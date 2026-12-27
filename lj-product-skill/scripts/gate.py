#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""gate.py — lj-product-skill 机械门禁（Python 版，Windows、macOS、Linux 同一条命令）

与 validate.sh 的分工：validate.sh 留给已在用 bash 的环境；本文件是跨平台入口，
被 hooks 调用，也可手工运行。**判定口径必须与 validate.sh 一致，改一边就要改另一边**。

模式映射（bash validate.sh → 本文件）：
  pretool  [stdin 载荷]   →  count                 检索与雷达计数自增，永不阻断
                           （pretool 是本文件 count 的别名，两条命令等价）
  posttool [项目目录]     →  prewrite              同一个判定**前移到落盘前**：结构不合法
                                                   直接 deny 并回原因，而不是像 bash 那样
                                                   写完再报一串 ❌
  posttool [项目目录]     →  posttool [项目目录]    写后全量报告（口径逐条照抄 bash，不通过 exit 1）
  doc <文件> [项目目录]   →  doc <文件> [项目目录]  ⑤验 显式全量校验（教练手工调用）
  docs [项目目录]         →  docs [项目目录]        **存在性**检查：编号表读 references/backbone.md，
                                                   只在显式模式跑，落盘前后都不拦
  （bash 无对应）         →  state [路径]           校验 state-product.json 自身结构

为什么落盘拦截只查"决策记录头"这一条：
  ④写 的既定流程是"先写文件头，再逐章 Edit 追加"（SKILL.md ④写 与 scaffold.sh 骨架），
  所以中途某次落盘**天然**只有一两个 ## 章节。把 validate.sh 的检查 2（章节数 ≥3）、
  检查 3（实证类文档的来源编号或假设标注）、检查 5（02 与 03 的 O 或 T 标记行）做成落盘拦截，
  等于要求模型"为过闸再多做一步"——唯一捷径就是灌水凑章节或凭空写个 S1，这正是要防的编状态。
  这四条只在**显式模式**（posttool、doc、docs、state）里判：照常列 ❌、照常以 1 退出交教练处理，
  但不拦落盘。

编号全集从哪来（docs 模式与 doc/posttool 的表外提示都用它）：
  唯一事实源是 references/backbone.md 的「一、全局编号表」；bash 侧解析器在 scripts/doc-set.sh，
  本文件的 parse_backbone() 是逐条对照的镜像实现，两侧结果由 lj-product-skill-workspace/_gate_test.py
  的「编号全集一致」与「docs 存在性一致」用例逐行比对。脚本里**不再另抄一份编号表**——旧 validate.sh
  的 DOC_PREFIX 就是抄来又没人引用、还漏掉 30 起模块篇与单数字 0《产品全貌》的那一份（收尾汇编
  因此从来没进过任何门禁）。
  解析不出表（backbone 改版、文件丢失）时两侧一律降级为「只提示、不判缺失」，宁漏判不误拦。
  阶段 4 的模块设计篇（30 起）清单按项目动态确定（backbone：由 15 §7 推导），脚本不读那份清单，
  所以模块篇**永不判 FAIL**，只报实存与跳号提示。

每条 ❌ 缺失为什么带上下游：docs 模式原先只打印「❌ 缺失 阶段2: 09」，使用者照抄下来拿到的就是
  门禁级答案——知道少两篇，不知道是谁要用 09 的结论、也不知道补不上去时哪几篇会被卡住。
  现在每条缺失点名列（编号-篇名）+ 消费这篇结论的下游篇 + 因此那些篇写不了什么。
  消费关系从 references/templates/ 每篇头部的「前置：…｜下游：…」现读
  （bash 侧在 scripts/doc-set.sh 的 bd_deps/bd_consumers，本文件的 parse_template_deps() 是镜像实现）；
  模板里没写「下游：」时降级为提示行，不编一个消费篇出来。

state-dir 解析顺序：--state-dir 参数、环境变量 LJ_STATE_DIR、~/.lj-skills
（validate.sh 把 STATE_FILE 硬编码成 $HOME/.lj-skills/state-product.json，无覆盖口；
 本文件默认路径与它一致，另加覆盖口便于测试与多机部署。）

计数存放处（本轮改动，bash 侧 validate.sh 的 pretool 分支同步跟着改）：
  计数的权威存放处是 <state-dir>/product-calls.jsonl（旁路账本，一行一条事件），只有 count 模式追加；
  state 里的 tool_call_counts 降级成人类可读镜像，count 模式每次把它写成账本推导出的值。
  · prewrite 现在也认 state-product.json：把镜像改得比账本大 → deny；直接写账本文件 → deny。
    编号文档那套判据不变（只拦决策记录头）。
  · state 模式的计数以账本为准；镜像与账本不一致时点名「镜像与账本不符」，两边都不悄悄取一个；
    镜像比账本小是允许的方向，只提示不判失败。
  · 账本不存在 / 一行有效记录都没有 / 有读不懂的行 → 这一层不判（fail-open）。
    search=0 那条仍是「只提示、不判失败」：做成硬判据会逼出编造的检索次数。

退出码口径：
  doc 与 state：显式传了路径而文件不存在 → 以 1 退出（调用方指名要校验那个文件，静默放行等于伪造结论）
  prewrite、count、posttool：文件或项目目录不存在 → 以 0 退出（与 validate.sh 的静默放行一致）
  prewrite 与 posttool、count 一样受 state 门栓约束：state 不存在或 state.skill 不匹配 → 以 0 退出，
  即使命令行显式给了项目目录也不判（bash 第 25 与 27 行就是这个行为）
  脚本自身任何异常（载荷不可解析、state 坏了、权限问题）→ hook 模式一律以 0 退出
  —— 门禁自己坏了，不能反过来拦住使用者的活。
  doc 模式：全过以 0 退出；有 ❌ 以 1 退出；用法错误以 2 退出（与 validate.sh 相同。
            唯一差别是"文档不存在"本文件给 1，bash 给 2，都是非 0）
  docs 模式：与 posttool 一样受 state 门栓与项目目录门栓约束（取不到就 exit 0，两侧同口径）；
            有 ❌（必选/收尾文档缺失）以 1 退出，编号表解析不出来时只提示并以 0 退出

编码纪律（Windows 实测坑）：hook 载荷一律用 sys.stdin.buffer.read() 取原始字节，再显式按
  UTF-8 解码。Windows 下 sys.stdin.read() 按 cp936 解码，载荷含中文会抛异常并被 fail-open
  静默放行——门禁看着在跑，其实什么都没判。stdout 输出前先 reconfigure 成 UTF-8。
"""

import io
import json
import os
import re
import sys
import time

SKILL_NAME = "lj-product-skill"
STATE_FILENAME = "state-product.json"

# validate.sh 第 21 行：实证类文档编号（backbone 性质列，与 backbone.md 一致）
EMPIRICAL_DOCS = ["01", "02", "03", "04", "16", "17"]
# 编号全集**不在这里抄一份**：parse_backbone() 现读 references/backbone.md
# （bash 侧的对照实现是 scripts/doc-set.sh 的 bb_parse；两侧由回归测试逐行比对）

# validate.sh 的 list_docs 通配（[0-9][0-9] / 0 / C1 C2 / B1 B2）与本文件的编号提取
# 单数字 0 = 收尾汇编《产品全貌》（backbone 根文档表），旧通配只认两位数字 → 它从来扫不到
DOC_FILE_RE = re.compile(r"^(?:[0-9]{2}|0|C[12]|B[12])-.*\.md$")
DOC_NUM_RE = re.compile(r"^([0-9]{2}|0|C[12]|B[12])-")
# validate.sh 第 113 行抽引用的写法：先 `sed -E 's/[0-9]{4}-[0-9]{2}-[0-9]{2}/ /g'` 把整段日期抹掉，
# 再 grep -oE "\b([0-9]{2}|C[12]|B[12])-§?[0-9]"。不抹日期的话，来源表的访问日「2026-10-03」会被
# 读成引用 10-0，每篇实证类文档都要报一条假断链。本文件用前置排除达到同一目的：
# 紧跟在连接号或句点之后的片段不算引用。两种修法对「年月日」这一段是等价的，
# 对裸月日「10-03」这类边缘输入不等价（bash 会抽出来，本文件也会），差异记录在测试报告里。
REF_RE = re.compile(r"(?<![0-9A-Za-z_\-§.])(?:[0-9]{2}|C[12]|B[12])-§?[0-9]")
# validate.sh 第 131 行 grep -c "| *[OT] *|"（BRE 的 ` *` 只含空格，不含制表符）
OT_RE = re.compile(r"\| *[OT] *\|")
# validate.sh 第 106 行 grep -q "S[0-9]\|R[0-9]\|假设\|未核验"
EVIDENCE_RE = re.compile(r"S[0-9]|R[0-9]|假设|未核验")

MAX_DEPTH = 2        # find -maxdepth 2
HEAD_LINES = 15      # head -15
MIN_SECTIONS = 3     # 章节数 ≥3

SEARCH_TOOLS = {"WebSearch", "WebFetch"}
RADAR_KEY = "Skill(lj-tech-radar)"      # validate.sh 第 44 行的计数键名，原样保留
ANYSEARCH_MARK = "anysearch_cli"        # validate.sh 第 40 行 case "$CMD" in *anysearch_cli*

# ── 旁路账本：计数的权威存放处（state 里的 tool_call_counts 降级成人类可读镜像）──
# 为什么加这一层（2026-10-04 promotion-2 的 industry 格实测到的真实缺陷，四条线共用这套协议）：
# 计数躺在模型能任意读写的 state JSON 里，任何「计数必须 ≥N」的判据都等于邀请模型去改数字而不是去做事
# —— 一条合成 hook 载荷就能把 search 从 13 推到 14。现在 count 模式每认到一次真实工具事件，
# 就往 <state-dir>/product-calls.jsonl 追加一行（一行一条事件），判据以该账本为准；
# prewrite 拒绝把镜像写得比账本推导出的值大，也拒绝直接写这个账本文件本身。
# 没变的两条纪律：账本不存在 / 一行有效记录都没有 / 有读不懂的行 → 这一层不判（fail-open）。
# 本技能的实证类要求（SKILL.md ③查）照旧只提示不判失败——拿闸逼模型补检索只会逼出编造的次数。
LEDGER_FILENAME = "product-calls.jsonl"
LEDGER_KEYS = ("search", RADAR_KEY)
LEDGER_BASELINE_NOTE = ("账本建立时 state 里已有的镜像计数（旧版本或只拷技能目录的装法留下的），"
                        "不是本次记录到的真实工具事件，只作基线，以免把升级前的合法计数当成手写")
CHECK_KEYS_MSG = ("计数由 hook 记进旁路账本，手写无效：要做功不要改数字。确实缺检索就去补一次真检索"
                  "（WebSearch / WebFetch / anysearch CLI 都算；装了 hooks 时自动记账，"
                  "只拷技能目录安装时没有这层自动闸，得自己跑 `python scripts/gate.py count`）；"
                  "拿不到检索就把这条结论标成待确认，并按 SKILL.md 明标「未核验」或「假设」，"
                  "不许把 tool_call_counts 改大来过闸。")


# ─────────────────────────────── 基础设施 ───────────────────────────────


# ── 门禁内核（lj-skills/scripts/gatekit.py）：旁路账本协议 + 调度与退出码策略都在那一份里 ──
# 引导解析器必须留在本文件：内核没法用来载入自己（与 atoms_check_path() 同一条解析链）。
GATEKIT_REL_PATHS = ("lj-skills/scripts/gatekit.py",)
SKILL_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SUITE_DIR = os.path.dirname(SKILL_DIR)


def gatekit_path():
    env = os.environ.get("LJ_GATEKIT")
    if env and os.path.isfile(env):
        return env
    for root in (SUITE_DIR, os.path.join(os.path.expanduser("~"), ".agents", "skills"), os.path.join(os.path.expanduser("~"), ".qoder", "skills"), os.path.join(os.path.expanduser("~"), ".claude", "skills"), os.path.join(".agents", "skills"), os.path.join(".qoder", "skills")):
        for rel in GATEKIT_REL_PATHS:
            cand = os.path.normpath(os.path.join(root, rel))
            if os.path.isfile(cand):
                return cand
    return None


def load_gatekit():
    import importlib.util
    path = gatekit_path()
    if not path:
        return None, None, None
    try:
        spec = importlib.util.spec_from_file_location("lj_gatekit", path)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
    except Exception as exc:
        return None, path, exc
    missing = [n for n in GATEKIT_IFACE if not hasattr(module, n)]
    if missing:
        return None, path, "缺接口: %s" % ", ".join(missing)
    return module, path, None


GATEKIT_IFACE = ("Gate", "utf8_stdout", "text_of", "count_value", "now_iso", "read_text",
                 "write_text_atomic", "payload_text", "bare_tokens_in", "unknown_flags_in",
                 "flag_value_in", "flag_values_in", "HOOK", "EXPLICIT", "FAILOPEN")
GK, GATEKIT_FOUND, GATEKIT_ERR = load_gatekit()


_GATE = None


def G():
    """内核实例。第一次用时才建：常量在文件里排得靠后，模块级引用会取不到。"""
    global _GATE
    if _GATE is None:
        _GATE = GK.Gate(skill=SKILL_NAME, state_filename=STATE_FILENAME,
                        ledger_filename=LEDGER_FILENAME,
                        ledger_keys=LEDGER_KEYS,
                        ledger_baseline_note=LEDGER_BASELINE_NOTE)
    return _GATE


def _kind(name, default):
    return getattr(GK, name, default) if GK else default


def gatekit_missing_exit():
    """载不到内核时的出口。这段一律不许碰内核（内核正是缺的那个），也不许引用任何需要内核
    才能算出来的东西——hook 模式名单在这里逐字写出。
    分档：hook 档放行（rc=0，说明写 stderr，绝不往 hook 的 stdout 印非 JSON）；
          显式档按「没校成」给 rc=1（说明写 stdout，与其余显式输出同一路）。
    实测踩过的两个坑：这函数里调 out_utf8() / resolve_mode() 会 AttributeError；
    引用一个从没定义过的常量也一样——门禁坏了不响，只剩一屏回溯。"""
    hook_modes = ("prewrite", "count", "pretool", "posttool", "docs")
    tail = sys.argv[1:]
    hook_like = any(t in hook_modes for t in tail)
    if not tail and False:
        hook_like = True
    why = ("载入失败（%s: %s）" % (type(GATEKIT_ERR).__name__, GATEKIT_ERR)
           if GATEKIT_ERR else "在套件目录与三个安装根下都没找到")
    msg = (u"✘ 载不到门禁内核 lj-skills/scripts/gatekit.py —— %s\n"
           u"  起点：%s ｜ 门禁做不了，不等于通过\n"
           % (why, GATEKIT_FOUND or "(无候选)"))
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8")
        except Exception:
            pass
    if hook_like:
        try:
            sys.stderr.write(msg)
        except Exception:
            pass
        sys.exit(0)
    sys.stdout.write(msg)
    sys.exit(1)

def utf8_stdout():
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass


def out_line(text):
    sys.stdout.write(text + "\n")


def state_dir():
    return G().state_dir()


def positional():
    """位置参数：剥掉 --state-dir 与它的值，避免把目录名当成文档路径。"""
    rest = []
    skip = False
    for arg in sys.argv[1:]:
        if skip:
            skip = False
            continue
        if arg == "--state-dir":
            skip = True
            continue
        if arg.startswith("--state-dir="):
            continue
        rest.append(arg)
    return rest


def state_path():
    return G().state_path()


def read_file(path):
    return GK.read_text(path)


def read_json(text):
    return json.loads(text or "{}")


def stdin_payload():
    text = sys.stdin.buffer.read().decode("utf-8", "replace")
    if "\ufffd" in text:
        # 解码出替换符 = 载荷不是合法 UTF-8（多半是管道按本地代码页转过一道），
        # 正文已经不可信，这时 deny 就是误拦：放行，交给显式模式判。
        hook_exit()
    try:
        doc = read_json(text or "{}")
    except Exception:
        return {}                      # 载荷坏掉 → 空对象：hook 模式继续 fail-open
    return doc if isinstance(doc, dict) else {}


def payload_field(payload, *keys):
    """取载荷字符串字段。等价 jq -r '...' | tr -d '\\r'：只去 \\r，不裁其余空白。"""
    cur = payload
    for key in keys:
        if not isinstance(cur, dict):
            return ""
        cur = cur.get(key)
    if cur is None:
        return ""
    if not isinstance(cur, str):
        cur = str(cur)
    return cur.replace("\r", "")


def hook_exit():
    sys.exit(0)


def load_state():
    """返回 (doc 或 None, 原因)。读不到、不可解析、skill 不匹配都让门禁不生效（同 bash 第 25-27 行）"""
    path = state_path()
    if not os.path.isfile(path):
        return None, "state 文件不存在: %s" % path
    try:
        doc = read_json(read_file(path))
    except Exception as exc:
        return None, "state JSON 不可解析: %s" % exc
    if not isinstance(doc, dict):
        return None, "state 顶层不是对象"
    if doc.get("skill") != SKILL_NAME:
        return None, "state.skill 不是 %s（当前 %s）" % (SKILL_NAME, doc.get("skill", "缺失"))
    return doc, ""


# ─────────────────────────── 旁路账本（计数的权威存放处） ───────────────────────────

def ledger_path():
    return G().ledger_path()


def now_iso():
    return GK.now_iso()


def coerce_count(value):
    """计数取值口径：None/false→0、非负整数→原值、数字串→整数，其余返回 None（不判）。"""
    if value is None or value is False:
        return 0
    if isinstance(value, bool):
        return None
    if isinstance(value, int):
        return value
    if isinstance(value, str) and re.match(r"^-?\d+$", value.strip()):
        return int(value.strip())
    return None


def ledger_summary():
    return G().ledger_summary()


def ledger_append(key, payload, doc):
    return G().ledger_append(key, payload, doc)


def judgement_counts(doc):
    return G().judgement_counts(doc)


def mirror_mismatches(doc, status, totals):
    return G().mirror_mismatches(doc, status, totals)


def counter_source(status):
    if status == "ok":
        return "旁路账本 %s" % ledger_path()
    if status == "unreadable":
        return "state 镜像（%s 有读不懂的行，账本层不判）" % LEDGER_FILENAME
    return "state 镜像（没有 %s 账本可对照，不判手写）" % LEDGER_FILENAME


def counter_note(key, mirror, led):
    return "镜像与账本不符: tool_call_counts.%s 写 %s，账本记到 %s" % (key, mirror, led)


def check_counter_inflation(doc):
    """prewrite 用：镜像比账本大 → 返回 deny 理由；账本不可用一律返回空（fail-open）。"""
    status, totals, _ = judgement_counts(doc)
    bad = [item for item in mirror_mismatches(doc, status, totals) if item[3] == "inflated"]
    return ["%s —— %s 账本：%s" % (counter_note(k, m, l), CHECK_KEYS_MSG, ledger_path())
            for k, m, l, _d in bad]


def target_is_ledger(path):
    base = os.path.basename(str(path or "").replace("\\", "/")).lower()
    return base == LEDGER_FILENAME.lower()


def target_is_state(path):
    base = os.path.basename(str(path or "").replace("\\", "/")).lower()
    return base == STATE_FILENAME.lower()


def norm(path):
    return os.path.normcase(os.path.abspath(str(path)))


def under(child, parent):
    child, parent = norm(child), norm(parent)
    return child == parent or child.startswith(parent.rstrip("\\/") + os.sep)


def iter_docs(project_dir, max_depth=MAX_DEPTH):
    """等价 find "$PROJECT_DIR" -maxdepth 2 -type f 的编号 .md 集合"""
    found = []
    if not project_dir or not os.path.isdir(project_dir):
        return found
    for root, dirs, files in os.walk(project_dir):
        rel = os.path.relpath(root, project_dir)
        depth = 0 if rel == "." else rel.count(os.sep) + 1
        if depth >= max_depth:
            dirs[:] = []
        for name in files:
            if DOC_FILE_RE.match(name):
                found.append(os.path.join(root, name))
    return found


def newest_doc(project_dir):
    """validate.sh 第 70-72 行：按修改时间取最新一篇编号文档（文档即状态，不依赖 phase 名）"""
    docs = iter_docs(project_dir)
    if not docs:
        return ""

    def mtime(path):
        try:
            return os.path.getmtime(path)
        except OSError:
            return 0.0

    docs.sort(key=lambda p: (mtime(p), norm(p)), reverse=True)
    return docs[0]


def find_doc_by_num(project_dir, num):
    for path in iter_docs(project_dir):
        if os.path.basename(path).startswith(num + "-"):
            return path
    return ""


def doc_number(path):
    name = os.path.basename(str(path or "").replace("\\", "/"))
    match = DOC_NUM_RE.match(name)
    return match.group(1) if match else ""


def resolve_project_dir(arg_dir, state_doc):
    """validate.sh 第 52-59 行：参数优先，其次 state.project_dir；空或不是目录 → 门禁不生效"""
    candidate = arg_dir or ""
    if not candidate and isinstance(state_doc, dict):
        candidate = state_doc.get("project_dir") or ""
    if not candidate or not os.path.isdir(candidate):
        return ""
    return candidate


# ────────────────── 编号全集（references/backbone.md 的唯一一份编号表） ──────────────────

BACKBONE_RELPATH = os.path.join("references", "backbone.md")
# doc-set.sh 用同名关键词（放在 awk 的 -v 里），两侧匹配条件一一对应
BB_KW_STAGE = "阶段"          # 「### 阶段 N」标题 → 阶段上下文
BB_KW_OVERVIEW = "收尾汇编"    # 行内含它 → overview（阶段 5 的收尾产物）
BB_KW_FIXED = "基建件（固定）"  # 阶段 4 是散文：从这里开始按两位数字取必选件
BB_KW_OPTIONAL = "基建件（可选）"
BB_KW_MODULE = "模块设计篇"    # 该行第一个两位数字 = 动态模块篇起始编号
BB_ROW_RE = re.compile(r"[0-9]+|[A-Z][0-9]")


def skill_dir():
    return os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def backbone_path():
    return os.path.join(skill_dir(), BACKBONE_RELPATH)


def _digits(line):
    """等价 awk: gsub(/[^0-9]+/, " "); split(_, a, " ") —— 抽出该行所有数字串，顺序保留"""
    return [x for x in re.split(r"[^0-9]+", line) if x]


def _two_digits(line):
    """等价 doc-set.sh 的 toks2()：只留「恰好两位」的数字串"""
    return [x for x in _digits(line) if len(x) == 2]


def parse_backbone(path=None):
    """镜像 scripts/doc-set.sh 的 bb_parse()：把 backbone.md 的全局编号表读成
    {"plan": [(阶段, 编号, kind)], "module_start": int|None, "ok": bool, "why": str}
    kind = core | optional | addon | overview
    解析不出必需构造（00、阶段 1–4 必选、收尾汇编、模块起始号）→ ok=False，调用方降级为只提示。
    """
    plan = []
    seen = set()
    module_start = None
    stage = None
    prose = ""
    path = path or backbone_path()
    try:
        text = read_file(path).replace("\r\n", "\n").replace("\r", "\n")
    except Exception as exc:
        return {"plan": [], "module_start": None, "ok": False,
                "why": "backbone.md 读不到: %s" % exc}
    for line in text.split("\n"):
        if line.startswith("#"):                               # 标题行：切阶段、关散文模式
            prose = ""
            if line.startswith("### ") and BB_KW_STAGE in line:
                nums = _digits(line)
                stage = int(nums[0]) if nums else None
            else:
                stage = None
            continue
        if line.startswith("|"):                                # 表格行：| [+]编号 | …
            if stage is None:
                continue
            cell = re.sub(r"^[|][ ]*", "", line)
            plus = bool(re.match(r"^[+]", cell))
            if plus:
                cell = re.sub(r"^[+][ ]*", "", cell)
            hit = BB_ROW_RE.match(cell)
            if not hit:
                continue
            num = hit.group(0)
            rest = cell[hit.end():].lstrip(" ")
            if not rest.startswith("|"):
                continue
            if BB_KW_OVERVIEW in line or (num.isdigit() and len(num) == 1):
                kind, out_stage = "overview", 5
            elif plus:
                kind, out_stage = "addon", stage
            else:
                kind, out_stage = "core", stage
            if num not in seen:
                seen.add(num)
                plan.append((out_stage, num, kind))
            continue
        if BB_KW_FIXED in line:                                 # 阶段 4 散文：固定基建件
            prose = "core"
        elif BB_KW_OPTIONAL in line:
            prose = "optional"
        elif BB_KW_MODULE in line:
            two = _two_digits(line)
            if two:
                module_start = int(two[0])
            prose = ""
            continue
        if not prose or stage is None:
            continue
        for num in _two_digits(line):
            if num not in seen:
                seen.add(num)
                plan.append((stage, num, prose))
    missing = []
    for want_stage, want_kind, label in ((0, "core", "00"), (1, "", "阶段1必选"), (2, "", "阶段2必选"),
                                         (3, "", "阶段3必选"), (4, "", "阶段4必选"), (5, "", "收尾汇编")):
        if not any(s == want_stage and (not want_kind or k == want_kind) for s, n, k in plan):
            missing.append(label)
    if module_start is None:
        missing.append("模块起始号")
    return {"plan": plan, "module_start": module_start, "ok": not missing,
            "why": "缺: %s" % " ".join(missing) if missing else "-"}


_BB_CACHE = {}


def backbone_plan():
    """带缓存的 parse_backbone（同一进程内 doc/posttool/docs 都要用，别反复读盘）"""
    path = backbone_path()
    key = norm(path)
    if key not in _BB_CACHE:
        try:
            _BB_CACHE[key] = parse_backbone(path)
        except Exception as exc:              # 解析器自己出问题 → 降级，不让门禁反手拦人
            _BB_CACHE[key] = {"plan": [], "module_start": None, "ok": False,
                              "why": "解析异常: %s" % exc}
    return _BB_CACHE[key]


def bb_nums(plan, kind, stage=None):
    """某类（可选某阶段）的编号清单，字节序排序 —— 与 bash 侧 LC_ALL=C sort -u 同序"""
    return sorted({n for s, n, k in plan if k == kind and (stage is None or s == stage)})


def bb_all_nums(plan):
    return sorted({n for s, n, k in plan})


def present_nums(project_dir):
    """doc_nums_present / list_docs 的等价：项目里实存编号文档的编号清单（去重排序）"""
    return sorted({doc_number(p) for p in iter_docs(project_dir) if doc_number(p)})


def profile_addons(project_dir):
    """.lj/profile.json 的 addons 数组（progress.sh 已在读同一个字段）；读不到 → 空"""
    path = os.path.join(project_dir, ".lj", "profile.json")
    if not os.path.isfile(path):
        return []
    try:
        doc = read_json(read_file(path))
    except Exception:
        return []
    addons = doc.get("addons") if isinstance(doc, dict) else None
    if not isinstance(addons, list):
        return []
    return [str(x) for x in addons]


# ─────────── 每篇模板头部的「前置/下游」依赖（doc-set.sh 的 bd_* 的镜像实现） ───────────
# 为什么要有这一段：docs 模式光报「缺 09」，使用者照抄下来拿到的就是门禁级答案——知道少两篇，
# 不知道是谁要用 09 的结论、也不知道补不上去时哪几篇会被卡住。消费关系每篇模板第 4 行本来就写了
# （`> 性质：…｜前置：…｜下游：…`），这里现读，不另抄一份依赖表（与 parse_backbone 同规矩）。
# 规则与 bd_deps() 逐条对齐，改一边就要改另一边。

BD_KW_PRE = "前置："
BD_KW_DOWN = "下游："
BD_CUT = "模板蒸馏稿"
BD_LPR = "（"
BD_RPR = "）"
BD_DUN = "、"
BD_VBAR = "｜"
BD_SEPS = ["-", "–", "—", "~", "～"]
BD_TWO = r"[0-9]{2}"
BD_TOK_RE = re.compile(r"[0-9]{2}|[CB][0-9]")
BD_HEAD_LINES = 12


def _bd_after(line, key):
    """关键词之后、到下一个 ｜（或 |）为止的原文；没有该关键词 → 空串"""
    pos = line.find(key)
    if pos < 0:
        return ""
    text = line[pos + len(key):]
    for cut in (BD_VBAR, "|"):
        q = text.find(cut)
        if q >= 0:
            text = text[:q]
    return text


def _bd_clean(text):
    """§节号 与 3 位以上数字整段抹掉，防它们被当成文档编号（01 §7 → 01；2026-10-03 → 空）"""
    text = re.sub(r"§[0-9]+", " ", text)
    return re.sub(r"[0-9]{3,}", " ", text)


def _bd_expand(text):
    """`NN<连接号>NN` 展开成 NN、NN+1…NN（backbone 侧只有 18 的「11–17 全部」这一处写法）"""
    def rep(match):
        low, high = int(match.group(1)), int(match.group(2))
        if high < low:
            return match.group(0)
        return BD_DUN.join("%02d" % i for i in range(low, high + 1))
    pats = [re.compile("(" + BD_TWO + ")" + re.escape(sep) + "(" + BD_TWO + ")") for sep in BD_SEPS]
    for _ in range(4):                       # 与 awk 的 expand() 同样最多四轮，收敛即停
        prev = text
        for pat in pats:
            text = pat.sub(rep, text)
        if text == prev:
            break
    return text


def _bd_trim(text):
    text = text.replace("*", "")
    text = text.strip(" \t")
    text = re.sub(r"(?:[ \t]|–|—)+$", "", text)
    return re.sub(r"[ \t]+$", "", text)


def _bd_toks(text):
    """{编号: 取用内容}：紧跟其后的全角括号里的文字算作该篇向上游取什么（第一次带内容的为准）"""
    out = {}
    for match in BD_TOK_RE.finditer(text):
        num = match.group(0)
        rest = text[match.end():]
        if num not in out:
            out[num] = ""
        if rest.startswith(BD_LPR) and out[num] == "":
            end = rest.find(BD_RPR)
            if end > len(BD_LPR):
                note = rest[len(BD_LPR):end]
                if note:
                    out[num] = note
    return out


def parse_template_deps(path=None):
    """镜像 bd_deps()：读 references/templates/*.md 的头部，出
    {"titles": {编号: 篇名}, "down": {编号: [消费它的编号]}, "pre": {编号: {上游: 取用内容}},
     "raw_down": {编号: 「下游：」原文}, "ok": bool, "why": str}
    """
    tpl_dir = path or os.path.join(skill_dir(), "references", "templates")
    titles, down, pre, raw_down = {}, {}, {}, {}
    if not os.path.isdir(tpl_dir):
        return {"titles": {}, "down": {}, "pre": {}, "raw_down": {},
                "ok": False, "why": "模板目录不存在: %s" % tpl_dir}
    try:
        names = sorted(os.listdir(tpl_dir))
    except Exception as exc:
        return {"titles": {}, "down": {}, "pre": {}, "raw_down": {},
                "ok": False, "why": "模板目录读不出来: %s" % exc}
    read_any = False
    for name in names:
        if not name.endswith(".md"):
            continue
        try:
            text = read_file(os.path.join(tpl_dir, name))
        except Exception:
            continue
        read_any = True
        lines = text.replace("\r\n", "\n").replace("\r", "\n").split("\n")[:BD_HEAD_LINES]
        if not lines or not lines[0].startswith("# ["):
            continue
        rest = lines[0][2:]
        pos = rest.find("] ")
        if pos <= 0:
            continue
        own = rest[1:pos]
        if own.startswith("+"):
            own = own[1:]
        if not own:
            continue
        title = _bd_trim(rest[pos + 2:])
        cut = title.find(BD_CUT)
        if cut > 0:
            title = _bd_trim(title[:cut])
        titles[own] = title
        pre_raw = down_raw = ""
        for line in lines:
            if not pre_raw:
                pre_raw = _bd_after(line, BD_KW_PRE)
            if not down_raw:
                down_raw = _bd_after(line, BD_KW_DOWN)
        raw_down[own] = down_raw
        down[own] = sorted(_bd_toks(_bd_expand(_bd_clean(down_raw))))
        pre[own] = _bd_toks(_bd_expand(_bd_clean(pre_raw)))
    if not read_any:
        return {"titles": titles, "down": down, "pre": pre, "raw_down": raw_down,
                "ok": False, "why": "模板目录里没有可读的 .md"}
    return {"titles": titles, "down": down, "pre": pre, "raw_down": raw_down,
            "ok": True, "why": ""}


_BD_CACHE = {}


def template_deps():
    """带缓存的 parse_template_deps（同一次 docs 里每篇缺失都要用）"""
    path = os.path.join(skill_dir(), "references", "templates")
    key = norm(path)
    if key not in _BD_CACHE:
        try:
            _BD_CACHE[key] = parse_template_deps(path)
        except Exception as exc:              # 读依赖表自己出问题 → 降级，不让门禁反手拦人
            _BD_CACHE[key] = {"titles": {}, "down": {}, "pre": {}, "raw_down": {},
                              "ok": False, "why": "解析异常: %s" % exc}
    return _BD_CACHE[key]


def dep_consumers(deps, num):
    """要消费 num 结论的篇：num 自己「下游：」点名的 + 把 num 写进自己「前置：」的
    → [(编号, 取用内容)]，按 C 字节序（UTF-8 字节序与码点序同）排，与 bash 侧 sort -u 同序
    """
    out = {}
    for child in deps["down"].get(num, []):
        out.setdefault(child, "")
    for doc, ups in deps["pre"].items():
        note = ups.get(num, "") or ""
        if num not in ups:
            continue
        if doc not in out:
            out[doc] = note
        elif not out[doc] and note:
            out[doc] = note
    return sorted(out.items())


def gap_report(deps, num, stage):
    """一条缺失 = 三行：编号-篇名 → 谁要消费它的结论 → 因此那些篇现在写不了什么。
    只报「缺 09」或「阶段门禁未过」是门禁级答案，使用者照抄下来不知道该先补哪一篇。"""
    title = deps["titles"].get(num, "")
    out_line("❌ 缺失 阶段%s: %s" % (stage, "%s-%s" % (num, title) if title else num))
    if deps["ok"]:
        items = []
        for child, note in dep_consumers(deps, num):
            child_title = deps["titles"].get(child, "")
            label = "%s-%s" % (child, child_title) if child_title else child
            if note:
                label += "（取它的 %s）" % note
            items.append(label)
        if items:
            out_line("    ↳ 要用 %s 结论的下游篇：%s" % (num, "、".join(items)))
            out_line("    ↳ 上面这些篇在 %s 补齐前没有可引的上游结论，对应小节写不了；"
                     "先补 %s，或把对应小节标成「假设（待验证）」" % (num, num))
            return
        raw = deps["raw_down"].get(num, "")
        if raw:
            out_line("    ↳ 要用 %s 结论的下游篇：模板的「下游：」写的是不点名的 %s" % (num, raw))
            out_line("    ↳ 上面这些下游在 %s 补齐前没有可引的上游结论，对应内容写不了；"
                     "先补 %s，或把对应内容标成「假设（待验证）」" % (num, num))
            return
        out_line("    ↳ 要用 %s 结论的下游篇：模板没写「下游：」，也没有文档在「前置：」里点名它"
                 " → 点不出消费篇，需人工核对 references/templates/" % num)
    else:
        out_line("    ↳ 要用 %s 结论的下游篇：模板依赖表读不出来（%s）→ 点不出消费篇"
                 % (num, deps["why"] or "doc-set.sh 的 bd_deps 不在"))
    out_line("    ↳ 这一篇虽然点不出消费篇，但它在必选编号表内，缺它这一篇阶段门禁就过不去")



# ─────────────────────────── 校验主体（口径逐条对齐 validate.sh） ───────────────────────────

def check_text(text, num, project_dir, structure_only=False):
    """返回 (results, notes)。results=[(是否通过, 说明)]；notes 为提示级、不参与判定。

    structure_only=True 只跑检查 1（决策记录头字段齐不齐）——落盘拦截用。
    """
    results = []
    notes = []
    lines = text.split("\n")          # grep 只按换行分行，不像 splitlines 会切断 \\x0c/\\u2028
    head = lines[:HEAD_LINES]

    # 1. 决策记录头：前 15 行含「决策状态」且含「证据口径」或「证据规则」
    has_state = any("决策状态" in ln for ln in head)
    has_basis = any(("证据口径" in ln) or ("证据规则" in ln) for ln in head)
    results.append((has_state and has_basis, "决策记录头（决策状态 + 证据口径）"))
    if has_state and has_basis and not any(re.match(r"^>\s*决策状态[:：]", ln) for ln in head):
        # bash 判据只看子串，scaffold.sh 的骨架提示行同时含两个关键词也能过——只提示，不改判定
        notes.append("决策头未见 `> 决策状态：` 字段行（命中的是标题或骨架提示行；"
                     "writing-standard §一 要求逐项填）")

    if structure_only:
        return results, notes

    # 2. 至少 3 个真实 ## 章节标题
    sections = sum(1 for ln in lines if ln.startswith("## "))
    results.append((sections >= MIN_SECTIONS, "章节数 ≥%d（实际 %d）" % (MIN_SECTIONS, sections)))

    # 3. 实证类文档：必须有来源编号或假设标注
    if num and num in EMPIRICAL_DOCS:
        results.append((bool(EVIDENCE_RE.search(text)), "实证类（%s）来源或假设标注" % num))

    # 4. 引用格式可解析（validate.sh 判为提示级，不阻断）
    if num and project_dir:
        broken = []
        for ref in sorted(set(REF_RE.findall(text))):
            ref_num = ref.split("-")[0]
            if ref_num == num:
                continue
            if not find_doc_by_num(project_dir, ref_num):
                broken.append(ref)
        if broken:
            notes.append("引用指向项目目录中不存在的文档: %s（下游预告引用属正常；"
                         "上游断链须停下处理——教练判断）" % " ".join(broken))

    # 5. 02 与 03 的 O 与 T 标记行（原 phase-gate 判据迁移）
    if num in ("02", "03"):
        ot = sum(1 for ln in lines if OT_RE.search(ln))
        results.append((ot > 0, "O 与 T 标记行（%s）: %d 行——影响汇总表与交接表的行要标 [O] 影响 或 "
                               "[T] 威胁，否则 05 的引用没有锚" % (num, ot)))

    bb = backbone_plan()
    if num and bb["ok"]:
        module_start = bb["module_start"]
        dynamic = num.isdigit() and module_start is not None and int(num) >= module_start
        if num not in bb_all_nums(bb["plan"]) and not dynamic:
            notes.append("编号 %s 不在 backbone 编号表全集内（仅提示，不参与判定）" % num)

    return results, notes


def check_doc(target, project_dir, structure_only=False):
    """check_text 的文件版：读正文 + 从文件名取编号"""
    return check_text(read_file(target), doc_number(target), project_dir, structure_only)


def render_report(target, results, notes):
    out_line("📋 validate %s" % target)
    for ok, label in results:
        out_line("%s %s" % ("✅" if ok else "❌", label))
    for note in notes:
        out_line("⚠️ %s" % note)


def deny(reason):
    payload = {"hookSpecificOutput": {"hookEventName": "PreToolUse",
                                      "permissionDecision": "deny",
                                      "permissionDecisionReason": reason}}
    sys.stdout.write(json.dumps(payload, ensure_ascii=False))
    sys.stdout.flush()


# ─────────────────────────────── 模式 ───────────────────────────────

def mode_prewrite():
    """hook(PreToolUse, Write|Edit)：即将落盘的编号文档做**结构**校验，缺决策头字段 → deny。
    另外管两件计数的事：state-product.json 里把 tool_call_counts 改得比旁路账本大 → deny；
    直接写旁路账本 product-calls.jsonl → deny（账本只由 count 模式追加）。"""
    payload = stdin_payload()
    tool_input = payload.get("tool_input")
    if not isinstance(tool_input, dict):
        hook_exit()
    path = tool_input.get("file_path") or tool_input.get("path") or tool_input.get("notebook_path") or ""

    if target_is_ledger(path):
        utf8_stdout()
        deny("lj-product-skill 门禁：%s 是 hook 记账的旁路账本，不接受直接写入（新增、改写、删行都不行）。%s"
             % (LEDGER_FILENAME, CHECK_KEYS_MSG))
        hook_exit()
    if target_is_state(path):
        content = tool_input.get("content")
        if content is None and tool_input.get("old_string") is not None:
            if not os.path.isfile(path) or tool_input.get("old_string") not in read_file(path):
                hook_exit()                              # Edit 拼不出正文，不猜
            content = read_file(path).replace(tool_input["old_string"],
                                               tool_input.get("new_string") or "", 1)
        if not isinstance(content, str):
            hook_exit()
        try:
            state_pending = read_json(content)
        except Exception:
            hook_exit()                                  # 坏 JSON 由文档/显式模式那套口径处理
        if isinstance(state_pending, dict) and state_pending.get("skill") == SKILL_NAME:
            counter_errs = check_counter_inflation(state_pending)
            if counter_errs:
                utf8_stdout()
                deny("lj-product-skill 门禁：state-product.json 镜像与账本不符（把计数改大了），未写入。"
                     "问题：%s" % "；".join(counter_errs[:4]))
                hook_exit()
        hook_exit()                                      # 没改大就放行（账本不可用时也不判）

    if not DOC_FILE_RE.match(os.path.basename(str(path).replace("\\", "/"))):
        hook_exit()                                     # 不是编号文档，与门禁无关

    state_doc, _ = load_state()
    if state_doc is None:
        hook_exit()                                     # state 缺失或 skill 不匹配 → 同 bash 不生效
    project_dir = resolve_project_dir("", state_doc)
    if not project_dir or not under(path, project_dir):
        hook_exit()                                     # 项目目录外的同名文件（含技能自带模板）不误拦
    skill_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    if under(path, skill_dir):
        hook_exit()

    content = tool_input.get("content")
    if content is None and tool_input.get("old_string") is not None:
        if not os.path.isfile(path):
            hook_exit()
        current = read_file(path)
        if tool_input.get("old_string") not in current:
            hook_exit()                                 # 编辑基点对不上，交给工具自己报错
        content = current.replace(tool_input["old_string"], tool_input.get("new_string") or "", 1)
    if content is None:
        hook_exit()                                     # 载荷里没有正文（MultiEdit 等异形）→ 放行

    results, _ = check_text(content, doc_number(path), project_dir, structure_only=True)
    fails = [label for ok, label in results if not ok]
    if not fails:
        hook_exit()
    utf8_stdout()
    deny("lj-product-skill 门禁：这篇编号文档缺决策记录头，未写入。头部要有 `> 决策状态：` 与 "
         "`> 证据口径：` 两行（writing-standard §一，可先跑 scaffold.sh 出骨架）。"
         "章节数、实证来源标注、02 与 03 的 O 与 T 标记都不在落盘前拦——④写 要求逐章追加，"
         "落盘后用 `gate.py doc <文件>` 做全量校验；不要为了过闸去编来源编号或凑章节。"
         "问题：%s" % "；".join(fails[:8]))
    hook_exit()


def mode_count():
    """hook(PostToolUse) / validate.sh pretool：检索与雷达计数自增。永不阻断。"""
    payload = stdin_payload()
    tool = payload_field(payload, "tool_name")
    key = ""
    if tool in SEARCH_TOOLS:
        key = "search"
    elif tool == "Bash":
        if ANYSEARCH_MARK in payload_field(payload, "tool_input", "command"):
            key = "search"
    elif tool == "Skill":
        if payload_field(payload, "tool_input", "skill") == "lj-tech-radar":
            key = RADAR_KEY
    if not key:
        hook_exit()
    state_doc, _ = load_state()
    if state_doc is None:
        hook_exit()                          # 与 bash 一致：无 state / skill 不匹配就不动
    path = state_path()
    counts = state_doc.get("tool_call_counts")
    if not isinstance(counts, dict):
        counts = {}
    try:
        base = int(counts.get(key) or 0)
    except (TypeError, ValueError):
        base = 0
    # 先追加旁路账本（计数的权威存放处），state 里那个键只写成账本推导出的镜像值。
    # 账本写不动就退回老的 +1：闸自己出问题不许拦住使用者的活，也不许把事件丢掉。
    new_value = base + 1
    if ledger_append(key, payload, state_doc):
        status, totals = ledger_summary()
        if status == "ok":
            new_value = totals[key]["total"]
    counts[key] = new_value
    state_doc["tool_call_counts"] = counts
    tmp = path + ".tmp"
    with io.open(tmp, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(json.dumps(state_doc, ensure_ascii=False, indent=2) + "\n")
    os.replace(tmp, path)
    hook_exit()


def mode_posttool():
    """hook(PostToolUse, Write|Edit) / validate.sh posttool：校验项目目录里最近修改的编号文档。
    跑**全量**检查并出报告，但不撤回已写的文件（那已是写后）；FAIL 时 exit 1 交教练处理。"""
    arg_dir = positional()[1] if len(positional()) > 1 else ""
    state_doc, _ = load_state()
    if state_doc is None:
        hook_exit()                                 # 与 bash 第 25-27 行同：state 门栓没通过就不判
    project_dir = resolve_project_dir(arg_dir, state_doc)
    if not project_dir:
        hook_exit()                                 # 同 bash 第 59 行：无项目目录 → 静默放行
    target = newest_doc(project_dir)
    if not target or not os.path.isfile(target):
        hook_exit()                                 # 同 bash 第 74-75 行：无目标文档 → 静默放行
    utf8_stdout()
    results, notes = check_doc(target, project_dir)
    render_report(target, results, notes)
    if [label for ok, label in results if not ok]:
        out_line("（写后报告：文件已落盘不撤回。修好该篇再推进，或用 gate.py doc <文件> 复验）")
        sys.exit(1)
    sys.exit(0)


def _sp(items):
    """bash 侧累加串都带一个前导空格（"OPT_P=\" $n"），照抄这个形状才能逐行比对"""
    return " " + " ".join(items) if items else ""


def mode_docs():
    """validate.sh docs 的镜像：编号文档**存在性**检查（显式模式，落盘前后都不拦）。

    编号表读 references/backbone.md（见 parse_backbone）：
      必选 = core + 收尾汇编《产品全貌》；按「阶段前沿」判缺失——第一个没写齐的阶段判 ❌，
      其后的阶段只报 ℹ️ 未开工，免得阶段 1 的项目被 07–28 全量 FAIL 淹没。
      可选（29）/增量包（C1 C2 B1 B2）→ ➖ 不判（backbone：增量文档可被用户显式跳过）。
      阶段 4 模块设计篇（30 起）→ 入选清单由 15 §7 按项目推导，脚本不读那份清单，
      一律 ⚠️ 不判缺失；实存与跳号只报提示。
    """
    arg_dir = positional()[1] if len(positional()) > 1 else ""
    state_doc, _ = load_state()
    if state_doc is None:
        hook_exit()                                 # 与 bash 第 25-27 行同：state 门栓没通过就不判
    project_dir = resolve_project_dir(arg_dir, state_doc)
    if not project_dir:
        hook_exit()                                 # 同 bash：无项目目录 → 静默放行
    utf8_stdout()
    plan_doc = backbone_plan()
    if not plan_doc["ok"]:
        out_line("⚠️ 未从 references/backbone.md 解析出编号表（%s）→ 不做存在性判定，只提示"
                 % plan_doc["why"])
        sys.exit(0)
    plan = plan_doc["plan"]
    module_start = plan_doc["module_start"]
    present = set(present_nums(project_dir))
    declared = set(profile_addons(project_dir))
    pres, miss = {}, {}
    for stage in range(0, 6):
        required = sorted(set(bb_nums(plan, "core", stage)) | set(bb_nums(plan, "overview", stage)))
        pres[stage] = [n for n in required if n in present]
        miss[stage] = [n for n in required if n not in present]
    frontier = None
    for stage in range(0, 6):
        if miss[stage] and frontier is None:
            frontier = stage

    out_line("📁 编号文档存在性检查 — %s" % project_dir)
    out_line("ℹ️ 编号表 references/backbone.md: 必选=%s | 可选=%s | 增量=%s | 收尾=%s | 模块设计篇=%s 起"
             % (" ".join(bb_nums(plan, "core")), " ".join(bb_nums(plan, "optional")),
                " ".join(bb_nums(plan, "addon")), " ".join(bb_nums(plan, "overview")), module_start))
    fails = 0
    all_nums = set(bb_all_nums(plan))
    for stage in range(0, 6):
        if frontier is None or stage < frontier:
            if pres[stage]:
                out_line("✅ 存在 阶段%s: %s" % (stage, " ".join(pres[stage])))
        elif stage == frontier:
            if pres[stage]:
                out_line("✅ 存在 阶段%s: %s" % (stage, " ".join(pres[stage])))
            for num in miss[stage]:
                gap_report(template_deps(), num, stage)
                fails += 1
        else:
            out_line("ℹ️ 未开工 阶段%s（不判缺失）%s"
                     % (stage, (" 已有: %s" % " ".join(pres[stage])) if pres[stage] else ""))
        if frontier is None or stage <= frontier:
            opt_p = [n for n in bb_nums(plan, "optional", stage) if n in present]
            opt_m = [n for n in bb_nums(plan, "optional", stage) if n not in present]
            if opt_p:
                out_line("✅ 存在 阶段%s 可选:%s" % (stage, _sp(opt_p)))
            if opt_m:
                out_line("➖ 不判 阶段%s 可选未写:%s" % (stage, _sp(opt_m)))
            add_p, add_m, add_decl = [], [], []
            for num in bb_nums(plan, "addon", stage):
                if num in present:
                    add_p.append(num)
                elif num in declared:
                    add_decl.append(num)
                else:
                    add_m.append(num)
            if add_p:
                out_line("✅ 存在 阶段%s 增量:%s" % (stage, _sp(add_p)))
            if add_m:
                out_line("➖ 不判 阶段%s 增量未写:%s" % (stage, _sp(add_m)))
            if add_decl:
                out_line("➖ 不判 阶段%s 增量已声明未写:%s（.lj/profile.json 判定过，可显式跳过并记录理由）"
                         % (stage, _sp(add_decl)))

    mods = [n for n in sorted(present) if n.isdigit() and int(n) >= module_start]
    outside = [n for n in sorted(present)
               if n.isdigit() and int(n) < module_start and n not in all_nums]
    if mods:
        out_line("✅ 存在 阶段4 模块设计篇:%s" % _sp(mods))
    else:
        if "15" in present:
            out_line("⚠️ 不判 阶段4 模块设计篇（%s 起）: 15 已在项目内，但入选清单按项目动态确定"
                     "（backbone：由 15 §7 推导），脚本不取该清单 → 只提示，不判缺失" % module_start)
        else:
            out_line("⚠️ 不判 阶段4 模块设计篇（%s 起）: 清单由 15 §7 按项目动态确定，"
                     "未取到清单依据 → 不判缺失" % module_start)
    if mods:
        prev = module_start - 1
        gaps = []
        for num in mods:
            cur = int(num)
            if cur > prev + 1:
                gaps.append(str(prev + 1))
            prev = cur
        if gaps:
            out_line("⚠️ 不判 阶段4 模块篇跳号:%s（模块清单按项目动态确定，跳号仅提示）" % _sp(gaps))
    if outside:
        out_line("⚠️ 表外 编号:%s（项目内实存，但不在 backbone 编号表的必选/可选/增量段内）" % _sp(outside))
    if fails:
        out_line("❌ 存在缺失（%d 篇必选/收尾文档）——先补齐再推进阶段门禁" % fails)
        sys.exit(1)
    out_line("✅ 必选与收尾文档齐备（可选/增量/模块设计篇的未写项见上列 ➖/⚠️）")
    sys.exit(0)


def mode_doc():
    """⑤验 显式校验：gate.py doc <文件> [项目目录]。全量检查，有 ❌ 则 exit 1。"""
    argv = positional()
    target = argv[1] if len(argv) > 1 else ""
    utf8_stdout()
    if not target:
        out_line("gate.py doc: 缺少文档路径")
        sys.exit(2)
    if not os.path.isfile(target):
        out_line("✘ gate.py doc: 文档不存在 %s" % target)
        sys.exit(1)                    # 显式指名的文件不存在 = 报错（bash 在这里给 2，同为非 0）
    arg_dir = argv[2] if len(argv) > 2 else ""
    state_doc, _ = load_state()
    project_dir = resolve_project_dir(arg_dir, state_doc)
    if not project_dir:
        # bash 在这里静默 exit 0（校验根本不做）。显式模式既然被点名，就用文档自身所在目录继续判。
        project_dir = os.path.dirname(os.path.abspath(target))
    results, notes = check_doc(target, project_dir)
    render_report(target, results, notes)
    if [label for ok, label in results if not ok]:
        out_line("✘ 存在校验失败")
        sys.exit(1)
    out_line("✔ %s 校验通过" % os.path.basename(target))
    sys.exit(0)


def mode_state():
    """显式校验 state-product.json：只查 validate.sh 真正消费的字段（skill / project_dir /
    tool_call_counts）。阶段类字段（current_phase / phases / checkpoints_*）没有任何 bash
    消费者，凭别的技能的 schema 给它们加判据就是造协议，故只在缺失时提示，不判失败。"""
    argv = positional()
    given = len(argv) > 1
    path = argv[1] if given else state_path()
    utf8_stdout()
    if not os.path.isfile(path):
        if not given:
            # 没点名文件时档案不存在＝会话还没开始，不是校验失败（与 efficiency/industry/
            # proposal 三处同口径），免得刚装完就报假警
            out_line("· 会话未开始：没有 %s，跳过校验" % os.path.basename(path))
            return
        out_line("✘ 指定的文件不存在: %s" % path)
        sys.exit(1)
    errs = []
    notes = []
    doc = None
    try:
        doc = read_json(read_file(path))
    except Exception as exc:
        errs.append("JSON 不可解析: %s" % exc)
    if doc is not None:
        if not isinstance(doc, dict):
            errs.append("顶层应为对象")
            doc = None
    if isinstance(doc, dict):
        if doc.get("skill") != SKILL_NAME:
            errs.append("skill 应为 %s（当前 %s）" % (SKILL_NAME, doc.get("skill", "缺失")))
        proj = doc.get("project_dir")
        if not isinstance(proj, str) or not proj.strip():
            errs.append("project_dir 缺失或为空（pretool 与 posttool 据此定位文档，空则门禁全程不生效）")
        elif not os.path.isdir(proj):
            errs.append("project_dir 指向的目录不存在: %s" % proj)
        counts = doc.get("tool_call_counts")
        if counts is None:
            notes.append("tool_call_counts 缺失：count 首次自增时会补建，不判失败")
        elif not isinstance(counts, dict):
            errs.append("tool_call_counts 应为对象（当前 %s）" % type(counts).__name__)
        else:
            for key in ("search", RADAR_KEY):
                if key not in counts:
                    continue
                val = counts[key]
                if isinstance(val, bool) or not isinstance(val, int) or val < 0:
                    errs.append("tool_call_counts.%s 应为非负整数（当前 %r）" % (key, val))
            unknown = sorted(k for k in counts if k not in ("search", RADAR_KEY))
            if unknown:
                notes.append("tool_call_counts 有未知键 %s（validate.sh 只认 search 与 %s）"
                             % ("、".join(unknown), RADAR_KEY))
            # 计数以旁路账本为准；账本不可用时回退 state 镜像（fail-open，同 bash 老口径）
            counter_status, counter_totals, counter_values = judgement_counts(doc)
            notes.append("计数来源: %s（search=%s，%s=%s）"
                         % (counter_source(counter_status), counter_values.get("search"),
                            RADAR_KEY, counter_values.get(RADAR_KEY)))
            if counter_status == "unreadable":
                notes.append("%s 里有读不懂的行 → 手写检查本次不判（fail-open）" % LEDGER_FILENAME)
            for key, mirror, led, direction in mirror_mismatches(doc, counter_status, counter_totals):
                if direction == "inflated":
                    errs.append("%s —— 以账本为准。%s" % (counter_note(key, mirror, led), CHECK_KEYS_MSG))
                else:
                    # 允许的方向（重新初始化 / 换机器只拷了 state）：只点名，不判失败
                    notes.append("%s —— 镜像比账本小，按账本读；要改镜像就对齐账本，不要把数字改大"
                                 % counter_note(key, mirror, led))
            search_value = counter_values.get("search")
            if counts and (search_value is None or int_or_zero(search_value) < 1):
                notes.append("search 计数为 0：SKILL.md ③查 要求实证类每节 ≥1 次实查。"
                             "validate.sh 只计数不判分，此处同样只提示、不判失败"
                             "（做成硬判据会逼出编造的检索次数）")
        for field in ("current_phase", "phase"):
            if doc.get(field) is not None and not str(doc.get(field)).strip():
                notes.append("%s 为空字符串" % field)
        if doc.get("mode") is not None and doc.get("mode") not in ("delivery", "coach"):
            errs.append("mode 取值非法：%r（允许 delivery|coach）" % (doc.get("mode"),))
        if doc.get("track") is not None and doc.get("track") not in ("fast", "full"):
            errs.append("track 取值非法：%r（允许 fast|full）" % (doc.get("track"),))
        if doc.get("current_phase") is None and doc.get("phase") is None:
            notes.append("current_phase 与 phase 均缺失：validate.sh 不读它（文档即状态），"
                         "只影响续跑类脚本定位阶段")
    for err in errs:
        out_line("✘ %s" % err)
    for note in notes:
        out_line("⚠️ %s" % note)
    if errs:
        out_line("✘ 存在校验失败")
        sys.exit(1)
    out_line("✔ %s 校验通过" % os.path.basename(path))
    sys.exit(0)


def int_or_zero(val):
    try:
        return int(val or 0)
    except (TypeError, ValueError):
        return 0


USAGE = ("用法: gate.py prewrite|count|pretool|posttool [项目目录]"
         "|doc <文件> [项目目录]|docs [项目目录]|state [路径] [--state-dir 目录]")


def main():
    if GK is None:
        gatekit_missing_exit()
    args = positional()
    mode = args[0] if args else "state"
    if mode in ("prewrite", "count", "pretool"):
        try:                                    # hook 模式：任何异常一律静默放行
            (mode_prewrite if mode == "prewrite" else mode_count)()
        except SystemExit:
            raise
        except Exception:
            hook_exit()
        hook_exit()
    elif mode == "posttool":
        try:                                    # 也是 hook 入口：闸坏了不能拦人
            mode_posttool()
        except SystemExit:
            raise
        except Exception:
            hook_exit()
        sys.exit(0)
    elif mode == "docs":
        try:                                    # 存在性检查同 bash：脚本自己出问题就 exit 0
            mode_docs()
        except SystemExit:
            raise
        except Exception:
            hook_exit()
        sys.exit(0)
    elif mode == "doc":
        mode_doc()
    elif mode == "state":
        mode_state()
    else:
        utf8_stdout()
        out_line(USAGE)
        sys.exit(2)


if __name__ == "__main__":
    main()
