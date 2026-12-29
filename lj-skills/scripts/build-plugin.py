#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""把 lj-skills 套件打成一个可安装的技能包（Qoder / Claude Code 两种运行时）。

为什么要有这个脚本：装进运行时的副本和工作副本是两份东西，手工拷一次就漂移一次
（本机 ~/.claude/skills 那份停在 9/7，全部迭代成果从未达运行时）。这个脚本让
"打包 → 落盘 → 逐文件 hash 核对" 成为一条命令，并留 MANIFEST 供事后核。

用法:
  python build-plugin.py build  [--runtime qoder|claude|both] [--platform auto|win|posix]
                                [--with-evals] [--version X.Y.Z] [--out dist/]
  python build-plugin.py verify [--runtime ...]            # dist 里的包与源目录是否还一致
  python build-plugin.py install --runtime qoder [--dest 目录] [--force]
                                                             # 镜像到 ~/.qoder/skills，逐文件核对

默认排除 evals/：那是判分标准与角色扮演剧本，交付给使用者没有用处，而真实会话一旦读到
自己的评分口径，训练表现就不再是自然表现。
"""

import argparse
import glob
import hashlib
import io
import json
import os
import re
import shutil
import subprocess
import sys
import zipfile

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
SKILLS = ["lj-career-skill", "lj-efficiency-skill", "lj-industry-skill",
          "lj-product-skill", "lj-proposal-skill", "lj-tech-radar",
          "lj-ui-copy-skill", "lj-skills"]
EXCLUDE_DIRS = {"__pycache__", ".claude-plugin", ".git", ".DS_Store"}
# 内部路线图文档不随包交付；evals/ 由 --with-evals 控制，不放这里
EXCLUDE_NAMES = {"PLAN-v2-upgrade.md", ".DS_Store"}
EXCLUDE_SUFFIX = (".bak", ".tmp", ".pyc")
PLUGIN_NAME = "lj-skills"
VERSION_FALLBACK = "2.18.0"

HOOKS = {
    "qoder": {
        "root_var": "QODER_PLUGIN_ROOT",
        "manifest_dir": ".qoder-plugin",
        "manifest_extra": {"displayName": "LJ 技能套件（求职/行业/产品/效率/方案/技术雷达）",
                           "descriptionZh": "六个可直接使用的中文技能，含求职一条龙 lj-career-skill",
                           "skills": "./skills/"},
    },
    "claude": {
        "root_var": "CLAUDE_PLUGIN_ROOT",
        "manifest_dir": ".claude-plugin",
        "manifest_extra": {"skills": "./skills/"},
    },
}


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def rel(path):
    return path.replace("\\", "/")


def gather(src_dir, with_evals):
    out = []
    for dirpath, dirnames, filenames in os.walk(src_dir):
        dirnames[:] = sorted(d for d in dirnames if d not in EXCLUDE_DIRS)
        if not with_evals and rel(dirpath).endswith("/evals"):
            dirnames[:] = []
            continue
        for fn in sorted(filenames):
            if fn in EXCLUDE_NAMES:
                continue
            if rel(dirpath) == rel(src_dir) and fn in (".DS_Store",):
                continue
            if fn.endswith(EXCLUDE_SUFFIX):
                continue
            if not with_evals and fn == "evals.json":
                continue
            full = os.path.join(dirpath, fn)
            out.append((os.path.relpath(full, src_dir), full))
    return out


def detect_platform(pref):
    if pref != "auto":
        return pref
    return "win" if os.name == "nt" else "posix"


def gate_command(runtime, platform, root_var, mode):
    script = "${%s}/bin/lj-gate.%s" % (root_var, "cmd" if platform == "win" else "sh")
    if runtime == "claude":
        # Claude Code hooks 契约要求单字符串 command（不认独立 args 数组）
        if platform == "win":
            return {"type": "command", "command": 'cmd.exe /d /c "%s" %s' % (script, mode)}
        return {"type": "command", "command": 'bash "%s" %s' % (script, mode)}
    # Qoder hooks 契约使用 command + args 拆分格式
    if platform == "win":
        return {"type": "command", "command": "cmd.exe", "args": ["/d", "/c", script, mode]}
    return {"type": "command", "command": "bash", "args": [script, mode]}


def hooks_json(runtime, platform):
    # 检索计数钩子的 matcher：除 WebSearch/WebFetch 外还要带 Skill（lj-tech-radar 的雷达调用），
    # 否则 phase-2 的雷达阈值永远计不到。不把 Bash 挂进来是故意的——
    # 那会让每条 shell 命令都起五个子进程；anysearch CLI 这条路径的计数由技能自己写回 state。
    cfg = HOOKS[runtime]
    pre = dict(gate_command(runtime, platform, cfg["root_var"], "prewrite"))
    post = dict(gate_command(runtime, platform, cfg["root_var"], "count"))
    sess = dict(gate_command(runtime, platform, cfg["root_var"], "session-check"))
    pre.update(name="lj-gate-state-write", timeout=10)
    post.update(name="lj-gate-search-count", timeout=10)
    sess.update(name="lj-gate-session-check", timeout=5)
    return {
        "description": "lj-skills 机械门禁：写 state/账本/编号文档前做结构校验（不合法直接拦下并点名缺什么）+ 检索计数 + 会话启动只读提醒",
        "hooks": {
            "SessionStart": [{"hooks": [sess]}],
            "PreToolUse": [{"matcher": "Write|Edit", "hooks": [pre]}],
            "PostToolUse": [{"matcher": "WebSearch|WebFetch|Skill", "hooks": [post]}],
        },
    }


def verify_hooks_schema(pkg, runtime):
    """按宿主契约校验打包产物 hooks/hooks.json，防止格式错配静默失效。"""
    hp = os.path.join(pkg, "hooks", "hooks.json")
    errs = []
    if not os.path.isfile(hp):
        return ["hooks/hooks.json 缺失 [%s]" % runtime]
    try:
        doc = json.loads(io.open(hp, encoding="utf-8-sig").read())
    except Exception as exc:
        return ["hooks/hooks.json 解析失败 [%s]: %s" % (runtime, exc)]
    hooks = doc.get("hooks") if isinstance(doc, dict) else None
    if not isinstance(hooks, dict):
        return ["hooks/hooks.json 缺少 hooks 对象 [%s]" % runtime]
    for ev in ("SessionStart", "PreToolUse", "PostToolUse"):
        groups = hooks.get(ev)
        if not isinstance(groups, list) or not groups:
            errs.append("hooks.%s 缺失或为空 [%s]" % (ev, runtime))
            continue
        for gi, grp in enumerate(groups):
            items = grp.get("hooks") if isinstance(grp, dict) else None
            if not isinstance(items, list) or not items:
                errs.append("hooks.%s[%d].hooks 为空 [%s]" % (ev, gi, runtime))
                continue
            for hi, item in enumerate(items):
                if not isinstance(item, dict) or not isinstance(item.get("command"), str) or not item["command"].strip():
                    errs.append("hooks.%s[%d].hooks[%d] command 非法 [%s]" % (ev, gi, hi, runtime))
                    continue
                if runtime == "claude" and "args" in item:
                    errs.append("hooks.%s[%d].hooks[%d] Claude 格式不允许包含 args 数组 [%s]" % (ev, gi, hi, runtime))
                if runtime == "qoder":
                    args_v = item.get("args")
                    if not isinstance(args_v, list) or not args_v:
                        errs.append("hooks.%s[%d].hooks[%d] Qoder 格式缺少非空 args 数组 [%s]" % (ev, gi, hi, runtime))
    return errs


def launcher_scripts():
    note = "门禁自身出问题不能拦住使用者的活，一律 0 退出"
    target = "bin\\lj-gate.py"
    win = ("@echo off\r\n"
           "setlocal enableextensions\r\n"
           'set "gate=%~dp0..' + "\\" + target + '"\r\n'
           'python -S "%gate%" %* 2>nul\r\n'
           "if %errorlevel%==0 exit /b 0\r\n"
           'py -3 -S "%gate%" %* 2>nul\r\n'
           "if %errorlevel%==0 exit /b 0\r\n"
           'python "%gate%" %* 2>nul\r\n'
           "rem " + note + "\r\n"
           "exit /b 0\r\n")
    posix = ("#!/usr/bin/env bash\n"
             "# " + note + "\n"
             'root="$(cd "$(dirname "$0")/.." && pwd)"\n'
             'python3 -S "$root/bin/lj-gate.py" "$@" || true\n')
    return {"bin/lj-gate.cmd": win, "bin/lj-gate.sh": posix}


def write(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with io.open(path, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(text)


def version_from_changelog():
    """只认版本标题行 `## vX.Y.Z`（取文件里第一条 = 最新一条）。
    原先的实现是"扫任意行、找含两个点的 token"，于是正文里的
    `current_best=v1-v2.8.3` 会被当成版本号写进 plugin.json。"""
    p = os.path.join(ROOT, "lj-skills", "CHANGELOG.md")
    head = re.compile(r"^##\s+v?(\d+\.\d+(?:\.\d+)?)\b")
    if os.path.isfile(p):
        for line in io.open(p, encoding="utf-8"):
            m = head.match(line.strip())
            if m:
                return m.group(1)
    return VERSION_FALLBACK


def version_consistency_problems(version, from_cli=False):
    """版本号必须在四处一致，否则包会带着旧号发出去。

    这轮撞上两次：一次是 build 跑在写台账之前，dist 里的 CHANGELOG 是旧的；
    一次是 VERSION_FALLBACK 停在旧号而真正取版来源是 CHANGELOG 标题行。
    这一把闸把"改版本号"变成要么四处齐改、要么 build 直接拒绝。
    """
    problems = []
    changelog = version_from_changelog()
    if from_cli:
        if changelog != version:
            problems.append("--version %s but CHANGELOG latest heading is v%s "
                            "(add the heading first, then build)" % (version, changelog))
    else:
        if version != changelog:
            problems.append("resolved version %s != CHANGELOG latest heading v%s" % (version, changelog))
        if version != VERSION_FALLBACK:
            problems.append("VERSION_FALLBACK=%s != %s (fallback would ship a stale number)"
                            % (VERSION_FALLBACK, version))
    readme = os.path.join(ROOT, "lj-skills", "README.md")
    marker = u"**\u73b0\u72b6 v%s**" % version            # 现状 v<version>
    if os.path.isfile(readme):
        if marker not in io.open(readme, encoding="utf-8").read():
            problems.append("lj-skills/README.md lacks the current-status marker for v%s" % version)
    else:
        problems.append("lj-skills/README.md missing")
    for pj in sorted(glob.glob(os.path.join(ROOT, "lj-*", ".claude-plugin", "plugin.json"))):
        if "/dist/" in pj.replace("\\", "/"):
            continue
        try:
            v = json.loads(io.open(pj, encoding="utf-8-sig").read()).get("version")
        except Exception as exc:
            problems.append("%s unreadable: %s" % (rel(pj), type(exc).__name__))
            continue
        if v != version:
            problems.append("%s version=%s != %s" % (rel(pj), v, version))
    return problems


def zip_pkg(pkg, runtime):
    """产出可交付 zip —— lj-career-skill/scripts/verify-package.sh 只吃 zip，
    没有这一步那条交付校验就一直悬着没东西可验。"""
    target = os.path.join(os.path.dirname(pkg), "%s-lj-skills.zip" % runtime)
    if os.path.isfile(target):
        os.remove(target)
    base = os.path.dirname(pkg)
    with zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED) as zf:
        for dirpath, dirnames, filenames in os.walk(pkg):
            dirnames.sort()
            for fn in sorted(filenames):
                full = os.path.join(dirpath, fn)
                zf.write(full, rel(os.path.relpath(full, base)))
    return target


def build(args):
    platform = detect_platform(args.platform)
    version = args.version or version_from_changelog()
    skew = version_consistency_problems(version, from_cli=bool(args.version))
    for p in skew:
        print("VERSION-SKEW %s" % p.encode("ascii", "replace").decode())
    if skew:
        raise SystemExit(2)
    runtimes = ["qoder", "claude"] if args.runtime == "both" else [args.runtime]
    summary = []
    for runtime in runtimes:
        cfg = HOOKS[runtime]
        pkg = os.path.join(args.out, runtime, PLUGIN_NAME)
        shutil.rmtree(pkg, ignore_errors=True)

        for skill in SKILLS:
            src = os.path.join(ROOT, skill)
            if not os.path.isdir(src):
                raise SystemExit("源目录缺失：%s" % src)
            for relpath, full in gather(src, args.with_evals):
                dst = os.path.join(pkg, "skills", skill, relpath.replace("/", os.sep))
                os.makedirs(os.path.dirname(dst), exist_ok=True)
                shutil.copyfile(full, dst)

        for relpath, text in launcher_scripts().items():
            write(os.path.join(pkg, relpath.replace("/", os.sep)), text)
        dispatcher = os.path.join(ROOT, "lj-skills", "assets", "lj-gate.py")
        if os.path.isfile(dispatcher):
            shutil.copyfile(dispatcher, os.path.join(pkg, "bin", "lj-gate.py"))

        cmd_src = os.path.join(ROOT, "commands")
        if os.path.isdir(cmd_src):
            for relpath, full in gather(cmd_src, True):
                dst = os.path.join(pkg, "commands", relpath.replace("/", os.sep))
                os.makedirs(os.path.dirname(dst), exist_ok=True)
                shutil.copyfile(full, dst)
        write(os.path.join(pkg, "hooks", "hooks.json"),
              json.dumps(hooks_json(runtime, platform), ensure_ascii=False, indent=2))

        manifest = {"name": PLUGIN_NAME, "version": version,
                    "description": "lj-skills suite: career coaching, industry, product, efficiency, proposal, tech radar",
                    "author": {"name": "lj"}}
        manifest.update(cfg["manifest_extra"])
        write(os.path.join(pkg, cfg["manifest_dir"], "plugin.json"),
              json.dumps(manifest, ensure_ascii=False, indent=2))

        entries = []
        for dirpath, dirnames, filenames in os.walk(pkg):
            dirnames.sort()
            for fn in sorted(filenames):
                if fn == "MANIFEST.txt":
                    continue
                full = os.path.join(dirpath, fn)
                entries.append("%s  %s" % (sha256(full), rel(os.path.relpath(full, pkg))))
        write(os.path.join(pkg, "MANIFEST.txt"), "\n".join(entries) + "\n")
        do_zip = not getattr(args, "no_zip", False)
        summary.append((runtime, pkg, len(entries), version, platform,
                        zip_pkg(pkg, runtime) if do_zip else None))
    return summary


def manifest_map(pkg):
    path = os.path.join(pkg, "MANIFEST.txt")
    if not os.path.isfile(path):
        raise SystemExit("包里没有 MANIFEST.txt，先 build")
    out = {}
    for line in io.open(path, encoding="utf-8"):
        line = line.strip()
        if line:
            out[line.split("  ", 1)[1]] = line.split("  ", 1)[0]
    return out


def expected_from_source(pkg, with_evals):
    """源目录里应当被原样拷进包的那些文件：{包内相对路径: 源文件绝对路径}。

    生成出来的文件（启动器、hooks.json、plugin.json、MANIFEST.txt）不在这里，它们由 build 现造，
    与源目录没有一一对应关系。
    """
    want = {}
    for skill in SKILLS:
        src = os.path.join(ROOT, skill)
        if not os.path.isdir(src):
            continue
        for relpath, full in gather(src, with_evals):
            want[("skills/%s/%s" % (skill, relpath)).replace("\\", "/")] = full
    cmd_src = os.path.join(ROOT, "commands")
    if os.path.isdir(cmd_src):
        for relpath, full in gather(cmd_src, True):
            want[("commands/%s" % relpath).replace("\\", "/")] = full
    dispatcher = os.path.join(ROOT, "lj-skills", "assets", "lj-gate.py")
    if os.path.isfile(dispatcher):
        want["bin/lj-gate.py"] = dispatcher
    return want


def verify(args):
    """两把检查都要过：包与自己 MANIFEST 一致（没被手改），且包与源目录逐文件同哈希（没打早了）。

    2026-10-08 之前这里只有前一把：源目录改完没重打时它照样报「213 个文件已核」，
    等于把"包是自己"说成"包是最新的"——本轮 CHANGELOG 与 SKILL.md 各撞过一次。
    """
    runtimes = ["qoder", "claude"] if args.runtime == "both" else [args.runtime]
    with_evals = bool(getattr(args, "with_evals", False))
    bad = 0
    for runtime in runtimes:
        pkg = os.path.join(args.out, runtime, PLUGIN_NAME)
        want = manifest_map(pkg)
        lost = 0
        for relpath, digest in sorted(want.items()):
            full = os.path.join(pkg, relpath.replace("/", os.sep))
            if not os.path.isfile(full):
                print("✘ 缺失 %s [%s]" % (relpath, runtime))
                bad += 1
                lost += 1
            elif sha256(full) != digest:
                print("✘ 包内被改 %s [%s]" % (relpath, runtime))
                bad += 1
                lost += 1

        exp = expected_from_source(pkg, with_evals)
        stale, absent = [], []
        for relpath, src in sorted(exp.items()):
            full = os.path.join(pkg, relpath.replace("/", os.sep))
            if not os.path.isfile(full):
                absent.append(relpath)
            elif sha256(src) != sha256(full):
                stale.append(relpath)
        generated = set(launcher_scripts()) | {"MANIFEST.txt"}
        cfg = HOOKS[runtime]
        generated.add("hooks/hooks.json")
        generated.add("%s/plugin.json" % cfg["manifest_dir"])
        extra = [r for r in want if r not in exp and r not in generated]

        if stale:
            for r in stale[:12]:
                print("✘ 源比包新（没重打）%s [%s]" % (r, runtime))
            if len(stale) > 12:
                print("  … 共 %d 个文件与源目录不一致" % len(stale))
            bad += len(stale)
        if absent:
            for r in absent[:8]:
                print("✘ 源里有而包里没有 %s [%s]" % (r, runtime))
            bad += len(absent)
        if extra:
            for r in extra[:8]:
                print("! 包里有而源里没有 %s [%s]" % (r, runtime))
            bad += len(extra)

        hook_errs = verify_hooks_schema(pkg, runtime)
        for he in hook_errs:
            print("✘ %s" % he)
        bad += len(hook_errs)

        tag = "✔" if bad == 0 else "✘"
        print("%s %s/%s：包内自核 %d 个文件，与源目录逐哈希比对 %d 个（不一致 %d，未打包 %d，多出 %d）"
              % (tag, runtime, PLUGIN_NAME, len(want), len(exp), len(stale), len(absent), len(extra)))
        if bad == 0 and not os.path.isfile(os.path.join(pkg, "MANIFEST.txt")):
            print("✘ 没有 MANIFEST.txt [%s]" % runtime)
            bad += 1
    return bad


def default_dest(runtime):
    home = os.path.expanduser("~")
    return os.path.join(home, ".qoder", "skills") if runtime == "qoder" \
        else os.path.join(home, ".claude", "skills")


def newest_source_mtime():
    """源目录里最新一次改动的时间。install 读的是 dist/ 里的包，源改完没 build
    就会把旧包镜像进运行时还报「已一致」，这个函数就是用来戳破它的。"""
    newest = 0.0
    for skill in SKILLS:
        base = os.path.join(ROOT, skill)
        for dp, dn, fn in os.walk(base):
            if EXCLUDE_DIRS.intersection(dp.split(os.sep)):
                continue
            for f in fn:
                if f in EXCLUDE_NAMES or f.endswith(EXCLUDE_SUFFIX):
                    continue
                if f == "evals.json" or os.sep + "evals" + os.sep in os.path.join(dp, f):
                    continue
                try:
                    m = os.path.getmtime(os.path.join(dp, f))
                except OSError:
                    continue
                if m > newest:
                    newest = m
    return newest


def install(args):
    pkg = os.path.join(args.out, args.runtime, PLUGIN_NAME)
    manifest_map(pkg)
    marker = os.path.join(pkg, "MANIFEST.txt")
    if os.path.isfile(marker) and newest_source_mtime() > os.path.getmtime(marker) + 2:
        print("⚠ 源目录比 %s 里的包新：先跑 build 再 install，否则装进运行时的还是旧版。"
              "（本轮仍按现有包安装）" % pkg)
    dest = args.dest or default_dest(args.runtime)
    os.makedirs(dest, exist_ok=True)
    copied, skipped, mismatched = 0, 0, []
    for skill in SKILLS:
        src_root = os.path.join(pkg, "skills", skill)
        if not os.path.isdir(src_root):
            continue
        for relpath, _ in gather(src_root, True):
            src = os.path.join(src_root, relpath.replace("/", os.sep))
            dst = os.path.join(dest, skill, relpath.replace("/", os.sep))
            if os.path.isfile(dst) and not args.force:
                if sha256(dst) == sha256(src):
                    skipped += 1
                    continue
                mismatched.append(rel(dst))
            os.makedirs(os.path.dirname(dst), exist_ok=True)
            shutil.copyfile(src, dst)
            copied += 1
    print("✔ 装入 %s：新写 %d 个文件，已一致跳过 %d 个" % (dest, copied, skipped))
    if mismatched:
        print("⚠ 覆盖前发现 %d 个内容与包不一致（可能是运行时里的手改或旧版）：" % len(mismatched))
        for m in mismatched[:20]:
            print("   - %s" % m)

    # 源里删掉的文件不会靠"复制"消失：装完必须比对一次，否则运行时留着上一版的幽灵入口。
    # 本轮实测：phase-gate.sh 从包里删了，~/.qoder/skills/lj-product-skill/scripts/ 里它还在且可执行。
    # 默认只点名不删（缓存类跳过）；确认要镜像删除才加 --prune。
    stale = []
    for skill in SKILLS:
        src_root = os.path.join(pkg, "skills", skill)
        dst_root = os.path.join(dest, skill)
        if not os.path.isdir(src_root) or not os.path.isdir(dst_root):
            continue
        # gather 交回来的是 os.sep 形状（Windows 是反斜杠），归一成 / 再比，否则永远对不上、整个目录都被当成残留
        want = {r.replace(os.sep, "/") for r, _ in gather(src_root, True)}
        for root, dirs, files in os.walk(dst_root):
            dirs[:] = [d for d in dirs if d != "__pycache__"]
            for name in files:
                if name.endswith(".pyc"):
                    continue
                relp = os.path.relpath(os.path.join(root, name), dst_root).replace(os.sep, "/")
                if relp not in want:
                    stale.append(os.path.join(skill, relp.replace("/", os.sep)))
    removed = 0
    if stale:
        for s in sorted(stale)[:20]:
            print("   STALE %s" % s)
        if len(stale) > 20:
            print("   ... 另有 %d 个" % (len(stale) - 20))
        if args.prune:
            for s in stale:
                path = os.path.join(dest, s)
                try:
                    os.remove(path)
                    removed += 1
                except OSError as exc:
                    print("   PRUNE-FAIL %s (%s)" % (s, type(exc).__name__))
            print("\u2714 --prune \u5df2\u5220\u9664 %d \u4e2a\u8fd0\u884c\u65f6\u591a\u51fa\u7684\u65e7\u6587\u4ef6" % removed)
        else:
            print("\u26a0 \u8fd0\u884c\u65f6\u6bd4\u5305\u591a\u51fa %d \u4e2a\u6587\u4ef6\uff08\u591a\u4e3a\u4e0a\u4e00\u7248\u672c\u6b8b\u7559\uff09\uff1b"
                  "\u8981\u6c42\u5b89\u88c5\u4fa7\u540c\u6b65\u5220\u9664\u5c31\u52a0 --prune\uff0c"
                  "\u5148\u5907\u4efd\u518d\u5220\u66f4\u7a33" % len(stale))
    print("提示：hooks 不随 skills 目录生效，需另外把包按插件方式安装（见 INSTALL.md），"
          "或在项目里放 .qoder/settings.json 的 hooks 段。hooks 只在**新会话**装载。")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("action", choices=["build", "verify", "install"])
    ap.add_argument("--runtime", choices=["qoder", "claude", "both"], default="both")
    ap.add_argument("--platform", choices=["auto", "win", "posix"], default="auto")
    ap.add_argument("--version", default=None)
    ap.add_argument("--out", default=os.path.join(ROOT, "dist"))
    ap.add_argument("--dest", default=None)
    ap.add_argument("--prune", action="store_true",
                    help="安装时把运行时多出的旧文件一并删掉（默认只点名）")
    ap.add_argument("--with-evals", action="store_true")
    ap.add_argument("--zip", action="store_true",
                    help="（现为默认行为，保留兼容旧命令）产出交付 zip，供 verify-package.sh 校验")
    ap.add_argument("--no-zip", dest="no_zip", action="store_true",
                    help="只出目录不出 zip：zip 默认每次都跟着重压，"
                         "否则 dist 里会留着上一版本的旧档，改名就当新版交出去")
    ap.add_argument("--force", action="store_true")
    args = ap.parse_args()
    sys.stdout.reconfigure(encoding="utf-8")

    if args.action == "build":
        for runtime, pkg, n, version, platform, zipped in build(args):
            print("✔ %s 包：%s（%d 文件，v%s，%s 启动器）" % (runtime, rel(pkg), n, version, platform))
            if zipped:
                print("✔ %s 交付 zip：%s（可喂给 lj-career-skill/scripts/verify-package.sh）" % (runtime, rel(zipped)))
    elif args.action == "verify":
        sys.exit(1 if verify(args) else 0)
    else:
        install(args)


if __name__ == "__main__":
    main()
