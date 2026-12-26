#!/bin/bash
# validate.sh — lj-efficiency-skill PreToolUse hook
# 跟踪强制工具调用: 搜索 (Phase 1), Skill("lj-tech-radar") (Phase 2)
# 调用方式：按插件安装时由 hooks/hooks.json → scripts/gate.py 触发；手工运行用 `bash validate.sh <mode> [state 路径]`（frontmatter 里的 hooks 已确认不被任何运行时读取，v2.8.3 删除）

set -euo pipefail
STATE_FILE="${LJ_STATE_DIR:-$HOME/.lj-skills}/state-efficiency.json"
MODE="${1:-pretool}"

case "$MODE" in
  pretool|posttool) : ;;
  *) echo "✘ validate.sh 只实现 pretool / posttool 两个 hook 模式；你要跑的「$MODE」请用同目录 gate.py（它有显式模式，被点名就必须出结论）" >&2
     exit 2 ;;
esac

if [ ! -f "$STATE_FILE" ]; then
  exit 0
elif ! jq -e '.' "$STATE_FILE" >/dev/null 2>&1; then
  # 坏档不静默放行：可见性靠这行 stderr；非零退出留给显式模式，本脚本只服务 hook。
  echo "✘ $STATE_FILE 不是合法 JSON，无法据它判定状态，请重写该文件后再继续" >&2
  exit 0
fi

SKILL=$(jq -r '.skill // ""' "$STATE_FILE" 2>/dev/null || echo "")
if [ "$SKILL" != "lj-efficiency-skill" ]; then
  case "$MODE" in
    pretool|posttool) exit 0 ;;
    *) echo "⚠ state 档案的 skill=「$SKILL」不是 lj-efficiency-skill：与 state 联动的检查项跳过，文档本体照常校验" ;;
  esac
fi

# ── 计数（pretool）：真实搜索 = anysearch CLI(Bash) 或 WebSearch/WebFetch；雷达 = Skill(lj-tech-radar) ──
if [ "$MODE" = "pretool" ]; then
  # stdin 只可读一次：一次性消费到变量，再用 here-string 解析（多次 jq 读 stdin 会依次耗尽）
  # Windows 下 jq 行尾带 \r，统一去掉以免精确匹配失败
  HOOK_JSON=$(cat 2>/dev/null || echo "")
  TOOL=$(jq -r '.tool_name // ""' <<<"$HOOK_JSON" 2>/dev/null | tr -d '\r' || echo "")
  CMD=$(jq -r '.tool_input.command // ""' <<<"$HOOK_JSON" 2>/dev/null | tr -d '\r' || echo "")
  SKILL_NAME=$(jq -r '.tool_input.skill // ""' <<<"$HOOK_JSON" 2>/dev/null | tr -d '\r' || echo "")
  HIT=""
  case "$TOOL" in
    WebSearch|WebFetch) HIT="search" ;;
    Bash)     case "$CMD" in *anysearch_cli*) HIT="search" ;; esac ;;
    Skill)    case "$SKILL_NAME" in lj-tech-radar) HIT="radar" ;; esac ;;
  esac
  if [ -n "$HIT" ]; then
    KEY="search"; [ "$HIT" = "radar" ] && KEY="Skill(lj-tech-radar)"
    COUNT=$(jq -r ".tool_call_counts[\"$KEY\"] // 0" "$STATE_FILE" 2>/dev/null || echo 0)
    COUNT=$((COUNT + 1))
    # ── 旁路账本 efficiency-calls.jsonl：计数的权威存放处（一行一条事件，只有本分支与
    #    gate.py count 模式追加），state 里那个键降级成人类可读镜像。
    #    第一次建账本时把 state 已有的镜像记成 baseline 行（明确标着不是真实事件），
    #    免得旧档案/只拷技能目录装法留下的合法计数被当成手写。口径与 gate.py 逐条对齐。
    LEDGER="$(dirname "$STATE_FILE")/efficiency-calls.jsonl"
    TS="$(date -Iseconds 2>/dev/null || echo "")"
    if [ ! -f "$LEDGER" ]; then
      for BK in search "Skill(lj-tech-radar)"; do
        BM="$(jq -r --arg k "$BK" '(.tool_call_counts[$k] // 0)
              | if type=="number" then .
                elif (type=="string" and test("^-?[0-9]+$")) then (tonumber) else 0 end' \
              "$STATE_FILE" 2>/dev/null || echo 0)" || BM=0
        case "${BM:-0}" in ''|*[!0-9]*) BM=0 ;; esac
        [ "$BM" -gt 0 ] && { printf '{"ts":"%s","kind":"baseline","key":"%s","count":%s,"skill":"lj-efficiency-skill","note":"账本建立时 state 里已有的镜像计数，不是真实事件，仅作基线"}\n' "$TS" "$BK" "$BM" >> "$LEDGER" 2>/dev/null || true; }
      done
    fi
    { printf '{"ts":"%s","kind":"event","key":"%s","tool":"%s","skill":"lj-efficiency-skill"}\n' "$TS" "$KEY" "$TOOL" >> "$LEDGER" 2>/dev/null || true; }
    EVN="$(jq -R -r --arg k "$KEY" 'fromjson? | select(.kind=="event" and .key==$k) | 1' "$LEDGER" 2>/dev/null | wc -l | tr -d ' ')" || EVN=""
    BAS="$(jq -R -r --arg k "$KEY" 'fromjson? | select(.kind=="baseline" and .key==$k) | .count' "$LEDGER" 2>/dev/null | sort -n | tail -1)" || BAS=""
    case "${BAS:-}" in ''|*[!0-9]*) BAS=0 ;; esac
    case "${EVN:-}" in ''|*[!0-9]*) EVN="" ;; esac
    [ -n "${EVN:-}" ] && COUNT=$((BAS + EVN))
    jq --argjson c "$COUNT" ".tool_call_counts[\"$KEY\"] = \$c" "$STATE_FILE" > "${STATE_FILE}.tmp" && mv "${STATE_FILE}.tmp" "$STATE_FILE"
  fi
  exit 0
fi

CURRENT_PHASE=$(jq -r '.current_phase // ""' "$STATE_FILE" 2>/dev/null)
[ -z "$CURRENT_PHASE" ] && exit 0

# ── 关键 Phase 的强制工具阈值 ──
case "$CURRENT_PHASE" in
  phase-1)
    # Phase 1.4 必须搜索对标
    WEB_SEARCH_MIN=1
    RADAR_MIN=0
    ;;
  phase-2)
    # Phase 2 必须调雷达
    WEB_SEARCH_MIN=0
    RADAR_MIN=1
    ;;
  phase-3)
    WEB_SEARCH_MIN=0
    RADAR_MIN=0
    ;;
  *)
    exit 0
    ;;
esac

# 仅在 PostToolUse 时做最终检查
if [ "$MODE" = "posttool" ]; then
  WEB_COUNT=$(jq -r '.tool_call_counts.search // 0' "$STATE_FILE" 2>/dev/null || echo 0)
  RADAR_COUNT=$(jq -r '.tool_call_counts["Skill(lj-tech-radar)"] // 0' "$STATE_FILE" 2>/dev/null || echo 0)

  if [ "$RADAR_MIN" -gt 0 ] && [ "$RADAR_COUNT" -lt "$RADAR_MIN" ]; then
    cat >&2 <<WARN

============================================
⚠️  efficiency Phase 2 要求雷达验证
============================================
  强制工具: Skill("lj-tech-radar")
  已调用: $RADAR_COUNT 次 / 最少: $RADAR_MIN 次
  雷达调用次数不足。请对每个推荐工具调用雷达。
============================================
WARN
  fi

  if [ "$WEB_SEARCH_MIN" -gt 0 ] && [ "$WEB_COUNT" -lt "$WEB_SEARCH_MIN" ]; then
    cat >&2 <<WARN

============================================
⚠️  efficiency Phase 1 强制对标搜索
============================================
  强制工具: 搜索 (至少 $WEB_SEARCH_MIN 次)
  已调用: $WEB_COUNT 次
  对标搜索必须执行。不可用训练数据代替。
  搜索关键词参考: references/search_templates.md
============================================
WARN
  fi
fi

exit 0
