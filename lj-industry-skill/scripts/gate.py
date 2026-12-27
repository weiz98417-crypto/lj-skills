#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""gate.py — lj-industry-skill 机械门禁（Python 版，Windows/macOS/Linux 同一条命令）

与 validate.sh 的分工：validate.sh 保留给已在用 bash 的环境；本文件是跨平台入口，
被 hooks.json / .qoder/settings.json 调用，也可手工运行。判据必须与 validate.sh 一致，
改一边就要改另一边。

模式名映射（validate.sh → 本文件）：
  validate.sh pretool   →  gate.py count      # 从 stdin 的 hook 载荷识别真实检索/雷达调用并累加计数
                                              #   （名字虽然叫 pretool，做的事是「计数」，故映射到 count）
  validate.sh posttool  →  gate.py state      # 按 current_phase 核对强制检索/雷达阈值
                                              #   （bash 只打 warning 且恒 exit 0；本文件的显式模式会 exit 1）
  （bash 无对应）        →  gate.py prewrite   # 写 state 文件前校验「即将落盘的正文」结构，非法则 deny
  （bash 无对应）        →  gate.py count/posttool 别名保留，两种调用方式都能用

本技能没有 claims 账本（career 那份才有），单文件协议：state-industry.json。

用法:
  gate.py prewrite            # hook(PreToolUse, Write|Edit): 校验即将落盘的 state 正文，非法则 deny
  gate.py count               # hook(PreToolUse/PostToolUse, Bash|WebSearch|WebFetch|Skill): 计数自增
  gate.py state  [路径]       # 显式校验：结构 + 本阶段强制阈值（默认 <state-dir>/state-industry.json）
  gate.py atoms  [输入]       # 显式复核同行案例：产物里每条案例的数字/引语都要能回指某条知识原子。
                              #   位置参数按扩展名分档：.jsonl = 原子层本身（进 validate()，逐条判
                              #   必填字段/效果句逐字回指/能不能当行业基准/这一层是不是空的）；
                              #   其余 = 对外产物（逐行核对回指）。明说用 --as-atoms / --as-doc，
                              #   --atoms <file.jsonl>（可重复）显式点名原子层文件，--kb-dir 换目录，
                              #   --kb-prefix <前缀> 只取该目录里此前缀开头的 .jsonl，
                              #   --expect-reject <目录> 顺手跑坏样本自检，--strict 让旧格式（atoms-1）条目也判失败，
                              #   --as-of YYYY-MM-DD 显式给日期才算「已过复核日」（不给就不读今天），
                              #   --allow-empty 才放行空层。--line 只接受 industry/auto（别的档位请用
                              #   lj-skills/scripts/atoms_check.py --line）；--report 本模式不收（收下不办
                              #   就是假绿灯，报告请用 validate_atoms.py --report）。
                              #   不带路径时只校验原子层本身；原子层判据在 scripts/validate_atoms.py，
                              #   产物侧逐行判据优先用 lj-skills/scripts/atoms_check.py（共用那一份，
                              #   按 line=industry 档），载不到才退回本文件里的历史副本并出声说明。
                              #   validate.sh 没有 atoms 这一条，字段口径见
                              #   references/user-knowledge-base/ATOMS_SCHEMA.md
  gate.py pretool|posttool    # 与 validate.sh 同名别名，判据逐字节对齐 bash 版

state-dir 解析顺序：--state-dir > 环境变量 LJ_STATE_DIR > ~/.lj-skills
  （validate.sh 93 行版也只认 LJ_STATE_DIR/$HOME，且不接受路径参数——所以本文件的「显式路径」
    是 Python 侧新增能力，SKILL.md 第 29 行「结构复核靠 python scripts/gate.py state」要的就是它。）
显式模式：文件不存在 exit 1（调用方指名要校验那个文件，静默通过等于伪造结论）。
hook 模式（prewrite/count/posttool）：文件不存在 → exit 0；任何异常 → exit 0 放行。
  门禁自己坏了不能反过来拦住使用者的活。validate.sh 第 12-16 行对坏档的处理是「写 stderr + exit 1」，
  本文件照抄那句 stderr 文案（坏档同样出声），但退出码保持 0——这条冲突已进报告「发现」节待裁决。

判据口径（照 validate.sh 实测行为写死）：
  · 检索命中 = tool_name ∈ {WebSearch, WebFetch}；tool_name=Bash 且 command 含 "anysearch_cli"
  · 雷达命中 = tool_name=Skill 且 tool_input.skill 精确等于 "lj-tech-radar"
  · tool_call_counts 不是对象（字符串/数组等）→ 与 jq 一样放弃写入，不做「顺手规范化」
  · 计数值非整数（"abc"/1.5/true）→ 与 bash 一样不写、不判
  · prewrite 只校验结构（必填字段 + 枚举合法），不校验「检索计数≥阈值」——
    那是需要模型补动作的要求，放进拦截会逼它空跑一次没必要的检索凑数；只在 state 模式里判。
  · 条件阈值（phase-0.3 / phase-2 / phase-5）：这三条的强制搜索在 SKILL.md 里是**有条件**的
    （110 行「未命中数据源指南 → 一次实时搜索判断」、210/230 行「只有对话时强制实时搜索」、
     137 行「Phase 2/3 无企业数据→强制实时搜索」；phase-5 见 scripts/search_templates.md 的
     「Phase 5 技术成熟度搜索」）。判据是 state.data_sources 里有没有「已接入的企业数据源」＝
     status=connected 且 method ∈ {导出|API|MCP}（method=文件/口述/搜索 按 137 行属降级模式，
     不算企业数据）。有 → 不要求检索；没有（含 data_sources=[]）→ 要求 search≥1；
     data_sources 缺失 / 不是数组 / 有条目读不懂（缺 status/method 或取值不在枚举内）→ **不判**，
     并把「为什么没判」写成说明块输出（fail-open：宁可漏检，也不拿闸逼模型空跑一次没必要的检索）。
     条件阈值同样只在 posttool/state 模式判，prewrite 一律不拦。

计数存放处（本轮改动，bash 侧 validate.sh 的 pretool 分支同步跟着改）：
  计数的权威存放处是 <state-dir>/industry-calls.jsonl（旁路账本，一行一条事件），只有 count 模式追加；
  state 里的 tool_call_counts 降级成人类可读镜像，count 模式每次把它写成账本推导出的值。
  · prewrite 拦「镜像比账本大」（改数字不等于做功），也拦直接写这个账本文件；
  · state/posttool 判阈值以账本为准；镜像与账本不一致时点名「镜像与账本不符」，两边都不悄悄取一个；
    镜像比账本小是允许的方向，只点名不判失败；
  · 账本不存在 / 一行有效记录都没有 / 有读不懂的行 → 这一层不判（fail-open）。
    这条纪律不许破：绝不能反过来逼模型为了过闸去编一次检索或编一个数字。
"""

import io
import json
import os
import re
import sys
import time

SCHEMA_VERSION = "2.1"
SKILL_NAME = "lj-industry-skill"
STATE_FILENAME = "state-industry.json"

RADAR_KEY = "Skill(lj-tech-radar)"
SEARCH_KEY = "search"

# SKILL.md「会话开始时」的初始化模板：这 12 个字段一个不少，缺哪个都算档案没初始化好
STATE_REQUIRED = ["schema_version", "session_id", "skill", "customer_tier", "project",
                  "project_dir", "current_phase", "started_at", "phases",
                  "checkpoints_passed", "checkpoints_failed", "tool_call_counts"]

# 档位 S/M/L；"" 是初始化占位（Phase 0.2 才锁档），不算非法值——否则 SKILL.md 自己的
# 初始化命令都会被 prewrite 拦掉。
TIER_ENUM = ["", "S", "M", "L"]
TRACK_ENUM = ["fast", "full"]
PHASE_RE = re.compile(r"^(?:phase-\d+(?:\.\d+)?|fast-track(?:-[a-z0-9-]+)?)$")

# data_sources 的枚举来自 product SKILL.md 第 75 行的共享 schema 约定
DS_REQUIRED = ["name", "method", "status"]
DS_METHOD_ENUM = ["导出", "API", "MCP", "文件", "口述", "搜索"]
DS_STATUS_ENUM = ["connected", "pending", "skipped"]
# 「已接入的企业数据源」= status=connected 且 method ∈ 这三类。导出/API/MCP 是 SKILL.md 0.3 的接入路径；
# 文件/口述/搜索 是 137 行降级原则里的「无企业数据」替代模式，不算。与 validate.sh 的 ds_verdict 同口径。
ENTERPRISE_METHODS = ["导出", "API", "MCP"]

# ── 各 Phase 的强制工具阈值（与 validate.sh 的 case 表逐行对应）──
THRESHOLDS = {
    "phase-1":   (1, 0),   # 行业定位必须搜索
    "phase-3":   (1, 0),   # 就绪度评估必须对标搜索
    "phase-3.5": (3, 0),   # 政策 + 案例 + 竞争对手
    "phase-3.6": (0, 1),   # 技术成熟度锚定
    "phase-4":   (1, 1),   # 场景推荐 + 成本
}

# ── 条件阈值：只有 state 里没有「已接入的企业数据源」时才要求检索（validate.sh 的 COND_WEB_MIN）──
CONDITIONAL_THRESHOLDS = {
    "phase-0.3": (1, 0),   # 未命中数据源指南 → 一次实时搜索判断
    "phase-2":   (1, 0),   # 只有对话（无企业数据）→ 强制痛点对标搜索
    "phase-5":   (1, 0),   # 实施计划的技术成熟度/定价搜索（search_templates.md Phase 5）
}

# 以下文案必须与 validate.sh posttool 里的告警 case（搜索: x/y — …）与横幅 heredoc 逐字节一致
# （含行尾字面 \n 与 ⚠️ 变体选择符），回归测试拿 bash 的 stderr 与 python 的 stderr 做全等比较。
WEB_HINTS = {
    "phase-1":   u"  搜索: %s/%s — 输出需含 AI渗透率数据 + URL来源\\n",
    "phase-3":   u"  搜索: %s/%s — 输出需含 同行业对标案例数 + 来源\\n",
    "phase-3.5": u"  搜索: %s/%s — 缺政策/案例/竞品搜索\\n",
    "phase-4":   u"  搜索: %s/%s — 成本估算需实时搜索验证\\n",
    "phase-0.3": u"  搜索: %s/%s — 未命中数据源指南的系统需一次实时搜索判断\\n",
    "phase-2":   u"  搜索: %s/%s — 无企业数据时须实时搜索行业痛点/效率瓶颈基准\\n",
    "phase-5":   u"  搜索: %s/%s — 实施计划需实时搜索技术成熟度与定价（scripts/search_templates.md）\\n",
}
WEB_HINT_DEFAULT = u"  搜索: %s/%s\\n"
RADAR_HINT = u"  Skill(lj-tech-radar): %s/%s — 所有技术必须有 Adopt/Trial/Assess/Hold 环位标签\\n"
BANNER_TOP = u"============================================"
BANNER_TITLE = u"⚠\ufe0f  industry %s 强制验证缺失"

# ── 条件阈值「没判」时的说明块（与 validate.sh 的 NOTE heredoc 逐字节一致；不带 emoji，
#    省得把 ⚠️ 变体选择符那套坑再复制一遍）──
NOTE_TITLE = u"industry %s 检索阈值未判（条件触发依赖 state.data_sources）"
NOTE_WHY = {
    "missing": (u"data_sources 字段缺失（SKILL.md「会话开始时」的初始化模板不含它，"
                u"Phase 0.3 收口决策时才写入）——判不出客户有没有给企业数据，本条不判（fail-open）。"),
    "not-array": u"data_sources 不是数组，无法逐项判定接入状态——含义不明，本条不判（fail-open）。",
    "unknown-item": (u"data_sources 存在读不懂的条目（缺 status/method，或取值不在 "
                     u"connected|pending|skipped 与 导出|API|MCP|文件|口述|搜索 之内）"
                     u"——含义不明，本条不判（fail-open）。"),
    "unreadable": u"data_sources 读不出结论（jq 无法在本状态文件上求值）——含义不明，本条不判（fail-open）。",
}
NOTE_BODY_1 = (u"判定口径：data_sources 里存在 status=connected 且 method 属于 导出|API|MCP 的条目"
               u"＝客户已给企业数据，本条不要求检索；")
NOTE_BODY_2 = u"一条都没有＝无企业数据，才要求 search≥%d；读不出结论时一律不判，以免逼出空跑检索凑数。"

# ── 旁路账本：计数的权威存放处（state 里的 tool_call_counts 降级成人类可读镜像）──
# 为什么加这一层（2026-10-04 promotion-2 的 industry 格实测到的真实缺陷，就是本格）：计数躺在模型能
# 任意读写的 state JSON 里，任何「计数必须 ≥N」的判据都等于邀请模型去改数字而不是去做事 —— 一条合成
# hook 载荷就能把 search 从 13 推到 14（模型自曝后降回 13，方向是纠偏，但洞还开着）。现在 count 模式
# 每认到一次真实工具事件就往 <state-dir>/industry-calls.jsonl 追加一行，判据以该账本为准；
# prewrite 拒绝把镜像写得比账本推导出的值大，也拒绝直接写这个账本文件本身。
# 没变的两条纪律：账本不存在 / 一行有效记录都没有 / 有读不懂的行 → 这一层不判（fail-open，
# 绝不反过来逼模型编一次检索或编一个数字过闸）。镜像与账本不符时点名，两边都不悄悄取其中一个。
LEDGER_FILENAME = "industry-calls.jsonl"
LEDGER_KEYS = (SEARCH_KEY, RADAR_KEY)
LEDGER_BASELINE_NOTE = (u"账本建立时 state 里已有的镜像计数（旧版本或只拷技能目录的装法留下的），"
                        u"不是本次记录到的真实工具事件，只作基线，以免把升级前的合法计数当成手写")

# ── 旗标形状（atoms 模式的接线用；bash 侧没有 atoms 分支，无对应口径要维护）──
# 带值旗标后面的那个 token 是它的取值，不能当成「显式路径」或模式名；上一版只处理
# --state-dir / --kb-dir，于是 `gate.py atoms x.jsonl --atoms y.jsonl` 会把 y.jsonl 当产物路径。
VALUE_FLAGS = ("--state-dir", "--kb-dir", "--atoms", "--expect-reject", "--kb-prefix",
               "--line", "--report", "--as-of")
BOOL_FLAGS = ("--as-atoms", "--as-doc", "--strict", "--allow-empty")
KNOWN_FLAGS = VALUE_FLAGS + BOOL_FLAGS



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
                        ledger_baseline_note=LEDGER_BASELINE_NOTE,
                        value_flags=tuple(f for f in VALUE_FLAGS if f != "--state-dir"),
                        bool_flags=BOOL_FLAGS)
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
    hook_modes = ("prewrite", "count", "pretool", "posttool")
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

def flag_present(name):
    return G().flag_present(name)


def flag_value(name):
    return G().flag_value(name)


def flag_values(name):
    return G().flag_values(name)


def unknown_flags():
    return G().unknown_flags()



def ledger_path():
    return G().ledger_path()


def now_iso():
    return GK.now_iso()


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
        return u"旁路账本 %s" % ledger_path()
    if status == "unreadable":
        return u"state 镜像（%s 有读不懂的行，账本层不判）" % LEDGER_FILENAME
    return u"state 镜像（没有 %s 账本可对照，不判手写）" % LEDGER_FILENAME


def counter_note(key, mirror, led):
    return u"镜像与账本不符: tool_call_counts[%s] 写 %s，账本记到 %s" % (key, mirror, led)


CHECK_KEYS_MSG = (u"计数由 hook 记进旁路账本，手写无效：要做功不要改数字。确实缺检索就去补一次真检索"
                  u"（WebSearch / WebFetch / anysearch CLI 都算；装了 hooks 时自动记账，"
                  u"只拷技能目录安装时没有这层自动闸，得自己跑 `python scripts/gate.py count`）；"
                  u"拿不到检索就把这条结论标成待确认，并按本技能口径写明「未检索到，以下为经验估算，"
                  u"不作数据使用」，不许把 tool_call_counts 改大来过闸。")


def check_counter_inflation(doc):
    """prewrite 用：镜像比账本大 → 返回 deny 理由；账本不可用一律返回空（fail-open）。"""
    status, totals, _ = judgement_counts(doc)
    bad = [item for item in mirror_mismatches(doc, status, totals) if item[3] == "inflated"]
    return [u"%s —— %s 账本：%s" % (counter_note(k, m, l), CHECK_KEYS_MSG, ledger_path())
            for k, m, l, _d in bad]



def state_dir():
    return G().state_dir()


def state_path():
    return G().state_path()


def write_utf8(stream, text):
    """控制台是 GBK 时 print 中文/⚠️ 会直接 UnicodeEncodeError——一律走字节写出。"""
    buf = getattr(stream, "buffer", None)
    if buf is not None:
        try:
            buf.write(text.encode("utf-8"))
            buf.flush()
            return
        except Exception:
            pass
    try:
        stream.reconfigure(encoding="utf-8")
    except Exception:
        pass
    stream.write(text)
    stream.flush()


def read_file(path):
    return GK.read_text(path)


BAD_STATE_MSG = u"✘ %s 不是合法 JSON，无法判定状态，请重写该文件后再继续\n"


def load_state_doc(path):
    """坏档的出声口径对齐 validate.sh 第 12-16 行（把「无法判定状态」写 stderr），
    但退出码仍归 0 —— 使用者定的纪律是「闸坏了不能反过来拦住使用者的活」，
    而 validate.sh 93 行版选的是 exit 1。这条冲突写进报告「发现」节交回人工裁决。"""
    try:
        return json.loads(read_file(path))
    except Exception:
        write_utf8(sys.stderr, BAD_STATE_MSG % path)
        raise


def stdin_json():
    """hook 载荷一律按字节读再显式 UTF-8 解：Windows 上 sys.stdin.read() 走 cp936，
    正文含中文会解码失败并被 fail-open 静默放行——门禁看起来在跑，其实什么都没判。"""
    raw = sys.stdin.buffer.read()
    return json.loads(raw.decode("utf-8", "replace") or "{}")


def hook_exit():
    sys.exit(0)


# ────────────────────────── 载荷分类（对齐 validate.sh 的 case 表） ──────────────────────────

def payload_str(doc, path):
    """近似 jq -r '.a.b // ""' + tr -d '\\r' 的口径。"""
    cur = doc
    for key in path:
        if not isinstance(cur, dict):
            return ""
        cur = cur.get(key)
    if cur is None or cur is False:
        return ""
    if isinstance(cur, str):
        return cur.replace("\r", "")
    if isinstance(cur, bool):
        return "true" if cur else ""
    if isinstance(cur, float) and cur.is_integer():
        return str(int(cur))
    if isinstance(cur, (int,)):
        return str(cur)
    return ""


def classify(payload):
    tool = payload_str(payload, ["tool_name"])
    if tool in ("WebSearch", "WebFetch"):
        return SEARCH_KEY
    if tool == "Bash":
        if "anysearch_cli" in payload_str(payload, ["tool_input", "command"]):
            return SEARCH_KEY
        return None
    if tool == "Skill":
        if payload_str(payload, ["tool_input", "skill"]) == "lj-tech-radar":
            return RADAR_KEY
    return None


def as_count(value):
    """jq `-r '<path> // 0'` 的取值口径 + bash 算术/测试的可比性。
    返回 int；返回 None 表示 bash 会在这一行报错并放弃写入/放弃判定。"""
    if value is None or value is False:
        return 0
    if value is True:
        return None
    if isinstance(value, int):
        return value
    if isinstance(value, float):
        return None
    if isinstance(value, str):
        text = value.strip()
        if re.match(r"^-?\d+$", text):
            return int(text)
    return None


# ────────────────────────────── 结构校验（prewrite / state 共用） ──────────────────────────────

def check_structure(doc):
    errs = []
    if not isinstance(doc, dict):
        return [u"state 顶层应为 JSON 对象"]
    for field in STATE_REQUIRED:
        if field not in doc:
            errs.append(u"缺必填字段 %s（SKILL.md 初始化模板要求全部存在）" % field)
    if doc.get("schema_version") != SCHEMA_VERSION:
        errs.append(u"schema_version 应为 %s（当前 %s）"
                    % (SCHEMA_VERSION, doc.get("schema_version", u"缺失")))
    if doc.get("skill") != SKILL_NAME:
        errs.append(u"skill 应为 %s（当前 %s）" % (SKILL_NAME, doc.get("skill", u"缺失")))

    tier = doc.get("customer_tier")
    if "customer_tier" in doc and tier not in TIER_ENUM:
        errs.append(u"customer_tier 非法: %s（合法值：%s；未锁档写空串）"
                    % (tier, u"|".join(t for t in TIER_ENUM if t)))

    if "track" in doc and doc.get("track") not in TRACK_ENUM:
        errs.append(u"track 非法: %r（合法值：fast|full）" % (doc.get("track"),))

    phase = doc.get("current_phase")
    if "current_phase" in doc:
        if not isinstance(phase, str) or not PHASE_RE.match(phase or ""):
            errs.append(u"current_phase 非法: %s（全轨形状应为 phase-N 或 phase-N.M；快轨应为 fast-track 或 fast-track-xxx）" % phase)

    if "phases" in doc and not isinstance(doc.get("phases"), dict):
        errs.append(u"phases 应为对象")
    for bucket in ("checkpoints_passed", "checkpoints_failed"):
        if bucket in doc:
            items = doc.get(bucket)
            if not isinstance(items, list):
                errs.append(u"%s 应为数组" % bucket)
            elif any(not isinstance(x, (str, int, float)) for x in items):
                errs.append(u"%s 元素应为产物 id 字符串" % bucket)

    if "tool_call_counts" in doc:
        counts = doc.get("tool_call_counts")
        if not isinstance(counts, dict):
            errs.append(u"tool_call_counts 应为对象（当前 %s，jq 在这之上无法累加）"
                        % type(counts).__name__)
        else:
            for key, value in counts.items():
                num = as_count(value)
                if num is None:
                    errs.append(u"tool_call_counts[%s] 应为整数（当前 %r）" % (key, value))
                elif num < 0:
                    errs.append(u"tool_call_counts[%s] 不能为负（当前 %d）" % (key, num))

    if "data_sources" in doc:
        sources = doc.get("data_sources")
        if not isinstance(sources, list):
            errs.append(u"data_sources 应为数组")
        else:
            for i, item in enumerate(sources):
                if not isinstance(item, dict):
                    errs.append(u"data_sources[%d] 应为对象" % i)
                    continue
                for field in DS_REQUIRED:
                    if field not in item:
                        errs.append(u"data_sources[%d] 缺字段 %s" % (i, field))
                method = item.get("method")
                if "method" in item and method not in DS_METHOD_ENUM:
                    errs.append(u"data_sources[%d] method 非法: %s（合法值：%s）"
                                % (i, method, u"|".join(DS_METHOD_ENUM)))
                status = item.get("status")
                if "status" in item and status not in DS_STATUS_ENUM:
                    errs.append(u"data_sources[%d] status 非法: %s（合法值：%s）"
                                % (i, status, u"|".join(DS_STATUS_ENUM)))
    return errs


def parse_and_check(text):
    try:
        doc = json.loads(text)
    except Exception as exc:
        return [u"JSON 不可解析: %s" % exc], None
    errs = check_structure(doc)
    return errs, doc


# ─────────────────────────────── 阈值判定（对齐 posttool） ───────────────────────────────

def get_counts(doc):
    counts = doc.get("tool_call_counts") if isinstance(doc, dict) else None
    return counts if isinstance(counts, dict) else {}


def data_sources_verdict(doc):
    """state 里「有没有企业数据」的读法，与 validate.sh 的 ds_verdict()（jq）逐条对应：
      has          有 status=connected 且 method ∈ 导出|API|MCP 的条目 → 客户已给企业数据
      none         有条目但一个都不算企业数据（全 pending/skipped/文件/口述/搜索），或数组是空的
      missing      没有 data_sources 字段（初始化模板就没有，Phase 0.3 收口才写）
      not-array    data_sources 不是数组
      unknown-item 有条目读不懂：不是对象 / 缺 status|method / 取值不在枚举内
    后三种都是「含义不明」，条件阈值一律不判（fail-open）。
    只要出现一个读不懂的条目就整体不判——即使同档里另有 connected 条目也一样，
    两边（jq 与 Python）都按「先扫全部、再看有没有 u」的同一顺序算，才不会分岔。"""
    if not isinstance(doc, dict) or "data_sources" not in doc:
        return "missing"
    sources = doc.get("data_sources")
    if not isinstance(sources, list):
        return "not-array"
    tags = []
    for item in sources:
        if not isinstance(item, dict):
            tags.append("u")
            continue
        status, method = item.get("status"), item.get("method")
        if not isinstance(status, str) or not isinstance(method, str):
            tags.append("u")
        elif status not in DS_STATUS_ENUM or method not in DS_METHOD_ENUM:
            tags.append("u")
        elif status == "connected" and method in ENTERPRISE_METHODS:
            tags.append("h")
        else:
            tags.append("n")
    if "u" in tags:
        return "unknown-item"
    return "has" if "h" in tags else "none"


def note_block(phase, why, cond_web_min):
    """validate.sh 那段 NOTE heredoc 的等价输出（说明为什么没判，不改变退出码语义）。"""
    return (u"\n" + BANNER_TOP + u"\n" + NOTE_TITLE % phase + u"\n" + BANNER_TOP + u"\n"
            + u"  " + NOTE_WHY.get(why, NOTE_WHY["unreadable"]) + u"\n"
            + u"  " + NOTE_BODY_1 + u"\n"
            + u"  " + (NOTE_BODY_2 % cond_web_min) + u"\n" + BANNER_TOP + u"\n")


def threshold_warnings(phase, doc):
    """返回 bash 版会打印的警告行（原样含行尾字面 \\n）；phase 不在阈值表内 → None（bash 是 exit 0）。"""
    warns, _ = threshold_check(phase, doc)
    return warns


def threshold_check(phase, doc):
    """返回 (warns, notes)；两者都是 list，phase 既不在阈值表也不在条件阈值表 → (None, None)。
    notes 非空表示「本条有条件阈值，但 state 读不出该不该要求检索」——不判，只出声说明。"""
    if phase in THRESHOLDS:
        web_min, radar_min = THRESHOLDS[phase]
    elif phase in CONDITIONAL_THRESHOLDS:
        web_min, radar_min = CONDITIONAL_THRESHOLDS[phase]
        verdict = data_sources_verdict(doc)
        if verdict == "has":          # 客户已给企业数据 → 不要求检索
            return [], []
        if verdict == "none":         # 一条企业数据都没有 → 强制检索兜底
            pass
        else:                         # missing / not-array / unknown-item → 不判
            return [], [note_block(phase, verdict, web_min)]
    else:
        return None, None
    # 计数以旁路账本为准；账本不存在时回退 state 镜像（与 bash 逐字同口径，两边互校不受影响）
    _status, _totals, values = judgement_counts(doc)
    web_count = values.get(SEARCH_KEY)
    radar_count = values.get(RADAR_KEY)
    warns = []
    if web_min > 0 and web_count is not None and web_count < web_min:
        warns.append((WEB_HINTS.get(phase) or WEB_HINT_DEFAULT) % (web_count, web_min))
    if radar_min > 0 and radar_count is not None and radar_count < radar_min:
        warns.append(RADAR_HINT % (radar_count, radar_min))
    return warns, []


def banner(phase, warns):
    return (u"\n" + BANNER_TOP + u"\n" + BANNER_TITLE % phase + u"\n" + BANNER_TOP + u"\n"
            + u"".join(warns) + u"\n"
            + u"  请完成以上强制工具调用后再继续下一 Phase。\n"
            + u"  搜索关键词参考: scripts/search_templates.md\n"
            + u'  雷达: 调用 Skill("lj-tech-radar")\n' + BANNER_TOP + u"\n")


# ─────────────────────────────────── 模式实现 ───────────────────────────────────

def target_kind(path):
    base = os.path.basename(str(path or "").replace("\\", "/")).lower()
    return "state" if base == STATE_FILENAME else None


def emit_deny(reason):
    out = {"hookSpecificOutput": {"hookEventName": "PreToolUse",
                                  "permissionDecision": "deny",
                                  "permissionDecisionReason": reason}}
    write_utf8(sys.stdout, json.dumps(out, ensure_ascii=False))
    hook_exit()


def target_is_ledger(path):
    base = os.path.basename(str(path or "").replace("\\", "/")).lower()
    return base == LEDGER_FILENAME.lower()


def mode_prewrite():
    """结构层照旧（不把「检索计数≥阈值」当拦截条件——那会逼模型空跑一次没必要的检索凑数）；
    计数层只拦一件事：把 state 里的镜像改得比旁路账本大。账本不可用时这一层不判。"""
    payload = stdin_json()
    tool_input = payload.get("tool_input") if isinstance(payload, dict) else None
    if not isinstance(tool_input, dict):
        hook_exit()
    disk = tool_input.get("file_path") or tool_input.get("path")
    if target_is_ledger(disk):
        # 账本只由 count 模式（hooks 注册的那条命令）追加；模型能手写它，计数层就白搭了
        emit_deny(u"lj-industry-skill 门禁：%s 是 hook 记账的旁路账本，不接受直接写入"
                  u"（新增、改写、删行都不行）。%s" % (LEDGER_FILENAME, CHECK_KEYS_MSG))
    if not target_kind(disk):
        hook_exit()

    content = tool_input.get("content")
    if content is None and tool_input.get("old_string") is not None:
        if not os.path.isfile(str(disk)) or tool_input.get("old_string") not in read_file(disk):
            hook_exit()
        content = read_file(disk).replace(tool_input["old_string"], tool_input.get("new_string") or "", 1)
    if content is None:
        hook_exit()

    errs, doc = parse_and_check(content)
    counter_errs = check_counter_inflation(doc) if isinstance(doc, dict) else []
    if counter_errs and not errs:
        emit_deny(u"lj-industry-skill 门禁：镜像与账本不符（把 state 里的计数改大了），未写入。问题：%s"
                  % u"；".join(counter_errs[:4]))
    if not errs:
        hook_exit()
    reason = (u"lj-industry-skill 门禁：state-industry.json 结构不合法，未写入。缺什么补什么"
              u"（按 SKILL.md「会话开始时」的初始化模板逐项写齐），档位没锁定就写空串、"
              u"检索没做过就把计数写 0——不要为了让校验过而编数字或伪造计数。问题：%s"
              % u"；".join((counter_errs + errs)[:8]))
    emit_deny(reason)


def mode_count():
    # 与 bash 同样的先后次序：先看档案（坏档要出声），再看 stdin 载荷
    path = state_path()
    if not os.path.isfile(path):
        hook_exit()
    doc = load_state_doc(path)
    payload = stdin_json()
    key = classify(payload)
    if key is None:
        hook_exit()
    if not isinstance(doc, dict):
        hook_exit()
    if doc.get("skill") != SKILL_NAME:
        hook_exit()
    if "tool_call_counts" in doc and doc.get("tool_call_counts") is not None \
            and not isinstance(doc.get("tool_call_counts"), dict):
        hook_exit()  # 与 jq `.tool_call_counts["k"] = n` 同样放弃写入（不顺手规范化坏字段）

    counts = doc.get("tool_call_counts")
    if counts is None:
        counts = {}
    current = as_count(counts.get(key))
    if current is None:
        hook_exit()  # 计数被写坏成非整数：bash 在这里报错且不写，Python 同样不写、但不误伤退出码
    # 先追加旁路账本（权威存放处），state 里那个键只写成账本推导出的镜像值。
    # 账本写不动就退回老的 +1：闸自己出问题不许拦住使用者的活，也不许把事件丢掉。
    new_value = current + 1
    if ledger_append(key, payload, doc):
        status, totals = ledger_summary()
        if status == "ok":
            new_value = totals[key]["total"]
    counts[key] = new_value
    doc["tool_call_counts"] = counts

    tmp = path + ".tmp"
    with io.open(tmp, "w", encoding="utf-8") as fh:
        fh.write(json.dumps(doc, ensure_ascii=False, indent=2))
    os.replace(tmp, path)
    hook_exit()


def mode_posttool():
    """validate.sh posttool 的等价复刻：阈值不足就把横幅写 stderr，恒 exit 0（只警告不阻断）。
    坏档时按 bash 的口径出声（文案见 BAD_STATE_MSG），但退出码仍是 0。"""
    path = state_path()
    if not os.path.isfile(path):
        hook_exit()
    doc = load_state_doc(path)
    if not isinstance(doc, dict):
        hook_exit()  # 顶层是数组/标量：bash 的 jq -e 不报错、.skill 取不到 → 静默 exit 0，两边同
    if doc.get("skill") != SKILL_NAME:
        hook_exit()
    phase = doc.get("current_phase")
    if not isinstance(phase, str) or phase.replace("\r", "") == "":
        hook_exit()
    warns, notes = threshold_check(phase, doc)
    if warns:
        write_utf8(sys.stderr, banner(phase, warns))
    for n in (notes or []):
        write_utf8(sys.stderr, n)
    hook_exit()


def clean_hint(w):
    """bash 的文案里行尾是字面量反斜杠+n（双引号里的 \\n 不会被解释），显式模式要把这个尾巴摘掉。
    不用 rstrip('\\\\n')：那会连正文结尾的拉丁字母 n 一起吃掉。"""
    w = w.strip()
    return w[:-2] if w.endswith(u"\\n") else w


def mode_state(explicit_path):
    path = explicit_path or state_path()
    if not os.path.isfile(path):
        if explicit_path:
            write_utf8(sys.stdout, u"✘ 指定的文件不存在: %s\n" % path)
            sys.exit(1)
        # hook/无参调用：档案尚未产生不算失败
        hook_exit()
    errs, doc = parse_and_check(read_file(path))
    lines = []
    if isinstance(doc, dict):
        status, totals, values = judgement_counts(doc)
        phase = doc.get("current_phase")
        lines.append(u"✔ 阶段: %s" % phase)
        lines.append(u"✔ 检索计数: search=%s, %s=%s"
                     % (values.get(SEARCH_KEY, 0), RADAR_KEY, values.get(RADAR_KEY, 0)))
        lines.append(u"· 计数来源: %s" % counter_source(status))
        if status == "unreadable":
            lines.append(u"· %s 里有读不懂的行 → 计数层本次不判（fail-open），"
                         u"阈值按 state 镜像走" % LEDGER_FILENAME)
        for key, mirror, led, direction in mirror_mismatches(doc, status, totals):
            if direction == "inflated":
                errs.append(u"%s —— 以账本为准。%s" % (counter_note(key, mirror, led), CHECK_KEYS_MSG))
            else:
                # 允许的方向（重新初始化 / 换机器只拷了 state）：只点名，不判失败，别逼模型补检索
                lines.append(u"· %s —— 镜像比账本小，按账本读；要改镜像就对齐账本，不要把数字改大"
                             % counter_note(key, mirror, led))
        passed = doc.get("checkpoints_passed")
        if isinstance(passed, list):
            lines.append(u"✔ 已完成产物: %d" % len(passed))
        # 阈值只在显式校验里判（prewrite 不判，避免逼模型空跑检索）
        warns, notes = threshold_check(phase if isinstance(phase, str) else "", doc)
        for w in (warns or []):
            errs.append(u"强制检索未达标 → " + clean_hint(w))
        for n in (notes or []):
            # 条件阈值「没判」的说明原样出（与 bash 的 NOTE 块同文案），但不算校验失败——fail-open
            lines.append(n.strip(u"\n"))

    write_utf8(sys.stdout, u"\n".join(lines) + (u"\n" if lines else u""))
    for e in errs:
        write_utf8(sys.stdout, u"✘ %s\n" % e)
    if errs:
        write_utf8(sys.stdout, u"✘ 存在校验失败\n")
        sys.exit(1)
    write_utf8(sys.stdout, u"✔ %s 校验通过\n" % os.path.basename(path))
    sys.exit(0)


def positional():
    """剥掉 --state-dir / --kb-dir / --atoms 这类带值选项的取值，避免它们的值被当成显式路径。
    布尔旗标（--as-atoms / --as-doc / --strict）本身也不是路径，一起剥掉。"""
    out, args = [], sys.argv[1:]
    i = 0
    while i < len(args):
        a = args[i]
        if a in VALUE_FLAGS:
            i += 2
            continue
        if a.startswith("--"):
            i += 1
            continue
        out.append(a)
        i += 1
    return out


# ───────────────────────── 原子层复核：gate.py atoms ─────────────────────────
# 显式模式（validate.sh 没有对应，也不挂 hook）：核对一份对外产物里给的同行案例，
# 每条都要能回指某一条知识原子；顺带把原子层本身再过一遍 validate_atoms 的三种拒绝。
# 判据只有机械的几条：id 存不存在、id 形状合不合本层约定、数字与引号有没有落在那条原子记的
# 那句话里、有没有把「不能当行业基准」的条目讲成行业水平、这一层是不是空的。素材本身真假不归它判。
#
# 位置参数分档（本轮补的洞）：.jsonl = 原子层本身 → 进 validate()；其余 = 对外产物 → 进逐行回指核对。
# 以前一律当产物，`gate.py atoms <atoms.jsonl>` 于是拿真原子层去跑产物侧词表，逐行误杀。
# 要明说就加 --as-atoms / --as-doc。
#
# 产物侧的逐行判据优先用 lj-skills/scripts/atoms_check.py 那一份（套件内唯一共用实现，
# 按 line=industry 档走）；载不到时才用本文件下面这份历史副本，并出声说明用的是副本
# —— 副本缺本轮补的两条判据（整句级免责放行 + 结构化 benchmark 依据 + 〔…〕里的自造编号）。
# 原子层自身的判据仍走 scripts/validate_atoms.py：它是 atoms_check.py 的历史副本，
# 两者由 `python lj-skills/scripts/atoms_check.py --cross-check` 逐案对齐（diffs=0 才算一致），
# 本文件的档位保持 id_re=None（industry 这条线从来不判编号形状，改了就会和那份副本分岔）。

ATOM_GATE_DIR = os.path.dirname(os.path.abspath(__file__))
ATOM_SKILL_DIR = os.path.dirname(ATOM_GATE_DIR)
ATOM_KB_DEFAULT = os.path.join(ATOM_SKILL_DIR, "references", "user-knowledge-base")
ATOM_LINE = "industry"                                           # atoms_check.LINE_PROFILES 里的档位
AS_OF_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")                     # --as-of 的形状（不给就不读今天）
ATOM_ID_RE = re.compile(r"\b(?:[A-Za-z][A-Za-z0-9]{1,7}-[a-z]\d{2}|[A-Za-z][A-Za-z0-9]{1,7}_\d{2,3})\b")
CASE_HEADING_RE = re.compile(u"案例|对标|同行|谁做过")
CASE_LINE_RE = re.compile(u"案例|对标|同行|企业|公司|样本")
NUMBER_UNIT_RE = re.compile(r"\d+(?:[.,]\d+)?\s*(?:%|％|倍|亿|万|小时|分钟|天|个月|个百分点)")
BENCHMARK_WORD_RE = re.compile(u"行业平均|行业普遍|行业基准|行业公认|全行业|平均水平|渗透率|经核实")
BENCHMARK_NEG_RE = re.compile(u"[不非未无别]$")
QUOTE_SPAN_RE = re.compile(u"「([^」]+)」")
HEADING_RE = re.compile(u"^#{1,6}\\s")


def atoms_check_path():
    """定位套件里那份唯一的共用判据：环境变量 LJ_ATOMS_CHECK > 兄弟目录 lj-skills > 常见安装根。"""
    env = os.environ.get("LJ_ATOMS_CHECK")
    if env and os.path.isfile(env):
        return env
    suite = os.path.dirname(ATOM_SKILL_DIR)
    for rel in ("lj-skills/scripts/atoms_check.py",):
        cand = os.path.normpath(os.path.join(suite, rel))
        if os.path.isfile(cand):
            return cand
    for root in (os.path.join(os.path.expanduser("~"), ".agents", "skills"), os.path.join(os.path.expanduser("~"), ".qoder", "skills"), os.path.join(os.path.expanduser("~"), ".claude", "skills"), os.path.join(".agents", "skills"), os.path.join(".qoder", "skills")):
        for rel in ("lj-skills/scripts/atoms_check.py",):
            cand = os.path.normpath(os.path.join(root, rel))
            if os.path.isfile(cand):
                return cand
    return None


def load_atoms_check():
    """载不到就返回 None（调用方出声说明退回历史副本，不静默放行）。"""
    path = atoms_check_path()
    if not path:
        return None, None
    import importlib.util
    try:
        spec = importlib.util.spec_from_file_location("lj_atoms_check_industry_gate", path)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
    except Exception:
        return None, path
    for needed in ("check_cited_lines", "load_atom_index", "get_profile"):
        if not hasattr(module, needed):
            return None, path
    return module, path


def benchmark_claim(line):
    """这句话是不是在断言行业水平。带否定的写法（「不代表行业平均」「不能当行业基准」）放行——
    那正是要求你写的免责声明，把它拦下来只会逼人把话说得更含糊。
    （历史副本：只看命中处前 4 个字，整句里隔着小半句的免责说法它认不出来。）"""
    for m in BENCHMARK_WORD_RE.finditer(line):
        head = line[max(0, m.start() - 4):m.start()]
        if BENCHMARK_NEG_RE.search(head + u"$") or any(n in head for n in u"不非未无别"):
            continue
        return m.group(0)
    return None


def kb_dir(default=None):
    return flag_value("--kb-dir") or default


def atom_files(kb_directory, prefix=None):
    """这一层目录里的原子文件。prefix 来自 --kb-prefix（默认 None = 全收，与历史行为一致）：
    收了旗标却不生效和静默忽略是一回事，所以这里真的按前缀过滤，不给就一律扫。"""
    if not os.path.isdir(kb_directory):
        return []
    names = [name for name in sorted(os.listdir(kb_directory)) if name.endswith(".jsonl")]
    if prefix:
        names = [n for n in names if n.startswith(prefix)]
    return [os.path.join(kb_directory, name) for name in names]


def load_atom_index(kb_directory, paths=None, prefix=None):
    """读原子层建 id 索引；读不懂的行直接点名（显式模式，静默通过等于给假绿灯）。"""
    index, unreadable = {}, []
    for path in (paths if paths is not None else atom_files(kb_directory, prefix)):
        if not os.path.isfile(path):
            unreadable.append(u"%s 不存在" % path)
            continue
        for no, line in enumerate(read_file(path).splitlines(), 1):
            if not line.strip():
                continue
            try:
                doc = json.loads(line)
            except Exception:
                unreadable.append(u"%s 第 %d 行不是合法 JSON" % (os.path.basename(path), no))
                continue
            if isinstance(doc, dict) and isinstance(doc.get("id"), type(u"")):
                index[doc["id"]] = doc
    return index, unreadable


def check_cited_lines(text, index):
    """历史副本（只在载不到共用判据时用）。产物正文逐行核对。返回 (errors, notes, cited_ids)。"""
    errors, notes, cited = [], [], set()
    in_case_section = False
    material_cache = {}
    for no, raw in enumerate(text.splitlines(), 1):
        line = raw.strip()
        if not line:
            continue
        if HEADING_RE.match(line):
            in_case_section = bool(CASE_HEADING_RE.search(line))
            continue
        ids = ATOM_ID_RE.findall(line)
        claim = benchmark_claim(line)
        for atom_id in ids:
            if atom_id not in index:
                errors.append(u"第 %d 行引用了 %s，原子层里没有这条 —— 编号不能自己造，"
                              u"要么指向已有条目，要么把这条结论的来源补进原子层" % (no, atom_id))
                continue
            cited.add(atom_id)
            atom = index[atom_id]
            status = atom.get("status")
            if status == "retired":
                errors.append(u"第 %d 行引用的 %s 已作废（status=retired），改用还在的条目" % (no, atom_id))
            elif status == "needs_recheck":
                notes.append(u"· 第 %d 行引用的 %s 已过复核日（status=needs_recheck），"
                             u"对外之前按它的 expire_if 重访一次原链" % (no, atom_id))
            if not claim or atom.get("benchmark_use") == "industry_baseline":
                continue
            errors.append(u"第 %d 行把 %s 讲成了行业水平（命中「%s」），但这条原子记的是：%s；"
                          u"benchmark_use=%s。一家企业自报的数不是行业平均"
                          % (no, atom_id, claim,
                             atom.get("effect_basis") or u"（没写效果口径）",
                             atom.get("benchmark_use") or u"（没写）"))
        has_number = bool(NUMBER_UNIT_RE.search(line))
        quotes = QUOTE_SPAN_RE.findall(line)
        looks_like_case = in_case_section or bool(CASE_LINE_RE.search(line))
        if not ids and looks_like_case and (has_number or quotes):
            errors.append(u"第 %d 行给了同行案例的数字或引语，却没回指任何原子 id —— "
                          u"按 references/user-knowledge-base/ATOMS_SCHEMA.md 在句末标出它来自哪条原子（如 %s）"
                          % (no, u"〔zjtx-a01〕"))
        for span in quotes:
            if not ids:
                continue
            verdict = span_in_atoms(span, ids, index, material_cache)
            if verdict is False:
                errors.append(u"第 %d 行引号里那句话，不在 %s 这条原子记的效果原话里，"
                              u"也不在它对应当初那份素材层的原文里：%s" % (no, u"、".join(ids), span[:40]))
        for atom_id in ids:
            atom = index.get(atom_id)
            if not atom:
                continue
            if atom.get("effect_kind") == "not_quantified" and has_number:
                errors.append(u"第 %d 行引用 %s 却写了数字：这条原子记的是「%s」，"
                              u"它撑不住任何提效%%或 ROI 断言（素材层 B 节）"
                              % (no, atom_id, atom.get("effect_quote") or u"未给量化效果"))
    return errors, notes, cited


def span_in_atoms(span, atom_ids, index, material_cache):
    """引号里的话要么就是某条原子记的效果原话，要么能在它对应的那份素材层原文里逐字找到。"""
    try:
        import validate_atoms as va
    except Exception:
        return None      # 校验器不在位就不判这一条（mode_atoms 载入时会另外出声并退出）
    needle = va.norm(span)
    for atom_id in atom_ids:
        atom = index.get(atom_id)
        if not atom:
            continue
        if needle and needle in va.norm(atom.get("effect_quote") or u""):
            return True
        rel = atom.get("material_file") or u""
        if rel and rel not in material_cache:
            path = os.path.join(ATOM_SKILL_DIR, rel.replace("/", os.sep))
            try:
                material_cache[rel] = va.read_text(path) if os.path.isfile(path) else None
            except Exception:
                material_cache[rel] = None
        text = material_cache.get(rel)
        if not text:
            continue
        entry, _anchor = va.find_entry(text, atom.get("material_entry") or u"")
        if entry and needle and needle in va.norm(entry):
            return True
    return False


def atoms_input_kind(pos):
    """.jsonl = 原子层本身；其余 = 对外产物。--as-atoms / --as-doc 显式覆盖，同时给算用法错。"""
    as_atoms, as_doc = flag_present("--as-atoms"), flag_present("--as-doc")
    if as_atoms and as_doc:
        write_utf8(sys.stdout, u"✘ --as-atoms 与 --as-doc 不能同时给：一次只验一种输入。\n"
                               u"用法: gate.py atoms [原子层.jsonl | 产物.md] [--as-atoms|--as-doc] "
                               u"[--atoms <file.jsonl>] [--kb-dir 目录] [--line 档位]\n")
        sys.exit(2)
    if as_atoms:
        return "atoms"
    if as_doc:
        return "doc"
    if not pos:
        return None
    base = str(pos).replace("\\", "/").rstrip("/").lower()
    return "atoms" if base.endswith(".jsonl") else "doc"


def mode_atoms(pos):
    bad = [a for a in unknown_flags()]
    if bad:
        write_utf8(sys.stdout, u"✘ 不认识的旗标: %s\n" % u" ".join(bad))
        sys.exit(2)
    if flag_present("--report"):
        write_utf8(sys.stdout, u"✘ gate.py atoms 这一模式不接受 --report —— 它不落报告（收下不办等于骗你说已经落了）。"
                               u"要 UTF-8 报告请用：python scripts/validate_atoms.py --report <路径> "
                               u"或 python ../lj-skills/scripts/atoms_check.py --skill-dir . --report <路径>\n")
        sys.exit(2)
    want_line = flag_value("--line")
    if want_line and want_line not in ("auto", ATOM_LINE):
        # 本文件的原子层判据走 scripts/validate_atoms.py（industry 那份），产物侧走 atoms_check.py 的
        # industry 档（id_re=None）。换档位等于换一整套必填字段与编号形状，这条线不掺。
        write_utf8(sys.stdout, u"✘ --line %s：industry 这条线的 gate.py 只按 line=%s 判。"
                               u"要按别的档位校一份原子层，请用 lj-skills/scripts/atoms_check.py --line %s\n"
                               % (want_line, ATOM_LINE, want_line))
        sys.exit(2)
    as_of = flag_value("--as-of")
    if as_of and not AS_OF_RE.match(as_of):
        write_utf8(sys.stdout, u"✘ --as-of 要写成 YYYY-MM-DD（显式给日期才算「已过复核日」，不给就不读今天）：%s\n"
                               % as_of)
        sys.exit(2)
    if flag_present("--as-doc") and not pos:
        write_utf8(sys.stdout, u"✘ --as-doc 要求点名一份产物（它没有默认值，缺参数不猜）\n"
                               u"用法: gate.py atoms <产物.md> --as-doc [--kb-dir 目录]\n")
        sys.exit(2)
    kb_directory = kb_dir(ATOM_KB_DEFAULT)
    kb_prefix = flag_value("--kb-prefix")
    named = list(flag_values("--atoms"))
    kind = atoms_input_kind(pos)
    if kind == "atoms" and pos and pos not in named:
        named.append(pos)
    files = named if named else atom_files(kb_directory, kb_prefix)
    if not files:
        write_utf8(sys.stdout, u"✘ 原子层是空的：找不到 %s/%s*.jsonl\n"
                               % (kb_directory, kb_prefix or u""))
        sys.exit(1)
    if kind == "doc" and pos and not os.path.isfile(pos):
        write_utf8(sys.stdout, u"✘ 指定的产物文件不存在：%s\n" % pos)
        sys.exit(1)
    try:
        sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
        import validate_atoms as va
    except Exception as exc:
        write_utf8(sys.stdout, u"✘ 原子层校验器 scripts/validate_atoms.py 载入失败（%s），"
                               u"这条复核没法做，别当成通过\n" % type(exc).__name__)
        sys.exit(1)
    strict = flag_present("--strict")
    allow_empty = flag_present("--allow-empty")
    material_cache = {}
    errors, notes, legacy, loaded = va.validate(files, strict_legacy=strict, as_of=as_of,
                                               material_cache=material_cache)
    rows_total = sum(len(rows) for _p, rows in loaded)
    if rows_total == 0 and not allow_empty:
        # 空层以前一路 rc=0：没有料不等于校验通过，这是本轮补的第二个洞。
        errors.append({"file": os.path.basename(files[0]), "id": "-", "class": u"EMPTY_LAYER",
                       "msg": u"原子层是空的：%s 一条可读条目都没有 —— 没有料不等于校验通过，"
                              u"先把这一层蒸出来"
                              % u"、".join(os.path.basename(p) for p in files)})
    layer_errs = [u"原子层自身不合格 [%s] %s：%s" % (e.get(u"id"), e[u"class"], e[u"msg"])
                  for e in errors]
    index, unreadable = load_atom_index(kb_directory, paths=named if named else None,
                                        prefix=kb_prefix)
    lines = [u"✔ 原子层：%d 条可读（另有 %d 条旧格式只登记），文件 %s"
             % (len(index), len(legacy), u"、".join(os.path.basename(p) for p in files))]
    if named:
        lines.append(u"✔ 这一层是按 --atoms/位置参数显式点名的文件（%d 个），没去扫 %s"
                     % (len(files), kb_directory))
    if kb_prefix:
        lines.append(u"✔ --kb-prefix %s：只取该目录里以此前缀开头的 .jsonl" % kb_prefix)
    if allow_empty:
        lines.append(u"⚠ --allow-empty：这一层一条可读条目都没有也算放行 —— 那是 hook 路径的纪律"
                     u"（闸自己没料不许反过来拦住使用者的活），显式复核请去掉这个旗标")
    if strict and legacy:
        lines.append(u"⚠ --strict：旧格式（atoms-1）条目这次按失败判，登记 %d 条" % len(legacy))
    for n in notes:
        lines.append(u"%s" % n)
    if unreadable:
        layer_errs.extend(u"原子层里有读不懂的行：%s" % u"；".join(unreadable))

    fixture_failures = []
    fix_dir = flag_value("--expect-reject")
    if fix_dir:
        fix_lines, fixture_failures = va.run_fixtures(fix_dir, strict, material_cache)
        for fl in fix_lines:
            lines.append(u"· %s" % fl)
        for ff in fixture_failures:
            layer_errs.append(u"✘ 坏样本没按预期被拒：%s" % ff)
        if not fixture_failures:
            lines.append(u"✔ 坏样本自检：%d 个 bad_*.jsonl 都撞上了自己名字里写着的拒绝类别"
                         % len(fix_lines))
    if kind != "doc":
        write_utf8(sys.stdout, u"\n".join(lines) + u"\n")
        for e in layer_errs:
            write_utf8(sys.stdout, u"✘ %s\n" % e)
        if layer_errs:
            write_utf8(sys.stdout, u"✘ 原子层校验未通过\n")
            sys.exit(3 if fixture_failures and not errors and not unreadable else 1)
        write_utf8(sys.stdout, u"✔ 原子层校验通过（%s，只查了原子层本身；"
                               u"要复核产物：gate.py atoms <产物.md> 或 --as-doc <产物.md>）\n"
                               % (u"位置参数按 .jsonl 认成原子层" if pos else u"没点名产物"))
        sys.exit(0)

    shared, shared_path = load_atoms_check()
    if shared is not None:
        cite_errs, cite_notes, cited = shared.check_cited_lines(read_file(pos), index,
                                                                ATOM_SKILL_DIR, profile=ATOM_LINE)
        judge_src = u"lj-skills/scripts/atoms_check.py（共用判据，line=%s）" % ATOM_LINE
    else:
        cite_errs, cite_notes, cited = check_cited_lines(read_file(pos), index)
        judge_src = u"本文件里的历史副本（载不到 lj-skills/scripts/atoms_check.py）"
        layer_errs.append(u"⚠ 产物侧逐行判据退回用了历史副本 —— 这份副本没有本轮补的"
                         u"「整句级免责放行 / 结构化 benchmark 依据 / 〔…〕里的自造编号」三条，"
                         u"结论可能比共用判据松，装好 lj-skills/scripts/atoms_check.py 再跑一次")

    lines.append(u"✔ 产物 %s：引用到 %d 条原子%s"
                 % (os.path.basename(pos), len(cited),
                    u"（%s）" % u"、".join(sorted(cited)) if cited else u"（没引用同行案例）"))
    lines.append(u"✔ 判据来源：%s" % judge_src)
    write_utf8(sys.stdout, u"\n".join(lines) + u"\n")
    for n in cite_notes:
        write_utf8(sys.stdout, u"%s\n" % n)
    for e in layer_errs + cite_errs:
        write_utf8(sys.stdout, u"✘ %s\n" % e)
    if layer_errs or cite_errs:
        write_utf8(sys.stdout, u"✘ 存在校验失败（原子层 %d 项、产物 %d 项）\n"
                               % (len(layer_errs), len(cite_errs)))
        # rc=3 的含义与 validate_atoms.py / atoms_check.py 一致：只有坏样本自检没过（原子层与产物本身没被点名）。
        sys.exit(3 if fixture_failures and not errors and not unreadable and not cite_errs else 1)
    write_utf8(sys.stdout, u"✔ 同行案例回指校验通过：给的每条案例都能回指到原子层\n")
    sys.exit(0)



def _run_query_cli(line_name, argv):
    import importlib.util
    gk_path = gatekit_path()
    q_path = os.path.join(os.path.dirname(gk_path), "atoms_query.py") if gk_path else None
    if not q_path or not os.path.isfile(q_path):
        sys.stderr.write("[gate.py query] 找不到 atoms_query.py\n")
        sys.exit(2)
    spec = importlib.util.spec_from_file_location("lj_atoms_query", q_path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    rest = list(argv)
    if not rest or rest[0].startswith("-"):
        rest = ["search"] + rest
    if "--line" not in rest and "--selfcheck" not in rest:
        rest += ["--line", line_name]
    sys.exit(mod.main(rest))


def main():
    if len(sys.argv) > 1 and sys.argv[1] == "query":
        _run_query_cli("industry", sys.argv[2:])
    if GK is None:
        gatekit_missing_exit()
    args = positional()
    mode = args[0] if args else "state"
    explicit = args[1] if len(args) > 1 else None

    if mode in ("prewrite", "count", "pretool", "posttool"):
        # hook 模式：脚本自身任何异常一律 exit 0 放行——闸坏了不能反过来拦住使用者的活
        try:
            if mode == "prewrite":
                mode_prewrite()
            elif mode in ("count", "pretool"):
                mode_count()
            else:
                mode_posttool()
        except SystemExit:
            raise
        except Exception:
            hook_exit()
        hook_exit()
    elif mode == "state":
        try:
            mode_state(explicit)
        except SystemExit:
            raise
        except Exception as exc:
            # 显式模式的解析异常也放行退出码语义：读不到就按「校验不通过」处理
            write_utf8(sys.stdout, u"✘ 校验器无法读取 %s: %s\n" % (explicit or state_path(), exc))
            sys.exit(1 if explicit else 0)
    elif mode == "atoms":
        try:
            mode_atoms(explicit)
        except SystemExit:
            raise
        except Exception as exc:
            write_utf8(sys.stdout, u"✘ 原子层复核无法完成（%s: %s）—— 拿不到结论不等于通过\n"
                       % (type(exc).__name__, exc))
            sys.exit(1)
    else:
        # 与 bash 一致：未知模式不阻断（恒 exit 0），但把用法打到 stderr 供人工排查接线笔误
        write_utf8(sys.stderr, u"用法: gate.py prewrite|count|state [路径]|atoms [原子层.jsonl|产物.md] "
                               u"[--as-atoms|--as-doc] [--atoms <file.jsonl>] "
                               u"[--kb-dir 目录] [--kb-prefix 前缀] [--expect-reject 目录] "
                               u"[--strict] [--as-of YYYY-MM-DD] [--allow-empty] [--line industry|auto] "
                               u"|pretool|posttool [--state-dir 目录]\n"
                               u"      atoms 不收 --report（报告用 scripts/validate_atoms.py --report）；"
                               u"没见过的旗标 exit 2，收下不办的旗标也 exit 2 —— 不留假绿灯。\n")
        hook_exit()


if __name__ == "__main__":
    main()
