#!/bin/bash
# archive-source.sh — 抓取 URL 正文为 Markdown 原文存档（D1 数字纪律：来源可回访）
# 用法: bash archive-source.sh <URL> <存档目录> [文件名slug]
# 依赖: anysearch CLI extract（默认）；失败时退出 1 并提示降级（T3 标记 / 手动粘贴正文）
set -euo pipefail
ANYSEARCH="$HOME/.claude/skills/anysearch/scripts/anysearch_cli.py"

URL="${1:-}"
OUTDIR="${2:-}"
SLUG="${3:-}"
[ -z "$URL" ] && echo "用法: bash archive-source.sh <URL> <存档目录> [slug]（URL 必填）" >&2 && exit 2
[ -z "$OUTDIR" ] && OUTDIR="$HOME/lj-projects/sources"
mkdir -p "$OUTDIR"

DATE=$(date +%Y-%m-%d)
[ -z "$SLUG" ] && SLUG=$(echo "$URL" | md5sum | cut -c1-8)
OUTFILE="$OUTDIR/${DATE}-${SLUG}.md"

PY="$(command -v python3 || command -v python)"
if "$PY" "$ANYSEARCH" extract "$URL" > "$OUTFILE" 2> "$OUTFILE.err"; then
  rm -f "$OUTFILE.err"
  echo "OK: $OUTFILE"
else
  rm -f "$OUTFILE" "$OUTFILE.err"
  echo "ARCHIVE_FAILED: $URL (anysearch extract 失败: 站点限制或 CLI 不可用)" >&2
  echo "降级: 引用该来源按 T3 标记; 或手动复制正文保存到 $OUTDIR" >&2
  exit 1
fi
