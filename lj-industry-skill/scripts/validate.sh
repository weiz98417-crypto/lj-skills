#!/bin/bash
# validate.sh — lj-industry-skill PreToolUse/PostToolUse hook
# 跟踪强制工具调用: 搜索 (无条件 Phase 1/3/3.5/4；条件 Phase 0.3/2/5 —— state 里没有
#                  已接入的企业数据源时才要求 search≥1), Skill("lj-tech-radar") (Phase 3.6/4)
# 判据与同目录 gate.py 逐 check 对应；改任何一条都要两边同改并重新对跑。
# 由 SKILL.md 的 hooks: PreToolUse + PostToolUse 调用

set -euo pipefail
STATE_FILE="${LJ_STATE_DIR:-$HOME/.lj-skills}/state-industry.json"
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
if [ "$SKILL" != "lj-industry-skill" ]; then
  case "$MODE" in
    pretool|posttool) exit 0 ;;
    *) echo "⚠ state 档案的 skill=「$SKILL」不是 lj-industry-skill：与 state 联动的检查项跳过，文档本体照常校验" ;;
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
    # ── 旁路账本 industry-calls.jsonl：计数的权威存放处（一行一条事件，只有本分支与
    #    gate.py count 模式追加），state 里那个键降级成人类可读镜像。
    #    第一次建账本时把 state 已有的镜像记成 baseline 行（明确标着不是真实事件），
    #    免得旧档案/只拷技能目录装法留下的合法计数被当成手写。口径与 gate.py 逐条对齐。
    LEDGER="$(dirname "$STATE_FILE")/industry-calls.jsonl"
    TS="$(date -Iseconds 2>/dev/null || echo "")"
    if [ ! -f "$LEDGER" ]; then
      for BK in search "Skill(lj-tech-radar)"; do
        BM="$(jq -r --arg k "$BK" '(.tool_call_counts[$k] // 0)
              | if type=="number" then .
                elif (type=="string" and test("^-?[0-9]+$")) then (tonumber) else 0 end' \
              "$STATE_FILE" 2>/dev/null || echo 0)" || BM=0
        case "${BM:-0}" in ''|*[!0-9]*) BM=0 ;; esac
        [ "$BM" -gt 0 ] && { printf '{"ts":"%s","kind":"baseline","key":"%s","count":%s,"skill":"lj-industry-skill","note":"账本建立时 state 里已有的镜像计数，不是真实事件，仅作基线"}\n' "$TS" "$BK" "$BM" >> "$LEDGER" 2>/dev/null || true; }
      done
    fi
    { printf '{"ts":"%s","kind":"event","key":"%s","tool":"%s","skill":"lj-industry-skill"}\n' "$TS" "$KEY" "$TOOL" >> "$LEDGER" 2>/dev/null || true; }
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

# ── 各 Phase 的强制工具阈值 ──
# WEB_MIN/RADAR_MIN 是无条件阈值（照旧）；COND_WEB_MIN 是条件阈值——只有 state 里
# 「没有任何已接入的企业数据源」时才抬进 WEB_MIN。
# 为什么必须做成条件：SKILL.md 137 行的降级原则写明「Phase 2/3 无企业数据→强制实时搜索」，
# 客户给了企业数据（导出/API/MCP 且 status=connected）时这条要求并不成立；
# 做成无条件 ≥1 就是拿闸逼模型空跑一次没必要的检索凑数，比漏检更糟。
WEB_MIN=0; RADAR_MIN=0; COND_WEB_MIN=0
case "$CURRENT_PHASE" in
  phase-1)    WEB_MIN=1 ;;            # 行业定位必须搜索
  phase-3)    WEB_MIN=1 ;;            # 就绪度评估必须对标搜索
  phase-3.5)  WEB_MIN=3 ;;            # 政策 + 案例 + 竞争对手
  phase-3.6)              RADAR_MIN=1 ;;  # 技术成熟度锚定
  phase-4)    WEB_MIN=1; RADAR_MIN=1 ;;   # 场景推荐 + 成本
  phase-0.3)  COND_WEB_MIN=1 ;;       # 110 行：未命中数据源指南 → 一次实时搜索判断
  phase-2)    COND_WEB_MIN=1 ;;       # 210/230 行：只有对话（无企业数据）→ 强制痛点对标搜索
  phase-5)    COND_WEB_MIN=1 ;;       # search_templates.md 专列 Phase 5 技术成熟度搜索模板
  *) exit 0 ;;
esac

# data_sources 里读不出结论时（字段缺失 / 不是数组 / 条目取值含义不明）一律不判：
# 宁可漏检，也不逼出假动作。判据与 gate.py 的 data_sources_verdict() 逐条对应。
ds_verdict() {
  jq -r '
    if (has("data_sources") | not) then "missing"
    elif (.data_sources | type) != "array" then "not-array"
    else ([ .data_sources[] as $it
            | ( if (($it | type) != "object") then "u"
                elif (($it.status | type) != "string") or (($it.method | type) != "string") then "u"
                elif ((["connected","pending","skipped"] | index($it.status)) == null) then "u"
                elif ((["导出","API","MCP","文件","口述","搜索"] | index($it.method)) == null) then "u"
                elif ($it.status == "connected") and ((["导出","API","MCP"] | index($it.method)) != null) then "h"
                else "n" end ) ]
          | if (map(. == "u") | any) then "unknown-item"
            elif (map(. == "h") | any) then "has"
            else "none" end)
    end' "$STATE_FILE" 2>/dev/null || echo "unreadable"
}

if [ "$MODE" = "posttool" ]; then
  WEB_COUNT=$(jq -r '.tool_call_counts.search // 0' "$STATE_FILE" 2>/dev/null || echo 0)
  RADAR_COUNT=$(jq -r '.tool_call_counts["Skill(lj-tech-radar)"] // 0' "$STATE_FILE" 2>/dev/null || echo 0)

  WARNINGS=""
  NOTE_LINE=""

  # ── 条件阈值：先问「客户给过企业数据吗」，没给才要求检索 ──
  if [ "$COND_WEB_MIN" -gt 0 ]; then
    DS_VERDICT=$(ds_verdict)
    case "$DS_VERDICT" in
      has)  WEB_MIN=0 ;;
      none) WEB_MIN="$COND_WEB_MIN" ;;
      *)    WEB_MIN=0
            case "$DS_VERDICT" in
              missing)      NOTE_LINE="data_sources 字段缺失（SKILL.md「会话开始时」的初始化模板不含它，Phase 0.3 收口决策时才写入）——判不出客户有没有给企业数据" ;;
              not-array)    NOTE_LINE="data_sources 不是数组，无法逐项判定接入状态——含义不明" ;;
              unknown-item) NOTE_LINE="data_sources 存在读不懂的条目（缺 status/method，或取值不在 connected|pending|skipped 与 导出|API|MCP|文件|口述|搜索 之内）——含义不明" ;;
              *)            NOTE_LINE="data_sources 读不出结论（jq 无法在本状态文件上求值）——含义不明" ;;
            esac
            NOTE_LINE="$NOTE_LINE，本条不判（fail-open）。" ;;
    esac
  fi

  if [ "$WEB_MIN" -gt 0 ] && [ "$WEB_COUNT" -lt "$WEB_MIN" ]; then
    case "$CURRENT_PHASE" in
      phase-1)    WARNINGS="$WARNINGS  搜索: $WEB_COUNT/$WEB_MIN — 输出需含 AI渗透率数据 + URL来源\n" ;;
      phase-3)    WARNINGS="$WARNINGS  搜索: $WEB_COUNT/$WEB_MIN — 输出需含 同行业对标案例数 + 来源\n" ;;
      phase-3.5)  WARNINGS="$WARNINGS  搜索: $WEB_COUNT/$WEB_MIN — 缺政策/案例/竞品搜索\n" ;;
      phase-4)    WARNINGS="$WARNINGS  搜索: $WEB_COUNT/$WEB_MIN — 成本估算需实时搜索验证\n" ;;
      phase-0.3)  WARNINGS="$WARNINGS  搜索: $WEB_COUNT/$WEB_MIN — 未命中数据源指南的系统需一次实时搜索判断\n" ;;
      phase-2)    WARNINGS="$WARNINGS  搜索: $WEB_COUNT/$WEB_MIN — 无企业数据时须实时搜索行业痛点/效率瓶颈基准\n" ;;
      phase-5)    WARNINGS="$WARNINGS  搜索: $WEB_COUNT/$WEB_MIN — 实施计划需实时搜索技术成熟度与定价（scripts/search_templates.md）\n" ;;
      *)          WARNINGS="$WARNINGS  搜索: $WEB_COUNT/$WEB_MIN\n" ;;
    esac
  fi

  if [ "$RADAR_MIN" -gt 0 ] && [ "$RADAR_COUNT" -lt "$RADAR_MIN" ]; then
    WARNINGS="$WARNINGS  Skill(lj-tech-radar): $RADAR_COUNT/$RADAR_MIN — 所有技术必须有 Adopt/Trial/Assess/Hold 环位标签\n"
  fi

  if [ -n "$WARNINGS" ]; then
    cat >&2 <<WARN

============================================
⚠️  industry $CURRENT_PHASE 强制验证缺失
============================================
$WARNINGS
  请完成以上强制工具调用后再继续下一 Phase。
  搜索关键词参考: scripts/search_templates.md
  雷达: 调用 Skill("lj-tech-radar")
============================================
WARN
  fi

  if [ -n "$NOTE_LINE" ]; then
    cat >&2 <<NOTE

============================================
industry $CURRENT_PHASE 检索阈值未判（条件触发依赖 state.data_sources）
============================================
  $NOTE_LINE
  判定口径：data_sources 里存在 status=connected 且 method 属于 导出|API|MCP 的条目＝客户已给企业数据，本条不要求检索；
  一条都没有＝无企业数据，才要求 search≥$COND_WEB_MIN；读不出结论时一律不判，以免逼出空跑检索凑数。
============================================
NOTE
  fi
fi

exit 0
