#!/bin/bash
# search-exemplar.sh — 示例库检索（⑤验丰富度审批员比对用）
# 用法: bash search-exemplar.sh <关键词> [项目目录] [每库条数上限=20]
#
# 读 .lj/exemplar-path（JSON: {"库名": "路径"}），在每个示例库目录内
# 递归扫描 .md 文件，输出匹配的 库名|相对文件|行号|行内容，
# 供教练快速定位示例库中与当前文档/主题最可比的章节（无需凭记忆翻库）。
#
# 退出码: 0 = 有匹配；1 = 无匹配/配置缺失/项目目录无效；2 = 用法错误

set -euo pipefail
QUERY="${1:-}"
PROJECT_DIR="${2:-}"
LIMIT="${3:-20}"
STATE_FILE="$HOME/.lj-skills/state-product.json"

[ -z "$QUERY" ] && echo "用法: bash search-exemplar.sh <关键词> [项目目录] [每库条数上限]" && exit 2

# 项目目录缺省读 state-product.json
if [ -z "$PROJECT_DIR" ]; then
  [ ! -f "$STATE_FILE" ] && echo "❌ 未找到 state-product.json，无法定位项目目录（传参数或先初始化）" && exit 1
  PROJECT_DIR=$(jq -r '.project_dir // ""' "$STATE_FILE" 2>/dev/null || echo "")
fi
[ -z "$PROJECT_DIR" ] || [ ! -d "$PROJECT_DIR" ] && echo "❌ 项目目录不存在: $PROJECT_DIR" && exit 1

CONFIG="$PROJECT_DIR/.lj/exemplar-path"
if [ ! -f "$CONFIG" ]; then
  echo "ℹ️ 无示例库配置（.lj/exemplar-path 不存在）——示例库比对跳过，用模板章节基线 + writing-standard 纪律"
  exit 1
fi

# 解析 JSON 配置（健壮解析：逐项输出 name<TAB>path；解析失败不退出）
MAP=$(jq -r 'to_entries[] | [.key, .value] | @tsv' "$CONFIG" 2>/dev/null || true)
if [ -z "$MAP" ]; then
  echo "❌ exemplar-path 不是合法 JSON（应为 {\"库名\": \"路径\"}）"
  exit 1
fi

TOTAL=0
echo "🔍 示例库检索: \"$QUERY\"（每库上限 $LIMIT 条）"
echo ""

while IFS=$'\t' read -r NAME RAW; do
  PATH_EXP="${RAW/#\~/$HOME}"
  if [ ! -d "$PATH_EXP" ]; then
    echo "⚠️ 库 [$NAME] 目录不存在: $PATH_EXP（跳过）"
    continue
  fi
  # cd 到库根，grep 输出相对路径；-F 固定串防关键词被当正则
  HITS=$(cd "$PATH_EXP" && grep -rIn -F --include="*.md" --include="*.markdown" "$QUERY" . 2>/dev/null | head -n "$LIMIT" || true)
  N=$(printf '%s\n' "$HITS" | grep -c . || true)
  if [ "$N" -gt 0 ]; then
    echo "── 库 [$NAME]（$N 条）──"
    printf '%s\n' "$HITS" | sed 's|^\./||; s|^|  |'
    echo ""
    TOTAL=$((TOTAL + N))
  fi
done <<< "$MAP"

if [ "$TOTAL" -eq 0 ]; then
  echo "无匹配：示例库中未找到 \"$QUERY\"（可换关键词，或该主题无先例可比对，用模板基线兜底）"
  exit 1
fi
echo "✅ 共 $TOTAL 条匹配"
exit 0
