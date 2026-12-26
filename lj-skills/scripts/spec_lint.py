#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""spec_lint.py — 拿官方技能规范对照本套件的七个 SKILL.md（借它的口径，不借它的依赖）。

对照对象是 vendored 官方 skill-creator 的 `scripts/quick_validate.py`
（harness/skill-creator/scripts/quick_validate.py:42 起），那条口径是可核的：
  · frontmatter 必须是 `---` 开头的一段 YAML 字典；
  · 允许的键只有 name / description / license / allowed-tools / metadata / compatibility；
  · name 必填、kebab-case（小写字母数字与连字符）、不许首尾连字符或连着两个、≤64 字符，
    且要和目录名一致（官方打包脚本按目录名出 .skill 包，名字不一致就等于装上来两个技能）；
  · description 必填、≤1024 字符（超过就被运行时截断，截掉的后半句正好是把触发条件丢掉的那半句）。
这里只用标准库重实现同一套判据（官方那份要 PyYAML；本套件是给使用者装的，多一个依赖就多一次
「装不上然后照旧报绿」的风险）。frontmatter 解析取的是子集：只认顶层 `key: value`，遇到解析不出的
形状就报 problem，不静当作空。

除了官方四条，这里还兜住两条我们自己踩出来的：
  · `hooks` / `triggers` 这两个键在 v2.8.3 实测过：Qoder 与 Claude Code 两个运行时都不读技能
    frontmatter 的 hooks，写了等于没写，而它看着像「拦截已生效」——那比没写更坏，所以直接判红；
  · SKILL.md 正文超过 500 行（官方建议上限）。超了不报错只算警告，但警告必须报出来，
    不然没人知道自己超了。

用法：
  python lj-skills/scripts/spec_lint.py [--root 套件根] [--report 输出.txt]
  python lj-skills/scripts/spec_lint.py --selfcheck
默认不落盘（给了 --report 才写文件），stdout 只打 ASCII（这台机器控制台 cp936）。
退出码：0 通过 / 1 有 problem / 2 找不到任何 SKILL.md（找不到东西查不算通过）
"""
import argparse
import ast
import glob
import io
import os
import re
import sys

# 官方 ALLOWED_PROPERTIES（quick_validate.py:42），逐字抄自那份文件，不要在这里加自家键
ALLOWED_KEYS = {"name", "description", "license", "allowed-tools", "metadata", "compatibility"}
# 实测两个运行时都不读、写了只会让人误以为拦截已生效的键
DEAD_KEYS = {"hooks", "triggers"}
NAME_RE = re.compile(r"^[a-z0-9-]+$")
FM_RE = re.compile(r"^---\n(.*?)\n---", re.DOTALL)
NAME_MAX = 64
DESC_MAX = 1024
BODY_SOFT_MAX = 500
SOURCE_SUFFIX = (".py", ".md", ".sh", ".json", ".jsonl", ".txt", ".yaml", ".yml")


def parse_frontmatter(text):
    """返回 (dict, error)。只认顶层 `key: value` —— 套件里七个 SKILL.md 全是这个形状。
    缩进的嵌套键（metadata 下面挂东西）不当顶层键，解析不出来的行直接报 error：
    「解析失败」被当成「没有那个键」是假绿灯的一种常见形状。"""
    if not text.startswith("---"):
        return None, "no YAML frontmatter"
    m = FM_RE.match(text)
    if not m:
        return None, "frontmatter not closed with ---"
    out = {}
    for raw in m.group(1).split("\n"):
        if not raw.strip() or raw.lstrip().startswith("#"):
            continue
        if raw[:1] in (" ", "\t"):
            continue                       # 嵌套行，属顶层键的值，不单独成键
        if ":" not in raw:
            return None, "unparseable frontmatter line: %r" % raw
        key, _, val = raw.partition(":")
        out[key.strip()] = val.strip()
    return out, None


def check_frontmatter(fm, folder):
    """官方那四条 + 两个死键。返回 (problems, warnings)。"""
    problems, warnings = [], []
    if fm is None:
        return (["frontmatter unreadable"], [])
    dead = sorted(set(fm) & DEAD_KEYS)
    for k in dead:
        problems.append("key %r is never read by either runtime (measured v2.8.3) - "
                        "it only looks like enforcement" % k)
    unknown = sorted(set(fm) - ALLOWED_KEYS - DEAD_KEYS)
    for k in unknown:
        problems.append("unexpected frontmatter key %r (official allowlist: %s)"
                        % (k, ", ".join(sorted(ALLOWED_KEYS))))
    if "name" not in fm:
        problems.append("missing 'name'")
    else:
        name = fm["name"].strip()
        if not name:
            problems.append("empty 'name'")
        else:
            if not NAME_RE.match(name):
                problems.append("name %r is not kebab-case" % name)
            if name.startswith("-") or name.endswith("-") or "--" in name:
                problems.append("name %r has a leading/trailing/double hyphen" % name)
            if len(name) > NAME_MAX:
                problems.append("name is %d chars, limit %d" % (len(name), NAME_MAX))
            if name and folder and name != folder:
                problems.append("name %r != folder %r (packaging keys off the folder)"
                                % (name, folder))
    if "description" not in fm:
        problems.append("missing 'description'")
    else:
        desc = fm["description"].strip()
        if not desc:
            problems.append("empty 'description'")
        if len(desc) > DESC_MAX:
            problems.append("description is %d chars, limit %d (the runtime truncates the tail, "
                            "which is exactly the part that states when to trigger)"
                            % (len(desc), DESC_MAX))
        if "\\/" in desc or desc.startswith("<") or desc.endswith(">"):
            warnings.append("description has angle-bracket-ish content")
    return problems, warnings


def body_line_count(text):
    m = FM_RE.match(text)
    return text[:m.end()].count("\n") if m else 0, text.count("\n")


def leftover_verdict(path):
    """构建残留分两档：.bak/.tmp 是人为留下的，清掉就不会回来 → problem；
    __pycache__/*.pyc 是门禁每跑一次就再生成一份的 → 只算警告，但它得说出口
    （「整目录拷进 ~/.qoder/skills」那条手工路子会把它们一起带走）。"""
    norm = path.replace("\\", "/")
    base = norm.rsplit("/", 1)[-1]
    if "__pycache__" in norm or base.endswith(".pyc"):
        return "warning"
    if base.endswith((".bak", ".tmp")):
        return "problem"
    return None


def check_skill_dir(skill_dir):
    """一个技能目录的全部检查。返回 (problems, warnings, files_checked)。"""
    problems, warnings, files = [], [], []
    for path in sorted(glob.glob(os.path.join(skill_dir, "**", "*"), recursive=True)):
        if os.path.isdir(path):
            continue
        files.append(path)
    folder = os.path.basename(skill_dir.rstrip("/\\"))
    skill_md = os.path.join(skill_dir, "SKILL.md")
    if not os.path.isfile(skill_md):
        return (["SKILL.md missing"], warnings, len(files))
    text = io.open(skill_md, encoding="utf-8-sig", errors="replace").read()
    fm, err = parse_frontmatter(text)
    if err:
        problems.append("frontmatter: %s" % err)
    p, w = check_frontmatter(fm, folder)
    problems += p
    warnings += w
    front_lines, total_lines = body_line_count(text)
    body = total_lines - front_lines
    if body > BODY_SOFT_MAX:
        warnings.append("SKILL.md body is %d lines, official guidance says keep it under %d "
                        "(split into references/ and point at it)" % (body, BODY_SOFT_MAX))
    for path in files:
        base = os.path.basename(path)
        verdict = leftover_verdict(path)
        if verdict == "warning":
            warnings.append("bytecode leftover %s/%s (build excludes it; a manual folder copy "
                            "would carry it)" % (os.path.dirname(
                                path.replace("\\", "/")).rsplit("/", 1)[-1], base))
            continue
        if verdict == "problem":
            problems.append("backup/temp leftover in the skill dir: %s" % base)
            continue
        if not path.endswith(SOURCE_SUFFIX):
            continue
        try:
            body_text = io.open(path, encoding="utf-8").read()
        except (UnicodeDecodeError, IOError):
            continue
        # 拼出来而不是写死：本文件自己就含这个字面量，写死的话 lint 会把自己的源码当成待办
        TODO_TOKEN = u"TODO" + u":"
        if TODO_TOKEN in body_text:
            problems.append("TODO left in %s" % base)
        if path.endswith(".py"):
            try:
                ast.parse(body_text.encode("utf-8"))
            except SyntaxError as exc:
                problems.append("does not parse: %s line %s (%s)"
                                % (base, exc.lineno, exc.msg[:120]))
            except Exception as exc:
                warnings.append("parse check skipped for %s: %s" % (base, type(exc).__name__))
    return problems, warnings, len(files)


def discover(root):
    dirs = sorted(glob.glob(os.path.join(root, "lj-*", "SKILL.md")))
    return [os.path.dirname(p) for p in dirs
            if "dist" not in p.replace("\\", "/").split(os.sep)
            and "-workspace" not in os.path.basename(os.path.dirname(p))]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", default=None)
    ap.add_argument("--report", default=None)
    ap.add_argument("--selfcheck", action="store_true")
    args = ap.parse_args()
    if args.selfcheck:
        return _selfcheck()
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass
    root = args.root or os.path.dirname(os.path.dirname(
        os.path.dirname(os.path.abspath(__file__))))
    dirs = discover(root)
    if not dirs:
        sys.stdout.write("NO-SKILLS-UNDER %s\n" % root.encode("ascii", "replace").decode())
        return 2
    n_problems = n_warn = n_files = 0
    lines = []
    for d in dirs:
        problems, warnings, files = check_skill_dir(d)
        n_files += files
        n_problems += len(problems)
        n_warn += len(warnings)
        lines.append(os.path.basename(d))
        lines.append("  files=%d problems=%d warnings=%d" % (files, len(problems), len(warnings)))
        for p in problems:
            lines.append("  ! " + p)
        for w in warnings:
            lines.append("  ~ " + w)

    # 报告只在显式给了 --report 时落盘：默认写到「root 旁边」这一条在源目录里没事，
    # 装到 ~/.qoder/skills 后跑一次就在运行时树里留一个包外文件，下次装它会被报成残留。
    out = args.report
    if out:
        io.open(out, "w", encoding="utf-8", newline="\n").write(
            u"官方技能规范对照（口径来源：harness/skill-creator/scripts/quick_validate.py）\n"
            + u"\n".join(lines) + u"\n")
    sys.stdout.write("SPEC-LINT skills=%d files=%d problems=%d warnings=%d report=%s\n"
                     % (len(dirs), n_files, n_problems, n_warn,
                        os.path.basename(out).encode("ascii", "replace").decode()
                        if out else "-"))
    for line in lines:
        if line.startswith("  !") or line.startswith("  ~"):
            sys.stdout.write(line.encode("ascii", "replace").decode() + "\n")
    return 1 if n_problems else 0


def _selfcheck():
    """测的是本文件自己的判据，不是被检对象。canary 先跑：明知为假的必须被抓到。"""
    fails = []
    counted = [0]

    def case(label, cond):
        if not label.startswith("__canary"):
            counted[0] += 1
        try:
            ok = cond() if callable(cond) else cond
        except Exception as exc:
            ok = False
            label = "%s (raised %s)" % (label, type(exc).__name__)
        if not ok:
            fails.append(label)

    case("__canary__", 1 == 2)
    if "__canary__" not in fails:
        print("INSTRUMENT-VACUOUS: case() 判不出明知为假的用例")
        print("[spec-lint-selfcheck] checks=%d misses=1" % counted[0])
        return 1
    fails = [f for f in fails if not f.startswith("__canary")]

    good = {"name": "lj-demo-skill", "description": "does the thing when the user says X"}
    case("合规样张不报问题", lambda: check_frontmatter(dict(good), "lj-demo-skill")[0] == [])
    case("官方六个允许键之外报 problem", lambda: any(
        "unexpected" in p for p in check_frontmatter(
            dict(good, version="1"), "lj-demo-skill")[0]))
    case("hooks 判红（实测从不被读）", lambda: any(
        "never read" in p for p in check_frontmatter(dict(good, hooks="[]"), "lj-demo-skill")[0]))
    case("缺 name 报 problem", lambda: any(
        "missing 'name'" in p for p in check_frontmatter({"description": "d"}, "x")[0]))
    case("缺 description 报 problem", lambda: any(
        "missing 'description'" in p for p in check_frontmatter({"name": "x"}, "x")[0]))
    case("name 不是 kebab-case 报 problem", lambda: any(
        "kebab" in p for p in check_frontmatter(dict(good, name="LJ_Demo"), "LJ_Demo")[0]))
    case("name 与目录名不一致报 problem", lambda: any(
        "!= folder" in p for p in check_frontmatter(dict(good, name="other"), "lj-demo-skill")[0]))
    case("description 超 1024 报 problem", lambda: any(
        "1024" in p for p in check_frontmatter(dict(good, description=u"字" * 1025),
                                               "lj-demo-skill")[0]))
    case("description 正好 1024 不报", lambda: check_frontmatter(
        dict(good, description=u"字" * 1024), "lj-demo-skill")[0] == [])
    case("空 description 也算缺", lambda: any(
        "empty" in p for p in check_frontmatter(dict(good, description="   "), "lj-demo-skill")[0]))
    case("frontmatter 读不动时不报「没问题」", lambda: check_frontmatter(None, "x")[0] != [])
    case("解析不出来的行报 error", lambda: parse_frontmatter(u"---\nnonsense line\n---\n")[1]
         is not None)
    case("嵌套键不当顶层键", lambda: "author" not in (
        parse_frontmatter(u"---\nname: x\nmetadata:\n  author: y\n---\n")[0] or {}))
    # 构建残留分两档：判错的代价不同——.pyc 判成 problem 会让每次跑门禁的人都看见一盏修不掉的红灯
    case(".bak 判 problem", lambda: leftover_verdict(os.path.join(
        "lj-demo-skill", "references", "a.jsonl.bak")) == "problem")
    case("__pycache__ 里的 .pyc 只判 warning", lambda: leftover_verdict(os.path.join(
        "lj-skills", "scripts", "__pycache__", "gatekit.cpython-311.pyc")) == "warning")
    case("正常源码不误报", lambda: leftover_verdict(os.path.join(
        "lj-skills", "scripts", "gatekit.py")) is None)
    if counted[0] < 12:
        fails.append(u"自检项只有 %d 条" % counted[0])
    print("[spec-lint-selfcheck] checks=%d misses=%d" % (counted[0], len(fails)))
    for f in fails:
        print("  FAIL " + f)
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
