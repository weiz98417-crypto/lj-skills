#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""eval_discrimination.py — 机判断言的判别力闸：两臂都过的断言按失效测试处理。

为什么要这么一道闸（2026-10-14 实测出来的）：把断言从「判分员读正文」换成「脚本退出码」，
本身不带来判别力。拿历史两臂产物探过：
  · 四条线 13 组 `gate.py state` 两臂对照 —— **0 组分得开**（state 档案是脚手架播种的，两臂同一份）；
  · 72 份 transcript 里 env-check 的真实输出 —— **0 份有**，而「提到 env-check」这件事
    基线臂 18/36 反而比带技能臂 5/36 更多（拿它当判据会反着判）；
  · career 28 组 state/claims 对照 —— **6 组分得开**（eval-9 / 11 / 13），20 组两臂都过。
也就是说：同一句「有脚本能判」，在不同线上的含金量差得很远。没有这道闸，
机判化会把 22 条模糊的人判换成 22 条看起来更可信的模糊机判，分数变好看，能力没动。

输入是 `machine_checks.py --json` 产出的两份（或多份）结果，通常一份带技能臂、一份基线臂。

用法：
  python lj-skills/scripts/machine_checks.py --skill X --case N --run-dir <臂A> --json a.json
  python lj-skills/scripts/machine_checks.py --skill X --case N --run-dir <臂B> --json b.json
  python lj-skills/scripts/eval_discrimination.py a.json b.json [--require-split]
  python lj-skills/scripts/eval_discrimination.py --selfcheck
退出码：0 没有装饰项 / 1 有装饰项（两臂都过）或两臂都不过的项，--require-split 时更严 / 2 用法错
"""
import argparse
import io
import json
import os
import sys

DECORATIVE = "BOTH-PASS"
NO_SIGNAL = "BOTH-FAIL"
SPLIT = "SPLITS"
BLIND = "UNAVAILABLE"


def load(path):
    d = json.loads(io.open(path, encoding="utf-8-sig").read())
    out = {}
    for r in d.get("rows") or []:
        out[(r.get("case"), r.get("index"))] = r.get("status")
    return d, out


def classify(pairs):
    """pairs = [(状态A, 状态B), ...] 按 (case,index) 对齐。"""
    verdicts = {}
    for key, (a, b) in sorted(pairs.items(), key=lambda kv: (str(kv[0][0]), str(kv[0][1]))):
        if a == "unavailable" or b == "unavailable":
            verdicts[key] = BLIND
        elif a == "pass" and b == "pass":
            verdicts[key] = DECORATIVE
        elif a == "fail" and b == "fail":
            verdicts[key] = NO_SIGNAL
        else:
            verdicts[key] = SPLIT
    return verdicts


def compare(paths):
    docs = []
    for p in paths:
        docs.append(load(p))
    keys = set(docs[0][1])
    for _d, m in docs[1:]:
        keys |= set(m)
    pairs = {}
    for k in keys:
        st = [m.get(k, "missing") for _d, m in docs]
        if "missing" in st:
            pairs[k] = ("unavailable", st[0])
        else:
            pairs[k] = (st[0], st[1])
    return docs, classify(pairs), pairs


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("jsons", nargs="*", help="两份以上 machine_checks --json 产物")
    ap.add_argument("--require-split", action="store_true",
                    help="更严的一档：一条都分不开两臂也算问题")
    ap.add_argument("--allow-both-pass", type=int, default=0,
                    help="容忍几条两臂都过（默认 0，即一条都不许）")
    ap.add_argument("--selfcheck", action="store_true")
    args = ap.parse_args()
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass
    if args.selfcheck:
        return _selfcheck()
    if len(args.jsons) < 2:
        sys.stdout.write("BAD-ARG 需要至少两份 machine JSON（或 --selfcheck）\n")
        return 2
    docs, verdicts, pairs = compare(args.jsons)
    counts = {SPLIT: 0, DECORATIVE: 0, NO_SIGNAL: 0, BLIND: 0}
    lines = [u"机判断言判别力：对比 %d 份结果（%s）"
             % (len(args.jsons), u"、".join(os.path.basename(p) for p in args.jsons)),
             u"两臂都过 = 装饰；两臂都不过 = 没信号；unavailable = 契约漂了（产物没按 run 布局落盘）", ""]
    for (case, idx), v in sorted(verdicts.items(), key=lambda kv: (str(kv[0][0]), str(kv[0][1]))):
        counts[v] = counts.get(v, 0) + 1
        a, b = pairs[(case, idx)]
        lines.append(u"  %-12s eval=%-4s #%-3s 臂A=%-11s 臂B=%s"
                     % (v, case, idx, a, b))
    problems = counts[DECORATIVE] + counts[NO_SIGNAL] + counts[BLIND]
    if args.require_split and counts[SPLIT] == 0:
        problems += 1
        lines.append(u"  ✘ --require-split：一条都分不开两臂")
    lines.append(u"")
    lines.append(u"合计 machine=%d 分得开=%d 装饰=%d 没信号=%d 契约漂=%d"
                 % (len(verdicts), counts[SPLIT], counts[DECORATIVE], counts[NO_SIGNAL], counts[BLIND]))
    for line in lines:
        sys.stdout.write(line.encode("ascii", "replace").decode() + "\n")
    sys.stdout.write("DISCRIMINATION machine=%d splits=%d decorative=%d no_signal=%d blind=%d\n"
                     % (len(verdicts), counts[SPLIT], counts[DECORATIVE],
                        counts[NO_SIGNAL], counts[BLIND]))
    return 1 if problems > args.allow_both_pass else 0


def _selfcheck():
    """测的是分类本身：四种类别各造一对输入，全部分对才算有牙。"""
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
        print("[discr-selfcheck] checks=%d misses=1" % counted[0])
        print("INSTRUMENT-VACUOUS: case() 判不出明知为假的用例")
        return 1
    fails = [f for f in fails if not f.startswith("__canary")]

    v = classify({(1, 0): ("pass", "pass"), (1, 1): ("pass", "fail"),
                  (1, 2): ("fail", "fail"), (1, 3): ("unavailable", "pass"),
                  (2, 0): ("fail", "pass")})
    case("两臂都过判装饰", lambda: v[(1, 0)] == DECORATIVE)
    case("一过一不过判分得开", lambda: v[(1, 1)] == SPLIT and v[(2, 0)] == SPLIT)
    case("两臂都不过判没信号", lambda: v[(1, 2)] == NO_SIGNAL)
    case("任一臂跑不了判契约漂", lambda: v[(1, 3)] == BLIND)

    import tempfile
    work = tempfile.mkdtemp(prefix="discr-")
    def w(name, rows):
        p = os.path.join(work, name)
        io.open(p, "w", encoding="utf-8").write(json.dumps({"rows": rows}))
        return p
    a = w("a.json", [{"case": 1, "index": 0, "status": "pass"},
                     {"case": 1, "index": 1, "status": "pass"}])
    b = w("b.json", [{"case": 1, "index": 0, "status": "fail"},
                     {"case": 1, "index": 1, "status": "fail"}])
    c = w("c.json", [{"case": 1, "index": 0, "status": "pass"}])
    # 一装饰一分得开的那一对：分得开的那条不该把装饰那条抵消掉
    f_dec = w("f.json", [{"case": 1, "index": 0, "status": "pass"},
                         {"case": 1, "index": 1, "status": "fail"}])
    case("两份 JSON 对齐后逐条分类", lambda: compare([a, b])[1][(1, 1)] == SPLIT)
    case("某臂少一条时按 unavailable 处理", lambda: compare([a, c])[1][(1, 1)] == BLIND)
    case("全装饰时退出码非零", lambda: _rc([w("d.json", [{"case": 1, "index": 0, "status": "pass"}]),
                                           w("e.json", [{"case": 1, "index": 0, "status": "pass"}])]) != 0)
    case("全部分得开时退出码为 0", lambda: _rc([a, b]) == 0)
    case("掺一条装饰就非零（分得开不能抵消）", lambda: _rc([a, f_dec]) == 1)
    case("--allow-both-pass 1 时容忍那一条", lambda: _rc([a, f_dec], ["--allow-both-pass", "1"]) == 0)
    if counted[0] < 7:
        fails.append("自检项只有 %d 条" % counted[0])
    print("[discr-selfcheck] checks=%d misses=%d" % (counted[0], len(fails)))
    for f in fails:
        print("  FAIL " + f)
    return 1 if fails else 0


def _rc(paths, extra=None):
    argv = [sys.argv[0]] + paths + (extra or [])
    old = sys.argv
    sys.argv = argv
    old_out = sys.stdout
    try:
        import contextlib
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            return main()
    finally:
        sys.argv = old
        sys.stdout = old_out


if __name__ == "__main__":
    sys.exit(main())
