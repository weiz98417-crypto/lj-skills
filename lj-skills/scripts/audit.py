#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""audit.py — 一条命令跑完全套体检，并把「检查器自己没看到东西」也算成问题。

为什么要这么一层（2026-10-13/14 这一轮的真实教训）：这次改动里出现的假绿灯，没有一处是「判定写错」，
全是「检查器什么都没查却报了绿」——gatekit 的自检里 24 格在比一个 lambda 的真假；对拍因为迁移脚本
没落盘而拿基线自己比自己，报「74/74 一致」；接线探针 ROOT 少退一层，六条线全 SKIP 却打印
「all wiring checks PASS」。同一个形状会反复出现，所以把它写成一条机械规则：

    每个检查器必须报出自己**看了多少东西**（coverage）。coverage=0 的绿不算绿，直接判问题。

用法:
  python lj-skills/scripts/audit.py                 # 全套（不联网）
  python lj-skills/scripts/audit.py --quick         # 只跑秒级项（结构/eval/内核自检/接线）
  python lj-skills/scripts/audit.py --links         # 加上出处回访（要联网，默认跳过）
  python lj-skills/scripts/audit.py --deep          # 加上变异电池/对拍/国企口径逐格（几分钟）
  python lj-skills/scripts/audit.py --report-dir DIR
  python lj-skills/scripts/audit.py --selfcheck     # 只测本文件的判读规则（18 条用例）
退出码: 0 全绿 / 1 有问题项 / 2 用法错、跑不起来、或一项都没真跑（全 SKIP 不算绿）

对拍、变异电池、打包核对这几项只在套件源目录跑得动（交付包里没有 *-workspace 目录）。
它们标了 dev_only：脚本不在就点名 SKIP，绝不静消失；若所有项都 SKIP，末行是 NO-TEETH 且退出码 2。
"""

import argparse
import io
import json
import os
import re
import subprocess
import sys
import time

_HERE = os.path.dirname(os.path.abspath(__file__))
if _HERE not in sys.path:
    sys.path.insert(0, _HERE)
from pathutil import safe_relpath        # 打印路径不许把跑完的体检弄崩（ADR 0002 的同类坑）


def _ground_archives(line_name):
    """这条线的抓取存档（相对套件根 + 用户级可复现本地存档目录）。"""
    import lines_registry
    try:
        entry = lines_registry.load_lines(_HERE)["lines"].get(line_name) or {}
        ground = entry.get("ground") or {}
        paths = list(ground.get("archives") or [])
        env_g = (os.environ.get("LJ_GROUNDING_DIR") or "").strip()
        user_root = os.path.abspath(env_g) if env_g else os.path.join(
            os.path.expanduser("~"), ".lj-skills", "grounding-archives"
        )
        paths.append(os.path.join(user_root, line_name))
        return paths
    except lines_registry.LinesRegistryError as exc:
        sys.stdout.write("LINES-REGISTRY-REJECTED %s\n" % ascii(str(exc)[:200]))
        raise

HERE = os.path.dirname(os.path.abspath(__file__))          # …/lj-skills/scripts
SUITE = os.path.dirname(os.path.dirname(HERE))             # 套件根（少退一层就会全场 FAIL，实测踩过）
if not os.path.isdir(os.path.join(SUITE, "lj-skills")):
    sys.stderr.write("RUNNER-ERROR: 套件根解析错了：%s\n" % SUITE)
    sys.exit(2)
# atoms_check 管的是 atoms-2 那层（字段齐不齐 + 效果句逐字回指到素材层）。
# career 的引用层不用那套字段（它按 cite=[行号,起,止] 回指），由自己的 gate.py atoms 管，
# 所以它出现在 GROUND/GATE 组而不是这里 —— 拿 atoms_check 跑它会得到「legacy=334、全 0」，
# 那是一张什么都没查的绿表。
ATOM_SKILLS = ["lj-efficiency-skill", "lj-industry-skill", "lj-proposal-skill"]
# 按线分档的原子层下限：industry/proposal 为案例与采购公告库，维持 200；
# efficiency 已于 v2.14.6 做快慢变量分家（202 条快变价格/额度退役迁至 stack_sync.py），
# v2.15.0 落地复核后保留 22 条可逐字核验的活跃条目，设 20 条防误截断下限。
ATOM_FLOOR = 200
ATOM_FLOORS = {
    "lj-efficiency-skill": 20,
    "lj-industry-skill": 200,
    "lj-proposal-skill": 200,
}
# 出处回访的读数下限：去重后的 URL 数远低于原子数（多条原子共用一页），
# 这一档只挡「一条都没打却报绿」，不冒充规模承诺。
LINK_FLOOR = 20
CITE_LAYERS = [("lj-career-skill 引用层", ["lj-career-skill/scripts/gate.py", "atoms",
                                          "--references", "lj-career-skill/references"], 1850)]
GROUND_SKILLS = ["proposal", "efficiency", "industry"]
GATES = ["lj-efficiency-skill", "lj-industry-skill", "lj-product-skill", "lj-proposal-skill",
         "lj-career-skill", "lj-tech-radar"]

# 每个检查器要报「自己看了多少东西」。规则：coverage=0 或没报数 = 不算绿。
# 计数一律从该行**权威字段**取（不是全场取最大值）：早先按最大值猜，
# 305 条原子的层被报成 coverage=1，267 条断言被报成 80 —— 那种数字看着像证据，其实是猜的。
COVERAGE_FIELDS = [
    r"atoms=(\d+)",                         # 原子层 / 落地铁证
    r"assertions=(\d+)", r"checks=(\d+)", r"cases=(\d+)",
    r"probed: (\d+)", r"pairs=(\d+)", r"links=(\d+)", r"files=(\d+)",
    r"killed=(\d+)/(\d+)", r"docs=(\d+)", r"cells=(\d+)", r"urls=(\d+)",
]
COVERAGE_CN_FIELDS = [
    # 有些检查器只在中文行文里报数（career 的引用层：「核了 1833 个 cite 指针」）
    r"核了 (\d+) 个", r"读入 (\d+) 条",
    # build-plugin verify：「包内自核 226 个文件，与源目录逐哈希比对 222 个」
    r"包内自核 (\d+) 个文件",
    # data_sources selfcheck：「selfcheck: 12 项通过 / 0 项失败（offline）」
    r"selfcheck:\s*(\d+)\s*项通过",
]

COVERAGE_SUM_FIELDS = [
    # 多行输出：把同一字段逐行加起来（eval_consistency 每个技能一行 assertions=N）
    ("assertions", r"assertions=(\d+)"),
    ("checks", r"\] checks=(\d+)"),
    ("files", r"files=(\d+)"),
    ("atoms", r"atoms=(\d+)"),
]


def coverage_of(text):
    best = None
    for pat in COVERAGE_FIELDS:
        for m in re.finditer(pat, text):
            vals = [int(g) for g in m.groups() if g and g.isdigit()]
            val = max(vals) if vals else 0
            if best is None or val > best:
                best = val
    # 逐行累加更准的场景：取「最大值」与「累加值」里较大的那个（同一字段重复出现时）
    for pat in COVERAGE_CN_FIELDS:
        for m in re.finditer(pat, text):
            val = int(m.group(1))
            if best is None or val > best:
                best = val
    for _name, pat in COVERAGE_SUM_FIELDS:
        total = sum(int(m.group(1)) for m in re.finditer(pat, text))
        if total and (best is None or total > best):
            best = total
    return best


def run(cmd, cwd=SUITE, timeout=900):
    env = dict(os.environ)
    env["PYTHONIOENCODING"] = "utf-8"
    for noise in ("LJ_GATEKIT", "LJ_STATE_DIR", "LJ_ATOMS_CHECK"):
        env.pop(noise, None)
    try:
        proc = subprocess.run(cmd, cwd=cwd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                              env=env, timeout=timeout)
        return proc.returncode, proc.stdout.decode("utf-8", "replace")
    except Exception as exc:
        return 99, "RUNNER-ERROR %s: %s\n" % (type(exc).__name__, exc)


class Check(object):
    def __init__(self, name, cmd, group="core", needs_net=False, deep=False,
                 min_coverage=1, note="", dev_only=False, requires=(), requires_any=()):
        self.name, self.cmd = name, cmd
        self.group, self.needs_net, self.deep = group, needs_net, deep
        self.min_coverage, self.note = min_coverage, note
        # dev_only = 只有套件源目录才跑得动的检查（对拍、变异电池、接线探针）。交付包里没有
        # 那些工作区目录，跑不了；这类项缺失时判 SKIP 并点名，但绝不能算进「绿」。
        self.dev_only = dev_only
        # requires / requires_any = 这一行**要读的输入**。脚本在不在是一回事，能不能判是另一回事：
        # eval_consistency 随包发出去了，可包里根本没有 evals.json，跑它只会得到一句「找不到东西」。
        # 那种红不是内容坏了，是环境不成立，必须和 FAIL 分开记（ADR 0002）。
        self.requires = list(requires)
        self.requires_any = list(requires_any)
        self.rc = None
        self.out = u""
        self.verdict = "SKIP"
        self.coverage = None

    def script(self):
        return self.cmd[1] if len(self.cmd) > 1 else ""

    def script_missing(self):
        path = self.script()
        if not path.endswith(".py"):
            return False
        return not os.path.isfile(os.path.join(SUITE, path))

    def missing_inputs(self):
        """返回这一行缺哪些输入（相对套件根的路径）。全缺才算缺，requires_any 只要有一个在就行。"""
        missing = [p for p in self.requires
                   if not os.path.exists(os.path.join(SUITE, p))]
        if self.requires_any:
            present = [p for p in self.requires_any
                       if os.path.exists(os.path.join(SUITE, p))]
            if not present:
                missing.append(u"（以下任一）" + u"、".join(self.requires_any))
        return missing

    def execute(self):
        self.rc, self.out = run(self.cmd)
        tail = u"\n".join(self.out.splitlines()[-3:])
        self.coverage = coverage_of(self.out)
        self.verdict = verdict_of(self.rc, self.coverage, self.min_coverage)
        return tail


def coverage_warning_needed(ran, total):
    """真正跑起来的行数不足一半时，`problems=0` 的含金量必须被说出来。
    按「跑了几行」判而不是按「几行不适用」判：交付包里 8 行不适用 + 3 行跳过，
    只剩 7/18 成立——那句「过半不成立」要是只看 not_shipped，这一张半空表就正好躲过去。
    单独成函数是为了能被自检与变异电池碰到；写在打印语句里就永远没人测它。"""
    return total > 0 and ran * 2 < total


def verdict_of(rc, coverage, min_coverage, missing_inputs=()):
    """判读规则单独成函数，好让自检能直接测它 —— 早先这两格测的是自检里现写的小 lambda，
    production 代码一行没碰到，报绿也只证明 lambda 会转弯。"""
    if missing_inputs:
        # 排在 rc 之前：输入不成立时那个非零退出码不说明被检对象有任何问题
        return "NOT-SHIPPED"
    if rc != 0:
        return "FAIL"
    if coverage is None:
        # 没报数就是没证据说自己查过东西 —— 宁可判问题，也不给「跑了但看不见跑了什么」放行
        return "NO-COVERAGE"
    if coverage < min_coverage:
        return "VACUOUS"
    return "PASS"


def _selfcheck():
    """自检的对象是 audit 自己的判读规则，不是被检对象：
    coverage=0、没报数、以及「按场上最大数字猜出来的 coverage」这三种假绿灯都必须被抓住。
    曾经真漏过一次：305 条原子的层被报成 coverage=1 而判 PASS，因为计数取的是全场最大数字。
    两条 canary 先看：明知为假的用例要是没进 fails，后面所有绿都不作数。"""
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
    case("__canary2__", lambda: False)
    if "__canary__" not in fails or "__canary2__" not in fails:
        # 中止也要报出 misses：变异电池只认「带着判据退出」为抓到，光崩不算（崩了可能是编译不过）
        print("INSTRUMENT-VACUOUS: case() 判不出明知为假的用例，后面所有绿都不作数")
        print("[audit-selfcheck] checks=%d misses=1" % counted[0])
        return 1
    fails = [f for f in fails if not f.startswith("__canary")]

    # 1) coverage 只认权威字段，不被无关大数字带高
    case("atoms=305 认得出来", lambda: coverage_of("line=x atoms=305 targets=305") == 305)
    case("无关大数字不算 coverage", lambda: coverage_of(
        u"· 报告写了 123456 字节\nSUMMARY atoms=305") == 305)
    case("完全没有权威字段 → None", lambda: coverage_of(u"一切正常，没问题") is None)
    case("多行 assertions 累加", lambda: coverage_of(
        "a assertions=44\nb assertions=40") == 84)
    case("中文报数也认", lambda: coverage_of(u"· 核了 1833 个 cite 指针") == 1833)
    case("打包核对的中文读数也认", lambda: coverage_of(
        u"✔ qoder/lj-skills：包内自核 226 个文件，与源目录逐哈希比对 222 个（不一致 0）") == 226)
    case("STALE docs 认得出来", lambda: coverage_of("STALE line='x' docs=305") == 305)
    case("killed=25/40 取分母（跑了几十个变异体，不是抓到了几个）",
         lambda: coverage_of("MUTATION killed=25/40 survived=15") == 40)
    case("SOE cells 认得出来", lambda: coverage_of("SOE-CROSSCHECK cells=92 problems=0") == 92)
    case("回访 urls 认得出来", lambda: coverage_of(
        u"LIVENESS urls=178 probed=0 cached=178 bad=0 codes=\"{'200': 178}\"") == 178)
    case("只有 0 也算 0（不是 None）", lambda: coverage_of("atoms=0 targets=0") == 0)

    # 2) 判读规则走的是 production 函数，不是自检里现写的 lambda
    case("rc 非零 → FAIL", lambda: verdict_of(1, 305, 1) == "FAIL")
    case("rc 非零即使报了数也 FAIL", lambda: verdict_of(2, None, 1) == "FAIL")
    case("没报数 → NO-COVERAGE", lambda: verdict_of(0, None, 1) == "NO-COVERAGE")
    case("报数低于下限 → VACUOUS", lambda: verdict_of(0, 3, 10) == "VACUOUS")
    case("报数够 → PASS", lambda: verdict_of(0, 10, 10) == "PASS")
    case("coverage=0 不能算绿", lambda: verdict_of(0, 0, 1) == "VACUOUS")

    # 2b) 「不适用」这一档：输入不成立时，那个非零退出码不说明被检对象坏了（ADR 0002）
    case("缺输入 → NOT-SHIPPED，且排在 rc 之前",
         lambda: verdict_of(2, None, 1, ["lj-x/evals"]) == "NOT-SHIPPED")
    case("输入齐备时不改原判", lambda: verdict_of(0, 305, 200, []) == "PASS")
    case("requires 缺一项就点名", lambda: Check(
        "z", [sys.executable, "x.py"], requires=["no-such-dir/evals.json"]
    ).missing_inputs() == ["no-such-dir/evals.json"])
    case("requires_any 有一个在就不算缺", lambda: Check(
        "z", [sys.executable, "x.py"],
        requires_any=["lj-skills/scripts/audit.py", "no-such-dir/x.json"]
    ).missing_inputs() == [])
    case("requires_any 全不在才算缺", lambda: len(Check(
        "z", [sys.executable, "x.py"], requires_any=["no-a/x.json", "no-b/x.json"]
    ).missing_inputs()) == 1)
    # 2c) 「什么时候该开口说覆盖率」也得能被测到（写在打印语句里就永远没人碰）
    case("实跑不足一半时要说", lambda: coverage_warning_needed(7, 18) is True)
    case("实跑刚好一半时不说（过半才算）", lambda: coverage_warning_needed(9, 18) is False)
    case("全跑完不说", lambda: coverage_warning_needed(18, 18) is False)
    case("总行数为 0 时不靠这句（走 NO-TEETH）", lambda: coverage_warning_needed(0, 0) is False)

    # 3) 打包成 Check 后走 execute 的同一条路（verdict 不许两份实现）
    c = Check("x", [sys.executable, "--version"])
    c.rc, c.out = 0, u"nothing counted here"
    c.coverage = coverage_of(c.out)
    case("Check 组装出的 verdict 与规则一致", lambda: (
        verdict_of(c.rc, c.coverage, c.min_coverage) == "NO-COVERAGE"))

    # 4) dev_only 项的脚本缺失要能被认出来（交付包里没有工作区目录）
    case("缺脚本能认出来", lambda: Check(
        "z", [sys.executable, "no-such-workspace/nope.py"]).script_missing() is True)
    case("包内脚本不该误判为缺失", lambda: Check(
        "z", [sys.executable, "lj-skills/scripts/audit.py"]).script_missing() is False)

    # 条数从实跑计数来，不写死：写死的数字改了一版就对不上，对不上又没人发现。
    # 这里走 fails 而不是直接退出 —— 电池只认「报了 misses」为抓到，崩掉不算。
    if counted[0] < 15:
        fails.append(u"自检项只有 %d 条，判读规则没被覆盖到" % counted[0])
    # misses= 这个字段名是给变异电池读的：它只认「报了 misses 且非零」为被抓到，
    # 半路崩掉不算（崩了可能是编译不过，不是判读有知觉）。
    print("[audit-selfcheck] checks=%d misses=%d" % (counted[0], len(fails)))
    for f in fails:
        print("  FAIL " + f)
    return 1 if fails else 0


def build(args):
    checks = []
    py = sys.executable
    checks.append(Check("audit 判读规则自检", [py, "lj-skills/scripts/audit.py", "--selfcheck"],
                        min_coverage=15, note="本文件自己的 coverage/verdict 规则有没有瞎"))
    checks.append(Check("gatekit 内核自检", [py, "lj-skills/scripts/gatekit.py", "--selfcheck"],
                        min_coverage=80, note="账本状态机 + 退出码策略"))
    checks.append(Check("refcheck 内核自检", [py, "lj-skills/scripts/refcheck.py", "--selfcheck"],
                        min_coverage=50, note="逐字回指判法 + 三个适配器"))
    checks.append(Check("atoms_query 检索自检", [py, "lj-skills/scripts/atoms_query.py", "--selfcheck"],
                        min_coverage=25, note="两段式检索压缩比、过期检测、退役默认屏蔽、叠加层合并与去重分位统计"))
    checks.append(Check("原子探活续期自检", [py, "lj-skills/scripts/atoms_refresh.py", "--selfcheck"],
                        min_coverage=16, note="PDF Range/软404/正文锚点/HTTP回退/年度TTL/overlay叠加/主机熔断退避与失败回滚"))
    checks.append(Check("SWR 自动保鲜自检", [py, "lj-skills/scripts/auto_refresh.py", "--selfcheck"],
                        min_coverage=13, note="脱离进程拉起、O_EXCL 并发锁、冷却防抖、陈旧锁接管、down_hosts退避与叠加层防篡改"))
    checks.append(Check("handoff 契约自检", [py, "lj-skills/scripts/handoff.py", "--selfcheck"],
                        min_coverage=5, note="跨线交接 schema 与合法原子 ID 过滤"))
    checks.append(Check("roi_calc 引擎自检", [py, "lj-proposal-skill/scripts/roi_calc.py", "--selfcheck"],
                        min_coverage=12, note="统一分母不变式、NPV/IRR 守恒、AI Full TCO 与分期拨款敞口"))
    checks.append(Check("export_pdf 转换自检", [py, "lj-proposal-skill/scripts/export_pdf.py", "--selfcheck"],
                        min_coverage=12, note="高管版/简洁版 A4 排版、KPI 提取与安全链接白名单"))
    checks.append(Check("proposal_cli 自检", [py, "lj-proposal-skill/scripts/proposal_cli.py", "--selfcheck"],
                        min_coverage=13, note="无损 handoff 承接、roi-input 透传、归一化财务真值核对、国企双账与经验库"))
    checks.append(Check("career_cli 自检", [py, "lj-career-skill/scripts/career_cli.py", "--selfcheck"],
                        min_coverage=24, note="JD 审计、嵌套 deep-2p/脱敏 MD、tailor-resume、AST 扫仓、数字核查与实时成本反算、作品集/作战卡"))
    checks.append(Check("resume_qa 自检", [py, "lj-career-skill/scripts/resume_qa.py", "--selfcheck"],
                        min_coverage=12, note="体裁档位、双档字号、禁词与示例残留拦截、ATS 阅读流/JD 覆盖及经验库联动"))
    checks.append(Check("retry_scheduler 自检", [py, "lj-career-skill/scripts/retry_scheduler.py", "--selfcheck"],
                        min_coverage=9, note="retry.md 契约对齐、verified 排除、防同轴与经验库联动"))
    checks.append(Check("product_cli 自检", [py, "lj-product-skill/scripts/product_cli.py", "--selfcheck"],
                        min_coverage=14, note="Spec-Driven init/compile-spec/promote/archive/verify、经验库联动与权威快照"))
    checks.append(Check("运行时经验库自检", [py, "lj-skills/scripts/lessons_store.py", "--selfcheck"],
                        min_coverage=13, note="隔离存储、跨项目升格、预算注入、TTL 退场、源码仓校验与失败回滚"))
    checks.append(Check("套件安全更新器自检", [py, "lj-skills/scripts/upgrade.py", "--selfcheck"],
                        min_coverage=12, note="脏树拒拉、跨通道清旧字段、锁校验、完整受管集回滚与退避静默"))
    checks.append(Check("readiness_calc 自检", [py, "lj-industry-skill/scripts/readiness_calc.py", "--selfcheck"],
                        min_coverage=8, note="数据探针、文档复杂度分类、加权评分、参数守卫与人民币单位经济"))
    checks.append(Check("governance_pack 自检", [py, "lj-industry-skill/scripts/governance_pack.py", "--selfcheck"],
                        min_coverage=6, note="R0-R3 治理包、空矩阵/荒谬阈值反向拦截、对抗 eval 与零越权"))
    checks.append(Check("scaffold_gen 自检", [py, "lj-efficiency-skill/scripts/scaffold_gen.py", "--selfcheck"],
                        min_coverage=10, note="多宿主资产编译、中文 slug 防碰撞与 ROI 换算"))
    checks.append(Check("动态技术栈同步自检", [py, "lj-tech-radar/scripts/stack_sync.py", "--selfcheck"],
                        min_coverage=22, note="运行态快照分离、OpenRouter+LiteLLM 降级、llms.txt 探测与权威摘要解析"))
    checks.append(Check("radar_cli 选型自检", [py, "lj-tech-radar/scripts/radar_cli.py", "--selfcheck"],
                        min_coverage=18, note="加权决策矩阵缺数不造分、多模型混合路由与盈亏平衡、POC 一票否决卡、ADR 生成与 handoff-1 导出"))
    checks.append(Check("radar 数据源离线自检", [py, "lj-tech-radar/scripts/data_sources.py", "selfcheck", "--offline"],
                        min_coverage=12, note="出处守卫、未接线渲染器与 scoped npm 编码"))
    checks.append(Check("eval 体系自洽", [py, "lj-skills/scripts/eval_consistency.py"],
                        min_coverage=200, note="六个技能的用例/断言/类别对得上",
                        requires_any=[os.path.join(sk, "evals", "evals.json") for sk in GATES]))
    checks.append(Check("官方技能规范对照", [py, "lj-skills/scripts/spec_lint.py", "--report",
                                           os.path.join(args.report_dir, "spec-lint.txt")],
                        min_coverage=150, note="frontmatter 口径、正文行数、待办与构建残渣"))
    # 措辞规则普查：规则清单在 lj-skills/references/prose-rules.json，没有的一律不判，
    # 所以这行红了只有一种解释——清单里点过名的形状又回来了。
    checks.append(Check("措辞规则普查", [py, "lj-skills/scripts/prose_lint.py", "--report",
                                        os.path.join(args.report_dir, "prose.txt")],
                        min_coverage=40, requires=[os.path.join("lj-skills", "references",
                                                                "prose-rules.json")],
                        note="七份 SKILL.md 与 references 的点名形状"))
    checks.append(Check("机械断言跑法自检", [py, "lj-skills/scripts/machine_checks.py", "--selfcheck"],
                        min_coverage=8, note="machine 断言的三态分类（pass/fail/跑不了）"))
    checks.append(Check("判别力闸自检", [py, "lj-skills/scripts/eval_discrimination.py", "--selfcheck"],
                        min_coverage=8, note="两臂都过的机判断言按失效测试处理"))
    checks.append(Check("行内豁免自检", [py, "lj-skills/scripts/link_liveness.py", "--selfcheck"],
                        min_coverage=15, note="豁免写法不合格就不许免打（夹具离线，不联网）"))
    checks.append(Check("措辞规则自检", [py, "lj-skills/scripts/prose_lint.py", "--selfcheck"],
                        min_coverage=10, note="规则文件契约 + 三种判法（清单外的形状一律不判）"))
    checks.append(Check("UI 微文案规则自检", [py, "lj-ui-copy-skill/scripts/gate.py", "--selfcheck"],
                        min_coverage=20, requires=[os.path.join("lj-ui-copy-skill", "scripts", "gate.py")],
                        note="规则契约、Tailwind/AntD/Element/shadcn、凑数编号词、<script> 隔离、Aria diff、反逃逸、inject-agents 与 lessons（不挂全局 hook）"))
    for sk in ATOM_SKILLS:
        # 下限按 ATOM_FLOORS 分档：efficiency 静态层已剥离快变价格至 stack_sync.py（下限 25），
        # industry / proposal 维持 200 —— 层被误截短/文件被移走时仍会红。
        floor = ATOM_FLOORS.get(sk, ATOM_FLOOR)
        checks.append(Check("原子层 %s" % sk,
                            [py, "lj-skills/scripts/atoms_check.py", "--skill-dir", sk],
                            min_coverage=floor, note="缺字段/编号形状/逐字回指/基准口径"))
        # --stale-report 一定要显式 --as-of：这个脚本从不自己读「今天」（读了就跑一次变一次，
        # 对拍与台账都没法比），所以日期由调用方给。
        checks.append(Check("到期工单 %s" % sk,
                            [py, "lj-skills/scripts/atoms_check.py", "--skill-dir", sk,
                             "--as-of", args.as_of, "--stale-report", "--report",
                             os.path.join(args.report_dir, "stale-%s.txt" % sk)],
                            min_coverage=1, note="只读，给待办；不看日期不算过期"))
    for gs in GROUND_SKILLS:
        # 存档目录支持工作区存档或用户级按需 hydrate 存档（~/.lj-skills/grounding-archives/<skill>），
        # 全缺时按 ADR 0002 标 NOT-SHIPPED；有存档时仅核现役 active 条目（显式报跳过数）。
        gfloor = ATOM_FLOORS.get("lj-%s-skill" % gs, ATOM_FLOOR)
        checks.append(Check("落地铁证 %s" % gs,
                            [py, "lj-skills/scripts/grounding.py", "--skill", gs, "--active-only",
                             "--report", os.path.join(args.report_dir, "ground-%s.txt" % gs)],
                            min_coverage=gfloor,
                            requires_any=_ground_archives(gs),
                            note="现役 active 条目的引句逐字回指到抓取存档（支持 --hydrate）"))
    checks.append(Check("门禁接线（六条线）",
                        [py, os.path.join("lj-career-skill-workspace", "gatekit-migrate",
                                          "probe_gatekit_wiring.py")],
                        min_coverage=6, dev_only=True,
                        note="内核在/坏/不在三种装配下的退出码"))
    # verify 是只读的（不重打包）：包与自己 MANIFEST 一致 + 包与源目录逐文件同哈希。
    # 后者是 2026-10-08 补的——那时只查前者，源目录改完没重打也报「213 个文件已核」。
    for cname, ccmd, cmin in [(n, c, m) for n, c, m in CITE_LAYERS]:
        checks.append(Check(cname, [py] + ccmd, min_coverage=cmin,
                            note="每条 cite 都能按 [行号,起,止] 取回正文"))
    # 下限取「一棵树的文件数」而不是两棵之和：verify 每棵树各报一行「包内自核 226 个文件」，
    # 读数按权威字段取最大那个，写成 400 就是把两棵树混着一个数当闸，一改版就假红。
    checks.append(Check("包与源目录同哈希", [py, "lj-skills/scripts/build-plugin.py", "verify"],
                        min_coverage=200, dev_only=True,
                        requires_any=[os.path.join("dist", rt, "lj-skills", "MANIFEST.txt")
                                      for rt in ("qoder", "claude")],
                        note="交付包不是旧档；版本号四处一致由 build 兜"))
    if args.links:
        cache = os.path.join(args.report_dir, "link-cache.jsonl")
        for sk in ATOM_SKILLS:
            cmd = [py, "lj-skills/scripts/link_liveness.py", "--skill", sk,
                   "--report", os.path.join(args.report_dir, "links-%s.txt" % sk)]
            if args.link_cache:
                cmd += ["--cache", cache, "--cache-ttl-days", str(args.link_ttl)]
            if args.link_exclude:
                cmd += ["--exclude-file", args.link_exclude]
            checks.append(Check("出处回访 %s" % sk, cmd, needs_net=True, min_coverage=LINK_FLOOR,
                                note="链接今天还打不打得开"))
    if args.deep:
        checks.append(Check("变异电池 gatekit",
                            [py, os.path.join("lj-career-skill-workspace", "mutate_gatekit.py")],
                            deep=True, dev_only=True, min_coverage=30))
        checks.append(Check("变异电池 refcheck",
                            [py, os.path.join("lj-career-skill-workspace", "mutate_refcheck.py")],
                            deep=True, dev_only=True, min_coverage=20))
        checks.append(Check("变异电池 audit",
                            [py, os.path.join("lj-career-skill-workspace", "mutate_audit.py")],
                            deep=True, dev_only=True, min_coverage=10))
        checks.append(Check("变异电池 link_liveness",
                            [py, os.path.join("lj-career-skill-workspace", "mutate_liveness.py")],
                            deep=True, dev_only=True, min_coverage=3))
        checks.append(Check("植入电池 prose_lint",
                            [py, os.path.join("lj-career-skill-workspace",
                                              "plant_prose_violations.py")],
                            deep=True, dev_only=True, min_coverage=3))
        checks.append(Check("对拍 proposal（旧 vs 新）",
                            [py, os.path.join("lj-proposal-skill-workspace", "gatekit-pilot",
                                              "parity_proposal_gate.py"), "compare"],
                            deep=True, dev_only=True, min_coverage=50))
        # 国企判定的 bash↔python 端到端逐格对照：这一项验的是「两套实现口径是否还一致」，
        # 只在套件源目录跑得动（要 bash、要 validate.sh 与工作区脚本）。
        checks.append(Check("国企判定 bash↔py 逐格",
                            [py, os.path.join("lj-proposal-skill-workspace",
                                              "soe_matrix_check.py")],
                            deep=True, dev_only=True, min_coverage=90,
                            note="92 格判定文本逐字对齐，不是比 rc"))
    if args.quick:
        # 给了 --links 就是显式要联网回访：quick 把它悄悄丢掉，表格会报「全绿」而一条链接都没打。
        checks = [c for c in checks if c.group == "core" and not c.deep
                  and (not c.needs_net or args.links)]
    return checks


def main():
    if "--selfcheck" in sys.argv:
        try:
            sys.stdout.reconfigure(encoding="utf-8")
        except Exception:
            pass
        sys.exit(_selfcheck())
    ap = argparse.ArgumentParser()
    ap.add_argument("--quick", action="store_true", help="只跑秒级的核心项")
    ap.add_argument("--links", action="store_true", help="加上联网的出处回访（默认跳过）")
    ap.add_argument("--deep", action="store_true", help="加上变异电池与对拍（几分钟）")
    ap.add_argument("--report-dir", default=os.path.join(SUITE, "lj-career-skill-workspace",
                                                          "audit-reports"))
    ap.add_argument("--json", default=None, help="把结果写成一份 JSON（给 CI 或台账用）")
    ap.add_argument("--link-cache", action="store_true",
                    help="出处回访结果写进 <report-dir>/link-cache.jsonl 并按 TTL 复用")
    ap.add_argument("--link-ttl", type=int, default=7, help="回访缓存有效期（天）")
    ap.add_argument("--link-exclude", default=None, help="出处回访排除清单文件")
    ap.add_argument("--as-of", default=time.strftime("%Y-%m-%d"),
                    help="到期工单用哪一天算「已过期」（默认今天；写进报告头，保证同一天跑两次一致）")
    args = ap.parse_args()

    if not os.path.isdir(SUITE) or not os.path.isfile(os.path.join(HERE, "gatekit.py")):
        sys.stdout.write("RUNNER-ERROR: 找不到套件结构\n")
        return 2
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass
    if not os.path.isdir(args.report_dir):
        os.makedirs(args.report_dir)

    checks = build(args)
    started = time.time()
    rows = []

    def note_skip(c, why):
        rows.append((c.name, "SKIP", "-", why))
        sys.stdout.write("%-28s %-12s coverage=%-6s %s\n"
                         % (c.name.encode("ascii", "replace").decode(), "SKIP", "-",
                            why.encode("ascii", "replace").decode()[:110]))

    def note_not_shipped(c, missing):
        rows.append((c.name, "NOT-SHIPPED", "-", u"缺输入：" + u"、".join(missing)))
        sys.stdout.write("%-28s %-12s coverage=%-6s %s\n"
                         % (c.name.encode("ascii", "replace").decode(), "NOT-SHIPPED", "-",
                            (u"缺输入：" + u"、".join(missing))
                            .encode("ascii", "replace").decode()[:110]))

    # 先判定哪些项要跳过 / 不适用，再把可跑项并发执行（只读子进程互不干扰），按原顺序打印汇总
    pending = []
    ordered_slots = [None] * len(checks)
    for idx, c in enumerate(checks):
        if c.needs_net and not args.links:
            ordered_slots[idx] = ("SKIP", c, u"要联网，加 --links")
            continue
        if c.dev_only and c.script_missing():
            ordered_slots[idx] = ("SKIP", c, u"只在套件源目录跑，交付包里没有这项脚本")
            continue
        missing = c.missing_inputs()
        if missing:
            ordered_slots[idx] = ("NOT-SHIPPED", c, missing)
            continue
        pending.append((idx, c))

    if pending:
        from concurrent.futures import ThreadPoolExecutor
        workers = min(8, len(pending))
        with ThreadPoolExecutor(max_workers=workers) as pool:
            futs = [(idx, c, pool.submit(c.execute)) for idx, c in pending]
            for idx, c, fut in futs:
                ordered_slots[idx] = ("RAN", c, fut.result())

    for kind, c, info in ordered_slots:
        if kind == "SKIP":
            note_skip(c, info)
        elif kind == "NOT-SHIPPED":
            note_not_shipped(c, info)
        else:
            tail = info
            rows.append((c.name, c.verdict, str(c.coverage), (c.out.splitlines() or [u""])[-1][:80]))
            sys.stdout.write("%-28s %-12s coverage=%-6s %s\n"
                             % (c.name.encode("ascii", "replace").decode(), c.verdict,
                                str(c.coverage), tail.replace("\n", " | ")
                                .encode("ascii", "replace").decode()[:110]))
            sys.stdout.flush()

    problems = [r for r in rows if r[1] in ("FAIL", "VACUOUS", "NO-COVERAGE")]
    skipped = [r for r in rows if r[1] == "SKIP"]
    not_shipped = [r for r in rows if r[1] == "NOT-SHIPPED"]
    # 一项都没跑成的「全绿」不是绿：所有检查器都被跳过时，problems=0 只说明没人在场。
    if len(rows) - len(skipped) - len(not_shipped) == 0:
        sys.stdout.write("NO-TEETH: %d 项全部 SKIP，这份体检什么都没查，不算绿\n" % len(rows))
        return 2
    stamp = time.strftime("%Y-%m-%d-%H%M%S", time.localtime())
    log_path = os.path.join(args.report_dir, "AUDIT-%s.txt" % stamp)
    with io.open(log_path, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(u"lj-skills 全套体检 %s\n" % stamp)
        fh.write(u"模式：quick=%s links=%s deep=%s  用时 %.0fs\n\n"
                 % (args.quick, args.links, args.deep, time.time() - started))
        for name, verdict, cov, line in rows:
            fh.write(u"%-30s %-12s coverage=%-6s %s\n" % (name, verdict, cov, line))
        fh.write(u"\n问题项 %d，跳过 %d，不适用（缺输入）%d\n"
                 % (len(problems), len(skipped), len(not_shipped)))
        for name, verdict, cov, line in not_shipped:
            fh.write(u"  － %s：%s\n" % (name, line))
        for name, verdict, cov, line in problems:
            fh.write(u"  ✘ %s：%s（coverage=%s）%s\n" % (name, verdict, cov, line))
        fh.write(u"\n判读规则：检查器必须报出自己看了多少东西；coverage=0 或没报数一律不算绿。\n")
        fh.write(u"「不适用」不算问题也不算通过：它说的是这一行的输入不在当前环境里，"
                 u"不是被检对象坏了（lj-skills/docs/adr/0002）。\n")
    if args.json:
        io.open(args.json, "w", encoding="utf-8", newline="\n").write(json.dumps(
            {"stamp": stamp, "rows": [dict(zip(("check", "verdict", "coverage", "line"), r))
                                      for r in rows],
             "problems": len(problems), "skipped": len(skipped),
             "not_shipped": len(not_shipped)}, ensure_ascii=False, indent=2))

    ran = len(rows) - len(skipped) - len(not_shipped)
    sys.stdout.write("AUDIT checks=%d problems=%d skipped=%d dev-skipped=%d elapsed=%ds\n"
                     % (len(rows), len(problems), len(skipped), len(not_shipped),
                        int(time.time() - started)))
    if coverage_warning_needed(ran, len(rows)):
        # 一半以上判据在当前环境根本没法成立时，"problems=0" 不是「全查过了」。
        # 不写这一句，交付包里那张表就是一张看着像全绿的半空表。
        sys.stdout.write("COVERAGE 实跑 %d/%d 项（不适用 %d、跳过 %d）——"
                         "这张表不代表全部判据都查过了\n"
                         % (ran, len(rows), len(not_shipped), len(skipped)))
    sys.stdout.write("report -> %s\n" % safe_relpath(log_path, SUITE))
    for name, verdict, cov, line in problems[:10]:
        sys.stdout.write("  PROBLEM %s: %s (coverage=%s)\n"
                         % (name.encode("ascii", "replace").decode(), verdict, cov))
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
