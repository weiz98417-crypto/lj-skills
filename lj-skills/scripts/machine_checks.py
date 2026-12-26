#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""machine_checks.py — 把 eval 里「能机械判」的那几条断言真的跑一遍，而不是交给判分员的印象。

断言在 `evals/evals.json` 里可以是两种形状（两种都合法，混用也合法）：
  · 字符串 —— 靠判分员读正文判（现状，绝大多数）；
  · 对象 —— {"text": "断言原文", "machine": true, "checker": "scripts/gate.py",
             "checker_args": ["doc", "{artifact}"]}
             还可以带 "class": "structural"（与 eval_metadata.json 里的声明必须一致，
             eval_consistency 会核这一致性）。

`{artifact}` 会被换成产物路径；`checker` 相对技能目录解析，也可写 `$SUITE_ROOT/...`。
判据是那条命令的退出码：0 = 这条断言满足，非 0 = 不满足。为什么值得这么绕：这一轮所有假绿灯里，
最贵的一类是「断言写得很具体，判分员却只能凭印象说它过了」——凡是有现成脚本能判的，就不该留在那个位置。

为什么借这个形状而不引进依赖：不装 pytest、不装任何外部 runner，只借用「断言自带可执行判据」这一条，
判据本身仍是套件里已经在跑的那些脚本（gate.py / atoms_check / refcheck），不新造一套口径。

用法：
  python lj-skills/scripts/machine_checks.py --skill lj-proposal-skill --case 12 --artifact 提案.txt
  python lj-skills/scripts/machine_checks.py --skill lj-proposal-skill --list      # 只看哪些断言是机械的
  python lj-skills/scripts/machine_checks.py --selfcheck
退出码：0 全部机械断言通过 / 1 有断言不满足，或有 checker 跑不了 / 2 用法错、用例或技能不存在
"""
import argparse
import io
import json
import os
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))               # …/lj-skills/scripts
SUITE = os.path.dirname(os.path.dirname(HERE))
PLACEHOLDER = "{artifact}"
ASSERTION_KEYS = {"text", "machine", "checker", "checker_args", "class"}


def load_evals(root, skill):
    path = os.path.join(root, skill, "evals", "evals.json")
    if not os.path.isfile(path):
        return None, path
    return json.loads(io.open(path, encoding="utf-8-sig").read()), path


def machine_assertions(case):
    """返回该用例里 machine=true 的断言；字符串形状一律视为非机械（不动现状）。"""
    out = []
    for i, a in enumerate(case.get("assertions") or []):
        if isinstance(a, dict) and a.get("machine"):
            out.append((i, a))
    return out


def resolve_checker(raw, skill_dir, root):
    if raw.startswith("$SUITE_ROOT"):
        raw = raw.replace("$SUITE_ROOT", root).lstrip("/\\")
        return os.path.normpath(raw)
    return os.path.normpath(os.path.join(skill_dir, raw))


def _looks_like_path(s):
    """只有带分隔符或带扩展名的参数才是产物路径。
    不这么筛的话，`["state", "state/state-career.json"]` 里第一个 `state`（那是模式名）
    也会被当成 run 目录下的子目录展开成绝对路径，checker 收到一个不认识的命令就直接非零退出——
    实测这样会把一条本来通过的断言报成 FAIL（判错方向还是红的，最误导人）。"""
    return ("/" in s) or (os.sep in s) or bool(os.path.splitext(s)[1])


def resolve_arg(a, artifact, run_dir):
    """换掉参数里的占位，返回 (值, 错误)。相对路径按 --run-dir 展开（ADR 0004：run 目录布局是契约）。

    带 `*` / `?` 的参数是通配：产物文件名是模型自己起的，一份一页纸可能叫
    `一页纸-某项目.md` 也可能叫 `one-page.md`。**通配命中 0 个或多个都算错误**——
    多个时随便挑一个，等于用另一份文件的合格与否给这一份背书。
    拼不出来的产物一律不当通过：`unavailable` 会进末行计数并让退出码非零。"""
    s = str(a).replace(PLACEHOLDER, artifact or "")
    if not run_dir or os.path.isabs(s) or not _looks_like_path(s):
        return s, None
    if "*" in s or "?" in s:
        import glob as _glob
        hits = sorted(_glob.glob(os.path.join(run_dir, s)))
        if len(hits) == 1:
            return os.path.abspath(hits[0]), None
        if not hits:
            return s, u"找不到匹配 %s 的产物" % s
        return s, u"%s 匹配到多个产物（%d 个），不代挑" % (s, len(hits))
    cand = os.path.join(run_dir, s)
    if os.path.exists(cand):
        return os.path.abspath(cand), None
    return s, u"run 目录里没有 %s" % s


def run_one(entry, skill_dir, root, artifact, run_dir=None, timeout=300):
    """跑一条机械断言。返回 (status, detail)，status ∈ pass/fail/unavailable。"""
    checker_raw = entry.get("checker")
    if not checker_raw:
        return "unavailable", "machine=true 但没写 checker"
    checker = resolve_checker(checker_raw, skill_dir, root)
    if not os.path.isfile(checker):
        return "unavailable", "checker 不在：%s" % checker
    args, errs = [], []
    for raw in (entry.get("checker_args") or []):
        val, err = resolve_arg(raw, artifact, run_dir)
        args.append(val)
        if err:
            errs.append(err)
    if errs:
        return "unavailable", u"；".join(errs)
    cmd = [sys.executable, checker] + args
    env = dict(os.environ)
    env["PYTHONIOENCODING"] = "utf-8"
    try:
        proc = subprocess.run(cmd, cwd=skill_dir, stdout=subprocess.PIPE,
                              stderr=subprocess.STDOUT, env=env, timeout=timeout)
    except Exception as exc:
        return "unavailable", "跑不起来 %s: %s" % (type(exc).__name__, exc)
    tail = u"\n".join(proc.stdout.decode("utf-8", "replace").splitlines()[-2:])
    if proc.returncode == 0:
        return "pass", tail
    return "fail", "rc=%d %s" % (proc.returncode, tail)


def run_case(root, skill, case_id, artifact, run_dir=None):
    ev, path = load_evals(root, skill)
    if ev is None:
        return None, "evals.json 不在：%s" % path
    case = next((c for c in ev.get("evals") or [] if c.get("id") == case_id), None)
    if case is None:
        return None, "用例不存在：%s eval %s" % (skill, case_id)
    if artifact and not os.path.isfile(artifact):
        return None, "产物文件不在：%s" % artifact
    if run_dir and not os.path.isdir(run_dir):
        return None, "run 目录不在：%s" % run_dir
    skill_dir = os.path.join(root, skill)
    rows = []
    for idx, entry in machine_assertions(case):
        status, detail = run_one(entry, skill_dir, root, artifact, run_dir)
        rows.append((idx, (entry.get("text") or "")[:60], status, detail))
    return rows, None


def main():
    if "--selfcheck" in sys.argv:
        sys.exit(_selfcheck())
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", default=SUITE)
    ap.add_argument("--skill", required=False)
    ap.add_argument("--case", type=int)
    ap.add_argument("--all", action="store_true",
                    help="跑这个技能里所有 machine 断言（按用例分组），不必逐条 --case")
    ap.add_argument("--artifact", default=None)
    ap.add_argument("--run-dir", default=None,
                    help="双臂的一个 run 目录；checker_args 里的相对路径按它展开（ADR 0004）")
    ap.add_argument("--list", action="store_true", help="只列出这条用例里带 machine 的断言")
    ap.add_argument("--report", default=None)
    ap.add_argument("--json", default=None,
                    help="把逐条结果写成 JSON，供双臂聚合侧算判别力（哪些 machine 断言两臂全过）")
    args = ap.parse_args()
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass
    if not args.skill:
        sys.stdout.write("BAD-ARG 需要 --skill（或 --selfcheck）\n")
        return 2
    ev, path = load_evals(args.root, args.skill)
    if ev is None:
        sys.stdout.write("BAD-ARG %s\n" % ascii(path))
        return 2
    if args.list:
        n_machine = 0
        for c in ev.get("evals") or []:
            for idx, entry in machine_assertions(c):
                n_machine += 1
                sys.stdout.write("  eval=%s #%s machine checker=%s %s\n"
                                 % (c.get("id"), idx, entry.get("checker", "-"),
                                    ascii((entry.get("text") or "")[:40])))
        sys.stdout.write("MACHINE-LIST skill=%s evals=%d machine=%d\n"
                         % (args.skill, len(ev.get("evals") or []), n_machine))
        return 0
    if args.case is None and not args.all:
        sys.stdout.write("BAD-ARG 需要 --case N（或 --all / --list）\n")
        return 2
    cases = ([c.get("id") for c in ev.get("evals") or []] if args.all else [args.case])
    rows, counts = [], {"pass": 0, "fail": 0, "unavailable": 0}
    for cid in cases:
        got, err = run_case(args.root, args.skill, cid, args.artifact, args.run_dir)
        if err:
            sys.stdout.write("BAD-ARG %s\n" % ascii(err))
            return 2
        for idx, text, status, detail in got:
            counts[status] += 1
            rows.append({"case": cid, "index": idx, "text": text, "status": status,
                         "detail": (detail or u"").replace(u"\n", u" | ")[:200]})
    lines = [u"机械断言实跑：%s（用例 %s；产物 %s；run 目录 %s）" % (
        args.skill, u",".join(str(c) for c in cases), args.artifact or u"未给",
        args.run_dir or u"未给")]
    for r in rows:
        lines.append(u"  [%s] eval %s #%s %s" % (r["status"].upper(), r["case"], r["index"], r["text"]))
        if r["detail"]:
            lines.append(u"        %s" % r["detail"])
    if not rows:
        # 一条机械断言都没有 = 这条用例没有实跑证据，不许报「0 失败所以通过」
        lines.append(u"  ✘ 选中的用例里一条 machine 断言都没有，本次没有可实跑的判据")
        counts["unavailable"] = 1
    problems = counts["fail"] + counts["unavailable"]
    lines.append(u"合计 machine=%d pass=%d fail=%d unavailable=%d" % (
        len(rows), counts["pass"], counts["fail"], counts["unavailable"]))
    out = args.report
    if out:
        io.open(out, "w", encoding="utf-8", newline="\n").write(u"\n".join(lines) + u"\n")
    for line in lines:
        sys.stdout.write(line.encode("ascii", "replace").decode() + "\n")
    if args.json:
        # 给双臂侧消费的形态：判别力闸（Q17）要拿「每条 machine 断言在两臂各是什么结果」做差，
        # 所以这里只报事实与计数，不下任何「该不该晋升」的结论。
        io.open(args.json, "w", encoding="utf-8", newline="\n").write(json.dumps(
            {"skill": args.skill, "run_dir": args.run_dir, "cases": cases, "rows": rows,
             "machine": len(rows), "pass": counts["pass"], "fail": counts["fail"],
             "unavailable": counts["unavailable"]}, ensure_ascii=False, indent=2))
    sys.stdout.write("MACHINE skill=%s cases=%s assertions=%d pass=%d fail=%d unavailable=%d\n"
                     % (args.skill, len(cases), len(rows), counts["pass"], counts["fail"],
                        counts["unavailable"]))
    return 1 if problems else 0


def _selfcheck():
    """测的是本文件自己的分类逻辑：pass/fail/unavailable 三态与「没有 machine 断言不算过」。"""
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
        print("[machine-selfcheck] checks=%d misses=1" % counted[0])
        return 1
    fails = [f for f in fails if not f.startswith("__canary")]

    work = tempfile.mkdtemp(prefix="machine-selfcheck-")
    skill = os.path.join(work, "lj-demo-skill")
    os.makedirs(os.path.join(skill, "evals"))
    io.open(os.path.join(skill, "scripts_ok.py"), "w", encoding="utf-8").write(
        "import sys\nsys.exit(0)\n")
    io.open(os.path.join(skill, "scripts_bad.py"), "w", encoding="utf-8").write(
        "import sys\nsys.exit(3)\n")
    cases = [
        {"id": 1, "assertions": ["老形状字符串",
                                 {"text": "机械且通过", "machine": True,
                                  "checker": "scripts_ok.py"},
                                 {"text": "机械但失败", "machine": True,
                                  "checker": "scripts_bad.py"},
                                 {"text": "机械但 checker 不在", "machine": True,
                                  "checker": "nope.py"}]},
        {"id": 2, "assertions": ["一条机械都没有"]},
        {"id": 3, "assertions": [{"text": "machine 但没写 checker", "machine": True}]},
    ]
    io.open(os.path.join(skill, "evals", "evals.json"), "w", encoding="utf-8").write(
        json.dumps({"skill_name": "lj-demo-skill", "evals": cases}))
    io.open(os.path.join(work, "artifact.txt"), "w", encoding="utf-8").write(u"正文\n")
    # run 目录夹具：一个有 state 产物、一个空着（用来验「展不出来就是 unavailable」）
    os.makedirs(os.path.join(work, "run1", "state"))
    os.makedirs(os.path.join(work, "run1", "outputs"))
    io.open(os.path.join(work, "run1", "state", "state-ok.json"), "w",
            encoding="utf-8").write("{}\n")
    io.open(os.path.join(work, "run1", "outputs", "report-one.md"), "w",
            encoding="utf-8").write(u"# 一份产物\n")
    io.open(os.path.join(work, "run1", "outputs", "two-a.md"), "w",
            encoding="utf-8").write(u"# 甲\n")
    io.open(os.path.join(work, "run1", "outputs", "two-b.md"), "w",
            encoding="utf-8").write(u"# 乙\n")
    os.makedirs(os.path.join(work, "run-empty"))

    rows, err = run_case(work, "lj-demo-skill", 1, os.path.join(work, "artifact.txt"))
    case("四条断言里挑出三条机械的", lambda: len(rows) == 3 and err is None)
    case("通过的那条判 pass", lambda: rows[0][2] == "pass")
    case("非零退出的判 fail", lambda: rows[1][2] == "fail")
    case("checker 不在的判 unavailable（不是 pass）", lambda: rows[2][2] == "unavailable")
    case("字符串形状不当机械断言", lambda: len(machine_assertions(cases[1])) == 0)
    case("没有 machine 断言的用例也算问题", lambda: len(
        run_case(work, "lj-demo-skill", 2, os.path.join(work, "artifact.txt"))[0]) == 0)
    rows3, _ = run_case(work, "lj-demo-skill", 3, os.path.join(work, "artifact.txt"))
    case("machine=true 却没写 checker 判 unavailable", lambda: rows3[0][2] == "unavailable")
    case("产物不存在时不停在读取阶段", lambda: run_case(
        work, "lj-demo-skill", 1, os.path.join(work, "no-such.txt"))[1] is not None)
    case("用例不存在时报错而不是空表通过", lambda: run_case(
        work, "lj-demo-skill", 99, None)[1] is not None)
    # run 目录契约（ADR 0004）：相对参数按 run 根展开；展不出来就是 unavailable，不是 pass
    case("run-dir 下的相对产物能解析", lambda: resolve_arg(
        "state/state-ok.json", None, os.path.join(work, "run1"))[1] is None)
    case("模式名 state 不被当路径改写", lambda: resolve_arg(
        "state", None, os.path.join(work, "run1"))[0] == "state")
    case("通配命中一个就用它", lambda: resolve_arg(
        "outputs/report-*.md", None, os.path.join(work, "run1"))[1] is None)
    case("通配命中零个要报找不到", lambda: "找不到" in (resolve_arg(
        "outputs/nope-*.md", None, os.path.join(work, "run1"))[1] or ""))
    case("通配命中多个不许随便挑", lambda: "多个" in (resolve_arg(
        "outputs/two-*.md", None, os.path.join(work, "run1"))[1] or ""))
    case("产物不在 run 目录 → unavailable", lambda: run_one(
        {"machine": True, "checker": "scripts_ok.py", "checker_args": ["state/nope.json"]},
        skill, work, None, os.path.join(work, "run-empty"))[0] == "unavailable")
    case("run 目录不存在时报错而不是空跑", lambda: run_case(
        work, "lj-demo-skill", 1, None, os.path.join(work, "no-such-run"))[1] is not None)

    if counted[0] < 8:
        fails.append(u"自检项只有 %d 条" % counted[0])
    print("[machine-selfcheck] checks=%d misses=%d" % (counted[0], len(fails)))
    for f in fails:
        print("  FAIL " + f)
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
