#!/bin/bash
# check-sources.sh — 来源表 URL 健康检查（续跑/收尾用；P2 级）
# 用法: bash check-sources.sh [项目目录] [超时秒数=5]
#
# 扫描全部编号文档，提取 http(s) URL → 去重 → curl -I -L 检查 →
# 报告 可达（2xx/3xx）/ 失效（404/500 等）/ 异常（超时/连接失败）。
# 注意: 403/405 等拒绝 HEAD 的站点计为"可达"（链接活着，只是拒绝头部请求）。
#
# 退出码: 0 = 全部可达（或无 URL）；1 = 有失效/异常；2 = 用法错误

set -euo pipefail
PROJECT_DIR="${1:-}"
TIMEOUT="${2:-5}"
STATE_FILE="$HOME/.lj-skills/state-product.json"

if [ -z "$PROJECT_DIR" ]; then
  [ ! -f "$STATE_FILE" ] && echo "❌ 未找到 state-product.json，无法定位项目目录（传参数或先初始化）" && exit 2
  PROJECT_DIR=$(jq -r '.project_dir // ""' "$STATE_FILE" 2>/dev/null || echo "")
fi
[ -z "$PROJECT_DIR" ] || [ ! -d "$PROJECT_DIR" ] && echo "❌ 项目目录不存在: $PROJECT_DIR" && exit 2

# 提取全部 URL（跨文件去重，按文档来源文件标注）
# 通配与 validate.sh 的 list_docs 同一套：两位数字（含 30 起模块设计篇）+ 单数字 0（产品全貌）+ C1 C2 B1 B2
DOCS=$(find "$PROJECT_DIR" -maxdepth 2 -type f \
  \( -name "[0-9][0-9]-*.md" -o -name "0-*.md" -o -name "C[12]-*.md" -o -name "B[12]-*.md" \) 2>/dev/null | sort)
if [ -z "$DOCS" ]; then
  echo "ℹ️ 无编号文档，跳过来源检查"
  exit 0
fi

# URL → 来源文件映射（首个出现的文件）
URLLIST=""
while IFS= read -r line; do
  url=$(echo "$line" | cut -d' ' -f1)
  src=$(echo "$line" | cut -d' ' -f2-)
  URLLIST="${URLLIST}${url}|${src}\n"
done < <(grep -hoE "https?://[^[:space:]>，。；、」】]+" $DOCS 2>/dev/null | sort -u | while read -r u; do
  SRC=$(grep -l "$u" $DOCS 2>/dev/null | head -1)
  printf '%s %s\n' "$u" "$SRC"
done)

N_URL=$(printf '%b' "$URLLIST" | grep -c . || true)
if [ "$N_URL" -eq 0 ]; then
  echo "ℹ️ 文档中未提取到 URL（来源表为空或全在文末未检出）"
  exit 0
fi

echo "🌐 来源 URL 健康检查 — $PROJECT_DIR（$N_URL 个 URL，超时 ${TIMEOUT}s/个）"
echo ""

OK=0
FAIL=0
while IFS='|' read -r url src; do
  [ -z "$url" ] && continue
  code=$(curl -s -o /dev/null -w "%{http_code}" -I -L --max-time "$TIMEOUT" -A "Mozilla/5.0 (compatible; SourceChecker/1.0)" "$url" 2>/dev/null || echo "000")
  case "$code" in
    2* | 3* | 403 | 405)
      OK=$((OK + 1))
      echo "✅ [$code] $url"
      ;;
    000)
      FAIL=$((FAIL + 1))
      echo "❌ [超时/连接失败] $url"
      echo "   来源: $(basename "$src")"
      ;;
    *)
      FAIL=$((FAIL + 1))
      echo "❌ [$code] $url"
      echo "   来源: $(basename "$src")"
      ;;
  esac
done <<< "$(printf '%b' "$URLLIST")"

echo ""
if [ "$FAIL" -eq 0 ]; then
  echo "✅ $OK/$N_URL 全部可达"
  exit 0
else
  echo "❌ $FAIL/$N_URL 失效或异常——失效链接在来源表中标注'待复核'或移除"
  exit 1
fi
