#!/bin/bash
# progress.sh — lj-product-skill 项目进度扫描（续跑入口调用）
# 用法: bash progress.sh [项目目录]（缺省用 ~/.lj-skills/state-product.json 的 project_dir）
#
# 输出: 进度报告（resume.md 的固定格式），并按阶段汇总完成/进行中/未开始
#
# 编号从哪来：阶段分组与必选编号**现读 references/backbone.md 的全局编号表**（scripts/doc-set.sh），
# 本脚本不再另抄一份 STAGE1..STAGE4OPT 镜像——旧镜像既漏 30 起的模块设计篇，也让《产品全貌》
# 只能靠硬编码文件名 "0-产品全貌.md" 认（换个名字就扫不到）。
# 阶段名是给人看的标签，不是编号表，所以留在这里。

set -euo pipefail
STATE_FILE="$HOME/.lj-skills/state-product.json"
SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
SKILL_DIR="$(dirname "$SCRIPT_DIR")"
# shellcheck source=doc-set.sh
[ -f "$SCRIPT_DIR/doc-set.sh" ] && . "$SCRIPT_DIR/doc-set.sh"

PROJECT_DIR="${1:-}"
if [ -z "$PROJECT_DIR" ] && [ -f "$STATE_FILE" ]; then
  PROJECT_DIR=$(jq -r '.project_dir // ""' "$STATE_FILE" 2>/dev/null || echo "")
fi
[ -z "$PROJECT_DIR" ] && echo "未找到项目目录" && exit 1
[ ! -d "$PROJECT_DIR" ] && echo "项目目录不存在: $PROJECT_DIR" && exit 1

# ── 项目内实存的全部编号文档（与 validate.sh 的 list_docs 同一套通配）──
ALL_NUMS=$(find "$PROJECT_DIR" -maxdepth 2 -type f -name "*.md" \
  \( -name "[0-9][0-9]-*.md" -o -name "0-*.md" -o -name "C[12]-*.md" -o -name "B[12]-*.md" \) \
  2>/dev/null | sed -E 's#.*/##; s/^([0-9]{2}|0|C[12]|B[12])-.*/\1/' | LC_ALL=C sort -u)

PROFILE=""
if [ -f "$PROJECT_DIR/.lj/profile.json" ]; then
  PROFILE=$(jq -r '.type // "未知" + " 增量:" + (.addons // [] | join(","))' "$PROJECT_DIR/.lj/profile.json" 2>/dev/null || echo "未知")
fi

# 一句话定义（00 前 30 行提取）
# 注意：grep 没命中时退出码是 1，pipefail + set -e 会把整个脚本打死（旧写法就在这里崩），
# 所以显式 || true；也不用 head -1（提前关管道会 SIGPIPE，pipefail 下同样误判）
DEF=""
if [ -f "$PROJECT_DIR/00-立项简报.md" ]; then
  DEF=$(head -30 "$PROJECT_DIR/00-立项简报.md" | grep -m1 "一句话定义\|产品定义" || true)
  DEF="${DEF:0:60}"
fi

echo "📂 项目：$(basename "$PROJECT_DIR")（${DEF:-未找到立项简报}）"
echo "形态：${PROFILE:-未判定}"

scan_stage() {
  local stage_name="$1"; shift
  local docs="$1"; shift
  local inc="${1:-}"
  local done=0 inprog=0 missing=0
  local list=""
  for d in $docs; do
    local f
    f=$(find "$PROJECT_DIR" -maxdepth 2 -name "${d}-*.md" -print -quit 2>/dev/null)
    if [ -n "$f" ]; then
      local sec
      sec=$(grep -c "^## " "$f" 2>/dev/null || true)
      [ -z "$sec" ] && sec=0
      if [ "$sec" -ge 3 ]; then
        done=$((done+1)); list="$list ✅$d"
      else
        inprog=$((inprog+1)); list="$list 🔄$d"
      fi
    else
      missing=$((missing+1)); list="$list ⬜$d"
    fi
  done
  local inc_list=""
  for d in $inc; do
    local f
    f=$(find "$PROJECT_DIR" -maxdepth 2 -name "${d}-*.md" -print -quit 2>/dev/null)
    if [ -n "$f" ]; then inc_list="$inc_list ✅$d"; else inc_list="$inc_list ➖$d"; fi
  done
  echo "阶段 $stage_name：$list${inc_list:+ | 增量/可选:$inc_list}"
}

BB=""
if type bb_parse >/dev/null 2>&1; then
  BB=$(bb_parse "$SKILL_DIR/references/backbone.md")
fi

if [ -n "$BB" ] && [ "$(bb_col "$BB" ok)" = "yes" ]; then
  BB_MODULE=$(bb_col "$BB" module_start)
  ROOT_DOC=$(bb_stage_nums "$BB" 0 core)
  [ -n "$ROOT_DOC" ] && scan_stage "0 立项简报" "$ROOT_DOC" ""
  scan_stage "1 市场洞察" "$(bb_stage_nums "$BB" 1 core)" "$(bb_stage_nums "$BB" 1 addon)"
  scan_stage "2 用户与价值" "$(bb_stage_nums "$BB" 2 core)" "$(bb_stage_nums "$BB" 2 addon)"
  scan_stage "3 验证与商业" "$(bb_stage_nums "$BB" 3 core)" "$(bb_stage_nums "$BB" 3 addon)"
  scan_stage "4 产品设计" "$(bb_stage_nums "$BB" 4 core)" \
    "$(bb_stage_nums "$BB" 4 addon) $(bb_stage_nums "$BB" 4 optional)"
  # 阶段 4 的动态模块设计篇：backbone 只说「30 起，清单按项目推导」，所以这里报实存、不报缺失
  MODS_ON_DISK=$(printf '%s\n' $ALL_NUMS | LC_ALL=C awk -v m="$BB_MODULE" \
    '$1 ~ /^[0-9][0-9]$/ && $1 + 0 >= m + 0 { printf " ✅%s", $1 }' | sed 's/^ //')
  if [ -n "$MODS_ON_DISK" ]; then
    echo "阶段 4 模块设计篇（$BB_MODULE 起，按项目动态确定）：$MODS_ON_DISK"
  else
    echo "阶段 4 模块设计篇（$BB_MODULE 起，按项目动态确定）：⬜ 项目内暂无（入选清单看 15 §7，缺失不判）"
  fi
  # 收尾汇编《产品全貌》：按通配认（旧写法只认硬编码文件名 0-产品全貌.md）
  if printf '%s\n' $ALL_NUMS | LC_ALL=C grep -qx "0"; then
    echo "产品全貌：✅ 已汇编（收尾门禁跑它要走 validate.sh doc / gate.py posttool）"
  else
    echo "产品全貌：⬜ 未汇编"
  fi
else
  if [ -n "$BB" ]; then
    echo "⚠️ 未从 references/backbone.md 解析出编号表（$(bb_col "$BB" why)）"
  else
    echo "⚠️ 缺 scripts/doc-set.sh，读不到 references/backbone.md 的编号表"
  fi
  echo "   → 只列项目内实存的编号文档，不判任何缺失"
  if [ -n "$ALL_NUMS" ]; then
    LIST=""
    for d in $ALL_NUMS; do
      f=$(find "$PROJECT_DIR" -maxdepth 2 -name "${d}-*.md" -print -quit 2>/dev/null)
      sec=$(grep -c "^## " "$f" 2>/dev/null || true)
      [ -z "$sec" ] && sec=0
      if [ "$sec" -ge 3 ]; then LIST="$LIST ✅$d"; else LIST="$LIST 🔄$d"; fi
    done
    echo "实存文档：$LIST"
  else
    echo "实存文档：（无）"
  fi
fi

echo
echo "下一步：请教练读取 resume.md，从断点继续。"
echo "存在性判定（必选/收尾缺哪篇）：bash scripts/validate.sh docs \"$PROJECT_DIR\" 或 python scripts/gate.py docs \"$PROJECT_DIR\""
