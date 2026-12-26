#!/bin/bash
# freeze.sh — 冻结自动化（⑥冻 用；替代手动三连：改决策状态/写 ledger/推 state）
# 用法: bash freeze.sh <文档文件> [项目目录]
#
# 1. 文档决策头: "> 决策状态：" → "> 决策状态：已冻结（{日期}）"（幂等，已冻结则跳过）
# 2. 文档尾部追加冻结戳: "> 冻结：{日期}（freeze.sh）"（幂等）
# 3. .lj/ledger.md 追加冻结时间线（append-only；文件不存在则创建）
# 4. state-product.json checkpoints_passed 追加 "freeze-{编号}"（去重）
#
# 注意: 本脚本只做机械动作；双 agent 必修清零 + 用户确认在调用前由教练完成
# 退出码: 0 = 完成；1 = 失败；2 = 用法错误

set -euo pipefail
DOC="${1:-}"
PROJECT_DIR="${2:-}"
STATE_FILE="$HOME/.lj-skills/state-product.json"

[ -z "$DOC" ] && echo "用法: bash freeze.sh <文档文件> [项目目录]" && exit 2
[ ! -f "$DOC" ] && echo "❌ 文档不存在: $DOC" && exit 1

BASE=$(basename "$DOC")
# 编号文档形态与 validate.sh 的 list_docs 一致：两位数字（含 backbone 的 30 起模块设计篇）
# + 单数字 0（收尾汇编《产品全貌》——旧通配只认两位数字，收尾那篇根本冻不了）
case "$BASE" in
  [0-9][0-9]-*.md | 0-*.md | C[12]-*.md | B[12]-*.md) ;;
  *) echo "❌ 非编号文档（应为 NN-*.md / 0-*.md / C[12]-*.md / B[12]-*.md）: $BASE" && exit 1 ;;
esac
NUM=$(echo "$BASE" | cut -d- -f1)
TODAY=$(date +%Y-%m-%d)

# 项目目录缺省读 state-product.json
if [ -z "$PROJECT_DIR" ]; then
  [ ! -f "$STATE_FILE" ] && echo "❌ 未找到 state-product.json，无法定位项目目录（传参数或先初始化）" && exit 1
  PROJECT_DIR=$(jq -r '.project_dir // ""' "$STATE_FILE" 2>/dev/null || echo "")
fi
[ -z "$PROJECT_DIR" ] || [ ! -d "$PROJECT_DIR" ] && echo "❌ 项目目录不存在: $PROJECT_DIR" && exit 1

echo "🧊 冻结 $BASE（$TODAY）"

# 1. 决策头 决策状态
if grep -q "^> 决策状态：" "$DOC"; then
  sed -i "s|^> 决策状态：.*|> 决策状态：已冻结（$TODAY）|" "$DOC"
  echo "  ✅ 决策头: 决策状态 → 已冻结（$TODAY）"
else
  echo "  ⚠️ 决策头无 '> 决策状态：' 行（writing-standard §一），跳过状态更新"
fi

# 2. 尾部冻结戳（幂等）
if ! grep -q "^> 冻结：$TODAY" "$DOC"; then
  printf '\n---\n> 冻结：%s（freeze.sh）\n' "$TODAY" >> "$DOC"
  echo "  ✅ 尾部冻结戳已追加"
else
  echo "  ⏭️ 尾部已有今日冻结戳，跳过"
fi

# 3. ledger 时间线
LEDGER="$PROJECT_DIR/.lj/ledger.md"
if [ ! -f "$LEDGER" ]; then
  printf '# 冻结时间线（append-only）\n\n' > "$LEDGER"
fi
printf -- "- %s 冻结 %s\n" "$TODAY" "$BASE" >> "$LEDGER"
echo "  ✅ ledger.md 已追加: $BASE"

# 4. state-product.json checkpoints_passed（去重追加）
if [ -f "$STATE_FILE" ]; then
  KEY="freeze-$NUM"
  if jq -e ".checkpoints_passed | index(\"$KEY\")" "$STATE_FILE" >/dev/null 2>&1; then
    echo "  ⏭️ state-product.json 已有 $KEY，跳过"
  else
    jq ".checkpoints_passed += [\"$KEY\"]" "$STATE_FILE" > "$STATE_FILE.tmp" && mv "$STATE_FILE.tmp" "$STATE_FILE"
    echo "  ✅ state-product.json 已追加: $KEY"
  fi
else
  echo "  ⚠️ 未找到 state-product.json（跳过状态推进）"
fi

echo "✅ 冻结完成: $BASE"
exit 0
