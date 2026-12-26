# -*- coding: utf-8 -*-
"""eval_consistency.py — 六个技能的 eval 体系一致性自检（套件内唯一实现）。

查五件事，任何一条不合格就点名并非零退出：
  1. evals.json 的用例 id 唯一；
  2. coverage 无孤儿（每条用例至少被一个流程键引用）、无幽灵（键里的用例号在 evals.json 里不存在）；
  3. eval_metadata.json 覆盖的用例集合与 evals.json 一致——少声明一条，那一整条用例的断言类别
     就只能靠证据前缀多数票推断，而那种推断不能当晋升结论用（2026-10-07 career 就是这样漏了 16 条）；
  4. 同一用例在两个文件里的断言条数与文本逐条一致（文本漂移会让双臂的断言集不可比）；
  5. 每条断言的 class 只取 structural 或 quality。

用法：
  python lj-skills/scripts/eval_consistency.py [--root 套件根] [--report 输出.txt]
stdout 只打 ASCII（这台机器控制台是 cp936，中文与 ✔ 会 UnicodeEncodeError），中文点名写进 --report。
退出码 0=全部通过 / 1=有问题项 / 2=找不到任何 evals.json
"""
import argparse, glob, io, json, os, sys


def load(path):
    return json.loads(io.open(path, encoding="utf-8-sig").read())


def text_of(a):
    return a if isinstance(a, str) else (a.get("text") or "")


def cls_of(a):
    return None if isinstance(a, str) else a.get("class")


# 断言对象的合法键（machine 形状是 v2.8.6 借来的形：断言自带可执行判据，判据是那条命令的退出码）。
# 写在这里而不是散在 evals.json 的注释里：多余一个键、少一个 checker，都是将来「机械断言其实没跑」
# 的形状，必须在体检里就红。
ASSERTION_KEYS = {"text", "machine", "checker", "checker_args", "class"}


def checker_path_ok(a, skill_dir, root):
    """machine=true 的断言必须指到一个真存在的判据脚本。返回 None 或一句点名。"""
    raw = a.get("checker")
    if not raw:
        return "machine=true without a checker"
    if raw.startswith("$SUITE_ROOT"):
        raw = raw.replace("$SUITE_ROOT", root).lstrip("/\\")
        path = os.path.normpath(raw)
    else:
        path = os.path.normpath(os.path.join(skill_dir, raw))
    if not os.path.isfile(path):
        return "checker not a file: %s" % os.path.basename(path)
    return None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", default=None)
    ap.add_argument("--report", default=None)
    args = ap.parse_args()

    root = args.root
    if root is None:
        root = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    files = sorted(glob.glob(os.path.join(root, "lj-*", "evals", "evals.json")))
    files = [f for f in files if "dist" not in f.replace("\\", "/").split("/")]
    if not files:
        sys.stdout.write("NO-EVALS-UNDER %s\n" % root.encode("ascii", "replace").decode())
        return 2

    problems, rows = [], []
    for ev_path in files:
        skill = os.path.basename(os.path.dirname(os.path.dirname(ev_path)))
        ev = load(ev_path)
        ids = [e["id"] for e in ev["evals"]]
        if len(ids) != len(set(ids)):
            problems.append("%s: duplicate eval ids" % skill)
        cov = ev.get("coverage") or {}
        cov_ids = set()
        for key, lst in cov.items():
            for i in lst:
                cov_ids.add(i)
        orphans = sorted(set(ids) - cov_ids)
        ghosts = sorted(cov_ids - set(ids))
        if orphans:
            problems.append("%s: evals not in coverage: %s" % (skill, orphans))
        if ghosts:
            problems.append("%s: coverage points at missing evals: %s" % (skill, ghosts))

        n_assert = sum(len(e["assertions"]) for e in ev["evals"])
        sc = qc = declared_evals = machine = 0
        skill_dir = os.path.dirname(os.path.dirname(ev_path))
        mt_path = os.path.join(os.path.dirname(ev_path), "eval_metadata.json")
        if not os.path.isfile(mt_path):
            problems.append("%s: no eval_metadata.json" % skill)
        else:
            mt = load(mt_path)
            mids = [m.get("eval_id") for m in mt["evals"]]
            if sorted(mids) != sorted(ids):
                problems.append("%s: metadata ids %s != evals ids %s" % (skill, sorted(mids), sorted(ids)))
            byid = dict((m.get("eval_id"), m) for m in mt["evals"])
            for e in ev["evals"]:
                m = byid.get(e["id"])
                if not m:
                    continue
                declared_evals += 1
                if len(m["assertions"]) != len(e["assertions"]):
                    problems.append("%s eval %s: assertion count %d != %d"
                                    % (skill, e["id"], len(m["assertions"]), len(e["assertions"])))
                    continue
                for i, (a, b) in enumerate(zip(e["assertions"], m["assertions"])):
                    if text_of(a) != (b.get("text") or ""):
                        problems.append("%s eval %s #%d text drift between the two files" % (skill, e["id"], i))
                    c = b.get("class")
                    if c == "structural":
                        sc += 1
                    elif c == "quality":
                        qc += 1
                    else:
                        problems.append("%s eval %s #%d class undeclared or not structural/quality: %r"
                                        % (skill, e["id"], i, c))
                    if isinstance(a, dict):
                        extra = sorted(set(a) - ASSERTION_KEYS)
                        if extra:
                            problems.append("%s eval %s #%d unknown keys in an assertion object: %s"
                                            % (skill, e["id"], i, extra))
                        if a.get("machine"):
                            machine += 1
                            bad = checker_path_ok(a, skill_dir, root)
                            if bad:
                                problems.append("%s eval %s #%d %s" % (skill, e["id"], i, bad))
                        ca = cls_of(a)
                        if ca is not None and ca != c:
                            problems.append("%s eval %s #%d class differs between the two files: %r vs %r"
                                            % (skill, e["id"], i, ca, c))
            if declared_evals and sc + qc != n_assert:
                problems.append("%s: declared classes %d != assertions %d" % (skill, sc + qc, n_assert))
        rows.append("%-22s evals=%-3d assertions=%-4d structural=%-4d quality=%-4d machine=%-3d coverage_keys=%d"
                    % (skill, len(ids), n_assert, sc, qc, machine, len(cov)))

    report = ["eval 一致性自检", "套件根：%s" % root, ""]
    report += rows
    report += ["", "问题项 %d 个" % len(problems)]
    report += ["  - %s" % p for p in problems]
    out = args.report or os.path.join(root, "EVAL-CONSISTENCY.txt")
    io.open(out, "w", encoding="utf-8", newline="\n").write("\n".join(report) + "\n")

    for r in rows:
        sys.stdout.write(r.encode("ascii", "replace").decode() + "\n")
    sys.stdout.write("PROBLEMS=%d report=%s\n" % (len(problems), os.path.basename(out)))
    for p in problems:
        sys.stdout.write("  ! %s\n" % p.encode("ascii", "replace").decode()[:200])
    return 1 if problems else 0


if __name__ == "__main__":
    raise SystemExit(main())
