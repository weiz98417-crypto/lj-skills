#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""upgrade.py — lj-skills 套件安全更新、哈希锁校验、事务备份与自动回滚引擎（零依赖）。

核心设计：
  · 分发态与源码态分离，更新后生成 skills-lock.json（确定性目录 SHA-256 哈希），防静默漂移；
  · 仅允许 git pull --ff-only；工作区有未提交修改或本地领先提交时直接中止，绝不 reset --hard；
  · 拉取后先在源码态完成构建 + verify + audit.py --quick，再备份并原子镜像至 ~/.agents/skills；
  · 镜像同步 ~/.agents/bin/lj-gate.py 与 ~/.claude/commands/lj-*.md；
  · 装后对安装态跑 audit.py --quick，任一项失败立即自动回滚至升级前快照；
  · check 带 24h 本地缓存，弱网/离线零报错降级；支持 snooze 退避与随时 rollback。
"""

import argparse
import hashlib
import io
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timezone

LOCK_SCHEMA = "lj-skills-lock-2"
UPDATE_TTL_SECONDS = 24 * 3600
SNOOZE_HOURS = {1: 24, 2: 48, 3: 168}
SKILLS = [
    "lj-career-skill",
    "lj-efficiency-skill",
    "lj-industry-skill",
    "lj-product-skill",
    "lj-proposal-skill",
    "lj-tech-radar",
    "lj-ui-copy-skill",
    "lj-skills",
]
SKIP_DIRS = frozenset(("__pycache__", ".git"))
SKIP_SUFFIX = (".pyc", ".tmp")
GITHUB_REPO_RE = re.compile(r"github\.com[:/]([^/\s]+)/([^/\s.]+?)(?:\.git)?/?$", re.I)


def _emit(text):
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass
    buf = getattr(sys.stdout, "buffer", None)
    if buf is not None:
        buf.write((text + "\n").encode("utf-8"))
        buf.flush()
    else:
        sys.stdout.write(text + "\n")


def _default_repo_root():
    # <repo_root>/lj-skills/scripts/upgrade.py
    return os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def _state_dir(override=None):
    if override:
        return os.path.abspath(override)
    env = (os.environ.get("LJ_STATE_DIR") or "").strip()
    if env:
        return os.path.abspath(env)
    return os.path.join(os.path.expanduser("~"), ".lj-skills")


def _default_dest():
    return os.path.join(os.path.expanduser("~"), ".agents", "skills")


def _default_gate_dest():
    return os.path.join(os.path.expanduser("~"), ".agents", "bin", "lj-gate.py")


def _default_commands_dest():
    return os.path.join(os.path.expanduser("~"), ".claude", "commands")


def _lock_path_for(dest, explicit=None):
    if explicit:
        return os.path.abspath(explicit)
    return os.path.join(os.path.dirname(os.path.abspath(dest)), "skills-lock.json")


def _atomic_write_text(path, content):
    d = os.path.dirname(path)
    if d:
        os.makedirs(d, exist_ok=True)
    tmp = path + ".tmp"
    with io.open(tmp, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(content)
    os.replace(tmp, path)


def _read_json(path, default=None):
    if not os.path.isfile(path):
        return default
    try:
        with io.open(path, encoding="utf-8", errors="replace") as fh:
            return json.load(fh)
    except Exception:
        return default


def _write_json(path, obj):
    _atomic_write_text(path, json.dumps(obj, ensure_ascii=False, indent=2) + "\n")


def _sha256_file(path):
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def compute_skill_hash(skill_dir):
    """计算单个技能目录的确定性哈希（跳过缓存与临时文件）。返回 (file_count, 'sha256:...')."""
    entries = []
    if not os.path.isdir(skill_dir):
        return 0, ""
    for dp, dns, fns in os.walk(skill_dir):
        dns[:] = sorted(d for d in dns if d not in SKIP_DIRS)
        for fn in sorted(fns):
            if fn.endswith(SKIP_SUFFIX):
                continue
            full = os.path.join(dp, fn)
            rel = os.path.relpath(full, skill_dir).replace(os.sep, "/")
            entries.append(f"{rel}:{_sha256_file(full)}")
    digest = hashlib.sha256("\n".join(entries).encode("utf-8")).hexdigest()
    return len(entries), f"sha256:{digest}"


def build_lock_data(dest, version, commit="", skills=None):
    want = list(skills or SKILLS)
    skill_map = {}
    for sk in want:
        sdir = os.path.join(dest, sk)
        if not os.path.isdir(sdir):
            continue
        cnt, h = compute_skill_hash(sdir)
        skill_map[sk] = {"file_count": cnt, "computedHash": h}
    return {
        "schema": LOCK_SCHEMA,
        "version": version,
        "commit": commit,
        "updated_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "skills": skill_map,
    }


def verify_lock(dest, lock_path=None):
    """校验磁盘上技能目录哈希与 skills-lock.json 是否一致。返回 (ok, problems, lock_obj)."""
    lp = _lock_path_for(dest, lock_path)
    lock_obj = _read_json(lp)
    if not isinstance(lock_obj, dict) or not isinstance(lock_obj.get("skills"), dict):
        return False, [f"锁文件缺失或损坏：{lp}"], None
    problems = []
    for sk, info in sorted(lock_obj["skills"].items()):
        sdir = os.path.join(dest, sk)
        if not os.path.isdir(sdir):
            problems.append(f"缺失目录：{sk}")
            continue
        cnt, actual = compute_skill_hash(sdir)
        want_hash = info.get("computedHash")
        if actual != want_hash:
            problems.append(f"哈希不一致：{sk}（预期文件 {info.get('file_count')} / 实际 {cnt}）")
    return len(problems) == 0, problems, lock_obj


def _read_local_version(root):
    chg = os.path.join(root, "lj-skills", "CHANGELOG.md")
    pat = re.compile(r"^##\s+v?(\d+\.\d+(?:\.\d+)?)\b")
    if os.path.isfile(chg):
        try:
            for ln in io.open(chg, encoding="utf-8", errors="replace"):
                m = pat.match(ln.strip())
                if m:
                    return m.group(1)
        except Exception:
            pass
    return "unknown"


def _run_cmd(cmd, cwd=None, timeout=30):
    proc = subprocess.run(
        cmd,
        cwd=cwd,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=timeout,
    )
    return proc.returncode, proc.stdout or ""


def _git_info(repo):
    info = {"is_git": False, "sha": "", "dirty": False, "ahead": 0, "remote_url": ""}
    if not os.path.isdir(os.path.join(repo, ".git")):
        return info
    rc, out = _run_cmd(["git", "rev-parse", "--short=7", "HEAD"], cwd=repo, timeout=5)
    if rc != 0:
        return info
    info["is_git"] = True
    info["sha"] = out.strip()
    rc_st, out_st = _run_cmd(["git", "status", "--porcelain"], cwd=repo, timeout=5)
    if rc_st == 0 and out_st.strip():
        info["dirty"] = True
    rc_ah, out_ah = _run_cmd(["git", "rev-list", "--count", "@{u}..HEAD"], cwd=repo, timeout=5)
    if rc_ah == 0:
        try:
            info["ahead"] = int(out_ah.strip())
        except ValueError:
            pass
    rc_rm, out_rm = _run_cmd(["git", "remote", "get-url", "origin"], cwd=repo, timeout=5)
    if rc_rm == 0:
        info["remote_url"] = out_rm.strip()
    return info


def _fetch_remote_sha(repo, remote_url="", timeout=6):
    """优先 git ls-remote，失败时降级 GitHub releases.atom。返回 (remote_sha, remote_version, status)."""
    if os.path.isdir(os.path.join(repo, ".git")):
        try:
            rc, out = _run_cmd(["git", "ls-remote", "origin", "refs/heads/main"], cwd=repo, timeout=timeout)
            if rc == 0 and out.strip():
                sha = out.strip().split()[0][:7]
                return sha, "", "ok_git"
        except Exception:
            pass

    m = GITHUB_REPO_RE.search(remote_url or "")
    if m:
        owner, name = m.group(1), m.group(2)
        url = f"https://github.com/{owner}/{name}/releases.atom"
        try:
            ua_ver = _read_local_version(repo)
            req = urllib.request.Request(url, headers={"User-Agent": f"lj-skills-upgrade/{ua_ver}"})
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                raw = resp.read()
            root = ET.fromstring(raw)
            ns = {"a": "http://www.w3.org/2005/Atom"}
            entry = root.find("a:entry", ns)
            if entry is not None:
                title = (entry.findtext("a:title", "", ns) or "").strip()
                ver = title.lstrip("v") if re.match(r"^v?\d+\.\d+", title) else ""
                return "", ver, "ok_atom"
        except Exception:
            pass
    return "", "", "offline_skipped"


def _ver_tuple(v):
    nums = re.findall(r"\d+", str(v or ""))
    return tuple(int(n) for n in nums[:3]) if nums else ()


def check_update(repo=None, state_dir=None, force=False, offline=False, ttl_seconds=UPDATE_TTL_SECONDS):
    repo_root = os.path.abspath(repo or _default_repo_root())
    sdir = _state_dir(state_dir)
    cache_path = os.path.join(sdir, "update-check.json")
    now = int(time.time())
    cached = _read_json(cache_path, {}) or {}
    if not force and cached.get("checked_at") and (now - int(cached["checked_at"])) < ttl_seconds:
        res = dict(cached)
        res["from_cache"] = True
        return res

    local_ver = _read_local_version(repo_root)
    ginfo = _git_info(repo_root)
    local_sha = ginfo["sha"]
    remote_sha = cached.get("remote_sha", "")
    remote_ver = cached.get("remote_version", "")
    net_status = "offline_skipped"
    update_available = bool(cached.get("update_available", False))

    if not offline:
        r_sha, r_ver, net_status = _fetch_remote_sha(repo_root, ginfo.get("remote_url", ""))
        if net_status == "ok_git":
            remote_sha = r_sha
            remote_ver = ""
            update_available = bool(local_sha and remote_sha and local_sha != remote_sha)
        elif net_status == "ok_atom":
            remote_ver = r_ver
            remote_sha = ""
            lt, rt = _ver_tuple(local_ver), _ver_tuple(remote_ver)
            update_available = bool(lt and rt and rt > lt)

    rec = {
        "checked_at": now,
        "local_version": local_ver,
        "local_sha": local_sha,
        "remote_sha": remote_sha,
        "remote_version": remote_ver,
        "update_available": update_available,
        "network_status": net_status,
        "snooze_until": cached.get("snooze_until", 0),
        "snooze_level": cached.get("snooze_level", 0),
        "repo_root": repo_root,
    }
    _write_json(cache_path, rec)
    rec["from_cache"] = False
    return rec


def snooze_update(state_dir=None, now_ts=None):
    sdir = _state_dir(state_dir)
    cache_path = os.path.join(sdir, "update-check.json")
    rec = _read_json(cache_path, {}) or {}
    now = int(time.time() if now_ts is None else now_ts)
    level = min(3, int(rec.get("snooze_level") or 0) + 1)
    hours = SNOOZE_HOURS[level]
    rec["snooze_level"] = level
    rec["snooze_until"] = now + hours * 3600
    _write_json(cache_path, rec)
    return rec, hours


def _mirror_tree(src_dir, dst_dir):
    os.makedirs(dst_dir, exist_ok=True)
    want_rels = set()
    copied = 0
    for dp, dns, fns in os.walk(src_dir):
        dns[:] = sorted(d for d in dns if d not in SKIP_DIRS)
        for fn in sorted(fns):
            if fn.endswith(SKIP_SUFFIX):
                continue
            sfp = os.path.join(dp, fn)
            rel = os.path.relpath(sfp, src_dir)
            want_rels.add(rel.replace(os.sep, "/"))
            dfp = os.path.join(dst_dir, rel)
            os.makedirs(os.path.dirname(dfp), exist_ok=True)
            shutil.copyfile(sfp, dfp)
            copied += 1
    removed = 0
    for dp, dns, fns in os.walk(dst_dir):
        dns[:] = [d for d in dns if d not in SKIP_DIRS]
        for fn in fns:
            if fn.endswith(SKIP_SUFFIX):
                continue
            dfp = os.path.join(dp, fn)
            rel = os.path.relpath(dfp, dst_dir).replace(os.sep, "/")
            if rel not in want_rels:
                os.remove(dfp)
                removed += 1
    return copied, removed


def _create_backup(backup_root, dest, gate_dest, commands_dest, lock_path, meta):
    ts = datetime.now().strftime("%Y%m%d-%H%M%S")
    bdir = os.path.join(backup_root, ts)
    suffix = 1
    while os.path.exists(bdir):
        bdir = os.path.join(backup_root, f"{ts}-{suffix}")
        suffix += 1
    os.makedirs(bdir, exist_ok=True)

    backed_skills = []
    for sk in SKILLS:
        sdir = os.path.join(dest, sk)
        if os.path.isdir(sdir):
            shutil.copytree(sdir, os.path.join(bdir, "skills", sk),
                            ignore=shutil.ignore_patterns("__pycache__", "*.pyc", "*.tmp"))
            backed_skills.append(sk)

    had_gate = False
    if gate_dest and os.path.isfile(gate_dest):
        os.makedirs(os.path.join(bdir, "bin"), exist_ok=True)
        shutil.copyfile(gate_dest, os.path.join(bdir, "bin", os.path.basename(gate_dest)))
        had_gate = True

    backed_cmds = []
    if commands_dest and os.path.isdir(commands_dest):
        for fn in sorted(os.listdir(commands_dest)):
            if fn.startswith("lj-") and fn.endswith(".md"):
                os.makedirs(os.path.join(bdir, "commands"), exist_ok=True)
                shutil.copyfile(os.path.join(commands_dest, fn), os.path.join(bdir, "commands", fn))
                backed_cmds.append(fn)

    had_lock = False
    if lock_path and os.path.isfile(lock_path):
        shutil.copyfile(lock_path, os.path.join(bdir, "skills-lock.json"))
        had_lock = True

    full_meta = dict(meta)
    full_meta.update({
        "backup_dir": bdir,
        "dest": os.path.abspath(dest),
        "gate_dest": os.path.abspath(gate_dest) if gate_dest else "",
        "commands_dest": os.path.abspath(commands_dest) if commands_dest else "",
        "lock_path": os.path.abspath(lock_path) if lock_path else "",
        "backed_skills": backed_skills,
        "had_gate": had_gate,
        "backed_cmds": backed_cmds,
        "had_lock": had_lock,
    })
    _write_json(os.path.join(bdir, "meta.json"), full_meta)
    return bdir


def _restore_backup(backup_dir):
    meta_path = os.path.join(backup_dir, "meta.json")
    meta = _read_json(meta_path)
    if not isinstance(meta, dict):
        raise ValueError(f"备份元数据缺失：{meta_path}")
    dest = meta["dest"]
    os.makedirs(dest, exist_ok=True)
    backed_set = set(meta.get("backed_skills") or [])
    for sk in SKILLS:
        target = os.path.join(dest, sk)
        b_sk = os.path.join(backup_dir, "skills", sk)
        if os.path.isdir(b_sk):
            if os.path.isdir(target):
                shutil.rmtree(target)
            shutil.copytree(b_sk, target)
        elif sk not in backed_set and os.path.isdir(target):
            shutil.rmtree(target)
    gate_dest = meta.get("gate_dest")
    if gate_dest:
        b_gate = os.path.join(backup_dir, "bin", os.path.basename(gate_dest))
        if meta.get("had_gate") and os.path.isfile(b_gate):
            os.makedirs(os.path.dirname(gate_dest), exist_ok=True)
            shutil.copyfile(b_gate, gate_dest)
        elif not meta.get("had_gate") and os.path.isfile(gate_dest):
            os.remove(gate_dest)

    cmd_dest = meta.get("commands_dest")
    if cmd_dest and os.path.isdir(cmd_dest):
        for fn in list(os.listdir(cmd_dest)):
            if fn.startswith("lj-") and fn.endswith(".md"):
                b_cmd = os.path.join(backup_dir, "commands", fn)
                if not os.path.isfile(b_cmd):
                    os.remove(os.path.join(cmd_dest, fn))
        b_cdir = os.path.join(backup_dir, "commands")
        if os.path.isdir(b_cdir):
            for fn in sorted(os.listdir(b_cdir)):
                shutil.copyfile(os.path.join(b_cdir, fn), os.path.join(cmd_dest, fn))

    lock_path = meta.get("lock_path")
    if lock_path:
        b_lock = os.path.join(backup_dir, "skills-lock.json")
        if meta.get("had_lock") and os.path.isfile(b_lock):
            shutil.copyfile(b_lock, lock_path)
        elif not meta.get("had_lock") and os.path.isfile(lock_path):
            os.remove(lock_path)
    return meta


def _latest_backup(state_dir=None):
    broot = os.path.join(_state_dir(state_dir), "backups")
    if not os.path.isdir(broot):
        return None
    dirs = [os.path.join(broot, d) for d in sorted(os.listdir(broot))
            if os.path.isfile(os.path.join(broot, d, "meta.json"))]
    return dirs[-1] if dirs else None


def apply_update(
    repo=None,
    dest=None,
    gate_dest=None,
    commands_dest=None,
    no_commands=False,
    no_pull=False,
    dry_run=False,
    skip_audit=False,
    state_dir=None,
    lock_path=None,
    post_audit_cmd=None,
):
    repo_root = os.path.abspath(repo or _default_repo_root())
    target_dest = os.path.abspath(dest or _default_dest())
    target_gate = os.path.abspath(gate_dest or _default_gate_dest())
    target_cmds = "" if no_commands else os.path.abspath(commands_dest or _default_commands_dest())
    sdir = _state_dir(state_dir)
    lp = _lock_path_for(target_dest, lock_path)

    ginfo = _git_info(repo_root)
    pre_sha = ginfo["sha"]

    # 阶段 A：脏树与分叉预检
    if not no_pull:
        if not ginfo["is_git"]:
            return {"ok": False, "stage": "preflight", "error": f"{repo_root} 不是 git 仓库，无法拉取更新"}
        if ginfo["dirty"]:
            return {"ok": False, "stage": "preflight", "error": "工作区存在未提交改动，已安全中止（绝不做破坏性重置）"}
        if ginfo["ahead"] > 0:
            return {"ok": False, "stage": "preflight", "error": f"本地领先上游 {ginfo['ahead']} 个提交，已中止拉取"}
        # 阶段 B：仅允许 ff-only 拉取
        rc, out = _run_cmd(["git", "pull", "--ff-only", "origin", "main"], cwd=repo_root, timeout=60)
        if rc != 0:
            return {"ok": False, "stage": "pull", "error": out.strip()[-500:]}
        ginfo = _git_info(repo_root)

    # 阶段 C：源态构建与验货
    bp = os.path.join(repo_root, "lj-skills", "scripts", "build-plugin.py")
    if not os.path.isfile(bp):
        return {"ok": False, "stage": "build", "error": f"缺少构建脚本：{bp}"}
    rc_b, out_b = _run_cmd([sys.executable, bp, "build", "--runtime", "both", "--no-zip"], cwd=repo_root, timeout=120)
    if rc_b != 0:
        return {"ok": False, "stage": "build", "error": out_b.strip()[-600:]}
    rc_v, out_v = _run_cmd([sys.executable, bp, "verify", "--runtime", "both"], cwd=repo_root, timeout=60)
    if rc_v != 0:
        return {"ok": False, "stage": "verify-pkg", "error": out_v.strip()[-600:]}
    if not skip_audit:
        audit_py = os.path.join(repo_root, "lj-skills", "scripts", "audit.py")
        rc_a, out_a = _run_cmd([sys.executable, audit_py, "--quick"], cwd=repo_root, timeout=120)
        if rc_a != 0:
            return {"ok": False, "stage": "source-audit", "error": out_a.strip()[-800:]}

    target_ver = _read_local_version(repo_root)
    pkg_root = os.path.join(repo_root, "dist", "claude", "lj-skills")
    if dry_run:
        return {
            "ok": True,
            "dry_run": True,
            "version": target_ver,
            "commit": ginfo["sha"],
            "dest": target_dest,
            "gate_dest": target_gate,
            "commands_dest": target_cmds,
            "lock_path": lp,
        }

    # 阶段 D：事务备份与原子镜像
    backup_dir = _create_backup(
        os.path.join(sdir, "backups"),
        target_dest,
        target_gate,
        target_cmds,
        lp,
        {"pre_sha": pre_sha, "target_version": target_ver, "target_sha": ginfo["sha"], "ts": int(time.time())},
    )

    total_copied = 0
    total_removed = 0
    try:
        os.makedirs(target_dest, exist_ok=True)
        for sk in SKILLS:
            src_sk = os.path.join(pkg_root, "skills", sk)
            if not os.path.isdir(src_sk):
                continue
            c, r = _mirror_tree(src_sk, os.path.join(target_dest, sk))
            total_copied += c
            total_removed += r

        src_gate = os.path.join(pkg_root, "bin", "lj-gate.py")
        if os.path.isfile(src_gate) and target_gate:
            os.makedirs(os.path.dirname(target_gate), exist_ok=True)
            shutil.copyfile(src_gate, target_gate)

        cmd_copied = 0
        if target_cmds:
            src_cmds = os.path.join(pkg_root, "commands")
            if os.path.isdir(src_cmds):
                os.makedirs(target_cmds, exist_ok=True)
                for fn in sorted(os.listdir(src_cmds)):
                    if fn.startswith("lj-") and fn.endswith(".md"):
                        shutil.copyfile(os.path.join(src_cmds, fn), os.path.join(target_cmds, fn))
                        cmd_copied += 1

        lock_obj = build_lock_data(target_dest, target_ver, commit=ginfo["sha"])
        _write_json(lp, lock_obj)
    except Exception as exc:
        _restore_backup(backup_dir)
        return {"ok": False, "stage": "mirror", "rolled_back": True, "backup_dir": backup_dir, "error": str(exc)}

    # 阶段 E：装后门禁 + 失败自动回滚
    if not skip_audit or post_audit_cmd is not None:
        inst_audit = os.path.join(target_dest, "lj-skills", "scripts", "audit.py")
        cmd = post_audit_cmd or [sys.executable, "-S", inst_audit, "--quick"]
        rc_pa, out_pa = _run_cmd(cmd, cwd=target_dest, timeout=120)
        if rc_pa != 0:
            _restore_backup(backup_dir)
            return {
                "ok": False,
                "stage": "post-audit",
                "rolled_back": True,
                "backup_dir": backup_dir,
                "pre_sha": pre_sha,
                "error": out_pa.strip()[-800:],
            }

    # 刷新本地缓存状态
    cache_path = os.path.join(sdir, "update-check.json")
    _write_json(cache_path, {
        "checked_at": int(time.time()),
        "local_version": target_ver,
        "local_sha": ginfo["sha"],
        "remote_sha": ginfo["sha"],
        "remote_version": target_ver,
        "update_available": False,
        "network_status": "synced",
        "snooze_until": 0,
        "snooze_level": 0,
        "repo_root": repo_root,
    })

    return {
        "ok": True,
        "dry_run": False,
        "version": target_ver,
        "commit": ginfo["sha"],
        "copied": total_copied,
        "removed": total_removed,
        "commands_copied": cmd_copied,
        "backup_dir": backup_dir,
        "lock_path": lp,
    }


def _selfcheck():
    checks = []

    def ok(label, cond):
        checks.append((label, bool(cond)))

    tmp = tempfile.mkdtemp(prefix="lj_upgrade_sc_")
    try:
        sdir = os.path.join(tmp, "state")
        dest = os.path.join(tmp, "agents", "skills")
        gate_dest = os.path.join(tmp, "agents", "bin", "lj-gate.py")
        cmd_dest = os.path.join(tmp, "claude", "commands")
        lp = _lock_path_for(dest)

        # 构造最小旧版安装态
        old_sk = os.path.join(dest, "lj-product-skill")
        os.makedirs(old_sk, exist_ok=True)
        _atomic_write_text(os.path.join(old_sk, "SKILL.md"), "OLD_VER\n")
        _atomic_write_text(os.path.join(old_sk, "stale-file.md"), "STALE\n")
        os.makedirs(os.path.dirname(gate_dest), exist_ok=True)
        _atomic_write_text(gate_dest, "# OLD GATE\n")
        os.makedirs(cmd_dest, exist_ok=True)
        _atomic_write_text(os.path.join(cmd_dest, "custom.md"), "KEEP_ME\n")
        old_lock = build_lock_data(dest, "2.14.0", commit="oldsha0")
        _write_json(lp, old_lock)

        # 1. verify-lock 正常通过
        ok_l1, prob_l1, _ = verify_lock(dest, lp)
        ok("verify-lock passes on clean tree", ok_l1 and not prob_l1)

        # 2. 篡改文件后 verify-lock 检出漂移
        _atomic_write_text(os.path.join(old_sk, "SKILL.md"), "TAMPERED\n")
        ok_l2, prob_l2, _ = verify_lock(dest, lp)
        ok("verify-lock detects tampered file", (not ok_l2) and any("lj-product-skill" in p for p in prob_l2))
        _atomic_write_text(os.path.join(old_sk, "SKILL.md"), "OLD_VER\n")

        # 3. 构造最小假仓库（含 build-plugin.py）
        repo = os.path.join(tmp, "repo")
        os.makedirs(os.path.join(repo, "lj-skills", "scripts"), exist_ok=True)
        _atomic_write_text(os.path.join(repo, "lj-skills", "CHANGELOG.md"), "## v2.14.3（2026-12-27）\n")
        pkg_sk = os.path.join(repo, "dist", "claude", "lj-skills", "skills", "lj-product-skill")
        os.makedirs(pkg_sk, exist_ok=True)
        _atomic_write_text(os.path.join(pkg_sk, "SKILL.md"), "NEW_VER\n")
        pkg_bin = os.path.join(repo, "dist", "claude", "lj-skills", "bin")
        os.makedirs(pkg_bin, exist_ok=True)
        _atomic_write_text(os.path.join(pkg_bin, "lj-gate.py"), "# NEW GATE\n")
        pkg_cmd = os.path.join(repo, "dist", "claude", "lj-skills", "commands")
        os.makedirs(pkg_cmd, exist_ok=True)
        _atomic_write_text(os.path.join(pkg_cmd, "lj-product.md"), "# cmd\n")
        _atomic_write_text(
            os.path.join(repo, "lj-skills", "scripts", "build-plugin.py"),
            "import sys; sys.exit(0)\n",
        )

        # 4. dry-run 不修改目标目录
        dr = apply_update(
            repo=repo, dest=dest, gate_dest=gate_dest, commands_dest=cmd_dest,
            no_pull=True, dry_run=True, skip_audit=True, state_dir=sdir,
        )
        ok("dry-run leaves destination untouched",
           dr["ok"] and dr["dry_run"] and io.open(os.path.join(old_sk, "SKILL.md"), encoding="utf-8").read() == "OLD_VER\n")

        # 5. 装后门禁失败自动回滚（恢复旧 SKILL.md、stale-file、旧 gate，保留用户 custom.md）
        rb_res = apply_update(
            repo=repo, dest=dest, gate_dest=gate_dest, commands_dest=cmd_dest,
            no_pull=True, skip_audit=True, state_dir=sdir,
            post_audit_cmd=[sys.executable, "-c", "import sys; print('post fail'); sys.exit(1)"],
        )
        ok("post-audit failure triggers auto-rollback",
           (not rb_res["ok"]) and rb_res.get("rolled_back") is True
           and io.open(os.path.join(old_sk, "SKILL.md"), encoding="utf-8").read() == "OLD_VER\n"
           and os.path.isfile(os.path.join(old_sk, "stale-file.md"))
           and io.open(gate_dest, encoding="utf-8").read() == "# OLD GATE\n"
           and os.path.isfile(os.path.join(cmd_dest, "custom.md"))
           and not os.path.exists(os.path.join(cmd_dest, "lj-product.md")))

        # 6. 正常 apply 镜像更新、清理旧文件、生成新 lockfile、保留非 lj-* 命令
        ok_res = apply_update(
            repo=repo, dest=dest, gate_dest=gate_dest, commands_dest=cmd_dest,
            no_pull=True, skip_audit=True, state_dir=sdir,
            post_audit_cmd=[sys.executable, "-c", "import sys; sys.exit(0)"],
        )
        ok_l3, _, lock3 = verify_lock(dest, lp)
        ok("apply mirrors skills/gate/commands and writes valid lockfile",
           ok_res["ok"] and ok_l3 and lock3["version"] == "2.14.3"
           and io.open(os.path.join(old_sk, "SKILL.md"), encoding="utf-8").read() == "NEW_VER\n"
           and not os.path.exists(os.path.join(old_sk, "stale-file.md"))
           and os.path.isfile(os.path.join(cmd_dest, "lj-product.md"))
           and os.path.isfile(os.path.join(cmd_dest, "custom.md")))

        # 7. rollback 恢复上一版备份
        meta_rb = _restore_backup(ok_res["backup_dir"])
        ok_l4, _, lock4 = verify_lock(dest, lp)
        ok("rollback restores previous snapshot and lockfile",
           meta_rb["target_version"] == "2.14.3" and ok_l4 and lock4["version"] == "2.14.0"
           and io.open(os.path.join(old_sk, "SKILL.md"), encoding="utf-8").read() == "OLD_VER\n")

        # 8. snooze 退避梯度 24 -> 48 -> 168
        _, h1 = snooze_update(state_dir=sdir, now_ts=1000)
        _, h2 = snooze_update(state_dir=sdir, now_ts=1000)
        _, h3 = snooze_update(state_dir=sdir, now_ts=1000)
        _, h4 = snooze_update(state_dir=sdir, now_ts=1000)
        ok("snooze backs off 24h -> 48h -> 168h", (h1, h2, h3, h4) == (24, 48, 168, 168))

        # 9. offline check 返回缓存或本地版本不报错，且 TTL 内二次读取命中缓存
        chk = check_update(repo=repo, state_dir=sdir, force=True, offline=True)
        ok("offline check succeeds cleanly with local version",
           chk["local_version"] == "2.14.3" and chk["network_status"] == "offline_skipped")
        chk2 = check_update(repo=repo, state_dir=sdir, force=False, offline=True)
        ok("second check within TTL returns cached result", chk2.get("from_cache") is True)

        # 10. 脏 git 仓库必须拒绝 pull
        dirty_repo = os.path.join(tmp, "dirty_git")
        os.makedirs(dirty_repo, exist_ok=True)
        rc_i, _ = _run_cmd(["git", "init"], cwd=dirty_repo, timeout=10)
        if rc_i == 0:
            _atomic_write_text(os.path.join(dirty_repo, "README.md"), "dirty\n")
            dres = apply_update(repo=dirty_repo, dest=dest, no_pull=False, state_dir=sdir, skip_audit=True)
            ok("dirty git tree is refused without destructive reset",
               (not dres["ok"]) and dres["stage"] == "preflight")
        else:
            ok("dirty git tree check skipped (git unavailable)", True)

        # 11. 跨通道切换（ok_atom -> ok_git）不得残留旧 remote_version
        mix_state = os.path.join(tmp, "mix_state")
        _write_json(os.path.join(mix_state, "update-check.json"), {
            "checked_at": 100,
            "local_version": "2.14.0",
            "local_sha": "aaa1111",
            "remote_sha": "",
            "remote_version": "2.99.9",
            "update_available": True,
            "network_status": "ok_atom",
            "snooze_until": 0,
            "snooze_level": 0,
            "repo_root": repo,
        })
        orig_fetch = globals()["_fetch_remote_sha"]
        try:
            globals()["_fetch_remote_sha"] = lambda _r, _u="", timeout=6: ("bbb2222", "", "ok_git")
            mres = check_update(repo=repo, state_dir=mix_state, force=True, offline=False)
            ok("ok_git clears stale remote_version from prior ok_atom cache",
               mres["remote_sha"] == "bbb2222" and mres["remote_version"] == "")
        finally:
            globals()["_fetch_remote_sha"] = orig_fetch

        # 12. 回滚必须清除备份后新增的受管技能目录
        rb_dest = os.path.join(tmp, "rb_skills")
        os.makedirs(os.path.join(rb_dest, "lj-product-skill"), exist_ok=True)
        _atomic_write_text(os.path.join(rb_dest, "lj-product-skill", "SKILL.md"), "OLD\n")
        bdir_new = _create_backup(os.path.join(tmp, "rb_bak"), rb_dest, "", "", "", {"pre_sha": "old"})
        os.makedirs(os.path.join(rb_dest, "lj-proposal-skill"), exist_ok=True)
        _atomic_write_text(os.path.join(rb_dest, "lj-proposal-skill", "SKILL.md"), "NEW\n")
        _restore_backup(bdir_new)
        ok("rollback removes newly added managed skill directory",
           os.path.isdir(os.path.join(rb_dest, "lj-product-skill"))
           and not os.path.exists(os.path.join(rb_dest, "lj-proposal-skill")))
    finally:
        shutil.rmtree(tmp, ignore_errors=True)

    misses = [lbl for lbl, passed in checks if not passed]
    _emit("[upgrade-selfcheck] checks=%d misses=%d" % (len(checks), len(misses)))
    for m in misses:
        _emit("  FAIL %s" % m)
    return 0 if not misses else 1


def main(argv=None):
    args_in = list(sys.argv[1:] if argv is None else argv)
    if "--selfcheck" in args_in:
        return _selfcheck()

    ap = argparse.ArgumentParser(description="lj-skills 安全更新与哈希锁管理器")
    sub = ap.add_subparsers(dest="cmd")

    p_chk = sub.add_parser("check")
    p_chk.add_argument("--repo", default=None)
    p_chk.add_argument("--force", action="store_true")
    p_chk.add_argument("--offline", action="store_true")
    p_chk.add_argument("--json", action="store_true")

    sub.add_parser("snooze")

    p_app = sub.add_parser("apply")
    p_app.add_argument("--repo", default=None)
    p_app.add_argument("--dest", default=None)
    p_app.add_argument("--gate-dest", default=None)
    p_app.add_argument("--commands-dest", default=None)
    p_app.add_argument("--no-commands", action="store_true")
    p_app.add_argument("--no-pull", action="store_true")
    p_app.add_argument("--dry-run", action="store_true")
    p_app.add_argument("--skip-audit", action="store_true")

    p_rb = sub.add_parser("rollback")
    p_rb.add_argument("--backup", default=None)

    p_vl = sub.add_parser("verify-lock")
    p_vl.add_argument("--dest", default=None)
    p_vl.add_argument("--lock", default=None)

    p_st = sub.add_parser("status")
    p_st.add_argument("--repo", default=None)
    p_st.add_argument("--dest", default=None)

    ns = ap.parse_args(args_in)
    if ns.cmd == "check":
        res = check_update(repo=ns.repo, force=ns.force, offline=ns.offline)
        if ns.json:
            _emit(json.dumps(res, ensure_ascii=False, indent=2))
        else:
            flag = "有更新" if res.get("update_available") else "已最新/未检出更新"
            src = "缓存" if res.get("from_cache") else res.get("network_status")
            _emit(f"本地 v{res.get('local_version')} ({res.get('local_sha') or '-'}) · "
                  f"远程 {res.get('remote_version') or res.get('remote_sha') or '-'} · {flag} [{src}]")
        return 0
    if ns.cmd == "snooze":
        _rec, hrs = snooze_update()
        _emit(f"✔ 已静默更新提醒 {hrs} 小时")
        return 0
    if ns.cmd == "apply":
        res = apply_update(
            repo=ns.repo, dest=ns.dest, gate_dest=ns.gate_dest,
            commands_dest=ns.commands_dest, no_commands=ns.no_commands,
            no_pull=ns.no_pull, dry_run=ns.dry_run, skip_audit=ns.skip_audit,
        )
        if not res["ok"]:
            rb = "（已自动回滚至升级前快照）" if res.get("rolled_back") else ""
            _emit(f"✘ 更新失败 [{res.get('stage')}]{rb}：{res.get('error')}")
            return 1
        if res.get("dry_run"):
            _emit(f"✔ [dry-run] 将同步 v{res['version']} ({res['commit'] or '-'}) → {res['dest']}"
                  f"，gate={res['gate_dest']}，commands={res['commands_dest'] or '跳过'}")
            return 0
        _emit(f"✔ 已更新至 v{res['version']} ({res['commit'] or '-'}) · "
              f"写入 {res['copied']} 个文件，清理 {res['removed']} 个旧文件，"
              f"命令薄壳 {res['commands_copied']} 个 · 锁文件 {res['lock_path']}")
        return 0
    if ns.cmd == "rollback":
        bdir = ns.backup or _latest_backup()
        if not bdir:
            _emit("✘ 未找到可用备份快照")
            return 1
        meta = _restore_backup(bdir)
        _emit(f"✔ 已回滚备份 {bdir}（原版本目标 v{meta.get('target_version')}，原提交 {meta.get('pre_sha') or '-'}）")
        return 0
    if ns.cmd == "verify-lock":
        dest = os.path.abspath(ns.dest or _default_dest())
        ok_l, probs, lock_obj = verify_lock(dest, ns.lock)
        if not ok_l:
            _emit(f"✘ 锁校验失败（{len(probs)} 项）：")
            for p in probs:
                _emit(f"  - {p}")
            return 1
        _emit(f"✔ 锁校验通过：v{lock_obj.get('version')} ({lock_obj.get('commit') or '-'}) · "
              f"{len(lock_obj.get('skills') or {})} 个技能目录哈希一致")
        return 0
    if ns.cmd == "status":
        repo_root = os.path.abspath(ns.repo or _default_repo_root())
        dest = os.path.abspath(ns.dest or _default_dest())
        ver = _read_local_version(repo_root)
        ginfo = _git_info(repo_root)
        ok_l, probs, lock_obj = verify_lock(dest)
        lock_txt = f"PASS (v{lock_obj.get('version')})" if ok_l else f"FAIL ({len(probs)})"
        latest = _latest_backup()
        cached = _read_json(os.path.join(_state_dir(), "update-check.json"), {}) or {}
        upd_txt = "有更新" if cached.get("update_available") else "无更新"
        _emit(f"源码 v{ver} ({ginfo['sha'] or '-'}, dirty={ginfo['dirty']}) · "
              f"锁状态 {lock_txt} · 缓存 {upd_txt} · 最近备份 {os.path.basename(latest) if latest else '无'}")
        return 0
    ap.print_help()
    return 2


if __name__ == "__main__":
    sys.exit(main())
