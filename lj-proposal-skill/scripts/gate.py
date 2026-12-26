#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""gate.py — lj-proposal-skill 机械门禁（Python 版，Windows/macOS/Linux 同一条命令）

与 scripts/validate.sh 的分工：validate.sh 留给 bash 环境；本文件是跨平台入口，被插件
hooks/hooks.json 或 .qoder/settings.json 调用，也可手工运行。判定口径必须与 validate.sh
一致（每处翻译都在注释里标了对应 bash 行号），改一边就要改另一边。

模式名映射（bash 名和 python 名不是平行对应的，别按名字猜；行号是 2026-10-04 加了
「国企判定联动」段之后的 validate.sh 现状，共 381 行；正文里散落的 `validate.sh:NNN` 注释
仍是加段前的编号，加段处往后各按 +2 / +85 / +99 估）：
  validate.sh pretool  (33-53)     ->  gate.py count     检索/雷达计数自增（唯一的 hook 写动作）
  validate.sh posttool (139-163)   ->  gate.py state     phase-3 计数提醒（只警告，不影响 exit）
  validate.sh posttool (171-186)   ->  gate.py scan      产物发现：project_dir 下每类前缀取最新一份
  validate.sh posttool (187-377)   ->  gate.py prewrite  结构类检查前移到写盘前拦截
  validate.sh doc <文件> (166-170) ->  gate.py doc <文件> 教练显式全量校验（结构 + 内容 + 占位符）
  validate.sh (55-136, 246-262, 346-358) <-> gate.py SOE_* 常量 + soe_ctx + soe_required_rows
                                        国企判定联动：两边同名同清单同文案，本轮起 bash 也读 state
  （bash 无对应实现）              ->  gate.py prewrite  对 state-proposal.json 的结构拦截，
                                        依据 SKILL.md「硬约束与状态管理」（hook 在落盘前拦下写坏的
                                        状态 + 初始化 JSON 块的字段表）；bash 只把 .skill 当前置开关用
                                        例外：state 的 soe_mode 取值校验两边都有（本文件 state_errors，
                                        bash 侧 validate.sh:55-136 的 soe_read_state），报错文案逐字一致
                                        注：SKILL.md 在改，本文件对它只用小节名定位。

检查项按三类分档，档位决定它能不能拦落盘：
  结构类（字段齐不齐 / 枚举 / 成对与先后 / 版本）  -> prewrite 拦截 + doc/scan 报
  内容口径类（要真实日期、真实量化阈值、真实数据）  -> 只在显式模式报，绝不拦落盘。
      理由：这类检查要使用者/模型多补一步真实验证，做成闸门只会逼出编造的数字来过关；
      SKILL.md「数据源优先级」的 拿不到实时数据时怎么写 明确要求写成「【未核验·估算】」并给依据，
      而「【未核验·估算】」永远凑不出 gate.py doc 想要的真实日期——拦下来就等于逼它撒谎。
  产物/存在性类（文件在不在、取哪一份）            -> 显式模式（state/doc/scan）的入参与存在性规则

用法:
  gate.py prewrite                 hook(PreToolUse Write|Edit)：校验即将落盘的正文，非法则 deny
  gate.py count                    hook(WebSearch|WebFetch|Bash|Skill)：计数自增 ≡ bash pretool
  gate.py pretool                  bash 模式名别名，等价于 count（posttool 没有别名，见下面说明）
  （bash 的 posttool 故意不做成 hook 别名：它的判定含内容类，配成闸就会逼模型编日期；
    gate.py posttool 只会打印这段说明并 exit 2。）
  gate.py state   [路径]           显式校验 state-proposal.json 结构 + 国企判定取值/联动口径
                                   + phase-3 计数提醒
                                   + 已宣称完成的那一步的产物存在性（SKILL.md「命名与自检」派给它的活）
  gate.py doc     <路径>           显式全量校验一页纸或完整报告
  gate.py scan                     显式按 state 的 project_dir 扫产物并全量校验（coach 自检用）
  gate.py atoms   [输入]         显式复核知识原子层 references/atoms-*.jsonl。位置参数按扩展名分档：
                                   .jsonl = 原子层本身 → 走 atoms_check.validate()（逐条判必填字段/编号形状/
                                     效果句逐字回指/能不能当行业基准/这一层是不是空的）；
                                   其他文件 = 对外产物 → 走 check_cited_lines() 逐行核对
                                     「同行对标 / 公告事实」里的数字与引语能不能回指到某一条原子。
                                   明说要哪一种用 --as-atoms / --as-doc；--atoms <file.jsonl>（可重复）
                                   显式列出原子层文件，--kb-dir / --kb-prefix 换目录与前缀，
                                   --line 换判定档位，--expect-reject <目录> 顺手跑坏样本自检，
                                   --strict 让旧格式（atoms-1）条目也判失败，--as-of YYYY-MM-DD 显式给日期
                                   才算「已过复核日」（不给就不读今天，所以同一份输入跑两次逐字节一致），
                                   --allow-empty 才放行空层（hook 档用法，会打印提醒）。
                                   --report 本模式不收：报告只由 atoms_check.py --report 一处出，
                                   在这里收下不办就是假绿灯（rc=2 并指路）。
                                   判据不在本文件——缺字段 / 逐字回指不到 / 把单方记载讲成行业普遍 /
                                   空层 / 编号形状 只在 lj-skills/scripts/atoms_check.py 一处定义，本模式只
                                   import 它：与 lj-industry-skill 那条线共用同一份，免得两处各自演化
                                   （这套件在 bash/python 两侧就踩过这个坑）。validate.sh 没有 atoms
                                   分支，因此不存在要跟 bash 对齐的第二份口径。载不到判据文件时 rc=1
                                   并明说「不等于通过」，绝不静默放行。
                                   为什么以前带路径就错：位置参数曾被一律当产物送进 check_cited_lines()，
                                   `gate.py atoms <atoms.jsonl>` 于是拿真原子层去跑产物侧词表——每条
                                   expire_if 里自写的「不可讲成行业平均」被当成违规断言，12 条净层报 25 项，
                                   而那份真数据从未进过 validate()。

state-dir 解析顺序：--state-dir > 环境变量 LJ_STATE_DIR > ~/.lj-skills（validate.sh:25 的
$HOME/.lj-skills 是这个目录的默认值；bash 版把路径写死，本文件让它可指到临时目录做测试）。

计数存放处（本轮改动，bash 侧 validate.sh 的 pretool 分支同步跟着改）：
  计数的权威存放处是 <state-dir>/proposal-calls.jsonl（旁路账本，一行一条事件），只有 count 模式追加；
  state 里的 tool_call_counts 降级成人类可读镜像，count 模式每次把它写成账本推导出的值。
  · prewrite 拦「镜像比账本大」（改数字不等于做功），也拦直接写这个账本文件；
  · state 的 phase-3 计数提醒以账本为准；镜像与账本不一致时点名「镜像与账本不符」，两边都不悄悄取一个；
    镜像比账本小是允许的方向，只点名不判失败；
  · 账本不存在 / 一行有效记录都没有 / 有读不懂的行 → 这一层不判（fail-open）。
    本技能「拿不到实时数据就写【未核验·估算】」的口径优先于任何计数判据，不许拿闸逼模型编数字。

退出码纪律：
  hook 模式（prewrite/count）：脚本自身任何异常一律 exit 0 放行——闸坏了不能反过来拦住使用者的活。
  显式模式（state/doc/scan）：显式传了路径而文件不存在 -> exit 1（调用方指名要校验那个文件，
      静默通过等于伪造结论；bash 版这里给的是 exit 2，两边都是「没校成」，非零口径一致）。
      未传路径且默认文件不存在 -> exit 0（沿用 validate.sh:28、186 的 fail-open）。
  用法错误（模式名不认识 / doc 不给路径）-> exit 2，与 validate.sh:168,183 一致。

编码纪律（这台机器上踩过的坑）：hook 载荷走 stdin、是 UTF-8 原始字节，Windows 上
sys.stdin.read() 默认按 cp936 解，正文含中文会解码失败并被 fail-open 静默放行——门禁看着在跑，
其实什么都没判。所以一律 sys.stdin.buffer.read() + .decode("utf-8", "replace")，
stdout 前 sys.stdout.reconfigure(encoding="utf-8")。
"""

import io
import json
import os
import re
import sys

# ── 门禁内核（lj-skills/scripts/gatekit.py）──
# 旁路账本协议、载荷读取、argv 拆解、退出码三档策略都在那一份里；本文件只留判定口径与文案。
# 引导解析器必须留在这里：内核没法用来载入自己（和下面 atoms_check_path() 同一条解析链）。
GATEKIT_REL_PATHS = ("lj-skills/scripts/gatekit.py",)          # 套件里的唯一一份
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
    missing = [n for n in ("Gate", "utf8_stdout", "text_of", "count_value", "now_iso",
                           "read_text", "HOOK", "EXPLICIT", "FAILOPEN")
               if not hasattr(module, n)]
    if missing:
        return None, path, "缺接口: %s" % ", ".join(missing)
    return module, path, None


GK, GATEKIT_FOUND, GATEKIT_ERR = load_gatekit()

# ── 协议常量（来源都注了行号，别在这儿随手加值）──
SCHEMA_VERSION = "2.1"                     # SKILL.md「会话开始时」初始化块
SKILL_NAME = "lj-proposal-skill"           # validate.sh:28
STATE_FILENAME = "state-proposal.json"     # validate.sh:23
# SKILL.md Step 1/2/2.5/3/4 各自 artifact 写入指令里出现的 phase 值
PHASES = ("phase-1", "phase-2", "phase-2.5", "phase-3", "phase-4", "phase-5")
STATE_REQUIRED = ("schema_version", "session_id", "skill", "customer_tier", "project",
                  "project_dir", "current_phase", "started_at", "phases",
                  "checkpoints_passed", "checkpoints_failed", "tool_call_counts")  # SKILL.md 初始化块
# 初始化块里的 soe_mode 不列进必填：判不出时它就该留空、键也可以还没写，
# 缺失按「不判」fail-open 放行（见 soe_ctx），只有「有值又不在清单内」才报错。
COUNT_SEARCH = "search"                                # validate.sh:45
COUNT_RADAR = "Skill(lj-tech-radar)"                   # validate.sh:45
SEARCH_TOOLS = ("WebSearch", "WebFetch")               # validate.sh:40
ANYSEARCH_SUBSTR = "anysearch_cli"                     # validate.sh:41
RADAR_SKILL_NAME = "lj-tech-radar"                     # validate.sh:42

# ── 旁路账本：计数的权威存放处（state 里的 tool_call_counts 降级成人类可读镜像）──
# 为什么加这一层（2026-10-04 promotion-2 的 industry 格实测到的真实缺陷，四条线共用这套协议）：
# 计数躺在模型能任意读写的 state JSON 里，任何「计数必须 ≥N」的判据都等于邀请模型去改数字而不是去做事
# —— 一条合成 hook 载荷就能把 search 从 13 推到 14。现在 count 模式每认到一次真实工具事件，
# 就往 <state-dir>/proposal-calls.jsonl 追加一行（一行一条事件），判据以该账本为准；
# prewrite 拒绝把镜像写得比账本推导出的值大，也拒绝直接写这个账本文件本身。
# 没变的两条纪律：账本不存在 / 一行有效记录都没有 / 有读不懂的行 → 这一层不判（fail-open，
# 绝不反过来逼模型编一次检索或编一个数字过闸 —— 本技能「拿不到实时数据就写【未核验·估算】」的口径优先）。
# 镜像与账本不一致时点名「镜像与账本不符」，两边都不悄悄取其中一个。
LEDGER_FILENAME = "proposal-calls.jsonl"
LEDGER_KEYS = (COUNT_SEARCH, COUNT_RADAR)
LEDGER_BASELINE_NOTE = ("账本建立时 state 里已有的镜像计数（旧版本或只拷技能目录的装法留下的），"
                        "不是本次记录到的真实工具事件，只作基线，以免把升级前的合法计数当成手写")
CHECK_KEYS_MSG = ("计数由 hook 记进旁路账本，手写无效：要做功不要改数字。确实缺检索就去补一次真检索"
                  "（WebSearch / WebFetch / anysearch CLI 都算；装了 hooks 时自动记账，"
                  "只拷技能目录安装时没有这层自动闸，得自己跑 `python scripts/gate.py count`）；"
                  "拿不到检索就把这条结论标成待确认，并按 SKILL.md「数据源优先级」写成"
                  "「【未核验·估算】」+ 估算依据，不许把 tool_call_counts 改大来过闸。")

ONE_PAGE_FIELDS = ("场景痛点", "方案", "投入", "产出",
                   "最大风险+退出条件", "同行对标", "申请事项")   # validate.sh:171
SCENARIOS = ("保守", "中性", "乐观")                                 # validate.sh:187
PLACEHOLDERS = ("XX", "{{", "}}", "X人×", "×X月")                    # validate.sh:142,254
DISCLAIMER = "仅供参考，不构成投资决策"                              # validate.sh:138,221
MIDDOT = "·"                                                          # validate.sh:204
ONE_PAGE_PREFIX = "一页纸"                                            # validate.sh:90,110
REPORT_PREFIX = "立项提案报告"                                        # validate.sh:90,110

RING_RE = re.compile(r"\[(Adopt|Trial|Assess|Hold)\]")                       # validate.sh:124,246
SECTION_RE = re.compile(r"现状与痛点|项目背景|行业对标|竞争态势|方案建议|技术方案|ROI"
                        r"|实施路线|实施计划|风险与应对|退出条件|申请事项|附录")   # validate.sh:117
RECOVERY_RE = re.compile(r"回收期|回本时间")                                  # validate.sh:190
DATE_RE = re.compile(r"验证于(?:20[0-9]{2})-(?:0[1-9]|1[0-2])-(?:0[1-9]|[12][0-9]|3[01])")  # :131,212
EXIT_LINE_RE = re.compile(r"^ *退出[:：]")                                    # validate.sh:195
EXIT_QUANT_RE = re.compile(r"^ *退出[:：].*[0-9%]")                           # validate.sh:196
SOE_REPORT_TRIGGER_RE = re.compile(r"【政治账】|一利五率|自主可控")            # validate.sh:151,169
POLICY_RE = re.compile(r"政策依据|政策文件")                                   # validate.sh:154,172
EXIT_MECH_RE = re.compile(r"退出机制|退出条件")                                # validate.sh:158,176

# ── 国企判定联动（bash 侧 validate.sh:55-136 读取判类、246-262 报告行、346-358 一页纸行；
#    同名同清单同文案，改一边就要改另一边）──
# 协议口径（本轮补齐）：SKILL.md「会话开始时」初始化块带 soe_mode 字段，Step 2.5 判定完成后
# 把结论写进 state 的 soe_mode —— 这是唯一规范键（SOE_CANONICAL_KEY）。
# 规范键的乱值是协议级错误：联动会静默失效，比留空更糟，所以 state 校验点名报错。
# SOE_LEGACY_KEYS 是规范落地前的容错候选键（别的工具或旧档案可能那样写），只读不认账：
# 它们的值不在清单内时仍按「不判」放行，不像规范键那样报错。
# 「事业单位」本轮进激活清单：Step 2.5 的档位锁定与 lj-industry-skill 的机构性质问题都把事业单位
# 当体制内客户（lj-skills/references/customer-tier-matrix.md:14,19），原来的激活词认不出它。
SOE_ENV = "LJ_SOE_MODE"                          # 临时显式覆盖，优先于 state：LJ_SOE_MODE=国企 / 民企
SOE_CANONICAL_KEY = "soe_mode"                   # 规范键 = SKILL.md Step 2.5 的落盘字段名
SOE_LEGACY_KEYS = ("is_soe", "soe", "org_type", "org_nature",                   # 兼容候选键
                   "enterprise_type", "customer_type", "institution_type")
SOE_STATE_KEYS = (SOE_CANONICAL_KEY,) + SOE_LEGACY_KEYS   # 读取顺序：规范键优先，首个非空者胜
SOE_YES_WORDS = ("国企", "央企", "国有", "事业单位", "state-owned", "soe")        # 激活清单
SOE_NO_WORDS = ("民企", "民营", "外企", "外资", "合资", "private", "foreign")      # 跳过清单
SOE_NEG_PREFIX = ("非", "不是", "不属于", "无关")   # 否定前缀：先于激活词判，否则"非国企"会被当成国企
SOE_TRUE_WORDS = ("true", "1", "yes", "y")       # 布尔/0-1 写法
SOE_FALSE_WORDS = ("false", "0", "no", "n")
SOE_B1B5 = (("政策依据", POLICY_RE, "line"), ("政治账", None, "sub"),
            ("一利五率", None, "sub"), ("自主可控", None, "sub"),
            ("退出机制", EXIT_MECH_RE, "line"))

# ── 同行对标：段落形状 + 出处形状（validate.sh:203-209 的加强版，替代「全文有没有 ·」）──
BENCH_HEAD = u"【同行对标】"                       # references/one-page-template.md:32
BENCH_STOP = u"━"                                  # 模板里的 ━━━ 分隔行 = 段落边界（按首字符判）
YEAR_RE = re.compile(r"20[0-9]{2}")               # 年份形状（2026 / 2026-06-11 / 2026年 都算）
# 「拿不到就明写」豁免口径：SKILL.md「数据源优先级」的 拿不到实时数据时怎么写
BENCH_DECL_WORDS = ("未核验", "未检索到", "未查到", "无公开", "无同行", "暂无", "待补", "不适用")
URL_TOKENS = ("http://", "https://", "www.", ".com", ".cn", ".net", ".org", ".gov", ".edu")
SOURCE_WORDS = ("报道", "新闻", "案例", "纪要", "公告", "白皮书", "研报", "研究报告", "年报",
                "财报", "官网", "发布会", "访谈", "采访", "论文", "文献", "研讨", "峰会",
                "公示", "招标", "中标", "公众号", "披露", "榜单", "报告", "来源", "调研",
                "统计", "数据", "评估", "期刊", "媒体")

# ── 完整报告的决策摘要章（SKILL.md Step 5 第 1 章；validate.sh:115-164 原来不复查四类字段）──
# 正则刻意写成 GNU grep -E 也能逐字接受的形状（不用 \S、不用含多字节的方括号类），
# 这样 bash 侧可以直接把同一条 pattern 交给 grep，两边判定天然同口径。
SUMMARY_HEAD_RE = re.compile(r"^ *(#|[0-9]).*(一页纸|决策摘要)")      # 「## 1. 一页纸决策摘要」/「1. 决策摘要」
SUMMARY_STOP_RE = re.compile(r"^ *(#|【)")                            # 下一个标题（markdown 或【】小节）即章尾
SUMMARY_FIELD_STYLE_RE = re.compile(
    r"^ *(【(场景痛点|方案|投入|产出|最大风险|同行对标|申请事项)|(保守|中性|乐观)[:：])")
SUMMARY_POINTER_RE = re.compile(r"一页纸.*\.md|见同目录|见附件|见附录|另见|独立成文")


def scenario_re(name):
    """validate.sh:188  grep -q "^ *${s}[:：]" —— 行首只允许空格（不含制表符），冒号半/全角都行。"""
    return re.compile(r"^ *" + re.escape(name) + r"[:：]")


# ── 行/次数口径：必须和 grep 一致 ──
def lines_of(text):
    """grep 只按 \\n 断行。str.splitlines() 还认 \\r、\\x0b、\\x1c-\\x1e、\\x85、\\u2028，
    中文正文里混进这些字符时行数会和 grep -c 对不上，所以手动 split("\\n")。"""
    return text.split("\n")


def grep_c(regex, text):
    """≡ grep -cE ：数的是「匹配行数」不是「出现次数」，同一行两个关键词也只算 1。
    （validate.sh 里 MARKERS/RECOVERY/RINGS/DATES 之外的计数全是行口径）"""
    return sum(1 for ln in lines_of(text) if regex.search(ln))


def grep_o(regex, text):
    """≡ grep -oE | wc -l：数「出现次数」，同一行两处算 2（validate.sh:131,212）。"""
    return sum(1 for ln in lines_of(text) for _ in regex.finditer(ln))


def grep_q(sub, text):
    """≡ grep -q <字面串>（validate.sh:138,170,182,183,221）。"""
    return sub in text


def grep_q_line(regex, text):
    """≡ grep -qE 带 ^ 锚（validate.sh:188）。"""
    return any(regex.search(ln) for ln in lines_of(text))


def grep_n_first(sub, text):
    """≡ grep -nF <串> | sed -n '1p' | cut -d: -f1 —— 首个命中行号（1 起），无命中给 None。
    （validate.sh:231-233）"""
    for i, ln in enumerate(lines_of(text)):
        if sub in ln:
            return i + 1
    return None


def placeholder_lines(text):
    """≡ grep -nF -e XX -e {{ -e }} -e X人× -e ×X月（validate.sh:142,254）—— 命中的行号列表。"""
    return [i + 1 for i, ln in enumerate(lines_of(text)) if any(p in ln for p in PLACEHOLDERS)]


def is_report_name(path):
    """≡ validate.sh:110  case "$(basename "$1")" in 立项提案报告*.md)"""
    base = os.path.basename(str(path or "").replace("\\", "/").rstrip("/"))
    return base.startswith(REPORT_PREFIX) and base.endswith(".md")


def is_gated_doc(path):
    """bash 只认这两类前缀（validate.sh:90 的 find -name 模式）。命中任一才进文档校验。"""
    base = os.path.basename(str(path or "").replace("\\", "/"))
    return base.endswith(".md") and (base.startswith(ONE_PAGE_PREFIX) or base.startswith(REPORT_PREFIX))


def strip_cell(s):
    """只去空格/制表/回车 —— 与 bash 侧的 ${var// /} 等手工剔除同口径（CRLF 文件里行尾带 \\r）。"""
    return s.strip(" \t\r")


def line_no_list(nums):
    """validate.sh:144 的 `cut -d: -f1 | tr '\\n' ' ' | sed 's/ *$//'` 同形：空格连接的行号。"""
    return " ".join(str(n) for n in nums)


# ── 国企判定：state / 环境变量 → yes|no|invalid|unknown（unknown 一律 fail-open 不判）──
def classify_soe_value(raw):
    v = str(raw).strip().lower()
    if not v:
        return None
    if v in SOE_TRUE_WORDS:
        return "yes"
    if v in SOE_FALSE_WORDS:
        return "no"
    # 否定式必须先判：「非国企」「不是国企」里含着"国企"这个子串，
    # 原先 YES 清单在前会把它们错向激活，而且一声不响（runner 实测复现）。
    hit_no = any(w in v for w in SOE_NO_WORDS)
    hit_yes = any(w in v for w in SOE_YES_WORDS)
    negated_yes = hit_yes and any(n in v for n in SOE_NEG_PREFIX)
    if hit_no or negated_yes:
        return "no"
    if hit_yes:
        return "yes"
    return "unknown"


def state_soe_raw(doc, key):
    """取 state 里某个键的判定文本；键缺失、值为 null 或空串 → None（交回下一个候选键）。"""
    if not isinstance(doc, dict) or key not in doc or doc.get(key) is None:
        return None
    val = doc.get(key)
    raw = ("true" if val else "false") if isinstance(val, bool) else str(val).strip()
    return raw if raw != "" else None


def soe_invalid_reason(raw):
    """规范键的乱值说明（bash 侧 validate.sh 逐字镜像同一段，改这里要一起改）。"""
    return (u"state.%s=「%s」既不在激活清单（%s）也不在跳过清单（%s）内："
            u"乱值会让国企联动静默失效，比留空更糟，按 SKILL.md Step 2.5 改成清单内的值，判不出就留空串"
            % (SOE_CANONICAL_KEY, raw, "/".join(SOE_YES_WORDS + SOE_TRUE_WORDS),
               "/".join(SOE_NO_WORDS + SOE_FALSE_WORDS)))


def load_state_doc():
    """读 state-proposal.json；不存在/不可解析 → None（≡ validate.sh:28-29 的放行，判定不判）。"""
    path = state_path()
    if not os.path.isfile(path):
        return None
    try:
        doc = json.loads(read_file(path))
    except Exception:
        return None
    return doc if isinstance(doc, dict) else None


def soe_ctx(state_doc=None):
    """返回 (mode, reason)：mode ∈ yes|no|invalid|unknown，reason 直接进报告文案（两边逐字一致）。
    invalid 只给规范键 soe_mode 的乱值（env 覆盖优先，见下）；候选键的乱值按 unknown 放行。"""
    doc = state_doc if isinstance(state_doc, dict) else load_state_doc()
    env = str(os.environ.get(SOE_ENV) or "").strip()
    if env:
        k = classify_soe_value(env)
        if k == "yes":
            return "yes", "%s=「%s」" % (SOE_ENV, env)
        if k == "no":
            return "no", "%s=「%s」" % (SOE_ENV, env)
        return "unknown", ("%s=「%s」不在激活（国企/央企/事业单位）或跳过（民企/外企）清单内，不判"
                           % (SOE_ENV, env))
    if doc is None:
        return "unknown", "无 state 档案或档案不可解析，国企判定无从取得，不判"
    for k in SOE_STATE_KEYS:
        raw = state_soe_raw(doc, k)
        if raw is None:
            continue
        verdict = classify_soe_value(raw)
        if verdict == "yes":
            return "yes", "state.%s=「%s」" % (k, raw)
        if verdict == "no":
            return "no", "state.%s=「%s」" % (k, raw)
        if k == SOE_CANONICAL_KEY:
            return "invalid", soe_invalid_reason(raw)
        return "unknown", ("state.%s 标注的机构性质「%s」不在 Step 2.5 的激活（国企/央企/事业单位）"
                          "或跳过（民企/外企）清单内，不判" % (k, raw))
    tier = str(doc.get("customer_tier") or "").strip() or "空"
    return "unknown", ("state 未写国企判定结果（候选键 %s 均缺失或为空，customer_tier=%s），不判"
                       % ("/".join(SOE_STATE_KEYS), tier))


def soe_b1b5_missing(text):
    """B1-B5 五项的缺项清单（≡ validate.sh:128-136 的 b1b5_missing，口径与顺序照抄）。"""
    miss = []
    for name, regex, kind in SOE_B1B5:
        if kind == "line":
            hit = grep_q_line(regex, text)
        else:
            hit = grep_q(name, text)
        if not hit:
            miss.append(name)
    return miss


# ── 同行对标：段落切分 + 形状判定 ──
def split_bench_section(text, offset=1):
    """取【同行对标】段（标题行之后、下一个小节标题/分隔行之前的非空行）。
    返回 (标题行号 or None, [(绝对行号, 原文)])；小节标题缺失时交回核心字段项报，这里不重复判。"""
    lines = lines_of(text)
    head = None
    for i, ln in enumerate(lines):
        if BENCH_HEAD in ln:
            head = i + offset
            break
    if head is None:
        return None, []
    entries = []
    for j in range(head - offset + 1, len(lines)):
        ln = lines[j]
        s = strip_cell(ln)
        if s == "":
            continue
        if s.startswith("【") or s.startswith("#") or s.startswith(BENCH_STOP):
            break
        entries.append((j + offset, ln))
    return head, entries


def entry_declared(line):
    """明标「未核验/未检索到…」的条目：按 SKILL.md 的标注义务放行，不逼模型编一个来源。"""
    return any(w in line for w in BENCH_DECL_WORDS)


def entry_shape_ok(line):
    """结构类形状：≥2 个 · 且末段（来源段）非空。"""
    if line.count(MIDDOT) < 2:
        return False
    return strip_cell(line.rsplit(MIDDOT, 1)[-1]) != ""


def entry_source_ok(line):
    """出处类形状：来源段含可回访标记（URL/域名/载体词），且整条含年份日期字段。"""
    last = line.rsplit(MIDDOT, 1)[-1]
    has_mark = any(t in last for t in URL_TOKENS) or any(w in last for w in SOURCE_WORDS)
    return bool(has_mark and YEAR_RE.search(line))


def bench_rows(text, id_prefix, suffix, offset=1):
    """同行对标两档：shape（结构类，prewrite 可拦）+ source（内容类，只在显式模式报）。
    ≡ validate.sh 的 bench 分支；suffix 用于标出这段是在一页纸还是在报告的决策摘要章里。"""
    head, entries = split_bench_section(text, offset)
    if head is None:
        return [Check("%s-bench-shape" % id_prefix, "struct", True,
                      u"同行对标（小节未出现，缺小节由核心字段项报）%s" % suffix),
                Check("%s-bench-source" % id_prefix, "content", True,
                      u"同行对标出处（小节未出现，缺小节由核心字段项报）%s" % suffix)]
    if not entries:
        return [Check("%s-bench-shape" % id_prefix, "struct", False,
                      u"同行对标：段为空，需至少 1 条目（同行名：场景·效果·来源）%s" % suffix),
                Check("%s-bench-source" % id_prefix, "content", False,
                      u"同行对标出处：段内无条目可查出处%s" % suffix)]
    bad_shape = [n for n, ln in entries if not entry_declared(ln) and not entry_shape_ok(ln)]
    shape_ok = Check("%s-bench-shape" % id_prefix, "struct", not bad_shape,
                     (u"同行对标（段内 %d 条目，每条≥2 个·且来源段非空）%s" % (len(entries), suffix))
                     if not bad_shape else
                     (u"同行对标：段内条目需「同行名：场景·效果·来源」（每条≥2 个·、来源段非空），"
                      u"不合格 %d 条: 第 %s 行%s" % (len(bad_shape), line_no_list(bad_shape), suffix)))
    checked = [(n, ln) for n, ln in entries if not entry_declared(ln) and entry_shape_ok(ln)]
    declared = [ln for _, ln in entries if entry_declared(ln)]
    bad_src = [n for n, ln in checked if not entry_source_ok(ln)]
    if checked:
        src = Check("%s-bench-source" % id_prefix, "content", not bad_src,
                    (u"同行对标出处（%d 条目含来源标记+日期，%d 条目已明标未核验）%s"
                     % (len(checked), len(declared), suffix)) if not bad_src else
                    (u"同行对标出处：%d 条目缺可回访来源标记或年份日期: 第 %s 行%s"
                     % (len(bad_src), line_no_list(bad_src), suffix)))
    elif declared:
        src = Check("%s-bench-source" % id_prefix, "content", True,
                    u"同行对标出处（0 条目含来源标记+日期，%d 条目已明标未核验）%s" % (len(declared), suffix))
    else:
        src = Check("%s-bench-source" % id_prefix, "content", False,
                    u"同行对标出处：段内无三段式条目可查出处（先补齐来源段）%s" % suffix)
    return [shape_ok, src]


# ── 完整报告的决策摘要章：SKILL.md Step 5 第 1 章的四类字段复查 ──
def summary_region(text):
    """返回 (标题行号, [(绝对行号, 原文)])；找不到决策摘要章给 (None, [])。"""
    lines = lines_of(text)
    head = None
    for i, ln in enumerate(lines):
        if SUMMARY_HEAD_RE.search(ln):
            head = i
            break
    if head is None:
        return None, []
    body = []
    for j in range(head + 1, len(lines)):
        if SUMMARY_STOP_RE.search(lines[j]):
            break
        body.append((j + 1, lines[j]))
    return head + 1, body


def summary_field_rows(region_pairs):
    """把一页纸的四类字段口径搬到报告的决策摘要章上（同一套口径，只是作用域换成章内）。"""
    text = "\n".join(ln for _, ln in region_pairs)
    suffix = u"〔报告决策摘要章〕"
    out = []
    invest = grep_q("一次性", text) and grep_q("年运维", text)
    out.append(Check("rp-sum-invest", "struct", invest,
                     u"投入分项（一次性 + 年运维）%s" % suffix))
    scen_ok = all(grep_q_line(scenario_re(s), text) for s in SCENARIOS)
    recovery = grep_c(RECOVERY_RE, text)
    out.append(Check("rp-sum-scenarios", "struct", scen_ok and recovery >= 3,
                     u"三场景（保守/中性/乐观 各含 回收期，实际回收期 %d 处）%s" % (recovery, suffix)))
    exit_lines = grep_c(EXIT_LINE_RE, text)
    quant = grep_c(EXIT_QUANT_RE, text)
    out.append(Check("rp-sum-exit-quant", "content", exit_lines >= 1 and quant >= 1,
                     (u"退出条件（退出: 行 %d 处，量化阈值 %d 处）%s" % (exit_lines, quant, suffix))
                     if (exit_lines >= 1 and quant >= 1) else
                     (u"退出条件：需“退出：[量化阈值·谁在什么时间叫停]”（含数字/%%）%s" % suffix)))
    out.extend(bench_rows(text, "rp-sum", suffix, region_pairs[0][0] if region_pairs else 1))
    return out


def summary_scope_rows(text):
    """报告分支的决策摘要章入口：章在不在、是正文还是指路、字段格式有没有。
    本行属内容类（缺一整章 = 要多补正文，不是缺一个字段），只在显式模式报，prewrite 不拦。"""
    head, body = summary_region(text)
    if head is None:
        return [Check("rp-summary-scope", "content", False,
                      u"报告决策摘要：未找到 一页纸决策摘要 章（SKILL.md Step 5 第1章），"
                      u"四类字段（三场景/投入分项/退出量化/同行对标）未复查")]
    non_blank = [(n, ln) for n, ln in body if strip_cell(ln) != ""]
    joined = "\n".join(ln for _, ln in non_blank)
    if non_blank and grep_q_line(SUMMARY_FIELD_STYLE_RE, joined):
        return ([Check("rp-summary-scope", "content", True,
                       u"报告决策摘要（章内按一页纸口径复查 三场景/投入分项/退出量化/同行对标）")]
                + summary_field_rows(body))
    if non_blank and grep_q_line(SUMMARY_POINTER_RE, joined):
        return [Check("rp-summary-scope", "content", True,
                      u"报告决策摘要（章内指向独立一页纸文件，四类字段由 一页纸*.md 侧复查）")]
    if not non_blank:
        return [Check("rp-summary-scope", "content", False,
                      u"报告决策摘要：章存在但无正文，四类字段（三场景/投入分项/退出量化/同行对标）未复查")]
    return [Check("rp-summary-scope", "content", False,
                  u"报告决策摘要：章内未见一页纸字段格式（【】小节或 保守/中性/乐观 行），"
                  u"四类字段（三场景/投入分项/退出量化/同行对标）未复查")]


def soe_required_rows(kind, text, soe):
    """国企判定联动（内容类：只在显式模式报，prewrite 绝不拦——多写两章正文不是「缺字段」）。
    kind: "op" 一页纸（政治账/经济账成对与位置）| "rp" 完整报告（B1-B5 + 一利五率 + 退出机制）。"""
    mode, reason = soe if soe else ("unknown", u"未取得 state 档案")
    cid = "%s-soe-required" % kind
    if mode == "invalid":
        # 规范键写了清单外的值：不猜它想说什么，点名报错（state 模式同一条案，validate.sh 同文案）
        return [Check(cid, "content", False, u"国企联动（%s）" % reason)]
    if mode == "unknown":
        return [Check(cid, "content", True, u"国企联动（不判·%s）" % reason)]
    if mode == "no":
        return [Check(cid, "content", True,
                      u"国企联动（state 判定非国企：%s 不强制）"
                      % (u"政治账/经济账" if kind == "op" else u"B1-B5"))]
    if kind == "op":
        pole = grep_c(re.compile(re.escape(u"【政治账】")), text)
        econ = grep_c(re.compile(re.escape(u"【经济账】")), text)
        if pole == 0 and econ == 0:
            return [Check(cid, "content", False,
                          u"国企联动（%s：一页纸缺【政治账】+【经济账】，"
                          u"需成对且位于【产出】与【最大风险+退出条件】之间）" % reason)]
        return [Check(cid, "content", True,
                      u"国企联动（%s：双账已在正文，成对与位置由「国企模式」项复查）" % reason)]
    if grep_c(SOE_REPORT_TRIGGER_RE, text) >= 1:
        return [Check(cid, "content", True,
                      u"国企联动（%s：正文已触发 B1-B5 齐查，缺项见上一项）" % reason)]
    miss = soe_b1b5_missing(text)
    if miss:
        return [Check(cid, "content", False,
                      u"国企联动（%s：报告缺 B1-B5 章节 %s）" % (reason, u" ".join(miss)))]
    return [Check(cid, "content", True, u"国企联动（%s：B1-B5 齐全）" % reason)]


class Check(object):
    def __init__(self, cid, cls, ok, label):
        self.id = cid          # 检查号，便于和 bash 行号对表
        self.cls = cls         # "struct" | "content"
        self.ok = ok
        self.label = label     # 文案与 validate.sh 的 check 说明同源

    def line(self):
        return "%s %s" % ("✅" if self.ok else "❌", self.label)


# ── 一页纸：references/one-page-template.md 字段的机械部分（validate.sh:165-261）──
def check_one_page(text, soe=None):
    """soe: (mode, reason) —— 国企判定联动；None 表示不联动（老调用口径）。"""
    out = []

    # 1. 核心字段：项目名称 + 7 个【】小节（validate.sh:169-178）—— 纯存在性 = 结构类
    missing = [] if grep_q("项目名称", text) else ["项目名称"]
    for f in ONE_PAGE_FIELDS:
        if ("【%s】" % f) not in text:
            missing.append("【%s】" % f)
    out.append(Check("op-fields", "struct", not missing,
                     "核心字段（项目名称 + 7 个【】小节）" if not missing
                     else "核心字段缺失: %s" % " ".join(missing)))

    # 2. 投入分项（validate.sh:181-184）—— 只要两个小标题在 = 结构类
    out.append(Check("op-invest-split", "struct",
                     grep_q("一次性", text) and grep_q("年运维", text),
                     "投入分项（一次性 + 年运维）"))

    # 3. 三场景标签 + 回收期出现 ≥3 行（validate.sh:186-192）
    #    bash 把「标签齐」和「回收期 ≥3 行」并成一个 check，这里也不拆，整体算结构类：
    #    它不验数字本身，只验三行都在且各自出现「回收期/回本时间」这个词。
    scen_ok = all(grep_q_line(scenario_re(s), text) for s in SCENARIOS)
    recovery = grep_c(RECOVERY_RE, text)
    # 说明文案与 validate.sh:192 同形（过与不过都打这一句，只换 ✅/❌），两侧对表才方便
    out.append(Check("op-scenarios", "struct", scen_ok and recovery >= 3,
                     "三场景（保守/中性/乐观 各含 回收期，实际回收期 %d 处）" % recovery))

    # 4. 退出条件量化（validate.sh:194-201）—— 要求真实量化阈值 = 内容口径类，不拦落盘
    exit_lines = grep_c(EXIT_LINE_RE, text)
    quant = grep_c(EXIT_QUANT_RE, text)
    out.append(Check("op-exit-quant", "content", exit_lines >= 1 and quant >= 1,
                     "退出条件（退出: 行 %d 处，量化阈值 %d 处）" % (exit_lines, quant)
                     if (exit_lines >= 1 and quant >= 1) else
                     "退出条件：需“退出：[量化阈值·谁在什么时间叫停]”（含数字/%）"))

    # 5. 同行对标：段落形状（结构类）+ 出处形状（内容类）
    #    原来只是「全文有没有 ·」（validate.sh:203-209），模板自身的标注行就带 ·，整段不写来源也能过；
    #    现在切出【同行对标】段逐条目判：形状齐不齐（≥2 个 ·、来源段非空）留在结构类，
    #    「来源可回访 + 年份日期」属内容类，只在显式模式报，绝不拦落盘（逼出来的就是编的出处）。
    out.extend(bench_rows(text, "op", "", 1))

    # 6. 验证日期（validate.sh:211-217）—— 要真实日期 = 内容口径类
    dates = grep_o(DATE_RE, text)
    out.append(Check("op-verify-dates", "content", dates >= 2,
                     "验证日期（技术+成本标注 %d 处真实日期）" % dates if dates >= 2 else
                     "验证日期：技术/成本标注需“验证于YYYY-MM-DD 真实日期”（当前 %d 处，占位符不合格）" % dates))

    # 7. 免责声明（validate.sh:219-222）—— 固定文案存在 = 结构类
    out.append(Check("op-disclaimer", "struct", grep_q(DISCLAIMER, text),
                     "免责声明（仅供参考，不构成投资决策）"))

    # 8. 国企模式：政治账/经济账 成对 + 位于【产出】与【最大风险+退出条件】之间
    #    （validate.sh:224-243）—— 成对与先后 = 结构类
    pole = grep_c(re.compile(re.escape("【政治账】")), text)
    econ = grep_c(re.compile(re.escape("【经济账】")), text)
    soe_ok = True
    if pole == 0 and econ == 0:
        soe_ok = True                      # 民企模式：两者皆无即过（validate.sh:228-229）
    elif pole >= 1 and econ >= 1:
        p_line = grep_n_first("【政治账】", text)
        out_line = grep_n_first("【产出】", text)
        risk_line = grep_n_first("【最大风险+退出条件】", text)
        soe_ok = bool(p_line and out_line and risk_line and p_line > out_line and p_line < risk_line)
    else:
        soe_ok = False                     # 只出现其一（validate.sh:240-241）
    out.append(Check("op-soe-pair", "struct", soe_ok,
                     "国企模式（政治账/经济账 成对，且位于【产出】与【最大风险】之间）"))

    # 8b. 国企判定联动（本轮补）：state 判定为国企时，「两者皆无即过」这条民企退路不再适用
    out.extend(soe_required_rows("op", text, soe))

    # 9. 技术环位（validate.sh:245-251）—— 环位枚举标记出现 ≥1 行 = 结构类
    rings = grep_c(RING_RE, text)
    out.append(Check("op-rings", "struct", rings >= 1,
                     "技术环位（[Adopt]/[Trial]/[Assess]/[Hold] 共 %d 处）" % rings if rings >= 1 else
                     "技术环位：技术建议必须标注 [Adopt]/[Trial]/[Assess]/[Hold]"))

    # 10. 占位符残留（validate.sh:253-260）—— 命中说明数据还没填真 = 内容口径类
    ph = placeholder_lines(text)
    out.append(Check("op-placeholder", "content", not ph,
                     "无占位符残留（XX/{{}}/X人×/×X月）" if not ph
                     else "占位符残留（XX/{{}}/X人×/×X月）: 第 %s 行" % " ".join(str(n) for n in ph)))
    return out


# ── 完整报告：SKILL.md Step 5 章节的机械部分（validate.sh:115-164）──
def check_report(text, soe=None):
    out = []

    # 1. 结构标识 ≥6 章（validate.sh:117-122）—— 行口径，同一行命中两个关键词只算 1 处
    markers = grep_c(SECTION_RE, text)
    out.append(Check("rp-sections", "struct", markers >= 6,
                     "报告结构（核心章节标识 %d 处 ≥6）" % markers if markers >= 6 else
                     "报告结构：需含 现状与痛点/行业对标/方案建议/ROI/实施路线/风险/申请事项 等核心章节（当前 %d 处）" % markers))

    # 2. 技术环位 ≥1（validate.sh:124-129）
    rings = grep_c(RING_RE, text)
    out.append(Check("rp-rings", "struct", rings >= 1,
                     "技术环位（[Adopt]/[Trial]/[Assess]/[Hold] 共 %d 处）" % rings if rings >= 1 else
                     "技术环位：所有技术建议必须标注 [Adopt]/[Trial]/[Assess]/[Hold]"))

    # 3. 验证日期 ≥2（validate.sh:131-136）—— 内容口径类
    dates = grep_o(DATE_RE, text)
    out.append(Check("rp-verify-dates", "content", dates >= 2,
                     "验证日期（技术+成本标注 %d 处真实日期）" % dates if dates >= 2 else
                     "验证日期：需“验证于YYYY-MM-DD 真实日期”（当前 %d 处，占位符不合格）" % dates))

    # 4. 免责声明（validate.sh:138-140）—— 结构类
    out.append(Check("rp-disclaimer", "struct", grep_q(DISCLAIMER, text),
                     "免责声明（仅供参考，不构成投资决策）"))

    # 5. 占位符残留（validate.sh:142-148）—— 内容口径类
    ph = placeholder_lines(text)
    out.append(Check("rp-placeholder", "content", not ph,
                     "无占位符残留（XX/{{}}/X人×/×X月）" if not ph
                     else "占位符残留（XX/{{}}/X人×/×X月）: 第 %s 行" % " ".join(str(n) for n in ph)))

    # 6. 国企模式 B1-B5 成对（validate.sh:150-164）：只有先出现 政治账/一利五率/自主可控 之一才触发，
    #    触发后要求 政策依据/政治账/一利五率/自主可控/退出机制 五个都齐 —— 存在性 = 结构类
    if grep_c(SOE_REPORT_TRIGGER_RE, text) >= 1:
        miss = []
        if not grep_q_line(POLICY_RE, text):
            miss.append("政策依据")
        if not grep_q("政治账", text):
            miss.append("政治账")
        if not grep_q("一利五率", text):
            miss.append("一利五率")
        if not grep_q("自主可控", text):
            miss.append("自主可控")
        if not grep_q_line(EXIT_MECH_RE, text):
            miss.append("退出机制")
        out.append(Check("rp-soe-b1b5", "struct", not miss,
                         "国企模式（政策依据/政治账/一利五率/自主可控/退出机制 B1-B5 齐全）"
                         if not miss else "国企模式缺章节: %s" % " ".join(miss) + " "))
    # 6b. 国企判定联动（本轮补）：state 判定为国企时，「没触发关键词就不查」这条退路不再适用
    out.extend(soe_required_rows("rp", text, soe))
    return out


def doc_checks(path, text, soe=None):
    """≡ validate.sh:115/165 的 is_report 分岔。soe 由显式模式（doc/scan）传 soe_ctx()，
    prewrite 不传：联动项是内容类，钩子按「结构类才拦」的纪律放行。"""
    return check_report(text, soe) if is_report_name(path) else check_one_page(text, soe)


# ── state-proposal.json 结构（bash 只在 validate.sh:27-28 看了 .skill；
#    其余字段口径来自 SKILL.md「会话开始时」的初始化块，是本轮补的，见文件头说明）──
def state_errors(doc):
    errs = []
    if not isinstance(doc, dict):
        return ["state 根节点应为对象（当前 %s）" % type(doc).__name__]
    if doc.get("schema_version") != SCHEMA_VERSION:
        errs.append("schema_version 应为 %s（当前 %s）"
                    % (SCHEMA_VERSION, doc.get("schema_version", "缺失")))
    if doc.get("skill") != SKILL_NAME:
        errs.append("skill 应为 %s（当前 %s）" % (SKILL_NAME, doc.get("skill", "缺失")))
    for f in STATE_REQUIRED:
        if f not in doc:
            errs.append("缺字段 %s（SKILL.md 初始化块要求的字段）" % f)
    phase = doc.get("current_phase")
    if phase is not None and phase not in PHASES:
        errs.append("current_phase 非法: %s（合法值：%s）" % (phase, "|".join(PHASES)))
    for f in ("phases", "tool_call_counts"):
        if f in doc and not isinstance(doc[f], dict):
            errs.append("%s 应为对象" % f)
    for f in ("checkpoints_passed", "checkpoints_failed"):
        if f in doc and not isinstance(doc[f], list):
            errs.append("%s 应为数组" % f)
    counts = doc.get("tool_call_counts")
    if isinstance(counts, dict):
        for k in (COUNT_SEARCH, COUNT_RADAR):
            if k not in counts:
                continue
            v = counts[k]
            if isinstance(v, bool) or not isinstance(v, (int, float)):
                errs.append("tool_call_counts.%s 应为数字（当前 %r）" % (k, v))
            elif v < 0:
                errs.append("tool_call_counts.%s 不能为负（当前 %s）" % (k, v))
    # 国企判定落盘字段：空串 = 判不出（fail-open 不判，合法）；有值就必须落在激活或跳过清单内。
    # 只校验规范键 soe_mode，候选键（SOE_LEGACY_KEYS）不在协议里，乱值也只当「不判」不报错。
    canonical = state_soe_raw(doc, SOE_CANONICAL_KEY)
    if canonical is not None and classify_soe_value(canonical) == "unknown":
        errs.append(soe_invalid_reason(canonical))
    return errs


def phase3_warnings(doc):
    """≡ validate.sh:53-77：phase-3 的雷达/搜索计数提醒。bash 只写 stderr、不置 FAIL，
    这里也不许它翻退出码（内容口径类）。
    计数以旁路账本为准；账本不存在时回退 state 镜像（与 bash 同口径，无账本时两边逐字一致）。"""
    warns = []
    if not isinstance(doc, dict) or doc.get("current_phase") != "phase-3":
        return warns
    _status, _totals, values = judgement_counts(doc)
    radar = values.get(COUNT_RADAR)
    web = values.get(COUNT_SEARCH)
    if radar is None:
        radar = 0
    if web is None:
        web = 0
    if isinstance(radar, (int, float)) and radar < 1:
        warns.append("  雷达调用: %s 次 (最少 1) — 一页纸中所有技术必须标注环位" % radar)
    if isinstance(web, (int, float)) and web < 2:
        warns.append("  搜索: %s 次 (最少 2: 成本 + 行业对标) — 实时数据不可替代" % web)
    return warns


# ── 路径与 I/O（实现在 gatekit，本文件只留同名薄封装；调用点一行没改）──
_GATE = None


def G():
    """内核实例。第一次用时才建：VALUE_FLAGS / LEDGER_KEYS 这些常量在文件里排得比较靠后。"""
    global _GATE
    if _GATE is None:
        _GATE = GK.Gate(skill=SKILL_NAME, state_filename=STATE_FILENAME,
                        ledger_filename=LEDGER_FILENAME, ledger_keys=LEDGER_KEYS,
                        ledger_baseline_note=LEDGER_BASELINE_NOTE,
                        value_flags=tuple(f for f in VALUE_FLAGS if f != "--state-dir"),
                        bool_flags=BOOL_FLAGS)
    return _GATE


def state_dir():
    return G().state_dir()


def state_path():
    return G().state_path()


def read_file(path):
    return GK.read_text(path)


# ─────────────────────────── 旁路账本（计数的权威存放处） ───────────────────────────

def ledger_path():
    return G().ledger_path()


def now_iso():
    return GK.now_iso()


def ledger_summary():
    """旁路账本的读侧（absent|empty|unreadable|ok + 逐格 events/baseline/total）在内核里，
    四条线共用同一台状态机；这里只留同名入口。"""
    return G().ledger_summary()


def ledger_append(key, payload, doc):
    """写侧同样在内核：一行一条事件，第一次建账本给旧镜像补 baseline 行，写不动返回 False
    （count 是 hook 档，账本层自己出问题不许拦住使用者的活，也不许把事件丢掉）。"""
    return G().ledger_append(key, payload, doc)


def judgement_counts(doc):
    """判据用的计数（账本可用以账本为准，否则回退镜像）在内核里。"""
    return G().judgement_counts(doc)


def mirror_mismatches(doc, status, totals):
    """[(key, 镜像, 账本, "inflated"|"behind")]：比账本大＝改数字（prewrite 拦），比账本小只点名；
    账本不可用一律不判。方向口径在内核里，怎么说由下面的 counter_note 决定。"""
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
    return ["%s —— %s 账本：%s" % (counter_note(k, m, l), CHECK_KEYS_MSG, ledger_path())
            for k, m, l, _d in G().inflated(doc)]


def stdin_json():
    return G().stdin_payload()


def hook_exit():
    sys.exit(0)                      # 出口的 rc 语义由内核的档位策略保证，这里保持原样


def out_utf8():
    GK.utf8_stdout()


MODE_NAMES = ("prewrite", "count", "pretool", "posttool", "state", "doc", "scan", "atoms")

# 带值的旗标：这些旗标后面的那个 token 是它的取值，不能当成位置参数（路径）或模式名。
# 上一版只处理 --state-dir / --kb-dir，于是 `atoms x.jsonl --atoms y.jsonl` 会把 y.jsonl
# 当成产物路径，调用方怎么都没法显式说清「这一份是原子层」——现在补齐。
VALUE_FLAGS = ("--state-dir", "--kb-dir", "--atoms", "--expect-reject", "--kb-prefix",
               "--line", "--report", "--as-of")
BOOL_FLAGS = ("--as-atoms", "--as-doc", "--strict", "--allow-empty")


def bare_tokens():
    return G().bare_tokens()


def unknown_flags():
    """没见过的旗标一律点名，不能默默忽略（静默忽略 = 调用方以为自己在要求某个档位，实际上
    什么都没发生，那和假绿灯是一回事）。hook 档不调用这个：闸自己的问题不许拦住使用者的活。"""
    return G().unknown_flags()


def flag_present(name):
    return G().flag_present(name)


def flag_value(name):
    return G().flag_value(name)


def flag_values(name):
    return G().flag_values(name)


def resolve_mode():
    return G().resolve_mode(MODE_NAMES, "state", aliases=MODE_ALIASES, scan=True)


def positional():
    return G().positional(MODE_NAMES)


# ── prewrite：写盘前拦结构 + 拦「把计数改大」 ──
def mode_prewrite():
    payload = stdin_json()
    tool_input = payload.get("tool_input") or {}
    target = tool_input.get("file_path") or tool_input.get("path") or ""
    base = os.path.basename(str(target).replace("\\", "/"))

    if G().is_ledger_path(target):
        # 账本只由 count 模式（hooks 注册的那条命令）追加；模型能手写它，计数层就白搭了
        deny_reason("lj-proposal-skill 门禁：%s 是 hook 记账的旁路账本，不接受直接写入"
                    "（新增、改写、删行都不行）。%s" % (LEDGER_FILENAME, CHECK_KEYS_MSG))

    is_state = G().is_state_path(target)
    if not is_state and not is_gated_doc(target):
        hook_exit()                      # 不是本技能管的东西，别插一脚

    content = tool_input.get("content")
    if content is None and tool_input.get("old_string") is not None:
        if not os.path.isfile(target) or tool_input.get("old_string") not in read_file(target):
            hook_exit()                  # Edit 拼不出正文，不猜
        content = read_file(target).replace(tool_input["old_string"], tool_input.get("new_string") or "", 1)
    if content is None:
        hook_exit()

    counter_errs = []
    if is_state:
        try:
            doc = json.loads(content)
        except Exception as exc:
            errs = ["JSON 不可解析: %s" % exc]
        else:
            errs = state_errors(doc)
            # 计数层只拦一件事：把 state 里的镜像改得比旁路账本大。账本不可用时不判（fail-open），
            # 也绝不拦「检索计数没到阈值」——那会逼模型空跑一次没必要的检索来凑数。
            counter_errs = check_counter_inflation(doc)
    else:
        errs = [c.label for c in doc_checks(base, content) if c.cls == "struct" and not c.ok]
    if counter_errs and not errs:
        deny_reason("lj-proposal-skill 门禁：state-proposal.json 镜像与账本不符（把计数改大了），未写入。"
                    "问题：%s" % "；".join(counter_errs[:4]))
    if not errs:
        hook_exit()

    reason = ("lj-proposal-skill 门禁：%s 结构不合法，未写入。缺的小节/标记补齐即可，"
              "内容类（真实验证日期、量化退出阈值、占位符）不在这里拦——"
              "拿不到实时数据就按 SKILL.md 写成「【未核验·估算】」并给估算依据，"
              "不要为了让校验过而编日期或数字。问题：%s"
              % ("state-proposal.json" if is_state else base,
                 "；".join((counter_errs + errs)[:8])))
    deny_reason(reason)


def deny_reason(reason):
    G().deny(reason)


# ── count ≡ bash pretool（validate.sh:31-51）──
def mode_count():
    payload = stdin_json()
    tool_name = str(payload.get("tool_name") or "").strip("\r\n")
    tool_input = payload.get("tool_input") or {}
    hit = None
    if tool_name in SEARCH_TOOLS:                       # validate.sh:40
        hit = COUNT_SEARCH
    elif tool_name == "Bash":                            # validate.sh:41
        if ANYSEARCH_SUBSTR in str(tool_input.get("command") or "").replace("\r", ""):
            hit = COUNT_SEARCH
    elif tool_name == "Skill":                           # validate.sh:42
        if str(tool_input.get("skill") or "").replace("\r", "") == RADAR_SKILL_NAME:
            hit = COUNT_RADAR
    if not hit:
        hook_exit()

    path = state_path()                                  # validate.sh:26 无档案即放行
    if not os.path.isfile(path):
        hook_exit()
    try:
        doc = json.loads(read_file(path))
    except Exception:
        hook_exit()                                      # validate.sh:27 的 jq 失败也是放行
    if not isinstance(doc, dict) or doc.get("skill") != SKILL_NAME:
        hook_exit()                                      # validate.sh:28
    counts = doc.get("tool_call_counts")
    if not isinstance(counts, dict):
        counts = {}
    try:
        current = int(counts.get(hit) or 0)              # validate.sh:46  // 0
    except (TypeError, ValueError):
        current = 0
    # 先追加旁路账本（计数的权威存放处），state 里那个键只写成账本推导出的镜像值。
    # 账本写不动就退回老的 +1：闸自己出问题不许拦住使用者的活，也不许把事件丢掉。
    new_value = current + 1                              # validate.sh:47
    if ledger_append(hit, payload, doc):
        status, totals = ledger_summary()
        if status == "ok":
            new_value = totals[hit]["total"]
    counts[hit] = new_value
    doc["tool_call_counts"] = counts
    tmp = path + ".tmp"                                  # validate.sh:48 先写 tmp 再原子换
    with io.open(tmp, "w", encoding="utf-8") as fh:
        fh.write(json.dumps(doc, ensure_ascii=False, indent=2))
    os.replace(tmp, path)
    hook_exit()


# ── 显式模式公共出口（全量口径：结构 + 内容，与 validate.sh:112-262 一致）──
def emit_doc_report(target_label, checks):
    out_utf8()
    print("📋 validate: %s" % target_label)
    for c in checks:
        print(c.line())
    return any(not c.ok for c in checks)


def mode_doc():
    path = positional()
    if not path:
        out_utf8()
        print("用法: gate.py doc <文件路径>（≡ validate.sh:83 的「缺少文档路径」→ exit 2）")
        sys.exit(2)
    if not os.path.isfile(path):
        out_utf8()
        print("✘ 指定的文件不存在: %s" % path)             # bash 这里是 exit 2（validate.sh:84）
        sys.exit(1)
    checks = doc_checks(path, read_file(path), soe_ctx())
    failed = emit_doc_report(path, checks)
    sys.exit(1 if failed else 0)


def artifact_exists(project_dir, prefix):
    """SKILL.md「命名与自检」把 该前缀文件的存在性 交给 gate.py state 复核。
    发现口径与 validate.sh:90-92 一致（project_dir 及其下一层，前缀匹配 *.md）。"""
    return latest_match(project_dir, prefix) is not None


def state_artifact_errors(doc):
    """只在 state 自己宣称该步已完成时才判产物缺失——纯一致性核对，不要求模型补任何内容。
    未宣称完成就只报一行 info，不翻退出码（与 validate.sh:100 的放行同口径）。"""
    errs, info = [], []
    ck = doc.get("checkpoints_passed") if isinstance(doc, dict) else None
    ck = ck if isinstance(ck, list) else []
    pdir = (doc or {}).get("project_dir") or ""
    for marker, prefix, label in (("one_page_confirmed", ONE_PAGE_PREFIX, u"一页纸*.md"),
                                  ("report_generated", REPORT_PREFIX, u"立项提案报告*.md")):
        if marker not in ck:
            continue
        if not pdir:
            errs.append("checkpoints_passed 有 %s 但 project_dir 为空，无法核对 %s 是否落盘"
                        % (marker, label))
        elif not os.path.isdir(pdir):
            errs.append("checkpoints_passed 有 %s 但 project_dir 不存在：%s（%s 无从核对）"
                        % (marker, pdir, label))
        elif not artifact_exists(pdir, prefix):
            errs.append("checkpoints_passed 有 %s 但 %s 下找不到 %s" % (marker, pdir, label))
        else:
            info.append("产物 %s 已在 project_dir 落盘" % label)
    return errs, info


def mode_state():
    path = positional() or state_path()
    explicit = positional() is not None
    if not os.path.isfile(path):
        out_utf8()
        if explicit:
            print("✘ 指定的文件不存在: %s" % path)
            sys.exit(1)
        print("· 无状态档案 %s，未做校验（≡ validate.sh:26 放行）" % path)
        sys.exit(0)
    errs = []
    try:
        doc = json.loads(read_file(path))
    except Exception as exc:
        errs = ["JSON 不可解析: %s" % exc]
        doc = None
    else:
        errs = state_errors(doc)
    art_errs, art_info = ([], [])
    if isinstance(doc, dict):
        art_errs, art_info = state_artifact_errors(doc)
    out_utf8()
    print("✔ state: %s" % os.path.basename(path))
    counter_status, counter_totals, counter_values = ("absent", {}, {})
    if isinstance(doc, dict):
        counter_status, counter_totals, counter_values = judgement_counts(doc)
        print("✔ 计数: search=%s | %s=%s" % (counter_values.get(COUNT_SEARCH),
                                          COUNT_RADAR, counter_values.get(COUNT_RADAR)))
        print("· 计数来源: %s" % counter_source(counter_status))
        if counter_status == "unreadable":
            print("· %s 里有读不懂的行 → 计数层本次不判（fail-open），阈值按 state 镜像走"
                  % LEDGER_FILENAME)
        for key, mirror, led, direction in mirror_mismatches(doc, counter_status, counter_totals):
            if direction == "inflated":
                errs.append("%s —— 以账本为准。%s" % (counter_note(key, mirror, led), CHECK_KEYS_MSG))
            else:
                # 允许的方向（重新初始化 / 换机器只拷了 state）：只点名，不判失败
                print("· %s —— 镜像比账本小，按账本读；要改镜像就对齐账本，不要把数字改大"
                      % counter_note(key, mirror, led))
    for w in phase3_warnings(doc):                        # 内容口径类：只提醒
        print("⚠️ %s" % w)
    if isinstance(doc, dict):                             # 国企判定联动：state 里读到的是什么口径
        soe_mode, soe_reason = soe_ctx(doc)
        if soe_mode == "yes":
            print("✔ 国企联动：激活（%s）— doc/scan 会按国企口径复查 政治账+经济账 与 B1-B5" % soe_reason)
        elif soe_mode == "no":
            print("· 国企联动：判定非国企（%s）— 双账与 B1-B5 不强制" % soe_reason)
        elif soe_mode == "invalid":
            print("· 国企联动：取值不合法（见下方报错）")
        else:
            print("· 国企联动：不判（%s）" % soe_reason)
    for s in art_info:
        print("✔ %s" % s)
    if not art_info and not art_errs:
        print("· 产物存在性：状态还没宣称任何一步已完成，无可核对项（%s）"
              % ((doc or {}).get("project_dir") or "project_dir 未设置"))
    for e in errs + art_errs:
        print("✘ %s" % e)
    if errs or art_errs:
        print("✘ 存在校验失败")
        sys.exit(1)
    print("✔ %s 结构校验通过" % os.path.basename(path))
    sys.exit(0)


def latest_match(project_dir, prefix):
    """≡ validate.sh:91-92  find -maxdepth 2 -type f -name '<前缀>*.md' 按 mtime 取最新一份。"""
    best, best_mtime = None, -1.0
    root = project_dir
    try:
        entries = []
        for name in os.listdir(root):
            p = os.path.join(root, name)
            if os.path.isfile(p) and name.startswith(prefix) and name.endswith(".md"):
                entries.append(p)
            elif os.path.isdir(p):                        # -maxdepth 2：再下一层
                for sub in os.listdir(p):
                    sp = os.path.join(p, sub)
                    if os.path.isfile(sp) and sub.startswith(prefix) and sub.endswith(".md"):
                        entries.append(sp)
    except OSError:
        return None
    for p in entries:
        try:
            m = os.path.getmtime(p)
        except OSError:
            continue
        if m > best_mtime:
            best, best_mtime = p, m
    return best


def mode_scan():
    """≡ validate.sh:86-95（产物发现）+ 112-262（全量校验）。给教练显式跑，不配 hook：
    它跑的是全量口径，含内容类，拿它当闸门就会逼模型编数字。"""
    path = positional() or state_path()
    if not os.path.isfile(path):
        out_utf8()
        if positional() is not None:
            print("✘ 指定的文件不存在: %s" % path)
            sys.exit(1)
        print("· 无状态档案 %s，没有可扫的 project_dir（≡ validate.sh:26 放行）" % path)
        sys.exit(0)
    try:
        doc = json.loads(read_file(path))
    except Exception:
        out_utf8()
        print("· 状态档案不可解析，跳过产物扫描（≡ validate.sh:27 放行）")
        sys.exit(0)
    project_dir = (doc or {}).get("project_dir") or ""
    targets = []
    if project_dir and os.path.isdir(project_dir):
        for prefix in (ONE_PAGE_PREFIX, REPORT_PREFIX):   # validate.sh:90
            f = latest_match(project_dir, prefix)
            if f:
                targets.append(f)
    if not targets:
        out_utf8()
        print("· project_dir 下没有 一页纸*.md / 立项提案报告*.md，未做校验（≡ validate.sh:100 放行）")
        sys.exit(0)
    failed = False
    soe = soe_ctx(doc)
    for t in targets:
        failed = emit_doc_report(t, doc_checks(t, read_file(t), soe)) or failed
    if failed:
        print("⚠️ 提醒: gate.py state 会另报 phase-3 的雷达/搜索计数缺失（validate.sh:53-77 的口径）。")
    sys.exit(1 if failed else 0)


def usage():
    out_utf8()
    print("用法: gate.py prewrite | count | state [路径] | doc <路径> | scan | atoms [输入] [旗标]")
    print("      bash 模式名映射: pretool->count, posttool->prewrite(结构)+state(提醒)+scan(产物)")
    print("      atoms 是显式模式（validate.sh 没有对应、也不挂 hook）：判据在 lj-skills/scripts/atoms_check.py，"
          "本文件只做接线。")
    print("      atoms 的输入档位：位置参数是 .jsonl 就按「原子层」校（进 validate()），是别的文件就按「对外产物」")
    print("      校引用回指；要明说就加 --as-atoms / --as-doc。--atoms <file.jsonl>（可重复）显式指定原子层文件，")
    print("      --kb-dir <目录> 换原子层目录，--kb-prefix <前缀> 换文件名前缀，--line <档位> 换判定档，")
    print("      --expect-reject <目录> 顺手跑坏样本自检。没见过的旗标会报错退出 2，不会静默忽略。")
    print("      atoms 还认 --strict（旧格式 atoms-1 条目也判失败）与 --as-of YYYY-MM-DD（显式给日期才算过期），")
    print("      --allow-empty 只对空层放行（hook 档用法，会打印提醒）。--report 在本模式不存在：报告只由")
    print("      lj-skills/scripts/atoms_check.py --report 一处出，这里收下不办就是假绿灯。")


# ───────────────────────── 原子层复核：gate.py atoms ─────────────────────────
# 接线模式，不是第二份校验器：三种拒绝（缺字段 / 逐字回指不到 / 把单方记载讲成行业普遍）
# 的判据只写在 lj-skills/scripts/atoms_check.py 一处，本文件不复制任何判定规则。
# 为什么要共用：industry 那条线的校验器（lj-industry-skill/scripts/validate_atoms.py）与本模块
# 是同一套判据的两份实现，历史上 bash/python 两侧就是这么各自演化的——所以这里既不另立判据，
# 也不复制一份，只 import；并留了 atoms_check.py --cross-check 当防漂移的对照。
# 载入不到共用模块时一律 rc=1 明说「拿不到结论不等于通过」，绝不静默放行。

ATOMS_REL_PATHS = ("lj-skills/scripts/atoms_check.py",)          # 套件里的唯一一份
# 本技能走 atoms_check.LINE_PROFILES 的哪一档。必填字段 / 编号形状 / 原子层目录 / 文件名前缀 /
# 词表 / 报错文案里的示例编号都由那一份档位表给（判据只在 atoms_check.py 一处定义，这里不复制），
# 所以本文件以前那几个 ATOM_FILE_PREFIX / ATOM_EXAMPLE_ID / ATOM_CASE_* 常量已经删掉了。
ATOM_LINE = "proposal"
AS_OF_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
# 这一档 atoms 模式不落报告文件：报告由 lj-skills/scripts/atoms_check.py --report 一处出
# （本文件是接线层，不复制它的报告器）。列在这里的旗标会被显式拒绝而不是「收下后什么都不做」——
# 收了不办和静默忽略是一回事：调用方以为自己在要求某个档位，实际上没发生，那就是一块假绿灯。
ATOMS_UNSUPPORTED = ("--report",)


def atoms_check_path():
    """定位共用校验器：环境变量 LJ_ATOMS_CHECK > 兄弟目录 lj-skills > 三个常见安装根目录。"""
    env = os.environ.get("LJ_ATOMS_CHECK")
    if env and os.path.isfile(env):
        return env
    here = os.path.dirname(os.path.abspath(__file__))
    suite = os.path.dirname(os.path.dirname(here))
    for rel in ATOMS_REL_PATHS:
        cand = os.path.normpath(os.path.join(suite, rel))
        if os.path.isfile(cand):
            return cand
    for root in (os.path.join(os.path.expanduser("~"), ".agents", "skills"), os.path.join(os.path.expanduser("~"), ".qoder", "skills"), os.path.join(os.path.expanduser("~"), ".claude", "skills"), os.path.join(".agents", "skills"), os.path.join(".qoder", "skills")):
        for rel in ATOMS_REL_PATHS:
            cand = os.path.normpath(os.path.join(root, rel))
            if os.path.isfile(cand):
                return cand
    return None


def load_atoms_check():
    import importlib.util
    path = atoms_check_path()
    if not path:
        out_utf8()
        print(u"✘ 载不到原子层判据文件 lj-skills/scripts/atoms_check.py（在 %s 下没找到）——"
              u"这条复核做不了，不等于通过" % SKILL_DIR)
        sys.exit(1)
    try:
        spec = importlib.util.spec_from_file_location("lj_atoms_check", path)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
    except Exception as exc:
        out_utf8()
        print(u"✘ 原子层判据 %s 载入失败（%s: %s）—— 不等于通过"
              % (path, type(exc).__name__, exc))
        sys.exit(1)
    for needed in ("validate", "atom_files", "load_atom_index", "check_cited_lines", "count_by_class",
                   "get_profile", "line_for_skill_dir", "run_fixtures"):
        if not hasattr(module, needed):
            out_utf8()
            print(u"✘ 原子层判据 %s 里没有 %s()——两边形状已经对不上，别当成通过"
                  % (os.path.basename(path), needed))
            sys.exit(1)
    return module, path


def kb_dir_arg(default=None):
    return flag_value("--kb-dir") or default


def resolve_line(va):
    """档位：--line 显式指定优先，否则用本技能声明的那一档（ATOM_LINE）。"""
    want = flag_value("--line")
    if want and want != "auto":
        return want
    return va.line_for_skill_dir(SKILL_DIR) or ATOM_LINE


def atoms_input_kind(pos):
    """位置参数到底是「原子层」还是「对外产物」——这一步是本轮补的核心洞。
    以前不管来的是什么一律当产物送进 check_cited_lines()，于是 `gate.py atoms <atoms.jsonl>`
    拿真原子层去跑产物侧词表，每条 expire_if 里自写的「不可讲成行业平均」都被判成违规断言，
    而那份真数据从头到尾没进过 validate()。现在：.jsonl = 原子层，其余 = 产物；
    --as-atoms / --as-doc 显式覆盖，两个同时给算用法错（别靠猜）。"""
    as_atoms, as_doc = flag_present("--as-atoms"), flag_present("--as-doc")
    if as_atoms and as_doc:
        out_utf8()
        print("✘ --as-atoms 与 --as-doc 不能同时给：一次只验一种输入。")
        usage()
        sys.exit(2)
    if as_atoms:
        return "atoms"
    if as_doc:
        return "doc"
    if not pos:
        return None
    base = str(pos).replace("\\", "/").rstrip("/").lower()
    return "atoms" if base.endswith(".jsonl") else "doc"


def mode_atoms():
    va, va_path = load_atoms_check()
    out_utf8()
    ignored = [f for f in ATOMS_UNSUPPORTED if flag_present(f)]
    if ignored:
        print(u"✘ gate.py atoms 这一模式不接受 %s —— 它不落报告（收下不办等于骗你说已经落了）。"
              u"要 UTF-8 报告请用：python lj-skills/scripts/atoms_check.py --skill-dir lj-proposal-skill "
              u"--report <路径>" % u" ".join(ignored))
        sys.exit(2)
    as_of = flag_value("--as-of")
    if as_of and not AS_OF_RE.match(as_of):
        print(u"✘ --as-of 要写成 YYYY-MM-DD（这是显式给「已过复核日」用的日期，不给就不按今天判）：%s" % as_of)
        sys.exit(2)
    line = resolve_line(va)
    try:
        prof = va.get_profile(line)
    except Exception as exc:
        print(u"✘ --line %r 不是已知档位（%s）：%s" % (line, u"/".join(sorted(va.LINE_PROFILES)), exc))
        sys.exit(2)
    kb_directory = os.path.abspath(kb_dir_arg(os.path.join(SKILL_DIR, prof["kb_dir_rel"])))
    kb_prefix = flag_value("--kb-prefix")
    kb_prefix = prof["kb_prefix"] if kb_prefix is None else kb_prefix
    named = list(flag_values("--atoms"))
    pos = positional()
    kind = atoms_input_kind(pos)
    if kind == "atoms" and pos and pos not in named:
        named.append(pos)
    if flag_present("--as-doc") and not pos:
        print(u"✘ --as-doc 要求点名一份产物（它没有默认值，缺参数不猜）")
        usage()
        sys.exit(2)
    if kind == "doc" and pos and not os.path.isfile(pos):
        print(u"✘ 指定的产物文件不存在：%s" % pos)
        sys.exit(1)

    print(u"✔ 判据来源：%s" % va_path)
    print(u"✔ 档位：%s ｜ 原子层目录：%s ｜ 文件前缀：%s ｜ 编号形状：%s"
          % (prof["label"], kb_directory, kb_prefix or u"（不限）",
             prof["id_shape"] or u"不判（id_re=None）"))

    layer_files = named if named else va.atom_files(kb_directory, kb_prefix)
    if not layer_files:
        print(u"✘ 原子层是空的：找不到 %s/%s*.jsonl" % (kb_directory, kb_prefix or u""))
        sys.exit(1)
    material_cache = {}
    allow_empty = flag_present("--allow-empty")
    errors, notes, legacy, _loaded = va.validate(layer_files, SKILL_DIR, profile=line,
                                                 material_cache=material_cache,
                                                 strict_legacy=flag_present("--strict"),
                                                 as_of=as_of, allow_empty=allow_empty)
    counts = va.count_by_class(errors)
    print(u"✔ 原子层：%d 个文件（另有 %d 条旧格式只登记）%s"
          % (len(layer_files), len(legacy),
             u"（位置参数按 .jsonl 认成原子层，走 validate()）" if kind == "atoms" else u""))
    if allow_empty:
        print(u"⚠ --allow-empty：这一层一条可读条目都没有也算放行 —— 那是 hook 路径的纪律"
              u"（闸自己没料不许反过来拦住使用者的活），显式复核请去掉这个旗标")
    if flag_present("--strict"):
        print(u"⚠ --strict：旧格式（atoms-1）条目这次按失败判，登记 %d 条" % len(legacy))
    for e in errors:
        print(u"✘ 原子层自身不合格 [%s] %s：%s" % (e.get(u"id"), e[u"class"], e[u"msg"]))
    for n in notes:
        print(u"· %s" % n)

    fixture_lines, fixture_failures = ([], [])
    fix_dir = flag_value("--expect-reject")
    if fix_dir:
        fixture_lines, fixture_failures = va.run_fixtures(fix_dir, SKILL_DIR, False,
                                                         material_cache, profile=line)
        for fl in fixture_lines:
            print(u"· %s" % fl)
        for ff in fixture_failures:
            print(u"✘ 坏样本没按预期被拒：%s" % ff)
        if not fixture_failures:
            print(u"✔ 坏样本自检：%d 个 bad_*.jsonl 都撞上了自己名字里写着的拒绝类别" % len(fixture_lines))

    if errors or fixture_failures:
        print(u"✘ 原子层校验未通过（缺字段 %d、取值非法 %d、逐字回指失败 %d、基准判定 %d、账目/编号 %d、空层 %d）"
              % (counts.get(u"MISSING_FIELD", 0), counts.get(u"BAD_ENUM", 0),
                 counts.get(u"VERBATIM", 0), counts.get(u"BENCHMARK", 0),
                 counts.get(u"BOOKKEEPING", 0), counts.get(u"EMPTY_LAYER", 0)))
        sys.exit(3 if fixture_failures and not errors else 1)
    print(u"✔ 原子层校验通过（必填字段齐、每条效果句能在素材层逐字找到、没有把单方记载讲成行业普遍、"
          u"编号合形状、这一层不是空的）")

    if kind != "doc":
        if not pos:
            print(u"· 没点名产物，只校了原子层本身。要复核一份对外产物的回指："
                  u"gate.py atoms <产物.md>（或 --as-doc <产物.md>）")
        sys.exit(0)

    index, unreadable = va.load_atom_index(kb_directory, kb_prefix, paths=named or None)
    if unreadable:
        for u in unreadable:
            print(u"✘ 原子层里有读不懂的行：%s" % u)
    cite_errors, cite_notes, cited = va.check_cited_lines(
        read_file(pos), index, SKILL_DIR, profile=line)
    print(u"✔ 产物 %s：引用到 %d 条原子%s"
          % (os.path.basename(pos), len(cited),
             u"（%s）" % u"、".join(sorted(cited)) if cited else u"（没引用同行案例）"))
    for n in cite_notes:
        print(u"%s" % n)
    for e in cite_errors:
        print(u"✘ %s" % e)
    if cite_errors or unreadable:
        print(u"✘ 存在校验失败（产物 %d 项）" % (len(cite_errors) + len(unreadable)))
        sys.exit(1)
    print(u"✔ 回指校验通过：给的每条同行对标/公告事实都能回指到原子层里的某一条")
    sys.exit(0)


MODE_ALIASES = {"pretool": "count"}          # bash 模式名兼容：pretool ≡ count


def _kind(name, default):
    return getattr(GK, name, default) if GK else default


# 档位决定退出码，不认模式名：hook 档异常静默放行，显式档必须给结论。
MODE_KINDS = {"prewrite": _kind("HOOK", "hook"),
              "count": _kind("HOOK", "hook"),
              "pretool": _kind("HOOK", "hook"),
              "state": _kind("EXPLICIT", "explicit"),
              "doc": _kind("EXPLICIT", "explicit"),
              "scan": _kind("EXPLICIT", "explicit"),
              "atoms": _kind("EXPLICIT", "explicit"),
              "posttool": _kind("EXPLICIT", "explicit")}
# 老 main 只对这四档查拼错的旗标（posttool 走的是「打印说明 + rc2」那条死路，照旧）
REJECT_UNKNOWN_IN = ("state", "doc", "scan", "atoms")


def mode_posttool_note():
    out_utf8()
    print("gate.py: bash 的 posttool 不做成 hook 了——结构部分进 prewrite（写盘前拦），"
          "计数提醒进 state，产物扫描进 scan。请显式跑: gate.py state && gate.py scan")
    sys.exit(2)


def gatekit_missing_exit():
    """载不到内核时的出口。这段一律不许碰内核（内核正是缺的那个），所以只用 stdlib 自己判档、
    自己写流——实测踩过的坑：以前这里调 out_utf8()/resolve_mode()，那两个都要 G()，
    于是「载不到内核」变成 AttributeError 回溯，hook 档还拿到 rc=1，闸自己坏了反而拦住院子的活。
    分档：hook 档放行（rc=0，说明写 stderr，绝不往 hook 的 stdout 上印非 JSON）；
          显式档按「没校成」给 rc=1（说明写 stdout，与其余显式输出同一路）。"""
    hook_like = any(t in ("prewrite", "count", "pretool") for t in sys.argv[1:])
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
        _run_query_cli("proposal", sys.argv[2:])
    if GK is None:
        gatekit_missing_exit()
    G().run(
        handlers={"prewrite": mode_prewrite, "count": mode_count,
                  "pretool": mode_count, "state": mode_state, "doc": mode_doc,
                  "scan": mode_scan, "atoms": mode_atoms,
                  "posttool": mode_posttool_note},
        kinds=MODE_KINDS, mode_names=MODE_NAMES, default_mode="state",
        aliases=MODE_ALIASES, scan=True, usage=lambda stream: usage(),
        usage_stream="stdout", usage_rc=2, reject_unknown=REJECT_UNKNOWN_IN,
        exc_msg=lambda mode, exc: (
            u"✘ 原子层复核无法完成（%s: %s）—— 拿不到结论不等于通过"
            % (type(exc).__name__, exc)) if mode == "atoms" else (
            u"✘ %s 校验无法完成（%s: %s）—— 拿不到结论不等于通过"
            % (mode, type(exc).__name__, exc)))


if __name__ == "__main__":
    main()
