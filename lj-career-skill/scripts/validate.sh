#!/bin/bash
# validate.sh — lj-career-skill 机械校验脚本
# 用法:
#   validate.sh pretool                  # hook: 搜索计数（stdin JSON，与 lj-skills 同款）
#   validate.sh posttool                 # hook: 校验 state/claims（Write/Edit 后）
#   validate.sh state [STATE_FILE]       # 显式校验：默认 ~/.lj-skills/state-career.json，可传路径（测试用）
#   validate.sh claims [CLAIMS_FILE]     # 显式校验主张账本：默认 ~/.lj-skills/state-claims.json（测试用）
#
# 校验项: JSON 可解析 + schema_version=2.1 + skill 字段 + profiles 数组及必填字段(+ claims 可选)
# 全部 PASS exit 0；FAIL 输出 exit 1。
# 文件不存在时的口径：hook 模式（未显式传路径）→ exit 0，档案尚未产生不算失败；
# 显式传了路径却找不到文件 → exit 1。调用方指名要校验那个文件，静默通过等于伪造结论。

set -euo pipefail
MODE="${1:-pretool}"

# ── pretool: 搜索计数（协议同款：anysearch CLI / WebSearch / WebFetch 计入 search）──
if [ "$MODE" = "pretool" ]; then
  HOOK_JSON=$(cat 2>/dev/null || echo "")
  TOOL=$(jq -r '.tool_name // ""' <<<"$HOOK_JSON" 2>/dev/null | tr -d '\r' || echo "")
  CMD=$(jq -r '.tool_input.command // ""' <<<"$HOOK_JSON" 2>/dev/null | tr -d '\r' || echo "")
  IS_SEARCH=0
  case "$TOOL" in
    WebSearch|WebFetch) IS_SEARCH=1 ;;
    Bash) case "$CMD" in *anysearch_cli*) IS_SEARCH=1 ;; esac ;;
  esac
  if [ "$IS_SEARCH" = "1" ]; then
    STATE_FILE="$HOME/.lj-skills/state-career.json"
    if [ -f "$STATE_FILE" ]; then
      jq '.tool_call_counts.search = ((.tool_call_counts.search // 0) + 1)' "$STATE_FILE" > "$STATE_FILE.tmp" && mv "$STATE_FILE.tmp" "$STATE_FILE"
    fi
  fi
  exit 0
fi

FAIL=0

# ── evals coverage 门禁(evals 模式 / posttool 顺带)——每个流程至少 1 条 eval ──
if [ "$MODE" = "evals" ] || [ "$MODE" = "posttool" ]; then
  EVALS_FILE="$(cd "$(dirname "$0")/.." && pwd)/evals/evals.json"
  if [ -f "$EVALS_FILE" ]; then
    jq -e '.' "$EVALS_FILE" >/dev/null 2>&1 || { echo "✘ evals.json 不可解析"; exit 1; }
    EMPTY=$(jq -r '.coverage | to_entries | map(select(.value | length == 0)) | .[].key' "$EVALS_FILE" 2>/dev/null || echo "")
    if [ -n "$EMPTY" ]; then
      echo "✘ evals coverage 空流程: $EMPTY"; FAIL=1
    else
      echo "✔ evals coverage 全流程有断言覆盖"
    fi
  fi
fi

# ── state 校验（posttool / state 模式共用）──
if [ "$MODE" = "state" ] || [ "$MODE" = "posttool" ]; then
  STATE_FILE="$HOME/.lj-skills/state-career.json"
  [ "$MODE" = "state" ] && STATE_FILE="${2:-$STATE_FILE}"
  if [ -f "$STATE_FILE" ]; then
    jq -e '.' "$STATE_FILE" >/dev/null 2>&1 || { echo "✘ state JSON 不可解析"; exit 1; }
    SV=$(jq -r '.schema_version // ""' "$STATE_FILE")
    [ "$SV" = "2.1" ] || { echo "✘ schema_version 应为 2.1（当前 ${SV:-缺失}）"; FAIL=1; }
    SK=$(jq -r '.skill // ""' "$STATE_FILE")
    [ "$SK" = "lj-career-skill" ] || { echo "✘ skill 应为 lj-career-skill（当前 ${SK:-缺失}）"; FAIL=1; }
    SR=$(jq -r '.search_required // false' "$STATE_FILE")
    if [ "$SR" = "true" ]; then
      SC=$(jq -r '.tool_call_counts.search // 0' "$STATE_FILE")
      if [ "$SC" -lt 1 ]; then
        echo "✘ search_required=true 但 search 计数为 0（命中公司特例/预测题集场次必须 ≥1 次实时检索）"; FAIL=1;
      fi
    fi
    FIELDS="date direction role_track questions_done scores weak_points death_chains"
    N=$(jq -r '.profiles | length' "$STATE_FILE")
    echo "✔ profile 场次数: $N"
    if [ "$N" -gt 0 ]; then
      for i in $(seq 0 $((N-1))); do
        for f in $FIELDS; do
          H=$(jq -r ".profiles[$i] | has(\"$f\")" "$STATE_FILE")
          [ "$H" = "true" ] || { echo "✘ profiles[$i] 缺字段 $f"; FAIL=1; }
        done
      done
    fi
    [ "$FAIL" -eq 0 ] && echo "✔ state-career.json 校验通过" || echo "✘ 存在校验失败"
    exit $FAIL
  elif [ -n "${2:-}" ]; then
    echo "✘ 显式指定的 state 文件不存在: $STATE_FILE"
    exit 1
  fi
fi

# ── claims 校验（claims 模式 / posttool 顺带检查）──
if [ "$MODE" = "claims" ] || [ "$MODE" = "posttool" ]; then
  CLAIMS_FILE="$HOME/.lj-skills/state-claims.json"
  [ "$MODE" = "claims" ] && CLAIMS_FILE="${2:-$CLAIMS_FILE}"
  if [ -f "$CLAIMS_FILE" ]; then
    jq -e '.' "$CLAIMS_FILE" >/dev/null 2>&1 || { echo "✘ claims JSON 不可解析"; exit 1; }
    SV=$(jq -r '.schema_version // ""' "$CLAIMS_FILE")
    [ "$SV" = "2.1" ] || { echo "✘ schema_version 应为 2.1（当前 ${SV:-缺失}）"; FAIL=1; }
    SK=$(jq -r '.skill // ""' "$CLAIMS_FILE")
    [ "$SK" = "lj-career-skill" ] || { echo "✘ claims skill 应为 lj-career-skill（当前 ${SK:-缺失}）"; FAIL=1; }
    CN=$(jq -r '.claims | length' "$CLAIMS_FILE")
    echo "✔ claim 条数: $CN"
    for i in $(seq 0 $((CN-1))); do
      for f in id source_fact candidate_wording responsibility_level verification_status boundary; do
        H=$(jq -r ".claims[$i] | has(\"$f\")" "$CLAIMS_FILE")
        [ "$H" = "true" ] || { echo "✘ claims[$i] 缺字段 $f"; FAIL=1; }
      done
      VS=$(jq -r ".claims[$i].verification_status" "$CLAIMS_FILE")
      case "$VS" in 已确认|待确认|已过期|不采用) ;; *) echo "✘ claims[$i] verification_status 非法: $VS"; FAIL=1 ;; esac
      RL=$(jq -r ".claims[$i].responsibility_level" "$CLAIMS_FILE")
      case "$RL" in 参与|负责模块|主导方案或交付|项目负责人) ;; *) echo "✘ claims[$i] responsibility_level 非法: $RL"; FAIL=1 ;; esac
    done
    [ "$FAIL" -eq 0 ] && echo "✔ state-claims.json 校验通过" || echo "✘ 存在校验失败"
    exit $FAIL
  elif [ -n "${2:-}" ]; then
    echo "✘ 显式指定的 claims 文件不存在: $CLAIMS_FILE"
    exit 1
  fi
fi

# 非 hook 模式且文件不存在 → 尚未产生档案，不算失败
exit $FAIL
