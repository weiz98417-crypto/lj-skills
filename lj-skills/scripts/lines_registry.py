# -*- coding: utf-8 -*-
"""lines_registry.py — 线表 lj-skills/scripts/lines.json 的唯一读入口与契约校验。

为什么要有这一层（2026-10-14）：线表是 2.8.6 把「一条线有哪些文件」从三处各抄一遍收成一份数据的，
但读的方式是「直接索引，取不到就抛异常」，既没有允许键的清单，也没有比对文件自己声明的版本。
后果是可验证的：把 `id_re` 拼成 `id_regex`，编号形状这条判据就**静默关掉**了——
`None` 在 industry 档里是合法值，所以没人会报错；而一个根本不认识的键会被整条忽略。
这类「写错一个字就把闸拆了」正是这套件一直在收的东西。

规则只有四条，都在 `validate()` 里：
  1. 键必须在白名单内（白名单在**代码**里，不放进数据：它是「代码读哪些键」的契约，
     让数据自己声明允许键等于拼错时数据也跟着错，闸就白装了）；
  2. `schema` 版本必须是认得的版本，不认就停；
  3. 允许为 null 的字段显式列出，其余字段为 null 一律算问题（否则「关掉一条判据」和「忘了写」长得一样）；
  4. 正则必须编译得过，编译不过就点名是哪个键。

用法：`from lines_registry import load_lines`，返回校验过的 dict。
自检：`python lines_registry.py --selfcheck`。
"""
import io
import json
import os
import re
import sys

SCHEMA_OK = {"lines-1"}
TOP_KEYS = {"schema", "default_line", "shared", "lines"}
SHARED_KEYS = {"required", "enums"}
LINE_KEYS = {"skill_dir", "label", "validator", "required", "enums", "id_re", "id_shape",
             "kb_dir_rel", "kb_prefix", "example_id", "case_heading_re", "case_line_re",
             "benchmark_word_re", "schema_doc", "quant_hint", "atoms_rel", "extra_atoms_rel",
             "link_probe", "link_probe_note", "validator_cmd", "ground"}
GROUND_KEYS = {"atoms", "material", "archives", "report"}
# 这些字段允许显式为 null：id_re/id_shape 是 industry 档的既有行为（那条线没有编号形状判据），
# 其余是「这条线不适用」的占位。允许 null 的清单本身就是要拦人的那道：
# 不在这里而值为 null，等于把一条判据悄悄关掉。
NULLABLE = {"id_re", "id_shape", "kb_prefix", "example_id", "link_probe_note",
            "validator_cmd", "ground", "enums", "required"}
COMMON_LINE_KEYS = {"skill_dir", "label", "validator", "atoms_rel", "link_probe"}
ATOMS_CHECK_LINE_KEYS = COMMON_LINE_KEYS | {
    "required", "enums", "id_re", "id_shape", "kb_dir_rel", "kb_prefix", "example_id",
    "case_heading_re", "case_line_re", "benchmark_word_re", "schema_doc", "quant_hint"}
REGEX_KEYS = {"id_re", "case_heading_re", "case_line_re", "benchmark_word_re"}


class LinesRegistryError(Exception):
    pass


def validate(reg):
    """返回问题清单（空 = 通过）。不抛异常，方便自检逐条比对。"""
    errs = []
    if not isinstance(reg, dict):
        return ["线表根节点应为对象（当前 %s）" % type(reg).__name__]
    unknown = sorted(set(reg) - TOP_KEYS)
    if unknown:
        errs.append("顶层未知键 %s（允许：%s）" % (unknown, sorted(TOP_KEYS)))
    schema = reg.get("schema")
    if schema not in SCHEMA_OK:
        errs.append("schema=%r 不认识（本版本只读 %s）" % (schema, sorted(SCHEMA_OK)))
    shared = reg.get("shared") or {}
    if not isinstance(shared, dict):
        errs.append("shared 应为对象")
        shared = {}
    else:
        s_unknown = sorted(set(shared) - SHARED_KEYS)
        if s_unknown:
            errs.append("shared 里未知键 %s" % s_unknown)
    if not shared.get("required"):
        errs.append("shared.required 缺失或为空：必填字段清单没有来源")
    if not isinstance(shared.get("enums"), dict) or not shared.get("enums"):
        errs.append("shared.enums 缺失或为空：枚举取值没有来源")
    lines = reg.get("lines")
    if not isinstance(lines, dict) or not lines:
        errs.append("lines 缺失或为空：一张没有线的线表不证明任何事")
        return errs
    for name, entry in sorted(lines.items()):
        if not isinstance(entry, dict):
            errs.append("%s: 应为对象" % name)
            continue
        bad = sorted(set(entry) - LINE_KEYS)
        if bad:
            errs.append("%s: 未知键 %s（拼错键名等于关掉那条判据）" % (name, bad))
        missing = sorted(COMMON_LINE_KEYS - set(entry))
        if missing:
            errs.append("%s: 缺必需键 %s" % (name, missing))
        validator = entry.get("validator")
        if validator == "atoms_check":
            for k in sorted(ATOMS_CHECK_LINE_KEYS - set(entry)):
                errs.append("%s: 这条线由 atoms_check 判，缺键 %s" % (name, k))
        elif not validator:
            errs.append("%s: validator 未声明，没人对这条线负责" % name)
        for k, v in sorted(entry.items()):
            if v is None and k not in NULLABLE:
                errs.append("%s: %s 为 null 但不允许为 null（会被当「没有这条判据」）" % (name, k))
            if k in REGEX_KEYS and isinstance(v, str):
                try:
                    re.compile(v)
                except re.error as exc:
                    errs.append("%s: %s 编译不过：%s" % (name, k, exc))
        ground = entry.get("ground")
        if isinstance(ground, dict):
            g_bad = sorted(set(ground) - GROUND_KEYS)
            if g_bad:
                errs.append("%s: ground 里未知键 %s" % (name, g_bad))
            g_missing = sorted(GROUND_KEYS - set(ground))
            if g_missing:
                errs.append("%s: ground 缺键 %s" % (name, g_missing))
        atoms_rel = entry.get("atoms_rel")
        if atoms_rel is not None and (not isinstance(atoms_rel, list) or not atoms_rel):
            errs.append("%s: atoms_rel 应为非空列表" % name)
        extra_atoms_rel = entry.get("extra_atoms_rel")
        if extra_atoms_rel is not None and (not isinstance(extra_atoms_rel, list)
                                            or not all(isinstance(x, str) and x for x in extra_atoms_rel)):
            errs.append("%s: extra_atoms_rel 应为非空字符串列表" % name)
    default = reg.get("default_line")
    if default and default not in lines:
        errs.append("default_line=%r 不在 lines 里" % default)
    return errs


def load(path):
    """读 + 校验；不通过就抛 LinesRegistryError，绝不退回「本地再抄一份」。"""
    if not os.path.isfile(path):
        raise LinesRegistryError("线表不存在：%s" % path)
    try:
        reg = json.loads(io.open(path, encoding="utf-8-sig").read())
    except ValueError as exc:
        raise LinesRegistryError("线表不是合法 JSON：%s（%s）" % (os.path.basename(path), exc))
    errs = validate(reg)
    if errs:
        raise LinesRegistryError("线表契约不满足（%s）：\n  - %s"
                                 % (os.path.basename(path), "\n  - ".join(errs)))
    return reg


def load_lines(suite_scripts_dir=None):
    return load(os.path.join(suite_scripts_dir or os.path.dirname(os.path.abspath(__file__)),
                             "lines.json"))


_GOOD = {
    "schema": "lines-1",
    "default_line": "demo",
    "shared": {"required": ["id"], "enums": {"status": ["active"]}},
    "lines": {
        "demo": {"skill_dir": "lj-demo-skill", "label": u"demo 线", "validator": "atoms_check",
                 "required": "shared", "enums": "shared", "id_re": None, "id_shape": None,
                 "kb_dir_rel": "references", "kb_prefix": "atoms", "example_id": "dm-a01",
                 "case_heading_re": u"案例", "case_line_re": u"同行", "benchmark_word_re": u"行业平均",
                 "schema_doc": "x.md", "quant_hint": u"", "atoms_rel": ["references/a.jsonl"],
                 "link_probe": True, "ground": None},
        "other": {"skill_dir": "lj-other-skill", "label": u"other 线", "validator": "other-gate",
                  "id_re": None, "id_shape": None, "kb_dir_rel": "references",
                  "kb_prefix": "atoms", "example_id": None, "atoms_rel": ["references/b.jsonl"],
                  "link_probe": False, "link_probe_note": u"这一层没有 URL", "ground": None},
    },
}


def _with(mutate):
    import copy
    reg = copy.deepcopy(_GOOD)
    mutate(reg)
    return reg


def _selfcheck():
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
        print("[lines-registry-selfcheck] checks=%d misses=1" % counted[0])
        print("INSTRUMENT-VACUOUS: case() 判不出明知为假的用例")
        return 1
    fails = [f for f in fails if not f.startswith("__canary")]

    def has(errs, needle):
        return any(needle in e for e in errs)

    case("合规样张零问题", lambda: validate(_GOOD) == [])
    case("真实线表过契约", lambda: validate(load_lines()) == [])
    case("schema 版本不认要报", lambda: has(validate(_with(lambda r: r.__setitem__("schema", "lines-9"))),
                                        "schema="))
    case("未知顶层键要报", lambda: has(validate(_with(lambda r: r.__setitem__("extra", 1))), "顶层未知键"))
    case("拼错 id_re 要报（本轮真实故障形状）", lambda: has(validate(_with(
        lambda r: (r["lines"]["demo"].pop("id_re"), r["lines"]["demo"].__setitem__("id_regex", "x")))),
        "未知键"))
    case("非空字段写成 null 要报", lambda: has(validate(_with(
        lambda r: r["lines"]["demo"].__setitem__("case_line_re", None))), "不允许为 null"))
    case("正则编译不过要点名键", lambda: has(validate(_with(
        lambda r: r["lines"]["demo"].__setitem__("benchmark_word_re", "([未闭合"))), "benchmark_word_re"))
    case("industry 那种 id_re=null 不许被误报", lambda: not has(
        [e for e in validate(load_lines()) if "id_re" in e], "不允许为 null"))
    case("atoms_check 线缺键要报", lambda: has(validate(_with(
        lambda r: r["lines"]["demo"].pop("schema_doc"))), "缺键"))
    case("validator 不声明要报", lambda: has(validate(_with(
        lambda r: r["lines"]["other"].__setitem__("validator", ""))), "validator"))
    case("shared.required 空要报", lambda: has(validate(_with(
        lambda r: r["shared"].__setitem__("required", []))), "shared.required"))
    case("lines 为空不算通过", lambda: has(validate(_with(lambda r: r.__setitem__("lines", {}))),
                                        "没有线的线表"))
    case("default_line 指向不存在的线要报", lambda: has(validate(_with(
        lambda r: r.__setitem__("default_line", "ghost"))), "default_line"))
    case("ground 缺键要报", lambda: has(validate(_with(
        lambda r: r["lines"]["demo"].__setitem__("ground", {"atoms": "a"}))), "ground 缺键"))
    case("坏 JSON 走异常不走空表", lambda: _raises_on_bad_json())
    if counted[0] < 14:
        fails.append("自检项只有 %d 条" % counted[0])
    print("[lines-registry-selfcheck] checks=%d misses=%d" % (counted[0], len(fails)))
    for f in fails:
        print("  FAIL " + f.encode("ascii", "replace").decode())
    return 1 if fails else 0


def _raises_on_bad_json():
    import tempfile
    work = tempfile.mkdtemp(prefix="lines-selfcheck-")
    p = os.path.join(work, "lines.json")
    io.open(p, "w", encoding="utf-8", newline="\n").write("{not json,")
    try:
        load(p)
    except LinesRegistryError:
        return True
    return False


if __name__ == "__main__":
    if "--selfcheck" in sys.argv:
        sys.exit(_selfcheck())
    sys.stdout.write("用法: python lines_registry.py --selfcheck\n")
    sys.exit(2)
