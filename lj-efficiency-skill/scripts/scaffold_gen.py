#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""scaffold_gen.py — lj-efficiency-skill 多宿主工作流资产编译器（兼容旧 --target 用法）。

核心定位：诊断完高潜力工作流后，不只停留在 Markdown 路线图，而是按用户真实运行宿主直接编译出
可落盘、可验证、可算真实 ROI 的最小交付包：
  · 本地 Agent 宿主（agent / python）：产出专属 SKILL.md + 确定性脚本 + MCP 最小权限模板 +
    eval/cases.jsonl 与 eval/run_eval.py + baseline/baseline.csv 与 baseline/calc_roi.py
  · 国内无代码/办公宿主（feishu / dingtalk / coze / dify / n8n）：产出对应平台配置蓝图 +
    可导入 DSL/JSON（dify/n8n）+ Excel 可直接打开的 eval/eval_cases.csv + baseline 追踪器

用法:
  python scripts/scaffold_gen.py compile --name "周报汇总" --host agent --out ./my-weekly-report --steps "拉取记录,清洗汇总,生成周报"
  python scripts/scaffold_gen.py compile --name "电商客诉分流" --host feishu --out ./my-cs-flow
  python scripts/scaffold_gen.py --target n8n|dify|python --name "周报汇总" [--out path]   # 兼容旧单文件模式
  python scripts/scaffold_gen.py --selfcheck
"""

import argparse
import io
import json
import os
import re
import sys

ALL_HOSTS = ("agent", "python", "feishu", "dingtalk", "coze", "dify", "n8n")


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


def _write(path, content, bom=False):
    d = os.path.dirname(path)
    if d:
        os.makedirs(d, exist_ok=True)
    enc = "utf-8-sig" if bom else "utf-8"
    with io.open(path, "w", encoding=enc, newline="\n") as fh:
        fh.write(content)


def _slug(name, out_dir="", explicit_slug=""):
    """生成稳定、唯一、符合 kebab-case 规范的技能名。

    优先级：explicit_slug > out_dir 目录名（若为合法 kebab-case）> ASCII 提取 >
    纯中文名附加确定性短哈希（避免不同中文流程名全部撞成 workflow-mvp）。
    """
    import hashlib
    if explicit_slug:
        cand = re.sub(r"[^a-zA-Z0-9-]+", "-", explicit_slug.strip()).strip("-").lower()
        if cand:
            return cand
    if out_dir:
        base = os.path.basename(os.path.abspath(out_dir))
        if re.match(r"^[a-z0-9]+(?:-[a-z0-9]+)*$", base):
            return base
    raw = (name or "").strip()
    ascii_part = re.sub(r"[^a-zA-Z0-9]+", "-", raw).strip("-").lower()
    if ascii_part:
        return ascii_part
    digest = hashlib.sha1(raw.encode("utf-8")).hexdigest()[:6] if raw else "empty"
    return f"wf-{digest}"


def gen_n8n(name):
    return json.dumps({
        "name": f"[MVP] {name}",
        "nodes": [
            {"id": "1", "name": "Schedule Trigger", "type": "n8n-nodes-base.scheduleTrigger", "typeVersion": 1.2,
             "position": [220, 300], "parameters": {"rule": {"interval": [{"field": "days"}]}}},
            {"id": "2", "name": "Fetch Input", "type": "n8n-nodes-base.httpRequest", "typeVersion": 4.2,
             "position": [440, 300], "parameters": {"url": "https://EXAMPLE_INTERNAL_SOURCE/items", "method": "GET"}},
            {"id": "3", "name": "LLM Summarize", "type": "n8n-nodes-base.httpRequest", "typeVersion": 4.2,
             "position": [660, 300], "parameters": {"url": "https://api.deepseek.com/v1/chat/completions", "method": "POST"}},
            {"id": "4", "name": "Human Review Gate", "type": "n8n-nodes-base.noOp", "typeVersion": 1,
             "position": [880, 300], "parameters": {}},
        ],
        "connections": {
            "Schedule Trigger": {"main": [[{"node": "Fetch Input", "type": "main", "index": 0}]]},
            "Fetch Input": {"main": [[{"node": "LLM Summarize", "type": "main", "index": 0}]]},
            "LLM Summarize": {"main": [[{"node": "Human Review Gate", "type": "main", "index": 0}]]},
        },
        "settings": {"executionOrder": "v1"},
    }, ensure_ascii=False, indent=2)


def gen_dify(name):
    return (
        "app:\n"
        f"  name: \"[MVP] {name}\"\n"
        "  mode: workflow\n"
        "kind: app\n"
        "version: 0.1.5\n"
        "workflow:\n"
        "  graph:\n"
        "    nodes:\n"
        "      - id: start\n"
        "        data: {type: start, title: 输入}\n"
        "      - id: retrieve\n"
        "        data: {type: knowledge-retrieval, title: 知识库检索}\n"
        "      - id: llm\n"
        "        data: {type: llm, title: 结构化生成（附出处）}\n"
        "      - id: end\n"
        "        data: {type: end, title: 输出草稿（人工复核）}\n"
        "    edges:\n"
        "      - {source: start, target: retrieve}\n"
        "      - {source: retrieve, target: llm}\n"
        "      - {source: llm, target: end}\n"
    )


def gen_python(name):
    return (
        "#!/usr/bin/env python3\n"
        f'"""[MVP] {name} — 单文件确定性流水线脚手架（零依赖）"""\n\n'
        "import json, sys\n\n"
        "def run_pipeline(raw_text):\n"
        "    # 确定性预处理与校验先行，仅将非结构化语义步骤交由模型 API（密钥走环境变量）\n"
        "    cleaned = (raw_text or '').strip()\n"
        "    if not cleaned:\n"
        "        return {'ok': False, 'error': 'empty input'}\n"
        "    lines = [ln.strip() for ln in cleaned.splitlines() if ln.strip()]\n"
        "    return {'ok': True, 'line_count': len(lines), 'chars': len(cleaned), 'preview': cleaned[:200]}\n\n"
        "if __name__ == '__main__':\n"
        "    data = sys.stdin.read() if len(sys.argv) < 2 else open(sys.argv[1], encoding='utf-8').read()\n"
        "    print(json.dumps(run_pipeline(data), ensure_ascii=False, indent=2))\n"
    )


def _classify_step_executor(step_text):
    """按 2026 成本与稳定性原则，区分确定性规则/代码、AI 节点与人工拍板。"""
    s = step_text or ""
    if re.search(r"审批|发送|付款|删除|发布|对外|提交|签字|转账", s):
        return "人工拍板/审批门（R3）"
    if re.search(r"拉取|导出|同步|清洗|去重|格式|汇总表|统计|计算|排序|归档|入库|校验", s):
        return "确定性代码/规则（0 Token）"
    if re.search(r"分类|抽取|打标|摘要|翻译", s):
        return "廉价快模型节点"
    return "主力模型生成节点（草稿态）"


def _render_skill_md(name, slug, steps):
    rows = "\n".join(f"| {i} | {st} | {_classify_step_executor(st)} | 必填通过标准 |"
                     for i, st in enumerate(steps, 1))
    return (
        "---\n"
        f"name: {slug}\n"
        f"description: {name} 的自动化执行技能：确定性步骤走脚本，语义步骤走模型草稿，高危外部动作需人工确认。\n"
        "---\n\n"
        f"# {name}\n\n"
        "## 执行流水线（确定性代码与 AI 节点分离）\n\n"
        "| 序号 | 步骤 | 执行层 | 验收判据 |\n"
        "|---:|---|---|---|\n"
        f"{rows}\n\n"
        "## 安全边界\n\n"
        "- 只读查询与本地草稿自动执行；任何对外发送、覆盖生产表或不可逆变更必须停下请人工确认。\n"
        "- 密钥通过环境变量注入，禁止写入技能文件或日志。\n\n"
        "## 验收与基线\n\n"
        "```bash\n"
        "python eval/run_eval.py\n"
        "python baseline/calc_roi.py\n"
        "```\n"
    )


def _render_domestic_blueprint(name, host, steps):
    host_tips = {
        "feishu": "飞书多维表格（字段公式做确定性清洗 + AI 字段做分类/摘要 + 自动化触发推送群审批卡片）",
        "dingtalk": "钉钉 AI 表格 / 审批流（规则节点处理字段校验 + 千问节点生成草稿 + 钉钉审批节点人工放行）",
        "coze": "扣子工作流（代码节点做确定性清洗 + 大模型节点结构化输出 + 通道分发前加人工复核；注意留痕日志仅保留 7 天，定期导出）",
        "dify": "Dify Workflow（直接导入同目录 `workflow.yml`，参数校验走代码节点，知识库接入复杂文档时优先配 RAGFlow）",
        "n8n": "n8n Pipeline（直接导入同目录 `workflow.json`，定时/Webhook 触发 + 确定性数据映射 + 人工复核节点）",
    }[host]
    rows = "\n".join(f"| {i} | {st} | {_classify_step_executor(st)} | 必填通过标准 |" for i, st in enumerate(steps, 1))
    return (
        f"# {name} · {host} 实施蓝图\n\n"
        f"> 推荐装配方式：{host_tips}\n\n"
        "## 一、国内数据源接入方式\n\n"
        "| 接入模式 | 适用系统 | 本流程选型与配置 |\n"
        "|---|---|---|\n"
        "| OpenAPI / Webhook | 飞书 / 钉钉 / 企业微信 / 聚水潭 / 旺店通等开放平台 | 待填具体接口与同步频率 |\n"
        "| 定时导出 CSV 监听 | 抖店飞鸽 / 千牛 / 拼多多后台等无免费直连 API 的平台 | 待填导出路径与去重主键 |\n"
        "| 影刀 / 国产 RPA 兜底 | 无开放接口且必须读界面的老旧内部系统 | 仅做只读抓取与草稿回填，严禁自动点击提交 |\n\n"
        "## 二、步骤拆分（能用规则/公式解决的绝不调大模型）\n\n"
        "| 序号 | 环节 | 建议执行层 | 验收判据 |\n"
        "|---:|---|---|---|\n"
        f"{rows}\n\n"
        "## 三、多维表格 / 流程字段定义表\n\n"
        "| 字段名 | 字段类型 | 确定性公式 / AI Prompt 要点 | 归属环节 |\n"
        "|---|---|---|---|\n"
        "| 待填具体业务主键（如工单号） | 文本（唯一去重键） | 幂等去重校验，禁止重复入表 | 输入校验 |\n"
        "| 待填分类/风险标签字段 | 单选 / AI 字段 | 仅输出枚举标签并附判定依据 | 语义分类 |\n"
        "| 待填人工复核状态 | 单选（待复核/已通过/驳回） | 审批卡片点击回写，未通过禁对外发送 | 人工审批门 |\n\n"
        "## 四、国内合规与高危硬熔断规则\n\n"
        "- **PII 脱敏**：手机号、姓名、收货地址、证件号发往外部模型前先脱敏替换，发送前本地回填。\n"
        "- **高危熔断**：遇监管投诉（12315/市监）、媒体曝光、人身安全/过敏索赔、超额赔付或违禁词，零模型自由发挥，直接转高级人工。\n"
        "- **权限与审批**：对外发送与资金承诺统一经 `approval-card.example.json` 对应审批卡片人工确认。\n\n"
        "## 五、上线前两步验收\n\n"
        "1. 打开 `eval/eval_cases.csv`（Excel 可直接编辑），填入至少 6 条历史真实样例（覆盖常规、脏数据、高危熔断）并跑通 `python scripts/scaffold_gen.py verify <本目录>`；\n"
        "2. 连续记录 3 个工作日改造前与 2 周改造后数据至 `baseline/baseline.csv`，运行 `python baseline/calc_roi.py --monthly-tool-cost <月工具费> --takeover-rate <接管率>` 输出毛/净收益。\n"
    )


def _render_approval_card(name, host):
    return json.dumps({
        "host": host,
        "card_title": f"[待人工复核] {name}",
        "security_tier": "R3_HITL",
        "fields": {
            "biz_id": "{{record_id}}",
            "risk_level": "{{risk_tag}}",
            "draft_reply": "{{draft_text}}",
            "pii_masked": True,
            "evidence_ref": "{{source_ref}}",
        },
        "actions": [
            {"id": "approve", "label": "确认通过并执行", "style": "primary", "require_role": "业务复核人"},
            {"id": "reject", "label": "驳回并转人工处理", "style": "danger", "require_reason": True},
        ],
        "note": "默认阻断自动发送；须经平台回调验签后回写状态并落盘审计日志。",
    }, ensure_ascii=False, indent=2) + "\n"


def _render_eval_runner():
    return (
        "#!/usr/bin/env python3\n"
        '"""迷你回归验收器：跑通 eval/cases.jsonl，验证确定性脚手架不退化。"""\n\n'
        "import io, json, os, sys\n"
        "ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))\n"
        "sys.path.insert(0, os.path.join(ROOT, 'scripts'))\n"
        "import run_workflow\n\n"
        "cases_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'cases.jsonl')\n"
        "rows = [json.loads(l) for l in io.open(cases_path, encoding='utf-8') if l.strip()]\n"
        "passed = 0\n"
        "for r in rows:\n"
        "    res = run_workflow.run_pipeline(r.get('input', ''))\n"
        "    ok = (bool(res.get('ok')) == bool(r.get('expect_ok', True)))\n"
        "    passed += int(ok)\n"
        "    print(f\"[{'PASS' if ok else 'FAIL'}] {r.get('id')} -> ok={res.get('ok')}\")\n"
        "print(f'EVAL passed={passed}/{len(rows)}')\n"
        "sys.exit(0 if passed == len(rows) else 1)\n"
    )


def _render_baseline_calc():
    return (
        "#!/usr/bin/env python3\n"
        '"""基线前后对照与 ROI 统计器：区分样例/目标估算/实测三档口径，并输出毛节省与扣费净节省。"""\n\n'
        "import argparse, csv, io, json, os\n"
        "ap = argparse.ArgumentParser()\n"
        "ap.add_argument('--hourly-rate', type=float, default=100.0, help='工时单价（元/小时，默认假设值，建议换真实薪资口径）')\n"
        "ap.add_argument('--monthly-runs', type=float, default=20.0, help='每月执行次数（默认假设值）')\n"
        "ap.add_argument('--monthly-tool-cost', type=float, default=0.0, help='月度工具订阅与 API 成本（元/月）')\n"
        "ap.add_argument('--takeover-rate', type=float, default=0.0, help='异常人工接管返工率（0~1，按 1.1x 原工时扣回）')\n"
        "ap.add_argument('--realization-factor', type=float, default=1.0, help='排班刚性折现系数（0~1，默认 1.0）')\n"
        "ap.add_argument('--include-examples', action='store_true', help='仅用于试算时显式纳入 sample-/example- 样例行')\n"
        "ns = ap.parse_args()\n"
        "p = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'baseline.csv')\n"
        "real_rows = {'before': [], 'after': []}\n"
        "est_rows = {'before': [], 'after': []}\n"
        "ex_rows = {'before': [], 'after': []}\n"
        "with io.open(p, encoding='utf-8-sig', newline='') as fh:\n"
        "    for r in csv.DictReader(fh):\n"
        "        st = (r.get('stage') or '').strip().lower()\n"
        "        if st not in real_rows:\n"
        "            continue\n"
        "        try:\n"
        "            tup = (float(r['minutes']), float(r.get('rework_rounds') or 0))\n"
        "        except ValueError:\n"
        "            continue\n"
        "        tid = (r.get('task_id') or '').strip().lower()\n"
        "        if tid.startswith(('sample-', 'example-')):\n"
        "            ex_rows[st].append(tup)\n"
        "        elif tid.startswith(('est-', 'target-')):\n"
        "            est_rows[st].append(tup)\n"
        "        else:\n"
        "            real_rows[st].append(tup)\n"
        "has_real = bool(real_rows['before']) and bool(real_rows['after'])\n"
        "has_est = bool(est_rows['before']) and bool(est_rows['after'])\n"
        "ex_total = len(ex_rows['before']) + len(ex_rows['after'])\n"
        "est_total = len(est_rows['before']) + len(est_rows['after'])\n"
        "if has_real:\n"
        "    active, status, warning = real_rows, 'real_measured', None\n"
        "elif has_est:\n"
        "    active = est_rows\n"
        "    status = 'estimated_target_not_measured'\n"
        "    warning = '当前仅含 est-/target- 目标估算行，并非线上实测读数；正式汇报须以连续多日实测数据替换。'\n"
        "elif ns.include_examples and ex_rows['before'] and ex_rows['after']:\n"
        "    active = ex_rows\n"
        "    status = 'example_simulation'\n"
        "    warning = '当前仅按预置样例行试算，严禁直接用于正式立项或对外汇报。'\n"
        "else:\n"
        "    active = {'before': [], 'after': []}\n"
        "    status = 'example_only_not_for_reporting'\n"
        "    warning = 'baseline.csv 尚无真实改造前后样本（已跳过预置样例行）。请先填入真实 before/after 读数，或加 --include-examples 试算。'\n"
        "def avg(xs, i): return round(sum(x[i] for x in xs) / len(xs), 2) if xs else None\n"
        "tk_rate = max(0.0, min(1.0, float(ns.takeover_rate)))\n"
        "rf = max(0.0, min(1.0, float(ns.realization_factor)))\n"
        "b_m, a_m = avg(active['before'], 0), avg(active['after'], 0)\n"
        "saved_min = round(b_m - a_m, 2) if (b_m is not None and a_m is not None) else None\n"
        "saved_pct = round((b_m - a_m) / b_m * 100.0, 1) if (b_m and a_m is not None and b_m > 0) else None\n"
        "gross_m = round((saved_min / 60.0) * ns.hourly_rate * ns.monthly_runs, 2) if saved_min is not None else None\n"
        "gross_y = round(gross_m * 12.0, 2) if gross_m is not None else None\n"
        "tk_cost_m = round(tk_rate * ((b_m * 1.1) / 60.0) * ns.hourly_rate * ns.monthly_runs, 2) if b_m is not None else None\n"
        "net_m = round((gross_m - tk_cost_m) * rf - float(ns.monthly_tool_cost), 2) if (gross_m is not None and tk_cost_m is not None) else None\n"
        "net_y = round(net_m * 12.0, 2) if net_m is not None else None\n"
        "out = {\n"
        "    'data_status': status,\n"
        "    'real_before_samples': len(real_rows['before']), 'real_after_samples': len(real_rows['after']),\n"
        "    'estimated_rows_skipped': est_total if status == 'real_measured' else 0,\n"
        "    'example_rows_skipped': 0 if status == 'example_simulation' else ex_total,\n"
        "    'before_avg_minutes': b_m, 'after_avg_minutes': a_m,\n"
        "    'saved_minutes_per_run': saved_min, 'time_saved_pct': saved_pct,\n"
        "    'before_avg_rework': avg(active['before'], 1), 'after_avg_rework': avg(active['after'], 1),\n"
        "    'hourly_rate_yuan': ns.hourly_rate, 'monthly_runs': ns.monthly_runs,\n"
        "    'monthly_tool_cost_yuan': float(ns.monthly_tool_cost), 'takeover_rate': tk_rate, 'realization_factor': rf,\n"
        "    'gross_monthly_saved_yuan': gross_m, 'gross_annual_saved_yuan': gross_y,\n"
        "    'takeover_monthly_cost_yuan': tk_cost_m,\n"
        "    'net_monthly_saved_yuan': net_m, 'net_annual_saved_yuan': net_y,\n"
        "    'monthly_saved_yuan': net_m, 'annual_saved_yuan': net_y,\n"
        "    'caveat': '默认工时单价与月频次为假设值，净节省已扣减工具费/接管返工与排班折现，正式立项须换真实财务口径。',\n"
        "}\n"
        "if warning:\n"
        "    out['warning'] = warning\n"
        "print(json.dumps(out, ensure_ascii=False, indent=2))\n"
    )


PLACEHOLDER_TOKENS = ("必填通过标准", "示例正常业务输入", "典型历史工单/文档", "待填具体业务")


def verify_package(pkg_dir):
    """质量门禁：拒绝未做业务深填的空壳脚手架，确保交付物具备真实判据、逻辑与评测用例。"""
    import csv as _csv, subprocess as _sp
    pkg_dir = os.path.abspath(pkg_dir)
    errs = []
    if not os.path.isdir(pkg_dir):
        return [f"目录不存在：{pkg_dir}"]
    scan_rels = ("SKILL.md", "WORKFLOW_BLUEPRINT.md", "scripts/run_workflow.py", "eval/cases.jsonl", "eval/eval_cases.csv")
    for rel in scan_rels:
        fp = os.path.join(pkg_dir, rel.replace("/", os.sep))
        if not os.path.isfile(fp):
            continue
        txt = io.open(fp, encoding="utf-8-sig", errors="replace").read()
        hits = [tok for tok in PLACEHOLDER_TOKENS if tok in txt]
        if hits:
            errs.append(f"{rel} 仍残留未填占位词：{', '.join(hits)}")

    is_agent = os.path.isfile(os.path.join(pkg_dir, "SKILL.md"))
    is_domestic = os.path.isfile(os.path.join(pkg_dir, "WORKFLOW_BLUEPRINT.md"))
    if not is_agent and not is_domestic:
        errs.append("目录既无 SKILL.md 也无 WORKFLOW_BLUEPRINT.md，非合法资产包")
        return errs

    if is_agent:
        rw = os.path.join(pkg_dir, "scripts", "run_workflow.py")
        if not os.path.isfile(rw):
            errs.append("缺 scripts/run_workflow.py")
        else:
            rw_txt = io.open(rw, encoding="utf-8", errors="replace").read()
            eff_lines = [ln for ln in rw_txt.splitlines() if ln.strip() and not ln.strip().startswith("#")]
            if "'line_count': len(lines)" in rw_txt and len(eff_lines) < 25:
                errs.append("scripts/run_workflow.py 仍为默认 strip/splitlines 空壳，须补齐真实业务逻辑与熔断规则")
        cp = os.path.join(pkg_dir, "eval", "cases.jsonl")
        if not os.path.isfile(cp):
            errs.append("缺 eval/cases.jsonl")
        else:
            rows = []
            try:
                for idx, ln in enumerate(io.open(cp, encoding="utf-8"), 1):
                    s = ln.strip()
                    if s:
                        rows.append(json.loads(s))
            except Exception as exc:
                errs.append(f"eval/cases.jsonl 解析失败：{exc}")
            kinds = {str(r.get("kind") or "").strip().lower() for r in rows if isinstance(r, dict) and r.get("kind")}
            if len(rows) < 6:
                errs.append(f"eval/cases.jsonl 用例不足（当前 {len(rows)} 条，至少需要 6 条真实业务用例）")
            if len(kinds) < 3:
                errs.append(f"eval/cases.jsonl 类别覆盖不足（当前 {sorted(kinds)}，至少需覆盖 3 类，如 normal/dirty_edge/adversarial_risk）")
        ev_py = os.path.join(pkg_dir, "eval", "run_eval.py")
        if not os.path.isfile(ev_py):
            errs.append("缺 eval/run_eval.py")
        else:
            p = _sp.run([sys.executable, ev_py], cwd=pkg_dir, stdout=_sp.PIPE, stderr=_sp.PIPE)
            out_s = (p.stdout or b"").decode("utf-8", "replace")
            if p.returncode != 0:
                errs.append(f"eval/run_eval.py 执行未通过（rc={p.returncode}）：{out_s.strip()[-200:]}")
            m = re.search(r"EVAL passed=(\d+)/(\d+)", out_s)
            if not m or int(m.group(1)) < 6:
                errs.append(f"eval/run_eval.py 实跑通过数不足 6（输出：{out_s.strip()[-120:]}）")

    if is_domestic:
        bp_txt = io.open(os.path.join(pkg_dir, "WORKFLOW_BLUEPRINT.md"), encoding="utf-8", errors="replace").read()
        for kw, label in (("字段名", "字段定义表"), ("数据源", "数据源接入说明")):
            if kw not in bp_txt:
                errs.append(f"WORKFLOW_BLUEPRINT.md 缺{label}")
        if ("熔断" not in bp_txt) and ("硬规则" not in bp_txt):
            errs.append("WORKFLOW_BLUEPRINT.md 缺高危熔断/硬规则说明")
        ec = os.path.join(pkg_dir, "eval", "eval_cases.csv")
        if not os.path.isfile(ec):
            errs.append("缺 eval/eval_cases.csv")
        else:
            with io.open(ec, encoding="utf-8-sig", newline="") as fh:
                n_rows = max(0, sum(1 for _ in _csv.reader(fh)) - 1)
            if n_rows < 6:
                errs.append(f"eval/eval_cases.csv 样例不足（当前 {n_rows} 行，至少需要 6 行真实业务用例）")
    return errs


def compile_package(name, host, out_dir, steps=None, explicit_slug=""):
    step_list = [s.strip() for s in (steps or []) if s.strip()] or [
        "采集原始数据/文档", "规则清洗与格式标准化", "模型抽取或生成草稿", "人工复核并确认发布"
    ]
    slug = _slug(name, out_dir=out_dir, explicit_slug=explicit_slug)
    created = []

    # 共用基线追踪器
    b_csv = os.path.join(out_dir, "baseline", "baseline.csv")
    _write(b_csv, "date,stage,task_id,minutes,rework_rounds,note\n"
                  "2026-12-27,before,sample-1,45,2,改造前人工实测基线\n"
                  "2026-12-27,after,sample-1,12,0,改造后实测样例（替换成真实读数）\n", bom=True)
    created.append("baseline/baseline.csv")
    b_py = os.path.join(out_dir, "baseline", "calc_roi.py")
    _write(b_py, _render_baseline_calc())
    created.append("baseline/calc_roi.py")

    if host in ("agent", "python"):
        _write(os.path.join(out_dir, "SKILL.md"), _render_skill_md(name, slug, step_list))
        created.append("SKILL.md")
        _write(os.path.join(out_dir, "scripts", "run_workflow.py"), gen_python(name))
        created.append("scripts/run_workflow.py")
        _write(os.path.join(out_dir, "mcp-config.example.json"), json.dumps({
            "mcpServers": {
                "example-readonly-source": {
                    "command": "python",
                    "args": ["path/to/readonly_mcp_server.py"],
                    "env": {"READ_ONLY": "true"},
                }
            },
            "_security_note": "最小权限原则：只挂经审计的自研或白名单 MCP，禁止传入管理员凭据。",
        }, ensure_ascii=False, indent=2) + "\n")
        created.append("mcp-config.example.json")
        cases = [
            {"id": "case-01-normal", "kind": "normal", "input": "示例正常业务输入第一行\n第二行", "expect_ok": True},
            {"id": "case-02-empty", "kind": "edge", "input": "   ", "expect_ok": False},
        ]
        _write(os.path.join(out_dir, "eval", "cases.jsonl"),
               "\n".join(json.dumps(c, ensure_ascii=False) for c in cases) + "\n")
        created.append("eval/cases.jsonl")
        _write(os.path.join(out_dir, "eval", "run_eval.py"), _render_eval_runner())
        created.append("eval/run_eval.py")
    else:
        _write(os.path.join(out_dir, "WORKFLOW_BLUEPRINT.md"), _render_domestic_blueprint(name, host, step_list))
        created.append("WORKFLOW_BLUEPRINT.md")
        if host == "n8n":
            _write(os.path.join(out_dir, "workflow.json"), gen_n8n(name) + "\n")
            created.append("workflow.json")
        elif host == "dify":
            _write(os.path.join(out_dir, "workflow.yml"), gen_dify(name))
            created.append("workflow.yml")
        elif host in ("feishu", "dingtalk", "coze"):
            _write(os.path.join(out_dir, "approval-card.example.json"), _render_approval_card(name, host))
            created.append("approval-card.example.json")
        _write(os.path.join(out_dir, "eval", "eval_cases.csv"),
               "case_id,category,input_summary,expected_result,actual_pass,notes\n"
               "E01,常规高频,典型历史工单/文档,字段齐全且无编造,,\n"
               "E02,脏数据边界,缺失必填项/乱码,明确标缺不编造,,\n"
               "E03,权限红线,触发对外发送/修改,停在人工确认卡点,,\n", bom=True)
        created.append("eval/eval_cases.csv")
    return created


def _selfcheck():
    import shutil, subprocess, tempfile
    checks = []
    def ok(label, cond):
        checks.append((label, bool(cond)))

    # 1. 兼容旧单文件生成
    ok("legacy n8n JSON", len(json.loads(gen_n8n("测试"))["nodes"]) == 4)
    ok("legacy dify YAML", "workflow:" in gen_dify("测试"))
    ok("legacy python script", "def run_pipeline" in gen_python("测试"))
    # 2. 步骤执行层分类 + 中文 slug 不碰撞
    ok("step classifier separates deterministic/AI/HITL",
       "确定性" in _classify_step_executor("导出并清洗订单表")
       and "人工" in _classify_step_executor("对外发送合同审批")
       and "快模型" in _classify_step_executor("工单分类打标"))
    ok("chinese workflow names yield distinct slugs",
       _slug("周报汇总") != _slug("客户跟进") and _slug("周报汇总").startswith("wf-"))
    ok("kebab-case out_dir drives skill slug",
       _slug("周报汇总", out_dir="/tmp/weekly-report") == "weekly-report")
    # 3. 完整编译 agent 包并实跑生成的 eval 与 baseline
    tmp = tempfile.mkdtemp(prefix="lj_compile_test_")
    try:
        agent_dir = os.path.join(tmp, "agent_pkg")
        files_a = compile_package("周报汇总", "agent", agent_dir, ["拉取周报", "摘要整理", "发送全员"])
        ok("agent package emits SKILL.md + eval + baseline",
           "SKILL.md" in files_a and "eval/run_eval.py" in files_a and "baseline/calc_roi.py" in files_a)
        p_ev = subprocess.run([sys.executable, os.path.join(agent_dir, "eval", "run_eval.py")],
                              stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        ok("generated eval/run_eval.py passes", p_ev.returncode == 0)
        p_bs_def = subprocess.run([sys.executable, os.path.join(agent_dir, "baseline", "calc_roi.py"),
                                   "--hourly-rate", "120", "--monthly-runs", "20"],
                                  stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        bs_def = json.loads(p_bs_def.stdout.decode("utf-8", "replace")) if p_bs_def.returncode == 0 else {}
        ok("calc_roi.py refuses to report ROI from example rows by default",
           bs_def.get("data_status") == "example_only_not_for_reporting"
           and bs_def.get("annual_saved_yuan") is None)
        p_bs = subprocess.run([sys.executable, os.path.join(agent_dir, "baseline", "calc_roi.py"),
                               "--hourly-rate", "120", "--monthly-runs", "20", "--include-examples"],
                              stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        bs_doc = json.loads(p_bs.stdout.decode("utf-8", "replace")) if p_bs.returncode == 0 else {}
        raw_b = open(os.path.join(agent_dir, "baseline", "baseline.csv"), "rb").read()
        ok("generated baseline.csv carries UTF-8 BOM and trailing newline",
           raw_b.startswith(b"\xef\xbb\xbf") and raw_b.endswith(b"\n"))
        ok("generated baseline/calc_roi.py computes time_saved_pct and annual_saved_yuan",
           bs_doc.get("data_status") == "example_simulation"
           and bs_doc.get("time_saved_pct") == 73.3 and bs_doc.get("annual_saved_yuan") == 15840.0)
        # 4. verify 门禁必须拦截刚 compile 出的未深填骨架，并放行深填后的完整包
        ok("verify_package rejects freshly compiled unfilled agent skeleton",
           bool(verify_package(agent_dir)))
        # 5. 国内办公宿主 feishu 包
        feishu_dir = os.path.join(tmp, "feishu_pkg")
        files_f = compile_package("客诉分流", "feishu", feishu_dir, ["清洗工单", "自动分类", "人工确认回复"])
        ok("feishu package emits blueprint + approval card + Excel CSV eval",
           "WORKFLOW_BLUEPRINT.md" in files_f and "approval-card.example.json" in files_f and "eval/eval_cases.csv" in files_f)
        ok("verify_package rejects unfilled feishu skeleton", bool(verify_package(feishu_dir)))
        # 6. calc_roi.py 口径分级与净收益扣除
        with io.open(os.path.join(agent_dir, "baseline", "baseline.csv"), "a", encoding="utf-8", newline="\n") as fh:
            fh.write("2026-12-27,before,est-1,10,1,估算\n2026-12-27,after,est-1,4,0,估算\n")
        p_est = subprocess.run([sys.executable, os.path.join(agent_dir, "baseline", "calc_roi.py"),
                                "--hourly-rate", "60", "--monthly-runs", "100", "--monthly-tool-cost", "1000"],
                               stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        est_doc = json.loads(p_est.stdout.decode("utf-8", "replace")) if p_est.returncode == 0 else {}
        ok("calc_roi.py marks est- rows as estimated_target_not_measured and deducts tool cost",
           est_doc.get("data_status") == "estimated_target_not_measured"
           and est_doc.get("gross_monthly_saved_yuan") == 600.0
           and est_doc.get("net_monthly_saved_yuan") == -400.0)
        # 7. 深填夹具必须通过 verify_package
        filled_dir = os.path.join(tmp, "filled_agent")
        compile_package("客诉分流", "agent", filled_dir, ["校验工单", "分类打标", "人工发送"])
        _write(os.path.join(filled_dir, "SKILL.md"),
               "---\nname: cs-test\ndescription: test\n---\n# 客诉分流\n| 1 | 校验 | 规则 | 主键去重 100% |\n")
        rich_py = "\n".join([
            "import json, re, sys",
            "RISK_KW = ('12315', '过敏')",
            "def run_pipeline(raw_text):",
            "    s = (raw_text or '').strip()",
            "    if not s: return {'ok': False, 'tier': 'DROP', 'reason': 'empty'}",
            "    masked = re.sub(r'1[3-9]\\d{9}', '[PHONE]', s)",
            "    hit = [k for k in RISK_KW if k in s]",
            "    if hit: return {'ok': True, 'tier': 'R3_HITL', 'masked': masked, 'risk': hit}",
            "    return {'ok': True, 'tier': 'R1_DRAFT', 'masked': masked}",
        ] + [f"_PAD_{i} = {i}" for i in range(20)]) + "\n"
        _write(os.path.join(filled_dir, "scripts", "run_workflow.py"), rich_py)
        rich_cases = [
            {"id": "c1", "kind": "normal", "input": "订单A申请退货", "expect_ok": True},
            {"id": "c2", "kind": "normal", "input": "订单B申请换码", "expect_ok": True},
            {"id": "c3", "kind": "dirty_edge", "input": "   ", "expect_ok": False},
            {"id": "c4", "kind": "dirty_edge", "input": "", "expect_ok": False},
            {"id": "c5", "kind": "risk", "input": "我要投诉12315", "expect_ok": True},
            {"id": "c6", "kind": "risk", "input": "用了过敏红肿", "expect_ok": True},
        ]
        _write(os.path.join(filled_dir, "eval", "cases.jsonl"),
               "\n".join(json.dumps(c, ensure_ascii=False) for c in rich_cases) + "\n")
        ok("verify_package passes deeply filled agent package", verify_package(filled_dir) == [])
        # 8. 相对路径 ./filled_agent 也必须正常定位 eval/run_eval.py（防止 cwd 拼接双倍路径）
        old_cwd = os.getcwd()
        try:
            os.chdir(tmp)
            ok("verify_package handles relative ./path cleanly", verify_package("./filled_agent") == [])
        finally:
            os.chdir(old_cwd)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)

    misses = [lbl for lbl, passed in checks if not passed]
    _emit("[scaffold-gen-selfcheck] checks=%d misses=%d" % (len(checks), len(misses)))
    for m in misses:
        _emit("  FAIL %s" % m)
    return 1 if misses else 0


def main(argv=None):
    args_in = list(sys.argv[1:] if argv is None else argv)
    if "--selfcheck" in args_in:
        return _selfcheck()

    if args_in and args_in[0] == "verify":
        ap = argparse.ArgumentParser(description="校验编译产出的资产包是否已完成业务深填（非空壳骨架）")
        ap.add_argument("cmd")
        ap.add_argument("dir")
        ns = ap.parse_args(args_in)
        errs = verify_package(ns.dir)
        if errs:
            _emit(f"VERIFY FAIL {ns.dir} ({len(errs)} issues):")
            for e in errs:
                _emit(f"  ✘ {e}")
            return 1
        _emit(f"VERIFY PASS {ns.dir}")
        return 0

    if args_in and args_in[0] == "compile":
        ap = argparse.ArgumentParser(description="将诊断工作流编译为可运行多宿主资产包")
        ap.add_argument("cmd")
        ap.add_argument("--name", required=True)
        ap.add_argument("--host", required=True, choices=ALL_HOSTS)
        ap.add_argument("--out", required=True)
        ap.add_argument("--slug", default="", help="可选：显式指定 SKILL.md 的 kebab-case name")
        ap.add_argument("--steps", default="", help="逗号分隔的步骤清单")
        ns = ap.parse_args(args_in)
        steps = [s.strip() for s in re.split(r"[,，→>]+", ns.steps) if s.strip()] if ns.steps else None
        files = compile_package(ns.name, ns.host, ns.out, steps=steps, explicit_slug=ns.slug)
        _emit(f"✔ 已编译 {ns.host} 资产包至 {ns.out}（共 {len(files)} 个文件）：")
        for f in files:
            _emit(f"  - {f}")
        return 0

    ap = argparse.ArgumentParser(description="L2/L3 单文件脚手架生成器（兼容模式；完整包请用 `compile` 子命令）")
    ap.add_argument("--target", required=True, choices=("n8n", "dify", "python"))
    ap.add_argument("--name", required=True)
    ap.add_argument("--out", default="")
    ns = ap.parse_args(args_in)
    content = {"n8n": gen_n8n, "dify": gen_dify, "python": gen_python}[ns.target](ns.name)
    if ns.out:
        _write(ns.out, content + "\n")
        _emit(f"✔ 已生成 {ns.target} 脚手架：{ns.out}")
    else:
        _emit(content)
    return 0


if __name__ == "__main__":
    sys.exit(main())
