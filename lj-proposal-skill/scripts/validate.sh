#!/bin/bash
# validate.sh — lj-proposal-skill 机械校验脚本
# 用法:
#   validate.sh pretool              # hook: 计数（搜索/雷达，从 stdin JSON 读 tool_name）
#   validate.sh posttool             # hook: Step 3 计数提醒 + 最近一页纸/完整报告结构校验（FAIL 阻断）
#   validate.sh doc <文件>
#   （本脚本没有 state 模式：状态档案的结构复核只能用 scripts/gate.py state）           # 教练显式校验一页纸或完整报告（Step 3/5 生成后自检用）
#
# 校验项（references/one-page-template.md 字段的机械部分）:
#   1. 核心字段: 项目名称 + 7 个【】小节
#   2. 投入分项（一次性/年运维）与三场景（保守/中性/乐观 各含 回收期）
#   3. 退出条件量化（退出: 行含数字或 %）
#   4. 同行对标（段内逐行要有出处或明写未核验；· 只是分隔符，不算来源）
#   5. 验证日期（技术+成本标注 ≥2 处真实日期；YYYY-MM-DD 占位符不合格）
#   6. 免责声明
#   7. 国企模式（政治账/经济账 成对，且位于【产出】与【最大风险】之间）
#   8. 技术环位（[Adopt]/[Trial]/[Assess]/[Hold] ≥1）
#   9. 国企判定联动（读 state 的 soe_mode：判定为激活词时「两者皆无即过」这条民企退路不再适用；
#      soe_mode 写了清单外的乱值 → FAIL 点名；没写或空串 → 不判。同 scripts/gate.py 的 SOE_* 口径）
#   ❌ 占位符残留（XX / {{}} / X人× / ×X月）→ 直接 FAIL
# 完整报告（立项提案报告*.md，对照 SKILL.md Step 5 结构）:
#   结构标识 ≥6 章 + 技术环位 ≥1 + 验证日期 ≥2 + 免责声明 + 无占位符 + 国企 B1-B5 成对
# 全部 PASS 时 exit 0 放行；FAIL 时输出报告 exit 1（posttool 阻断，doc 模式由教练处理）

set -euo pipefail
STATE_FILE="$HOME/.lj-skills/state-proposal.json"
MODE="${1:-pretool}"

case "$MODE" in
  pretool|posttool|doc|docs) : ;;
  *) echo "✘ validate.sh 没有「$MODE」这个模式（本脚本实现 pretool / posttool / doc）；state 一类的结构校验请用同目录 gate.py" >&2
     exit 2 ;;
esac

# 缺档与坏档都不许静默放行：fail-open 只留给 hook 路径（pretool/posttool 不该拦住使用者的写操作）。
# 2026-10-13 实测：改前 `validate.sh doc <产物>` 在 $HOME 下没有 state 档案时零输出 exit 0，
# 档案是坏 JSON 时同样零输出 exit 0——文档本体的检查一条都没跑，"没报错"却被当成"校验通过"。
if [ ! -f "$STATE_FILE" ]; then
  case "$MODE" in
    pretool|posttool) exit 0 ;;
    *) echo "⚠ state 档案不存在（$STATE_FILE）：与 state 联动的检查项跳过，文档本体照常校验" ;;
  esac
elif ! jq -e '.' "$STATE_FILE" >/dev/null 2>&1; then
  echo "✘ $STATE_FILE 不是合法 JSON：无法据它判定状态，请重写该文件后再跑「$MODE」" >&2
  case "$MODE" in
    pretool|posttool) exit 0 ;;
    *) exit 1 ;;
  esac
fi
SKILL=$(jq -r '.skill // ""' "$STATE_FILE" 2>/dev/null || echo "")
if [ "$SKILL" != "lj-proposal-skill" ]; then
  case "$MODE" in
    pretool|posttool) exit 0 ;;
    *) echo "⚠ state 档案的 skill=「$SKILL」不是 lj-proposal-skill：与 state 联动的检查项跳过，文档本体照常校验" ;;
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
    # ── 旁路账本 proposal-calls.jsonl：计数的权威存放处（一行一条事件，只有本分支与
    #    gate.py count 模式追加），state 里那个键降级成人类可读镜像。
    #    第一次建账本时把 state 已有的正整数镜像记成 baseline 行（明确标着不是真实事件），
    #    免得旧档案/只拷技能目录装法留下的合法计数被当成手写。口径与 gate.py 逐条对齐。
    LEDGER="$(dirname "$STATE_FILE")/proposal-calls.jsonl"
    TS="$(date -Iseconds 2>/dev/null || echo "")"
    if [ ! -f "$LEDGER" ]; then
      for BK in search "Skill(lj-tech-radar)"; do
        BM="$(jq -r --arg k "$BK" '(.tool_call_counts[$k] // 0)
              | if type=="number" then .
                elif (type=="string" and test("^-?[0-9]+$")) then (tonumber) else 0 end' \
              "$STATE_FILE" 2>/dev/null || echo 0)" || BM=0
        case "${BM:-0}" in ''|*[!0-9]*) BM=0 ;; esac
        [ "$BM" -gt 0 ] && { printf '{"ts":"%s","kind":"baseline","key":"%s","count":%s,"skill":"lj-proposal-skill","note":"账本建立时 state 里已有的镜像计数，不是真实事件，仅作基线"}\n' "$TS" "$BK" "$BM" >> "$LEDGER" 2>/dev/null || true; }
      done
    fi
    { printf '{"ts":"%s","kind":"event","key":"%s","tool":"%s","skill":"lj-proposal-skill"}\n' "$TS" "$KEY" "$TOOL" >> "$LEDGER" 2>/dev/null || true; }
    EVN="$(jq -R -r --arg k "$KEY" 'fromjson? | select(.kind=="event" and .key==$k) | 1' "$LEDGER" 2>/dev/null | wc -l | tr -d ' ')" || EVN=""
    BAS="$(jq -R -r --arg k "$KEY" 'fromjson? | select(.kind=="baseline" and .key==$k) | .count' "$LEDGER" 2>/dev/null | sort -n | tail -1)" || BAS=""
    case "${BAS:-}" in ''|*[!0-9]*) BAS=0 ;; esac
    case "${EVN:-}" in ''|*[!0-9]*) EVN="" ;; esac
    [ -n "${EVN:-}" ] && COUNT=$((BAS + EVN))
    jq --argjson c "$COUNT" ".tool_call_counts[\"$KEY\"] = \$c" "$STATE_FILE" > "${STATE_FILE}.tmp" && mv "${STATE_FILE}.tmp" "$STATE_FILE"
  fi
  exit 0
fi

# ── 国企判定联动（与 scripts/gate.py 的 SOE_* 常量同名、同清单、同文案，改一边就要改另一边）──
# 规范键 soe_mode 由 SKILL.md Step 2.5 落盘（判定结论写进 state）；其余候选键是规范落地前的
# 容错读取，只认不作报错。读取顺序=规范键优先，首个非空者胜；LJ_SOE_MODE 临时覆盖优先于 state；
# 键缺失或空串 → 不判（fail-open）。pretool 已在上面 exit，这里只影响 posttool 与 doc 两个模式。
SOE_CANONICAL="soe_mode"
SOE_CANDIDATE_KEYS="soe_mode is_soe soe org_type org_nature enterprise_type customer_type institution_type"
SOE_YES_LIST="国企 央企 国有 事业单位 state-owned soe"      # 激活清单 ≡ gate.py:SOE_YES_WORDS
SOE_NO_LIST="民企 民营 外企 外资 合资 private foreign"        # 跳过清单 ≡ gate.py:SOE_NO_WORDS
SOE_NEG_LIST="非 不是 不属于 无关"                            # 否定前缀 ≡ gate.py:SOE_NEG_PREFIX
SOE_TRUE_LIST="true 1 yes y"                                 # ≡ gate.py:SOE_TRUE_WORDS
SOE_FALSE_LIST="false 0 no n"                                # ≡ gate.py:SOE_FALSE_WORDS

soe_slash() { printf '%s' "$*" | tr ' ' '/'; }              # 词表 → gate.py 里的 "/" 连接串
soe_trim()  { printf '%s' "${1:-}" | sed 's/^[[:space:]]*//;s/[[:space:]]*$//'; }
soe_state_raw() { # 取 state 里某个键的文本；键缺失或为 null → 空串（jq 失败也当空，≡ gate.py 放行）
  jq -r --arg k "$1" 'if (has($k) and (.[$k] != null)) then (.[$k]|tostring) else "" end' \
    "$STATE_FILE" 2>/dev/null | tr -d '\r' || true
}
soe_classify() { # 判定文本 → yes|no|unknown；空串 → 空（= 不判）。顺序与 gate.py:classify_soe_value 一致
  local v w negated
  v=$(soe_trim "${1:-}" | tr '[:upper:]' '[:lower:]')
  [ -z "$v" ] && { echo ""; return 0; }
  for w in $SOE_TRUE_LIST; do
    case "$v" in "$w") echo yes; return 0 ;; esac
  done
  for w in $SOE_FALSE_LIST; do
    case "$v" in "$w") echo no; return 0 ;; esac
  done
  # 否定式先判：「非国企」含着"国企"子串，YES 在前会错向激活且不报错
  negated=""
  for w in $SOE_YES_LIST; do
    case "$v" in *"$w"*) negated="yes_hit" ;; esac
  done
  for w in $SOE_NO_LIST; do
    case "$v" in *"$w"*) echo no; return 0 ;; esac
  done
  if [ -n "$negated" ]; then
    for w in $SOE_NEG_LIST; do
      case "$v" in *"$w"*) echo no; return 0 ;; esac
    done
    echo yes; return 0
  fi
  echo unknown
}

SOE_MODE=""; SOE_WHY=""
soe_read_state() {
  local envv k r verdict tier
  envv=$(soe_trim "${LJ_SOE_MODE:-}")
  if [ -n "$envv" ]; then
    verdict=$(soe_classify "$envv")
    if [ "$verdict" = "yes" ] || [ "$verdict" = "no" ]; then
      SOE_MODE="$verdict"; SOE_WHY="LJ_SOE_MODE=「$envv」"
    else
      SOE_MODE=""; SOE_WHY="LJ_SOE_MODE=「$envv」不在激活（国企/央企/事业单位）或跳过（民企/外企）清单内，不判"
    fi
    return 0
  fi
  for k in $SOE_CANDIDATE_KEYS; do
    r=$(soe_trim "$(soe_state_raw "$k")")
    [ -z "$r" ] && continue
    verdict=$(soe_classify "$r")
    case "$verdict" in
      yes|no) SOE_MODE="$verdict"; SOE_WHY="state.$k=「$r」" ;;
      unknown)
        if [ "$k" = "$SOE_CANONICAL" ]; then
          # 规范键写了清单外的值：联动会静默失效，比不写更糟，必须点名（≡ gate.py:soe_invalid_reason）
          SOE_MODE="invalid"
          SOE_WHY="state.soe_mode=「$r」既不在激活清单（$(soe_slash $SOE_YES_LIST $SOE_TRUE_LIST)）也不在跳过清单（$(soe_slash $SOE_NO_LIST $SOE_FALSE_LIST)）内：乱值会让国企联动静默失效，比留空更糟，按 SKILL.md Step 2.5 改成清单内的值，判不出就留空串"
        else
          SOE_MODE=""; SOE_WHY="state.$k 标注的机构性质「$r」不在 Step 2.5 的激活（国企/央企/事业单位）或跳过（民企/外企）清单内，不判"
        fi ;;
      *) SOE_MODE=""; SOE_WHY="state.$k 标注的机构性质「$r」不在 Step 2.5 的激活（国企/央企/事业单位）或跳过（民企/外企）清单内，不判" ;;
    esac
    return 0
  done
  tier=$(soe_trim "$(jq -r '.customer_tier // ""' "$STATE_FILE" 2>/dev/null || true)")
  [ -n "$tier" ] || tier="空"
  SOE_MODE=""; SOE_WHY="state 未写国企判定结果（候选键 $(soe_slash $SOE_CANDIDATE_KEYS) 均缺失或为空，customer_tier=$tier），不判"
}
soe_read_state

b1b5_missing() { # B1-B5 缺项（≡ gate.py:soe_b1b5_missing，同一组 grep、同一顺序，尾带空格）
  local m=""
  grep -qE "政策依据|政策文件" "$TARGET" 2>/dev/null || m="${m}政策依据 "
  grep -q "政治账" "$TARGET" 2>/dev/null || m="${m}政治账 "
  grep -q "一利五率" "$TARGET" 2>/dev/null || m="${m}一利五率 "
  grep -q "自主可控" "$TARGET" 2>/dev/null || m="${m}自主可控 "
  grep -qE "退出机制|退出条件" "$TARGET" 2>/dev/null || m="${m}退出机制 "
  printf '%s' "$m"
}

# ── Step 3 (phase-3) 计数提醒（posttool 专用·提醒不阻断）──
if [ "$MODE" = "posttool" ]; then
  CURRENT_PHASE=$(jq -r '.current_phase // ""' "$STATE_FILE" 2>/dev/null || echo "")
  if [ "$CURRENT_PHASE" = "phase-3" ]; then
    RADAR_COUNT=$(jq -r '.tool_call_counts["Skill(lj-tech-radar)"] // 0' "$STATE_FILE" 2>/dev/null || echo 0)
    WEB_COUNT=$(jq -r '.tool_call_counts.search // 0' "$STATE_FILE" 2>/dev/null || echo 0)
    WARNINGS=""
    [ "$RADAR_COUNT" -lt 1 ] && \
      WARNINGS="$WARNINGS  雷达调用: $RADAR_COUNT 次 (最少 1) — 一页纸中所有技术必须标注环位\n"
    [ "$WEB_COUNT" -lt 2 ] && \
      WARNINGS="$WARNINGS  搜索: $WEB_COUNT 次 (最少 2: 成本 + 行业对标) — 实时数据不可替代\n"
    if [ -n "$WARNINGS" ]; then
      # printf %b 解释 WARNINGS 内的 \n（heredoc 变量内的 \n 不转义）
      printf "%b" "

============================================
⚠️  proposal Step 3 强制验证缺失
============================================
${WARNINGS}  完成这些验证后，一页纸决策摘要才能出给用户看。
  用户确认后才能进入 Step 4。
============================================
" >&2
    fi
  fi
fi

# ── 目标定位：doc 单文件 / posttool 一页纸+完整报告各取最新 ──
TARGETS=()
if [ "$MODE" = "doc" ]; then
  TARGET="${2:-}"
  [ -z "$TARGET" ] && echo "validate.sh doc: 缺少文档路径" && exit 2
  [ ! -f "$TARGET" ] && echo "validate.sh doc: 文档不存在 $TARGET" && exit 2
  TARGETS=("$TARGET")
elif [ "$MODE" = "posttool" ]; then
  PROJECT_DIR=$(jq -r '.project_dir // ""' "$STATE_FILE" 2>/dev/null || echo "")
  if [ -n "$PROJECT_DIR" ] && [ -d "$PROJECT_DIR" ]; then
    # sed 全部读入只打印首行: 避免 head 提前关闭管道触发 SIGPIPE（pipefail 下误判）
    for PAT in "一页纸*.md" "立项提案报告*.md"; do
      F=$(find "$PROJECT_DIR" -maxdepth 2 -type f -name "$PAT" \
        -printf "%T@ %p\n" 2>/dev/null | sort -rn | sed -n '1s/^[^ ]* //p')
      [ -n "$F" ] && TARGETS+=("$F")
    done
  fi
else
  echo "用法: validate.sh pretool | posttool | doc <文件>" >&2
  exit 2
fi
[ "${#TARGETS[@]}" -eq 0 ] && exit 0

# ── 校验 ──
FAIL=0
REPORT=""

check() { # check <通过?> <说明>；1=过 0=不过
  if [ "$1" -eq 1 ]; then REPORT="${REPORT}✅ $2\n"; else FAIL=1; REPORT="${REPORT}❌ $2\n"; fi
}

is_report() { case "$(basename "$1")" in 立项提案报告*.md) return 0 ;; *) return 1 ;; esac; }

for TARGET in "${TARGETS[@]}"; do
  echo -e "📋 validate: $TARGET"

  if is_report "$TARGET"; then
    # ── 完整报告结构（SKILL.md Step 5 章节的机械部分）──
    MARKERS=$(grep -cE "现状与痛点|项目背景|行业对标|竞争态势|方案建议|技术方案|ROI|实施路线|实施计划|风险与应对|退出条件|申请事项|附录" "$TARGET" 2>/dev/null) || MARKERS=0
    if [ "$MARKERS" -ge 6 ]; then
      check 1 "报告结构（核心章节标识 $MARKERS 处 ≥6）"
    else
      check 0 "报告结构：需含 现状与痛点/行业对标/方案建议/ROI/实施路线/风险/申请事项 等核心章节（当前 $MARKERS 处）"
    fi

    RINGS=$(grep -cE "\[(Adopt|Trial|Assess|Hold)\]" "$TARGET" 2>/dev/null) || RINGS=0
    if [ "$RINGS" -ge 1 ]; then
      check 1 "技术环位（[Adopt]/[Trial]/[Assess]/[Hold] 共 $RINGS 处）"
    else
      check 0 "技术环位：所有技术建议必须标注 [Adopt]/[Trial]/[Assess]/[Hold]"
    fi

    DATES=$(grep -oE "验证于(20[0-9]{2})-(0[1-9]|1[0-2])-(0[1-9]|[12][0-9]|3[01])" "$TARGET" 2>/dev/null | wc -l | tr -d '[:space:]') || DATES=0
    if [ "$DATES" -ge 2 ]; then
      check 1 "验证日期（技术+成本标注 $DATES 处真实日期）"
    else
      check 0 "验证日期：需“验证于YYYY-MM-DD 真实日期”（当前 $DATES 处，占位符不合格）"
    fi

    grep -q "仅供参考，不构成投资决策" "$TARGET" 2>/dev/null \
      && check 1 "免责声明（仅供参考，不构成投资决策）" \
      || check 0 "免责声明（仅供参考，不构成投资决策）"

    PLACE=$(grep -nF -e "XX" -e "{{" -e "}}" -e "X人×" -e "×X月" "$TARGET" 2>/dev/null || true)
    if [ -n "$PLACE" ]; then
      LINES=$(echo "$PLACE" | cut -d: -f1 | tr '\n' ' ' | sed 's/ *$//')
      check 0 "占位符残留（XX/{{}}/X人×/×X月）: 第 $LINES 行"
    else
      check 1 "无占位符残留（XX/{{}}/X人×/×X月）"
    fi

    # 国企模式：B1-B5 特殊章节成对（要么全有，要么全无）
    SOE=$(grep -cE "【政治账】|一利五率|自主可控" "$TARGET" 2>/dev/null) || SOE=0
    if [ "$SOE" -ge 1 ]; then
      MISS=$(b1b5_missing)
      if [ -z "$MISS" ]; then
        check 1 "国企模式（政策依据/政治账/一利五率/自主可控/退出机制 B1-B5 齐全）"
      else
        check 0 "国企模式缺章节: ${MISS}"
      fi
    fi

    # 国企判定联动（gate.py:soe_required_rows("rp") 同口径同文案）
    case "$SOE_MODE" in
      invalid) check 0 "国企联动（${SOE_WHY}）" ;;
      yes)
        if [ "$SOE" -ge 1 ]; then
          check 1 "国企联动（${SOE_WHY}：正文已触发 B1-B5 齐查，缺项见上一项）"
        else
          MISS_ALL=$(b1b5_missing)
          if [ -n "$MISS_ALL" ]; then
            check 0 "国企联动（${SOE_WHY}：报告缺 B1-B5 章节 ${MISS_ALL% }）"
          else
            check 1 "国企联动（${SOE_WHY}：B1-B5 齐全）"
          fi
        fi ;;
      no) check 1 "国企联动（state 判定非国企：B1-B5 不强制）" ;;
      *)  check 1 "国企联动（不判·${SOE_WHY}）" ;;
    esac
  else
    # ── 一页纸校验（references/one-page-template.md 字段的机械部分）──

    # 1. 核心字段（项目名称 + 7 个【】小节）
    MISSING=""
    grep -q "项目名称" "$TARGET" 2>/dev/null || MISSING="${MISSING}项目名称 "
    for f in 场景痛点 方案 投入 产出 最大风险+退出条件 同行对标 申请事项; do
      grep -qF "【${f}】" "$TARGET" 2>/dev/null || MISSING="${MISSING}【${f}】 "
    done
    if [ -z "$MISSING" ]; then
      check 1 "核心字段（项目名称 + 7 个【】小节）"
    else
      check 0 "核心字段缺失: ${MISSING}"
    fi

    # 2. 投入分项 + 三场景
    PASS=1
    grep -q "一次性" "$TARGET" 2>/dev/null || PASS=0
    grep -q "年运维" "$TARGET" 2>/dev/null || PASS=0
    check $PASS "投入分项（一次性 + 年运维）"

    PASS=1
    for s in 保守 中性 乐观; do
      grep -q "^ *${s}[:：]" "$TARGET" 2>/dev/null || PASS=0
    done
    RECOVERY=$(grep -cE "回收期|回本时间" "$TARGET" 2>/dev/null) || RECOVERY=0
    [ "$RECOVERY" -ge 3 ] || PASS=0
    check $PASS "三场景（保守/中性/乐观 各含 回收期，实际回收期 $RECOVERY 处）"

    # 3. 退出条件量化
    EXIT_LINES=$(grep -cE "^ *退出[:：]" "$TARGET" 2>/dev/null) || EXIT_LINES=0
    QUANT=$(grep -cE "^ *退出[:：].*[0-9%]" "$TARGET" 2>/dev/null) || QUANT=0
    if [ "$EXIT_LINES" -ge 1 ] && [ "$QUANT" -ge 1 ]; then
      check 1 "退出条件（退出: 行 $EXIT_LINES 处，量化阈值 $QUANT 处）"
    else
      check 0 "退出条件：需“退出：[量化阈值·谁在什么时间叫停]”（含数字/%）"
    fi

    # 4. 同行对标：只看【同行对标】这一段的每一行，都得到得出可回访出处或明写未核验。
    #    原先这里是 grep -c "·" 全文，全文任何地方有个 · 就发 ✅——假绿灯，2026-10-04 修。
    BENCH_SEC=$(awk '/【同行对标】/{f=1;next} f&&/^( *[【#━])/{f=0} f&&NF{print}' "$TARGET" 2>/dev/null)
    BENCH_ROWS=$(printf '%s\n' "$BENCH_SEC" | grep -c '[^[:space:]]') || BENCH_ROWS=0
    BENCH_BARE=$(printf '%s\n' "$BENCH_SEC" | grep -cvE 'https?://|验证于|未核验|未检索到|无公开|暂无|待补|不适用') || BENCH_BARE=0
    if [ "$BENCH_ROWS" -ge 1 ] && [ "$BENCH_BARE" -eq 0 ]; then
      check 1 "同行对标（段内 $BENCH_ROWS 行，逐行带出处或未核验声明）"
    else
      check 0 "同行对标：段内 $BENCH_ROWS 行、$BENCH_BARE 行给不出处——每行写成「[同行名]：[场景]·[效果]·[来源 URL + 验证于 YYYY-MM-DD]」，查不到就标【未核验·估算】，分隔符本身不是来源"
    fi

    # 5. 验证日期（技术+成本标注 ≥2 处真实日期）
    DATES=$(grep -oE "验证于(20[0-9]{2})-(0[1-9]|1[0-2])-(0[1-9]|[12][0-9]|3[01])" "$TARGET" 2>/dev/null | wc -l | tr -d '[:space:]') || DATES=0
    if [ "$DATES" -ge 2 ]; then
      check 1 "验证日期（技术+成本标注 $DATES 处真实日期）"
    else
      check 0 "验证日期：技术/成本标注需“验证于YYYY-MM-DD 真实日期”（当前 $DATES 处，占位符不合格）"
    fi

    # 6. 免责声明
    PASS=1
    grep -q "仅供参考，不构成投资决策" "$TARGET" 2>/dev/null || PASS=0
    check $PASS "免责声明（仅供参考，不构成投资决策）"

    # 7. 国企模式（政治账/经济账 成对，且位于【产出】与【最大风险】之间）
    POLE=$(grep -cF "【政治账】" "$TARGET" 2>/dev/null) || POLE=0
    ECON=$(grep -cF "【经济账】" "$TARGET" 2>/dev/null) || ECON=0
    PASS=1
    if [ "$POLE" -eq 0 ] && [ "$ECON" -eq 0 ]; then
      :  # 民企模式：两者皆无即过
    elif [ "$POLE" -ge 1 ] && [ "$ECON" -ge 1 ]; then
      P_LINE=$(grep -nF "【政治账】" "$TARGET" 2>/dev/null | sed -n '1p' | cut -d: -f1 || echo "")
      OUT_LINE=$(grep -nF "【产出】" "$TARGET" 2>/dev/null | sed -n '1p' | cut -d: -f1 || echo "")
      RISK_LINE=$(grep -nF "【最大风险+退出条件】" "$TARGET" 2>/dev/null | sed -n '1p' | cut -d: -f1 || echo "")
      if [ -n "$P_LINE" ] && [ -n "$OUT_LINE" ] && [ -n "$RISK_LINE" ] && \
         [ "$P_LINE" -gt "$OUT_LINE" ] && [ "$P_LINE" -lt "$RISK_LINE" ]; then
        PASS=1
      else
        PASS=0
      fi
    else
      PASS=0  # 只出现其一
    fi
    check $PASS "国企模式（政治账/经济账 成对，且位于【产出】与【最大风险】之间）"

    # 7b. 国企判定联动（gate.py:soe_required_rows("op") 同口径同文案）：
    #     判定为国企时上面「两者皆无即过」这条民企退路不再适用，双账必须写。
    case "$SOE_MODE" in
      invalid) check 0 "国企联动（${SOE_WHY}）" ;;
      yes)
        if [ "$POLE" -eq 0 ] && [ "$ECON" -eq 0 ]; then
          check 0 "国企联动（${SOE_WHY}：一页纸缺【政治账】+【经济账】，需成对且位于【产出】与【最大风险+退出条件】之间）"
        else
          check 1 "国企联动（${SOE_WHY}：双账已在正文，成对与位置由「国企模式」项复查）"
        fi ;;
      no) check 1 "国企联动（state 判定非国企：政治账/经济账 不强制）" ;;
      *)  check 1 "国企联动（不判·${SOE_WHY}）" ;;
    esac

    # 8. 技术环位（所有技术建议须标注 [Adopt]/[Trial]/[Assess]/[Hold]）
    RINGS=$(grep -cE "\[(Adopt|Trial|Assess|Hold)\]" "$TARGET" 2>/dev/null) || RINGS=0
    if [ "$RINGS" -ge 1 ]; then
      check 1 "技术环位（[Adopt]/[Trial]/[Assess]/[Hold] 共 $RINGS 处）"
    else
      check 0 "技术环位：技术建议必须标注 [Adopt]/[Trial]/[Assess]/[Hold]"
    fi

    # 9. 占位符残留（XX / {{}} / X人× / ×X月）→ 直接 FAIL
    PLACE=$(grep -nF -e "XX" -e "{{" -e "}}" -e "X人×" -e "×X月" "$TARGET" 2>/dev/null || true)
    if [ -n "$PLACE" ]; then
      LINES=$(echo "$PLACE" | cut -d: -f1 | tr '\n' ' ' | sed 's/ *$//')
      check 0 "占位符残留（XX/{{}}/X人×/×X月）: 第 $LINES 行"
    else
      check 1 "无占位符残留（XX/{{}}/X人×/×X月）"
    fi
  fi
done

echo -e "$REPORT"
[ "$FAIL" -eq 1 ] && exit 1
exit 0
