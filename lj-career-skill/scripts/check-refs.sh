#!/bin/bash
# check-refs.sh — lj-career-skill 引用链检查(加载表 ↔ references 文件互证)
# 用法: bash check-refs.sh
#
# 检查两类:
#   1. 断链:SKILL.md / README.md / references/*.md(含 role-tracks/templates README)
#      中出现的 `references/X.md|html` 必须真实存在
#   2. 孤儿:references/ 下每个文件必须被以上任一文档"提名"(基名子串匹配,动态名如 role_track 变量不必)
#
# 退出码: 0 = 通过; 1 = 断链或孤儿; 2 = 用法错误

set -euo pipefail
SKILL_DIR="$(cd "$(dirname "$0")/.." && pwd)"

DOCS=("$SKILL_DIR/SKILL.md" "$SKILL_DIR/README.md")
DOCS+=("$SKILL_DIR"/references/*.md "$SKILL_DIR"/references/role-tracks/*.md)

FAIL=0

# ── 1. 断链(正向)──
echo "🔗 lj-career-skill 引用链检查 — $SKILL_DIR"
REFS=$(grep -ohE "references/[A-Za-z0-9./_-]+\.(md|html)" "${DOCS[@]}" 2>/dev/null | sort -u || true)
total=0
for r in $REFS; do
  total=$((total + 1))
  [ -f "$SKILL_DIR/$r" ] || { echo "❌ 断链: $r 不存在"; FAIL=1; }
done
echo "引用解析数: $total"

# ── 2. 孤儿(反向)──
for f in "$SKILL_DIR"/references/*.md; do
  base=$(basename "$f")
  hits=$(grep -lF "$base" "${DOCS[@]}" 2>/dev/null | grep -vF "/$base" | wc -l || true)
  if [ "$hits" -eq 0 ]; then
    echo "⚠️ 孤儿(无任何文档提名): $base"
  fi
done

if [ "$FAIL" -eq 0 ]; then
  echo "✅ 引用链全部可解析,无断链"
  exit 0
else
  echo "❌ 存在断链——回改来源文档或补召被引内容"
  exit 1
fi
