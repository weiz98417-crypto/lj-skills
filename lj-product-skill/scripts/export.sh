#!/bin/bash
# export.sh — 全套文档导出（收尾"信号建议导出全套"用）
# 用法: bash export.sh [项目目录]
#
# 按编号顺序（00, 01…29, 30 起的模块设计篇, B1, B2, C1, C2）收集全部编号文档，
# 收尾汇编《产品全貌》（单数字 0）排在最后（它是全套的导航页，不是第 40 篇文档）→
# 输出到 .lj/export/：
#   全套文档.md  — 带目录（编号/标题清单），分隔线 + 原文
#   全套文档.html — 目录 + <pre> 原文（保真不渲染，无需 md 渲染器）
#
# 退出码: 0 = 导出完成；1 = 无文档可导出/失败；2 = 用法错误

set -euo pipefail
PROJECT_DIR="${1:-}"
STATE_FILE="$HOME/.lj-skills/state-product.json"

if [ -z "$PROJECT_DIR" ]; then
  [ ! -f "$STATE_FILE" ] && echo "❌ 未找到 state-product.json，无法定位项目目录（传参数或先初始化）" && exit 2
  PROJECT_DIR=$(jq -r '.project_dir // ""' "$STATE_FILE" 2>/dev/null || echo "")
fi
[ -z "$PROJECT_DIR" ] || [ ! -d "$PROJECT_DIR" ] && echo "❌ 项目目录不存在: $PROJECT_DIR" && exit 2

# 编号排序天然正确：ASCII '0'(48) < 'B'(66) < 'C'(67) → 00…28, 30 起模块篇, B1, B2, C1, C2
# 单数字 0（产品全貌）在 ASCII 里排在 "00" 之前，所以单独取出来放末尾——收尾汇编必须压轴
DOCS=$(find "$PROJECT_DIR" -maxdepth 2 -type f -name "*.md" \
  \( -name "[0-9][0-9]-*.md" -o -name "B[12]-*.md" -o -name "C[12]-*.md" \) 2>/dev/null | LC_ALL=C sort)
OVERVIEW=$(find "$PROJECT_DIR" -maxdepth 2 -type f -name "0-*.md" 2>/dev/null | LC_ALL=C sort)
DOCS=$(printf '%s\n%s\n' "$DOCS" "$OVERVIEW" | sed '/^$/d')
N_DOCS=$(printf '%s\n' "$DOCS" | grep -c . || true)
if [ "$N_DOCS" -eq 0 ]; then
  echo "ℹ️ 无编号文档可导出"
  exit 1
fi

OUT_DIR="$PROJECT_DIR/.lj/export"
mkdir -p "$OUT_DIR"
MD="$OUT_DIR/全套文档.md"
HTML="$OUT_DIR/全套文档.html"

# ── Markdown 导出 ──
{
  echo "# 全套产品文档（$(date +%Y-%m-%d) 导出，共 $N_DOCS 篇）"
  echo ""
  echo "## 目录"
  for doc in $DOCS; do
    TITLE=$(grep -m1 "^# " "$doc" 2>/dev/null | sed 's/^# //')
    echo "- $(basename "$doc")：${TITLE:-（无标题）}"
  done
  echo ""
  for doc in $DOCS; do
    echo ""
    echo "---"
    echo ""
    echo "# [$(basename "$doc")]"
    echo ""
    cat "$doc"
    echo ""
  done
} > "$MD"
echo "✅ Markdown: $MD"

# ── HTML 导出（保真：<pre> 原文，转义 <>&）──
html_escape() {
  sed 's/&/\&amp;/g; s/</\&lt;/g; s/>/\&gt;/g'
}
{
  echo "<!DOCTYPE html>"
  echo "<html lang=\"zh-CN\"><head><meta charset=\"utf-8\">"
  echo "<title>全套产品文档</title>"
  echo "<style>body{max-width:900px;margin:2em auto;font-family:system-ui,sans-serif;line-height:1.7}"
  echo "h1{font-size:1.5em;margin-top:2em;border-bottom:2px solid #ddd;padding-bottom:.3em}"
  echo "pre{white-space:pre-wrap;word-break:break-word;background:#fafafa;border:1px solid #eee;border-radius:6px;padding:1em;font-size:.9em}"
  echo "h2{font-size:1.1em}</style></head><body>"
  echo "<h1>全套产品文档（$(date +%Y-%m-%d) 导出，共 $N_DOCS 篇）</h1>"
  for doc in $DOCS; do
    TITLE=$(grep -m1 "^# " "$doc" 2>/dev/null | sed 's/^# //')
    echo "<h2>$(basename "$doc")：${TITLE:-（无标题）}</h2>"
    echo "<pre>"
    cat "$doc" | html_escape
    echo "</pre>"
  done
  echo "</body></html>"
} > "$HTML"
echo "✅ HTML: $HTML"
echo "✅ 导出完成（$N_DOCS 篇）"
exit 0
