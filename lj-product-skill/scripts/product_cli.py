#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""product_cli.py — lj-product-skill 跨平台项目脚手架 CLI（替代 Windows 原生不可用的 .sh 脚本）。

覆盖：
  init <project_dir>                  初始化 .lj/ 与 00-立项简报.md 骨架
  progress [project_dir]              扫描编号文档状态（草稿/已冻结）与下一步建议
  freeze <doc_path>                   把文档头部的「决策状态」标为已冻结并追加 .lj/ledger.md
  check-refs [project_dir]            核对文档间编号引用是否全部指向真实存在的文件
  impact <doc_id> [project_dir]       沿着 backbone 依赖图 + 实际引用计算下游受影响文档（BFS）
  export [project_dir] [--out file]   按编号顺序汇编全部文档为单文件 Markdown 合集
  --selfcheck                         离线自检
"""

import argparse
import io
import os
import re
import sys
import time
from collections import deque

# 来自 references/backbone.md 的完整上游→下游依赖边（阶段 0 → 1 → 2 → 3 → 4）
BACKBONE_EDGES = {
    "00": ["01", "02", "03"],
    "01": ["04", "07", "10", "11"],
    "02": ["05", "12"],
    "03": ["05"],
    "04": ["05", "11", "16"],
    "05": ["06", "07", "08", "09", "10"],
    "06": ["11", "12", "13", "14", "15", "16", "17", "18"],
    "07": ["08"],
    "08": ["09", "10"],
    "09": ["10", "12", "13"],
    "10": ["12", "17"],
    "11": ["12", "13"],
    "12": ["14", "15", "16", "18"],
    "13": ["15"],
    "14": ["15", "18"],
    "15": ["19", "20", "21", "22", "23", "24", "25", "26", "27", "28"],
    "16": ["17", "18"],
    "17": ["18"],
}

DOC_FILE_RE = re.compile(r"^([0-9]{2}|0|C[12]|B[12])-.*\.md$")
# 先剥离 URL、代码块与日期，再只匹配带 § 或「引用/消费/参考/承接/见」语境的文档编号引用
_STRIP_NOISE_RE = re.compile(
    r"```[\s\S]*?```|https?://\S+|\b20\d{2}-\d{1,2}-\d{1,2}\b|\b\d{1,2}-\d{1,2}-20\d{2}\b"
)
REF_SECTION_RE = re.compile(r"(?<![\dA-Za-z\-])(0[0-9]|[12][0-9]|C[12]|B[12])-(?:§\s*\d+|\d+-\d*[xX]?)")
REF_CONTEXT_RE = re.compile(r"(?:参考|引用|消费|承接|回改|见)\s*(?:文档\s*)?(0[0-9]|[12][0-9]|C[12]|B[12])(?:-|\b)")
STATUS_RE = re.compile(r"^>\s*决策状态[：:]\s*(.+)$", re.M)


def extract_doc_refs(text, self_id=""):
    cleaned = _STRIP_NOISE_RE.sub(" ", text or "")
    found = set(REF_SECTION_RE.findall(cleaned)) | set(REF_CONTEXT_RE.findall(cleaned))
    found.discard(self_id)
    return sorted(found)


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


def _scan_docs(project_dir):
    docs = {}
    if not os.path.isdir(project_dir):
        return docs
    for fn in sorted(os.listdir(project_dir)):
        m = DOC_FILE_RE.match(fn)
        if not m:
            continue
        fp = os.path.join(project_dir, fn)
        if not os.path.isfile(fp):
            continue
        txt = io.open(fp, encoding="utf-8", errors="replace").read()
        sm = STATUS_RE.search(txt)
        status = sm.group(1).strip() if sm else "未标注"
        refs = extract_doc_refs(txt, self_id=m.group(1))
        docs[m.group(1)] = {"id": m.group(1), "file": fn, "path": fp,
                            "status": status, "refs": refs, "text": txt}
    return docs


def compute_impact(doc_id, docs):
    """沿 backbone 依赖图 + 文档内实际引用做 BFS，返回下游受影响文档列表（含原因）。"""
    adj = {}
    for src, targets in BACKBONE_EDGES.items():
        adj.setdefault(src, set()).update(targets)
    for did, info in docs.items():
        for upstream in info["refs"]:
            adj.setdefault(upstream, set()).add(did)

    visited = {doc_id}
    q = deque([(doc_id, 0)])
    affected = []
    while q:
        cur, depth = q.popleft()
        for nxt in sorted(adj.get(cur, ())):
            if nxt in visited:
                continue
            visited.add(nxt)
            q.append((nxt, depth + 1))
            if nxt in docs:
                affected.append({"id": nxt, "file": docs[nxt]["file"],
                                 "depth": depth + 1, "status": docs[nxt]["status"],
                                 "via": cur})
            else:
                affected.append({"id": nxt, "file": "(未创建)",
                                 "depth": depth + 1, "status": "缺失",
                                 "via": cur})
    return affected


def cmd_init(project_dir):
    os.makedirs(os.path.join(project_dir, ".lj"), exist_ok=True)
    brief = os.path.join(project_dir, "00-立项简报.md")
    if not os.path.isfile(brief):
        io.open(brief, "w", encoding="utf-8", newline="\n").write(
            "# 00 · 立项简报\n\n"
            "> 决策状态：草稿\n"
            "> 证据口径：待补充\n\n"
            "## 一句话定义\n\n"
            "## 真实问题\n\n"
            "## 先为谁\n\n"
            "## 非目标\n\n"
            "## 已知约束\n\n"
            "## 进入条件\n"
        )
    ledger = os.path.join(project_dir, ".lj", "ledger.md")
    if not os.path.isfile(ledger):
        io.open(ledger, "w", encoding="utf-8", newline="\n").write("# 冻结台账\n\n")
    _emit(f"✔ 已初始化：{project_dir}")
    return 0


def cmd_progress(project_dir):
    docs = _scan_docs(project_dir)
    if not docs:
        _emit(f"（{project_dir} 下未发现编号产品文档）")
        return 0
    frozen = sum(1 for d in docs.values() if "冻结" in d["status"])
    _emit(f"# 产品文档进度 · 共 {len(docs)} 篇（已冻结 {frozen} 篇）\n")
    _emit("| 编号 | 文件 | 决策状态 | 引用上游 |")
    _emit("|---|---|---|---|")
    for did in sorted(docs):
        d = docs[did]
        _emit(f"| {did} | {d['file']} | {d['status']} | {', '.join(d['refs']) or '—'} |")
    return 0


def cmd_freeze(doc_path):
    if not os.path.isfile(doc_path):
        _emit(f"✘ 文档不存在：{doc_path}")
        return 2
    txt = io.open(doc_path, encoding="utf-8", errors="replace").read()
    today = time.strftime("%Y-%m-%d")
    new_line = f"> 决策状态：已冻结（{today}）"
    if STATUS_RE.search(txt):
        new_txt = STATUS_RE.sub(new_line, txt, count=1)
    else:
        lines = txt.splitlines()
        insert_at = 1 if lines and lines[0].startswith("#") else 0
        lines.insert(insert_at, new_line)
        new_txt = "\n".join(lines) + "\n"
    tmp = doc_path + ".tmp"
    io.open(tmp, "w", encoding="utf-8", newline="\n").write(new_txt)
    os.replace(tmp, doc_path)
    proj = os.path.dirname(os.path.abspath(doc_path))
    ledger_dir = os.path.join(proj, ".lj")
    os.makedirs(ledger_dir, exist_ok=True)
    with io.open(os.path.join(ledger_dir, "ledger.md"), "a", encoding="utf-8", newline="\n") as fh:
        fh.write(f"- {today} 冻结 `{os.path.basename(doc_path)}`\n")
    _emit(f"✔ 已冻结：{doc_path}")
    return 0


def cmd_check_refs(project_dir):
    docs = _scan_docs(project_dir)
    broken = []
    for did, info in sorted(docs.items()):
        for r in info["refs"]:
            if r not in docs:
                broken.append((info["file"], r))
    if broken:
        for fn, r in broken:
            _emit(f"✘ 断链：{fn} 引用了不存在的文档编号 {r}")
        return 1
    _emit(f"✔ 引用完整：检查 {len(docs)} 篇文档，断链 0")
    return 0


def cmd_export(project_dir, out_path):
    docs = _scan_docs(project_dir)
    if not docs:
        _emit("✘ 没有可导出的编号文档")
        return 1
    target = out_path or os.path.join(project_dir, "0-产品文档合集.md")
    parts = [f"# 产品文档合集（{time.strftime('%Y-%m-%d')}）\n"]
    for did in sorted(docs):
        parts.append(f"\n---\n\n<!-- source: {docs[did]['file']} -->\n\n")
        parts.append(docs[did]["text"].strip() + "\n")
    io.open(target, "w", encoding="utf-8", newline="\n").write("\n".join(parts))
    _emit(f"✔ 已导出 {len(docs)} 篇文档至：{target}")
    return 0


def _selfcheck():
    import shutil, tempfile
    tmp = tempfile.mkdtemp(prefix="lj_prod_cli_")
    try:
        cmd_init(tmp)
        io.open(os.path.join(tmp, "01-市场洞察.md"), "w", encoding="utf-8").write(
            "# 01\n> 决策状态：已冻结（2026-12-26）\n日期 2026-12-26 与 05-03-2026 不是引用；参考 00-§1\n")
        io.open(os.path.join(tmp, "05-战略定位.md"), "w", encoding="utf-8").write(
            "# 05\n> 决策状态：已冻结（2026-12-26）\n消费 01 §2 与 02-12-x\n")
        docs = _scan_docs(tmp)
        imp = compute_impact("00", docs)
        imp_ids = {x["id"] for x in imp}
        refs_01 = docs["01"]["refs"]
        ok_date_clean = (refs_01 == ["00"])
        ok_graph = ("01" in imp_ids and "05" in imp_ids and "18" in imp_ids and len(docs) == 3)
        misses = int(not ok_date_clean) + int(not ok_graph)
        _emit("[product-cli-selfcheck] checks=2 misses=%d" % misses)
        return 0 if misses == 0 else 1
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def main(argv=None):
    args_in = list(sys.argv[1:] if argv is None else argv)
    if "--selfcheck" in args_in:
        return _selfcheck()
    ap = argparse.ArgumentParser(description="lj-product-skill 跨平台 CLI")
    sub = ap.add_subparsers(dest="cmd")

    p_init = sub.add_parser("init")
    p_init.add_argument("dir")
    p_prog = sub.add_parser("progress")
    p_prog.add_argument("dir", nargs="?", default=".")
    p_frz = sub.add_parser("freeze")
    p_frz.add_argument("doc")
    p_cr = sub.add_parser("check-refs")
    p_cr.add_argument("dir", nargs="?", default=".")
    p_imp = sub.add_parser("impact")
    p_imp.add_argument("doc_id")
    p_imp.add_argument("dir", nargs="?", default=".")
    p_exp = sub.add_parser("export")
    p_exp.add_argument("dir", nargs="?", default=".")
    p_exp.add_argument("--out", default="")

    ns = ap.parse_args(args_in)
    if ns.cmd == "init":
        return cmd_init(ns.dir)
    if ns.cmd == "progress":
        return cmd_progress(ns.dir)
    if ns.cmd == "freeze":
        return cmd_freeze(ns.doc)
    if ns.cmd == "check-refs":
        return cmd_check_refs(ns.dir)
    if ns.cmd == "impact":
        docs = _scan_docs(ns.dir)
        affected = compute_impact(ns.doc_id, docs)
        existing = [x for x in affected if x["file"] != "(未创建)"]
        _emit(f"# 变更影响分析：上游 `{ns.doc_id}` → 已存在下游 {len(existing)} 篇（全部规划下游 {len(affected)} 篇）\n")
        for x in existing:
            _emit(f"- 深度 {x['depth']} · `{x['file']}`（{x['status']}，经由 `{x['via']}`）")
        return 0
    if ns.cmd == "export":
        return cmd_export(ns.dir, ns.out)
    ap.print_help()
    return 2


if __name__ == "__main__":
    sys.exit(main())
