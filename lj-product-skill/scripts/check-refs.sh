#!/bin/bash
# check-refs.sh — 全项目引用链检查（比 validate.sh 的单文档校验更强）
# 用法: bash check-refs.sh [项目目录]
#
# 扫描全部编号文档（NN-*.md / 0-*.md 收尾汇编 / C[12]-*.md / B[12]-*.md）中的两类引用：
#   1. 行号引用: 02-12-1 → 该完整引用串须存在于被引文档（行号引用精确校验，与 validate.sh O/T 判据同源）
#   2. 章节引用: 02-§12 / 03-§11 → 被引文档的 ## 章节数须 ≥ 章节号
# 提示级（不拦截）：通配行号（02-12-x）、无法解析格式、被引文档缺模板前缀
#
# 用途: 续跑前/门禁前全量扫一遍，防跨文档引用漂移（文档即状态原则的引用侧校验）
# 退出码: 0 = 无断链；1 = 有断链；2 = 用法错误

set -euo pipefail
PROJECT_DIR="${1:-}"
STATE_FILE="$HOME/.lj-skills/state-product.json"

if [ -z "$PROJECT_DIR" ]; then
  [ ! -f "$STATE_FILE" ] && echo "❌ 未找到 state-product.json，无法定位项目目录（传参数或先初始化）" && exit 2
  PROJECT_DIR=$(jq -r '.project_dir // ""' "$STATE_FILE" 2>/dev/null || echo "")
fi
[ -z "$PROJECT_DIR" ] || [ ! -d "$PROJECT_DIR" ] && echo "❌ 项目目录不存在: $PROJECT_DIR" && exit 2

# 编号文档通配与 validate.sh 的 list_docs 同一套：两位数字（含 backbone 的 30 起模块设计篇）
# + 单数字 0（收尾汇编《产品全貌》）+ 增量包 C1 C2 B1 B2
DOCS=$(find "$PROJECT_DIR" -maxdepth 2 -type f \
  \( -name "[0-9][0-9]-*.md" -o -name "0-*.md" -o -name "C[12]-*.md" -o -name "B[12]-*.md" \) 2>/dev/null | sort)
N_DOCS=$(printf '%s\n' "$DOCS" | grep -c . || true)
if [ "$N_DOCS" -eq 0 ]; then
  echo "ℹ️ 项目目录中未发现编号文档，无需检查"
  exit 0
fi

echo "🔗 全项目引用链检查 — $PROJECT_DIR（$N_DOCS 篇）"
echo ""

FAIL=0
TOTAL_REF=0
BROKEN=""
WARN=""

for doc in $DOCS; do
  BASE=$(basename "$doc")
  # 行号引用（02-12-1）与章节引用（02-§12）分开提取；排除文档自身编号表的误匹配（无 - 分隔不命中）
  # 编号段用 [0-9][0-9]（不是 0[0-9]|1[0-9]|2[0-9]）——backbone 的模块设计篇从 30 起，
  # 只列到 29 就把 30-§2 这类引用整条放过，与 validate.sh 判据 4 的抽法也不一致
  REFS=$(sed -E 's/[0-9]{4}-[0-9]{2}-[0-9]{2}/ /g' "$doc" 2>/dev/null | grep -oE "\b([0-9][0-9]|C[12]|B[12])-(§[0-9]+|[0-9]{1,2}-[0-9]{1,2})" 2>/dev/null | sort -u || true)
  for ref in $REFS; do
    TOTAL_REF=$((TOTAL_REF + 1))
    NUM=$(echo "$ref" | cut -d- -f1)
    REST=$(echo "$ref" | cut -d- -f2-)
    SRCDOC=$(find "$PROJECT_DIR" -maxdepth 2 -type f -name "${NUM}-*.md" -print -quit 2>/dev/null)
    if [ -z "$SRCDOC" ]; then
      FAIL=1
      BROKEN="${BROKEN}$BASE → $ref（被引文档不存在）\n"
      continue
    fi
    case "$REST" in
      §[0-9]*)
        N=${REST#§}
        CNT=$(grep -c "^## " "$SRCDOC" 2>/dev/null || true)
        if [ "$CNT" -lt "$N" ]; then
          FAIL=1
          BROKEN="${BROKEN}$BASE → $ref（被引文档仅 $CNT 个 ## 章节）\n"
        fi
        ;;
      *-x|*-X)
        WARN="${WARN}$BASE → $ref（通配行号，跳过精确校验）\n"
        ;;
      *)
        if ! grep -Fq "$ref" "$SRCDOC" 2>/dev/null; then
          FAIL=1
          BROKEN="${BROKEN}$BASE → $ref（行号不存在于被引文档）\n"
        fi
        ;;
    esac
  done
done

echo "引用总数: $TOTAL_REF"
if [ -n "$BROKEN" ]; then
  echo ""
  echo "❌ 断链（$FAIL 组触发拦截）:"
  printf '%b' "$BROKEN" | sed 's/^/  /'
fi
if [ -n "$WARN" ]; then
  echo ""
  echo "⚠️ 提示级:"
  printf '%b' "$WARN" | sed 's/^/  /'
fi
echo ""
if [ "$FAIL" -eq 0 ]; then
  echo "✅ 引用链全部可解析"
  exit 0
else
  echo "❌ 引用链存在断链——回改来源文档或补写被引内容，不要在本篇私改"
  exit 1
fi
