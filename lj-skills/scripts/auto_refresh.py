#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""auto_refresh.py — 套件共享 SWR（Stale-While-Revalidate）后台无感保鲜与运行态叠加层模块（零依赖）。

核心设计：
  · 静态底库（~/.agents/skills/ 与 Git 源码仓中的 .jsonl）保持只读、不破坏 skills-lock.json 哈希锁；
  · 后台刷新结果只写入用户目录 ~/.lj-skills/（stack-snapshot.json 与 atoms-overlay.json）；
  · 双触发入口（lj-gate.py session-check 以及 stack_sync/atoms_query 运行时）一律先返回现有结果，
    再以冷却期 + O_EXCL 原子锁 + 脱离进程在后台异步拉起刷新（零阻塞、不重复拉起）；
  · 设置环境变量 LJ_NO_AUTO_REFRESH=1 可全局关断后台拉起（CI / 离线测试零副作用）。

用法:
  python lj-skills/scripts/auto_refresh.py status
  python lj-skills/scripts/auto_refresh.py --selfcheck
"""

import argparse
import datetime
import io
import json
import os
import subprocess
import sys
import tempfile
import time

_HERE = os.path.dirname(os.path.abspath(__file__))
SUITE_ROOT = os.path.dirname(os.path.dirname(_HERE))
if _HERE not in sys.path:
    sys.path.insert(0, _HERE)

OVERLAY_SCHEMA = "atoms-overlay-1"
DEFAULT_COOLDOWN_SECONDS = 24 * 3600
STALE_LOCK_SECONDS = 600
PROTECTED_ATOM_FIELDS = (
    "effect_quote",
    "benchmark_note",
    "material_file",
    "material_entry",
    "source_url",
    "id",
    "schema_version",
)
OVERLAY_ALLOWED_FIELDS = (
    "status",
    "accessed_on",
    "review_days",
    "review_due",
    "note",
    "overlay_transport",
    "checked_at",
)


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


def state_dir(override=None):
    if override:
        return os.path.abspath(override)
    env = (os.environ.get("LJ_STATE_DIR") or "").strip()
    if env:
        return os.path.abspath(env)
    return os.path.join(os.path.expanduser("~"), ".lj-skills")


def overlay_path(override=None, sdir=None):
    if override:
        return os.path.abspath(override)
    env = (os.environ.get("LJ_ATOMS_OVERLAY") or "").strip()
    if env:
        return os.path.abspath(env)
    return os.path.join(state_dir(sdir), "atoms-overlay.json")


def meta_path(sdir=None):
    return os.path.join(state_dir(sdir), "auto-refresh-meta.json")


def lock_path(task, sdir=None):
    safe = "".join(ch for ch in str(task or "task") if ch.isalnum() or ch in ("-", "_")) or "task"
    return os.path.join(state_dir(sdir), f"auto-refresh-{safe}.lock")


def log_path(task, sdir=None):
    safe = "".join(ch for ch in str(task or "task") if ch.isalnum() or ch in ("-", "_")) or "task"
    return os.path.join(state_dir(sdir), f"auto-refresh-{safe}.log")


def auto_refresh_disabled():
    val = (os.environ.get("LJ_NO_AUTO_REFRESH") or "").strip().lower()
    return val in ("1", "true", "yes", "on")


def _atomic_write_text(path, content):
    d = os.path.dirname(os.path.abspath(path))
    if d:
        os.makedirs(d, exist_ok=True)
    tmp = path + f".{os.getpid()}.tmp"
    with io.open(tmp, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(content)
    os.replace(tmp, path)


def load_overlay(path=None, sdir=None):
    fp = overlay_path(path, sdir=sdir)
    if not os.path.isfile(fp):
        return {"schema": OVERLAY_SCHEMA, "updated_at": None, "lines": {}}
    try:
        with io.open(fp, encoding="utf-8-sig", errors="replace") as fh:
            doc = json.load(fh)
        if isinstance(doc, dict) and isinstance(doc.get("lines"), dict):
            return doc
    except Exception:
        pass
    return {"schema": OVERLAY_SCHEMA, "updated_at": None, "lines": {}}


def save_overlay(doc, path=None, sdir=None):
    fp = overlay_path(path, sdir=sdir)
    out = {
        "schema": OVERLAY_SCHEMA,
        "updated_at": datetime.datetime.now(datetime.timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z"),
        "lines": doc.get("lines") if isinstance(doc.get("lines"), dict) else {},
    }
    _atomic_write_text(fp, json.dumps(out, ensure_ascii=False, indent=2) + "\n")
    return fp


def _parse_iso_date(s):
    if not isinstance(s, str) or len(s) < 10:
        return None
    try:
        return datetime.date.fromisoformat(s[:10])
    except ValueError:
        return None


def merge_atom_with_overlay(line_name, row, overlay_doc):
    """将运行态保鲜叠加层合并到只读原子 dict（返回新 dict 或原 dict，绝不改受保护字段，不复活 retired）。"""
    if not isinstance(row, dict) or not isinstance(overlay_doc, dict):
        return row
    static_status = str(row.get("status") or "").strip().lower()
    if static_status == "retired":
        return row
    line_map = (overlay_doc.get("lines") or {}).get(line_name)
    if not isinstance(line_map, dict):
        return row
    aid = str(row.get("id") or "")
    ov = line_map.get(aid)
    if not isinstance(ov, dict):
        return row

    ov_acc = _parse_iso_date(ov.get("accessed_on"))
    row_acc = _parse_iso_date(row.get("accessed_on"))
    ov_checked = _parse_iso_date(ov.get("checked_at"))
    # 允许覆盖的条件：叠加层 accessed_on >= 原条目 accessed_on，或叠加层是更新日期的失败降级记录
    ov_is_newer_fail = (
        str(ov.get("status") or "") == "needs_recheck"
        and ov_checked is not None
        and (row_acc is None or ov_checked >= row_acc)
    )
    if not ov_is_newer_fail:
        if ov_acc is None:
            return row
        if row_acc is not None and ov_acc < row_acc:
            return row

    merged = dict(row)
    for k in OVERLAY_ALLOWED_FIELDS:
        if k in ov and k not in PROTECTED_ATOM_FIELDS:
            merged[k] = ov[k]
    merged["overlay_applied"] = True
    return merged


def _load_meta(sdir=None):
    fp = meta_path(sdir)
    if not os.path.isfile(fp):
        return {}
    try:
        with io.open(fp, encoding="utf-8-sig", errors="replace") as fh:
            doc = json.load(fh)
        return doc if isinstance(doc, dict) else {}
    except Exception:
        return {}


def _save_meta(doc, sdir=None):
    try:
        _atomic_write_text(meta_path(sdir), json.dumps(doc, ensure_ascii=False, indent=2) + "\n")
    except Exception:
        pass


def acquire_lock(task, sdir=None, stale_seconds=STALE_LOCK_SECONDS):
    """基于 os.O_CREAT|os.O_EXCL 的原子文件锁；超 stale_seconds 自动接管陈旧锁。"""
    lp = lock_path(task, sdir)
    os.makedirs(os.path.dirname(lp), exist_ok=True)
    now_ts = time.time()
    payload = json.dumps({"pid": os.getpid(), "ts": now_ts}, ensure_ascii=False)
    for _attempt in range(2):
        try:
            fd = os.open(lp, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
            try:
                os.write(fd, payload.encode("utf-8"))
            finally:
                os.close(fd)
            return True, lp
        except FileExistsError:
            try:
                age = now_ts - os.path.getmtime(lp)
            except OSError:
                continue
            if age > stale_seconds:
                try:
                    os.unlink(lp)
                except OSError:
                    return False, lp
                continue
            return False, lp
        except OSError:
            return False, lp
    return False, lp


def release_lock(task, rc=0, sdir=None):
    lp = lock_path(task, sdir)
    try:
        if os.path.isfile(lp):
            os.unlink(lp)
    except OSError:
        pass
    meta = _load_meta(sdir)
    rec = meta.get(task) if isinstance(meta.get(task), dict) else {}
    rec["last_done_ts"] = int(time.time())
    rec["last_rc"] = int(rc)
    meta[task] = rec
    _save_meta(meta, sdir)


def maybe_spawn_refresh(
    task,
    cmd,
    cooldown_seconds=DEFAULT_COOLDOWN_SECONDS,
    sdir=None,
    stale_seconds=STALE_LOCK_SECONDS,
    now_ts=None,
    force=False,
):
    """非阻塞脱离进程拉起后台保鲜任务。绝不等待子进程结束。"""
    if not force and auto_refresh_disabled():
        return {"spawned": False, "reason": "disabled"}

    ts = int(time.time() if now_ts is None else now_ts)
    meta = _load_meta(sdir)
    rec = meta.get(task) if isinstance(meta.get(task), dict) else {}
    last_spawn = int(rec.get("last_spawn_ts") or 0)
    if not force and cooldown_seconds > 0 and last_spawn > 0 and (ts - last_spawn) < int(cooldown_seconds):
        return {"spawned": False, "reason": "cooldown", "retry_in_s": int(cooldown_seconds) - (ts - last_spawn)}

    got, lp = acquire_lock(task, sdir=sdir, stale_seconds=stale_seconds)
    if not got:
        return {"spawned": False, "reason": "locked", "lock": lp}

    lg = log_path(task, sdir)
    os.makedirs(os.path.dirname(lg), exist_ok=True)
    log_fh = None
    try:
        log_fh = open(lg, "ab")
        kwargs = {
            "stdin": subprocess.DEVNULL,
            "stdout": log_fh,
            "stderr": subprocess.STDOUT,
            "close_fds": True,
        }
        if os.name == "nt":
            DETACHED_PROCESS = 0x00000008
            CREATE_NEW_PROCESS_GROUP = 0x00000200
            CREATE_NO_WINDOW = 0x08000000
            kwargs["creationflags"] = DETACHED_PROCESS | CREATE_NEW_PROCESS_GROUP | CREATE_NO_WINDOW
        else:
            kwargs["start_new_session"] = True
        env = dict(os.environ)
        env["PYTHONIOENCODING"] = "utf-8"
        if sdir:
            env["LJ_STATE_DIR"] = os.path.abspath(sdir)
        kwargs["env"] = env
        proc = subprocess.Popen(list(cmd), **kwargs)
    except Exception as exc:
        release_lock(task, rc=99, sdir=sdir)
        return {"spawned": False, "reason": f"spawn_error:{type(exc).__name__}"}
    finally:
        if log_fh is not None:
            try:
                log_fh.close()
            except Exception:
                pass

    meta[task] = {
        "last_spawn_ts": ts,
        "last_done_ts": int(rec.get("last_done_ts") or 0),
        "last_rc": rec.get("last_rc"),
        "pid": proc.pid,
        "log": lg,
    }
    _save_meta(meta, sdir)
    return {"spawned": True, "pid": proc.pid, "log": lg, "lock": lp}


def needs_stack_refresh(ttl_days=14, as_of=None):
    snap_env = (os.environ.get("LJ_STACK_SNAPSHOT") or "").strip()
    sp = snap_env if snap_env else os.path.join(os.path.expanduser("~"), ".lj-skills", "stack-snapshot.json")
    if not os.path.isfile(sp):
        return True, "missing"
    try:
        with io.open(sp, encoding="utf-8-sig", errors="replace") as fh:
            snap = json.load(fh)
        stamp = str(snap.get("updated_at") or "")[:10]
        if not stamp:
            entries = snap.get("entries") or {}
            dates = [str(v.get("retrieved_at") or "")[:10] for v in entries.values() if isinstance(v, dict) and v.get("retrieved_at")]
            stamp = max(dates) if dates else ""
        dt = _parse_iso_date(stamp)
        if dt is None:
            return True, "invalid_date"
        today = _parse_iso_date(as_of) or datetime.datetime.now(datetime.timezone.utc).date()
        age = (today - dt).days
        return (age > int(ttl_days)), f"age={age}d"
    except Exception:
        return True, "unreadable"


def _load_down_hosts(sdir=None):
    env = (os.environ.get("LJ_LIVENESS_CACHE") or "").strip()
    fp = os.path.abspath(env) if env else os.path.join(state_dir(sdir), "liveness-cache.json")
    if not os.path.isfile(fp):
        return {}
    try:
        with io.open(fp, encoding="utf-8-sig", errors="replace") as fh:
            doc = json.load(fh)
        dh = doc.get("down_hosts") if isinstance(doc, dict) else None
        return dh if isinstance(dh, dict) else {}
    except Exception:
        return {}


def _is_url_host_backed_off(url, down_hosts, today, backoff_days=7):
    if not url or not down_hosts or backoff_days <= 0:
        return False
    import urllib.parse
    host = urllib.parse.urlparse(str(url)).netloc.lower()
    rec = down_hosts.get(host)
    if not isinstance(rec, dict) or not rec.get("failed_on"):
        return False
    df = _parse_iso_date(rec.get("failed_on"))
    return df is not None and 0 <= (today - df).days < int(backoff_days)


def needs_atoms_refresh(suite_root=SUITE_ROOT, as_of=None, due_within=14, overlay_doc=None, down_hosts=None, backoff_days=7):
    """快速只读扫描三条原子线合并叠加层后是否存在逾期、due_within 天内到期或非退避 needs_recheck 条目。"""
    import lines_registry
    scripts_dir = os.path.join(suite_root, "lj-skills", "scripts")
    if not os.path.isdir(scripts_dir):
        return False, 0
    try:
        reg = lines_registry.load_lines(scripts_dir)["lines"]
    except Exception:
        return False, 0

    today = _parse_iso_date(as_of) or datetime.date.today()
    ov = overlay_doc if overlay_doc is not None else load_overlay()
    dh = down_hosts if down_hosts is not None else _load_down_hosts()
    pending = 0
    for ln in ("industry", "proposal", "efficiency"):
        entry = reg.get(ln) or {}
        sk_dir = os.path.join(suite_root, entry.get("skill_dir", ""))
        for rel in entry.get("atoms_rel") or []:
            fp = os.path.join(sk_dir, rel.replace("/", os.sep))
            if not os.path.isfile(fp):
                continue
            try:
                with io.open(fp, encoding="utf-8", errors="replace") as fh:
                    for raw in fh:
                        if not raw.strip():
                            continue
                        row = json.loads(raw)
                        merged = merge_atom_with_overlay(ln, row, ov)
                        st = str(merged.get("status") or "").strip().lower()
                        if st == "retired":
                            continue
                        if st == "needs_recheck":
                            if not _is_url_host_backed_off(merged.get("source_url"), dh, today, backoff_days):
                                pending += 1
                            continue
                        if st == "active":
                            due = _parse_iso_date(merged.get("review_due"))
                            if due is not None and (due - today).days <= int(due_within):
                                pending += 1
            except Exception:
                continue
    return pending > 0, pending


def _selfcheck():
    import concurrent.futures
    import shutil

    checks = []

    def ok(name, cond):
        checks.append((name, bool(cond)))

    tmp = tempfile.mkdtemp(prefix="lj_swr_")
    old_env = os.environ.get("LJ_NO_AUTO_REFRESH")
    try:
        os.environ.pop("LJ_NO_AUTO_REFRESH", None)
        # 1. overlay 合并：新日期覆盖、绝不改受保护字段
        base_row = {
            "id": "jl-b01",
            "status": "needs_recheck",
            "accessed_on": "2026-10-06",
            "review_days": 31,
            "review_due": "2026-11-06",
            "effect_quote": "中标金额：4985000.00元",
            "source_url": "https://example.gov.cn/1",
        }
        ov_doc = {
            "schema": OVERLAY_SCHEMA,
            "lines": {
                "proposal": {
                    "jl-b01": {
                        "status": "active",
                        "accessed_on": "2026-12-28",
                        "review_days": 365,
                        "review_due": "2027-12-28",
                        "effect_quote": "恶意篡改",
                        "checked_at": "2026-12-28",
                    }
                }
            },
        }
        merged = merge_atom_with_overlay("proposal", base_row, ov_doc)
        ok("overlay updates fresh fields without touching protected effect_quote",
           merged["status"] == "active" and merged["review_due"] == "2027-12-28"
           and merged["effect_quote"] == "中标金额：4985000.00元" and merged.get("overlay_applied") is True)
        # 2. 旧日期 overlay 不覆盖新静态条目
        newer_row = dict(base_row, status="active", accessed_on="2027-01-10", review_due="2028-01-10")
        not_over = merge_atom_with_overlay("proposal", newer_row, ov_doc)
        ok("older overlay does not overwrite newer static row", not_over["accessed_on"] == "2027-01-10")
        # 3. retired 永不被复活
        ret_row = dict(base_row, status="retired")
        ret_m = merge_atom_with_overlay("proposal", ret_row, ov_doc)
        ok("retired row is never resurrected by overlay", ret_m["status"] == "retired")
        # 4. 最新日期失败降级允许覆盖 active
        fail_ov = {"schema": OVERLAY_SCHEMA, "lines": {"proposal": {"jl-b01": {
            "status": "needs_recheck", "checked_at": "2026-12-29", "note": "502"}}}}
        fail_m = merge_atom_with_overlay("proposal", dict(base_row, status="active"), fail_ov)
        ok("newer failure overlay marks active row as needs_recheck", fail_m["status"] == "needs_recheck")
        # 5. O_EXCL 原子锁并发互斥（3 并发仅 1 个成功）
        with concurrent.futures.ThreadPoolExecutor(max_workers=3) as pool:
            futs = [pool.submit(acquire_lock, "race-test", tmp, 600) for _ in range(3)]
            wins = [f.result()[0] for f in futs]
        ok("atomic lock allows exactly 1 of 3 concurrent callers", wins.count(True) == 1)
        release_lock("race-test", rc=0, sdir=tmp)
        # 6. 陈旧锁自动接管
        slp = lock_path("stale-test", tmp)
        _atomic_write_text(slp, json.dumps({"pid": 99999, "ts": 1}))
        old_t = time.time() - 700
        os.utime(slp, (old_t, old_t))
        got_stale, _ = acquire_lock("stale-test", tmp, stale_seconds=600)
        ok("stale lock past threshold is reclaimed", got_stale is True)
        release_lock("stale-test", rc=0, sdir=tmp)
        # 7. LJ_NO_AUTO_REFRESH 开关关断
        os.environ["LJ_NO_AUTO_REFRESH"] = "1"
        dis = maybe_spawn_refresh("dis-task", [sys.executable, "-c", "pass"], sdir=tmp)
        ok("LJ_NO_AUTO_REFRESH=1 disables background spawn", dis["spawned"] is False and dis["reason"] == "disabled")
        os.environ.pop("LJ_NO_AUTO_REFRESH", None)
        # 8. 脱离子进程实跑：父进程零等待返回，子进程独立写出标记文件
        marker = os.path.join(tmp, "detached.ok")
        worker_code = (
            "import sys, time, os; "
            f"sys.path.insert(0, {repr(_HERE)}); "
            "import auto_refresh as AR; "
            "time.sleep(0.15); "
            f"open({repr(marker)}, 'w', encoding='utf-8').write('OK'); "
            f"AR.release_lock('bg-test', rc=0, sdir={repr(tmp)})"
        )
        t0 = time.perf_counter()
        sp = maybe_spawn_refresh("bg-test", [sys.executable, "-c", worker_code], cooldown_seconds=3600, sdir=tmp)
        spawn_ms = (time.perf_counter() - t0) * 1000.0
        ok("detached refresh spawns without blocking parent", sp["spawned"] is True and spawn_ms < 500.0)
        # 9. 冷却期防抖拦截
        cd = maybe_spawn_refresh("bg-test", [sys.executable, "-c", "pass"], cooldown_seconds=3600, sdir=tmp)
        ok("cooldown blocks duplicate spawn", cd["spawned"] is False and cd["reason"] == "cooldown")
        # 等待子进程落地标记文件
        deadline = time.time() + 5.0
        while not os.path.isfile(marker) and time.time() < deadline:
            time.sleep(0.05)
        ok("detached worker completes and writes marker independently",
           os.path.isfile(marker) and open(marker, encoding="utf-8").read() == "OK")
        # 10. 锁被子进程释放并记录 last_done_ts
        time.sleep(0.1)
        ok("detached worker releases lock on exit", not os.path.isfile(lock_path("bg-test", tmp)))
        # 11. overlay 落盘读写闭环
        op = save_overlay(ov_doc, sdir=tmp)
        reloaded = load_overlay(op)
        ok("overlay save/load roundtrip preserves entries",
           reloaded["schema"] == OVERLAY_SCHEMA and "jl-b01" in reloaded["lines"]["proposal"])
        # 12. 真实套件只读扫描可运行
        has_due, cnt = needs_atoms_refresh(SUITE_ROOT, as_of="2026-12-28", due_within=14, overlay_doc={"lines": {}})
        ok("needs_atoms_refresh scans real suite lines cleanly", isinstance(has_due, bool) and isinstance(cnt, int))
        # 13. down_hosts 退避屏蔽 needs_recheck，避免每天空转拉起后台进程
        d_today = datetime.date(2026, 12, 28)
        dh_map = {"www.ccgp-hubei.gov.cn": {"failed_on": "2026-12-28", "reason": "timeout"}}
        ok("down_hosts backoff masks failing host within 7d window",
           _is_url_host_backed_off("http://www.ccgp-hubei.gov.cn/notice/1.html", dh_map, d_today, 7)
           and not _is_url_host_backed_off("http://www.ccgp-hubei.gov.cn/notice/1.html", dh_map, datetime.date(2027, 1, 5), 7))
    finally:
        if old_env is None:
            os.environ.pop("LJ_NO_AUTO_REFRESH", None)
        else:
            os.environ["LJ_NO_AUTO_REFRESH"] = old_env
        shutil.rmtree(tmp, ignore_errors=True)

    misses = [n for n, passed in checks if not passed]
    _emit("[auto-refresh-selfcheck] checks=%d misses=%d" % (len(checks), len(misses)))
    for m in misses:
        _emit("  FAIL %s" % m)
    return 0 if not misses else 1


def main(argv=None):
    args_in = list(sys.argv[1:] if argv is None else argv)
    if "--selfcheck" in args_in:
        return _selfcheck()

    ap = argparse.ArgumentParser(description="SWR 后台无感自动保鲜与叠加层状态查看")
    sub = ap.add_subparsers(dest="cmd")
    sub.add_parser("status")
    ns = ap.parse_args(args_in)

    if ns.cmd == "status":
        s_stale, s_info = needs_stack_refresh()
        a_due, a_cnt = needs_atoms_refresh(SUITE_ROOT)
        meta = _load_meta()
        ov = load_overlay()
        ov_counts = {k: len(v) for k, v in (ov.get("lines") or {}).items() if isinstance(v, dict)}
        _emit(json.dumps({
            "disabled": auto_refresh_disabled(),
            "stack_needs_refresh": s_stale,
            "stack_info": s_info,
            "atoms_needs_refresh": a_due,
            "atoms_pending_count": a_cnt,
            "overlay_path": overlay_path(),
            "overlay_counts": ov_counts,
            "tasks": meta,
        }, ensure_ascii=False, indent=2))
        return 0
    ap.print_help()
    return 2


if __name__ == "__main__":
    sys.exit(main())
