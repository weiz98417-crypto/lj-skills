#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""scaffold_gen.py — lj-efficiency-skill 可运行工作流脚手架生成器（n8n / Dify / Python）。

让诊断产出不再止步于 Markdown 路线图，当天即可导入或运行最小可行原型。

用法:
  python scripts/scaffold_gen.py --target n8n|dify|python --name "周报汇总" [--out path]
  python scripts/scaffold_gen.py --selfcheck
"""

import argparse
import io
import json
import os
import sys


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
        f'"""[MVP] {name} — 单文件自动化脚手架（零依赖，先跑通输入→校验→输出）"""\n\n'
        "import json, os, sys\n\n"
        "def run_pipeline(raw_text):\n"
        "    # 在此接入实际数据源与模型 API（密钥通过环境变量注入，勿硬编码）\n"
        "    if not raw_text.strip():\n"
        "        return {'ok': False, 'error': 'empty input'}\n"
        "    return {'ok': True, 'chars': len(raw_text), 'summary_stub': raw_text[:200]}\n\n"
        "if __name__ == '__main__':\n"
        "    data = sys.stdin.read() if len(sys.argv) < 2 else open(sys.argv[1], encoding='utf-8').read()\n"
        "    print(json.dumps(run_pipeline(data), ensure_ascii=False, indent=2))\n"
    )


def _selfcheck():
    n = json.loads(gen_n8n("测试流程"))
    d = gen_dify("测试流程")
    p = gen_python("测试流程")
    ok = (len(n["nodes"]) == 4 and "workflow:" in d and "def run_pipeline" in p)
    _emit("[scaffold-gen-selfcheck] checks=3 misses=%d" % (0 if ok else 1))
    return 0 if ok else 1


def main(argv=None):
    args_in = list(sys.argv[1:] if argv is None else argv)
    if "--selfcheck" in args_in:
        return _selfcheck()
    ap = argparse.ArgumentParser(description="L2/L3 工作流脚手架生成器")
    ap.add_argument("--target", required=True, choices=("n8n", "dify", "python"))
    ap.add_argument("--name", required=True)
    ap.add_argument("--out", default="")
    ns = ap.parse_args(args_in)
    content = {"n8n": gen_n8n, "dify": gen_dify, "python": gen_python}[ns.target](ns.name)
    if ns.out:
        d = os.path.dirname(ns.out)
        if d:
            os.makedirs(d, exist_ok=True)
        io.open(ns.out, "w", encoding="utf-8", newline="\n").write(content + "\n")
        _emit(f"✔ 已生成 {ns.target} 脚手架：{ns.out}")
    else:
        _emit(content)
    return 0


if __name__ == "__main__":
    sys.exit(main())
