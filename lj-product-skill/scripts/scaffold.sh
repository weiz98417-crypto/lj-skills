#!/bin/bash
# scaffold.sh — 模板骨架生成（④写 用）
# 用法: bash scaffold.sh <文档编号> [-o <输出文件>]
#
# 从 references/templates/{编号}-*.md 的"二、章节结构与条目基线"表格
# 提取 序号|章节|基线，输出骨架（模板不进上下文，只输出骨架，省 token）：
#   # [{编号}] {模板标题} — 骨架草稿
#   > 决策记录头（writing-standard §一，逐项填：…）
#   ## 1. {章节标题}（条目基线：{基线}）
#   …
#
# 默认输出到 stdout（教练重定向落盘）；-o <文件> 直接写文件。
# 退出码: 0 = 成功；1 = 模板/编号问题；2 = 用法错误

set -euo pipefail
NUM="${1:-}"
OUT=""
if [ "${2:-}" = "-o" ]; then
  OUT="${3:-}"
fi

[ -z "$NUM" ] && echo "用法: bash scaffold.sh <文档编号 如 07|B1|module-design> [-o <输出文件>]" && exit 2

SKILL_DIR="$(cd "$(dirname "$0")/.." && pwd)"
TPL=$(find "$SKILL_DIR/references/templates" -maxdepth 1 -type f -name "${NUM}-*.md" -print -quit 2>/dev/null)
if [ -z "$TPL" ]; then
  echo "❌ 模板不存在: 编号 ${NUM}（参考 references/templates/ 下的文件名）"
  exit 1
fi

# 模板首个 # 标题（含编号，如 "# [0] 产品全貌 — 模板蒸馏稿 v0.1（收尾汇编产物）"）
TITLE=$(grep -m1 "^# " "$TPL" 2>/dev/null | sed 's/^# //')
[ -z "$TITLE" ] && TITLE="${NUM} 产品文档（模板无标题）"

# 章节表行: | 0 | 决策记录头（…） | 固定 |  → 字段序: 空|SEQ|NAME|BASE
ROWS=$(grep -E "^\| *[0-9]+ *\|" "$TPL" 2>/dev/null || true)
if [ -z "$ROWS" ]; then
  echo "❌ 模板 $TPL 未找到章节表（应含 '| 序号 | 章节 | 条目基线 |' 表格）"
  exit 1
fi

gen() {
  echo "# ${TITLE} — 骨架草稿（scaffold.sh 生成）"
  echo ""
  echo "> 决策记录头（writing-standard §一，逐项填：文档类型/阅读对象/适用阶段/版本/信息截止日/证据口径/决策状态）"
  echo ""
  echo "## 章节"
  echo ""
  printf '%s\n' "$ROWS" | while IFS='|' read -r _ SEQ NAME BASE; do
    SEQ=$(echo "$SEQ" | xargs)
    NAME=$(echo "$NAME" | xargs)
    BASE=$(echo "$BASE" | xargs)
    if [ "$SEQ" = "0" ]; then
      echo "（§0 决策记录头 = 上方头部模板，按 writing-standard §一 填写；决策状态/版本随进度更新）"
    else
      echo "## ${SEQ}. ${NAME}"
      if [ -n "$BASE" ]; then
        echo ""
        echo "条目基线：${BASE}"
      fi
      echo ""
    fi
  done
}

if [ -n "$OUT" ]; then
  gen > "$OUT"
  echo "✅ 骨架已写入 $OUT（章节数: $(printf '%s\n' "$ROWS" | grep -cE "^\| *[1-9]")）"
else
  gen
fi
exit 0
