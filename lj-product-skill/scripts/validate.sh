#!/bin/bash
# validate.sh — lj-product-skill 机械校验脚本
# 用法:
#   validate.sh pretool              # hook: 计数（搜索/雷达，从 stdin JSON 读 tool_name）
#   validate.sh posttool [项目目录]   # hook: 校验最近修改的编号文档
#   validate.sh doc <文件>           # 教练显式校验指定文档（⑤验 步骤用）
#   validate.sh docs [项目目录]      # 教练显式校验「编号文档存在性」（阶段推进/收尾前用；不拦落盘）
#
# 校验项（writing-standard 判据的机械部分）:
#   1. 决策记录头（前 15 行含 决策状态 与 证据口径）
#   2. 至少 3 个真实 ## 章节标题
#   3. 实证类文档（01 02 03 04 16 17）: 有 S#/R#/假设/未核验 标注
#   4. 引用格式（{编号}-{章节}）: 被引文档在项目目录中存在
# 以上全部 PASS 时 exit 0 放行；FAIL 时输出报告 exit 1（教练模式，由教练处理）
#
# docs 模式跑的是另一类判据——**存在性**，同样只在显式模式跑（落盘前后都不拦）：
#   编号全集现读 references/backbone.md（scripts/doc-set.sh），脚本内不再另抄一份编号表
#   （旧 DOC_PREFIX 就是抄来又没人引用的那一份，且只列到 29：漏了 30 起的模块设计篇，
#     也漏了单数字 0《产品全貌》——收尾汇编从来没过任何门禁）
#   必选（core + 收尾汇编）按「阶段前沿」判：第一个没写齐的阶段判 ❌，其后的阶段判 ℹ️ 未开工；
#   每条 ❌ 都不止报编号：紧跟「谁要消费这篇的结论」与「因此那些篇现在写不了什么」
#   （消费关系从 references/templates/ 每篇头部的「前置：…｜下游：…」现读，见 doc-set.sh 的 bd_deps）
#   可选件（29）/增量包（C1 C2 B1 B2）/模块设计篇（30 起，清单按项目动态确定）一律 ➖/⚠️ 不判缺失。

set -euo pipefail
STATE_FILE="$HOME/.lj-skills/state-product.json"
MODE="${1:-pretool}"
PROJECT_DIR="${2:-}"
SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
SKILL_DIR="$(dirname "$SCRIPT_DIR")"
# shellcheck source=doc-set.sh
[ -f "$SCRIPT_DIR/doc-set.sh" ] && . "$SCRIPT_DIR/doc-set.sh"

# ── 实证类文档编号（backbone 性质列，与 backbone.md 保持一致）──
# 注意：这是「性质」表，不是「编号全集」；编号全集只从 backbone.md 现读（见 doc-set.sh）
EMPIRICAL_DOCS="01 02 03 04 16 17"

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
if [ "$SKILL" != "lj-product-skill" ]; then
  case "$MODE" in
    pretool|posttool) exit 0 ;;
    *) echo "⚠ state 档案的 skill=「$SKILL」不是 lj-product-skill：与 state 联动的检查项跳过，文档本体照常校验" ;;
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
    # ── 旁路账本 product-calls.jsonl：计数的权威存放处（一行一条事件，只有本分支与
    #    gate.py count 模式追加），state 里那个键降级成人类可读镜像。
    #    第一次建账本时把 state 已有的正整数镜像记成 baseline 行（明确标着不是真实事件），
    #    免得旧档案/只拷技能目录装法留下的合法计数被当成手写。口径与 gate.py 逐条对齐。
    LEDGER="$(dirname "$STATE_FILE")/product-calls.jsonl"
    TS="$(date -Iseconds 2>/dev/null || echo "")"
    if [ ! -f "$LEDGER" ]; then
      for BK in search "Skill(lj-tech-radar)"; do
        BM="$(jq -r --arg k "$BK" '(.tool_call_counts[$k] // 0)
              | if type=="number" then .
                elif (type=="string" and test("^-?[0-9]+$")) then (tonumber) else 0 end' \
              "$STATE_FILE" 2>/dev/null || echo 0)" || BM=0
        case "${BM:-0}" in ''|*[!0-9]*) BM=0 ;; esac
        [ "$BM" -gt 0 ] && { printf '{"ts":"%s","kind":"baseline","key":"%s","count":%s,"skill":"lj-product-skill","note":"账本建立时 state 里已有的镜像计数，不是真实事件，仅作基线"}\n' "$TS" "$BK" "$BM" >> "$LEDGER" 2>/dev/null || true; }
      done
    fi
    { printf '{"ts":"%s","kind":"event","key":"%s","tool":"%s","skill":"lj-product-skill"}\n' "$TS" "$KEY" "$TOOL" >> "$LEDGER" 2>/dev/null || true; }
    EVN="$(jq -R -r --arg k "$KEY" 'fromjson? | select(.kind=="event" and .key==$k) | 1' "$LEDGER" 2>/dev/null | wc -l | tr -d ' ')" || EVN=""
    BAS="$(jq -R -r --arg k "$KEY" 'fromjson? | select(.kind=="baseline" and .key==$k) | .count' "$LEDGER" 2>/dev/null | sort -n | tail -1)" || BAS=""
    case "${BAS:-}" in ''|*[!0-9]*) BAS=0 ;; esac
    case "${EVN:-}" in ''|*[!0-9]*) EVN="" ;; esac
    [ -n "${EVN:-}" ] && COUNT=$((BAS + EVN))
    jq --argjson c "$COUNT" ".tool_call_counts[\"$KEY\"] = \$c" "$STATE_FILE" > "${STATE_FILE}.tmp" && mv "${STATE_FILE}.tmp" "$STATE_FILE"
  fi
  exit 0
fi

# 项目目录缺省读 state（文档即状态：写哪篇由文件系统决定，不依赖 phase 名）
# doc 模式的第三个参数是项目目录；posttool / docs 的第二个参数是项目目录
if [ "$MODE" = "doc" ]; then
  PROJECT_DIR="${3:-}"
  if [ -z "$PROJECT_DIR" ]; then
    PROJECT_DIR=$(jq -r '.project_dir // ""' "$STATE_FILE" 2>/dev/null || echo "")
  fi
else
  if [ -z "$PROJECT_DIR" ]; then
    PROJECT_DIR=$(jq -r '.project_dir // ""' "$STATE_FILE" 2>/dev/null || echo "")
  fi
  if [ -z "$PROJECT_DIR" ] || [ ! -d "$PROJECT_DIR" ]; then
    # 目录取不到时的处置按模式分岔：posttool 是 hook，不该拦住使用者写操作，静默放行是故意的；
    # docs 是教练显式点名的存在性检查，没目录就不能装作"齐备"——改前它零输出 exit 0，
    # 和"全部必选文档都在"的退出码一模一样，分不清没跑与跑过且通过。
    case "$MODE" in
      posttool) exit 0 ;;
      *) echo "✘ docs 模式必须给项目目录：bash scripts/validate.sh docs <项目目录>（state 的 project_dir 也是空的）" >&2
         exit 1 ;;
    esac
  fi
fi

# ── 编号文档扫描（posttool / docs 共用同一套通配，别各写一份）──
# 编号形态（backbone 全局编号表）：两位数字 00–28 与 30 起的模块设计篇 + 单数字 0（产品全貌）
#                                   + 增量包 C1 C2 B1 B2
list_docs() { # list_docs <项目目录> → 每行 "mtime 路径"，按 mtime 倒序
  # sed 全部读入只打印首行: 避免 head 提前关闭管道触发 SIGPIPE（pipefail 下误判）
  find "$1" -maxdepth 2 -type f -name "*.md" \
    \( -name "[0-9][0-9]-*.md" -o -name "0-*.md" -o -name "C[12]-*.md" -o -name "B[12]-*.md" \) \
    -printf "%T@ %p\n" 2>/dev/null | LC_ALL=C sort -rn
}

doc_nums_present() { # doc_nums_present <项目目录> → 项目内实存编号，每行一个（去重、字节序）
  list_docs "$1" | sed -E 's/^[^ ]* //; s#.*/##; s/^([0-9]{2}|0|C[12]|B[12])-.*/\1/' | LC_ALL=C sort -u
}

bb_nums() { # bb_nums <TSV> <kind> → 该类的编号串（空格分隔、去重、字节序）
  bb_col "$1" "$2" | cut -f2 | LC_ALL=C sort -u | tr '\n' ' ' | sed 's/ $//'
}

# ── docs：编号文档存在性检查（显式模式；编号表读 references/backbone.md）──
if [ "$MODE" = "docs" ]; then
  type bb_parse >/dev/null 2>&1 || { echo "⚠️ 缺 scripts/doc-set.sh → 不做存在性判定"; exit 0; }
  BB=$(bb_parse "$SKILL_DIR/references/backbone.md")
  if [ "$(bb_col "$BB" ok)" != "yes" ]; then
    echo "⚠️ 未从 references/backbone.md 解析出编号表（$(bb_col "$BB" why)）→ 不做存在性判定，只提示"
    exit 0
  fi
  PRESENT=$(doc_nums_present "$PROJECT_DIR")
  BB_MODULE=$(bb_col "$BB" module_start)
  BB_ALL=$(bb_col "$BB" plan | cut -f3 | LC_ALL=C sort -u)
  PROFILE_ADDONS=""
  if [ -f "$PROJECT_DIR/.lj/profile.json" ]; then
    PROFILE_ADDONS=$(jq -r '(.addons // [])[]' "$PROJECT_DIR/.lj/profile.json" 2>/dev/null || echo "")
  fi
  present() { printf '%s\n' "$PRESENT" | grep -qx -- "$1"; }
  plan_has() { printf '%s\n' "$BB_ALL" | grep -qx -- "$1"; }

  # 缺失点名：编号-篇名 → 哪几篇要消费它的结论 → 因此那些篇现在写不了什么。
  # 光报「缺 09」「阶段门禁未过」是门禁级答案：使用者照抄下来只知道少两篇，不知道先补哪篇、
  # 也不知道补不上去时谁会被卡住。消费关系从 references/templates/ 每篇头部的
  # 「前置：…｜下游：…」现读（见 doc-set.sh 的 bd_deps），脚本里不另存一份依赖表。
  DEP=""
  DEP_OK=""
  if type bd_deps >/dev/null 2>&1; then
    DEP=$(bd_deps "$SKILL_DIR/references/templates")
    DEP_OK=$(bd_ok "$DEP")
  fi
  gap_report() { # gap_report <编号> <阶段号>
    local n="$1" s="$2" t cs="" c ct ann label raw why
    t=$(bd_title "$DEP" "$n")
    echo "❌ 缺失 阶段$s: ${n}${t:+-$t}"
    if [ "$DEP_OK" = "yes" ]; then
      while IFS=$'\t' read -r c ann; do
        [ -z "$c" ] && continue
        ct=$(bd_title "$DEP" "$c")
        label="$c${ct:+-$ct}"
        [ -n "$ann" ] && label="$label（取它的 $ann）"
        cs="${cs:+$cs、}$label"
      done < <(bd_consumers "$DEP" "$n")
      if [ -n "$cs" ]; then
        echo "    ↳ 要用 $n 结论的下游篇：$cs"
        echo "    ↳ 上面这些篇在 $n 补齐前没有可引的上游结论，对应小节写不了；先补 $n，或把对应小节标成「假设（待验证）」"
        return 0
      fi
      raw=$(bd_rawdown "$DEP" "$n")
      if [ -n "$raw" ]; then
        echo "    ↳ 要用 $n 结论的下游篇：模板的「下游：」写的是不点名的 $raw"
        echo "    ↳ 上面这些下游在 $n 补齐前没有可引的上游结论，对应内容写不了；先补 $n，或把对应内容标成「假设（待验证）」"
        return 0
      fi
      echo "    ↳ 要用 $n 结论的下游篇：模板没写「下游：」，也没有文档在「前置：」里点名它 → 点不出消费篇，需人工核对 references/templates/"
    else
      why=""
      type bd_why >/dev/null 2>&1 && why=$(bd_why "$DEP")
      echo "    ↳ 要用 $n 结论的下游篇：模板依赖表读不出来（${why:-doc-set.sh 的 bd_deps 不在}）→ 点不出消费篇"
    fi
    echo "    ↳ 这一篇虽然点不出消费篇，但它在必选编号表内，缺它这一篇阶段门禁就过不去"
    return 0
  }

  # 第一遍：按阶段算必选（core + 收尾汇编）的实存/缺失，定出「阶段前沿」
  for s in 0 1 2 3 4 5; do PRES[$s]=""; MISS[$s]=""; done
  for s in 0 1 2 3 4 5; do
    REQ=$( { bb_stage_nums "$BB" "$s" core; printf '\n'; bb_stage_nums "$BB" "$s" overview; } \
           | tr ' \t' '\n\n' | sed '/^$/d' | LC_ALL=C sort -u)
    for n in $REQ; do
      if present "$n"; then PRES[$s]="${PRES[$s]:+${PRES[$s]} }$n"; else MISS[$s]="${MISS[$s]:+${MISS[$s]} }$n"; fi
    done
  done
  FRONTIER=""
  for s in 0 1 2 3 4 5; do
    if [ -n "${MISS[$s]}" ] && [ -z "$FRONTIER" ]; then FRONTIER=$s; fi
  done

  echo "📁 编号文档存在性检查 — $PROJECT_DIR"
  echo "ℹ️ 编号表 references/backbone.md: 必选=$(bb_nums "$BB" core) | 可选=$(bb_nums "$BB" optional) | 增量=$(bb_nums "$BB" addon) | 收尾=$(bb_nums "$BB" overview) | 模块设计篇=$BB_MODULE 起"
  FAILS=0
  for s in 0 1 2 3 4 5; do
    if [ -z "$FRONTIER" ] || [ "$s" -lt "$FRONTIER" ]; then
      [ -n "${PRES[$s]}" ] && echo "✅ 存在 阶段$s: ${PRES[$s]}"
    elif [ "$s" -eq "$FRONTIER" ]; then
      [ -n "${PRES[$s]}" ] && echo "✅ 存在 阶段$s: ${PRES[$s]}"
      for n in ${MISS[$s]}; do gap_report "$n" "$s"; FAILS=$((FAILS + 1)); done
    else
      echo "ℹ️ 未开工 阶段$s（不判缺失）${PRES[$s]:+ 已有: ${PRES[$s]}}"
    fi
    # 可选件与增量包：写了就报，没写一律 ➖（backbone：增量文档可被用户显式跳过 → 跳过不是缺失）
    if [ -z "$FRONTIER" ] || [ "$s" -le "$FRONTIER" ]; then
      OPT_P=""; OPT_M=""
      for n in $(bb_stage_nums "$BB" "$s" optional); do
        if present "$n"; then OPT_P="$OPT_P $n"; else OPT_M="$OPT_M $n"; fi
      done
      [ -n "$OPT_P" ] && echo "✅ 存在 阶段$s 可选:$OPT_P"
      [ -n "$OPT_M" ] && echo "➖ 不判 阶段$s 可选未写:$OPT_M"
      ADD_P=""; ADD_M=""; ADD_DECL=""
      for n in $(bb_stage_nums "$BB" "$s" addon); do
        if present "$n"; then
          ADD_P="$ADD_P $n"
        elif [ -n "$PROFILE_ADDONS" ] && printf '%s\n' "$PROFILE_ADDONS" | grep -qx -- "$n"; then
          ADD_DECL="$ADD_DECL $n"
        else
          ADD_M="$ADD_M $n"
        fi
      done
      [ -n "$ADD_P" ] && echo "✅ 存在 阶段$s 增量:$ADD_P"
      [ -n "$ADD_M" ] && echo "➖ 不判 阶段$s 增量未写:$ADD_M"
      [ -n "$ADD_DECL" ] && echo "➖ 不判 阶段$s 增量已声明未写:$ADD_DECL（.lj/profile.json 判定过，可显式跳过并记录理由）"
    fi
  done

  # 阶段 4 动态模块设计篇（30 起）：入选清单由 15 §7 按项目推导，脚本不读那份清单 → 一律只做提示
  MODS=""
  OUTSIDE=""
  for n in $PRESENT; do
    case "$n" in *[A-Za-z]*) continue ;; esac
    if [ "$n" -ge "$BB_MODULE" ] 2>/dev/null; then
      MODS="$MODS $n"
    elif ! plan_has "$n"; then
      OUTSIDE="$OUTSIDE $n"
    fi
  done
  [ -n "$MODS" ] && echo "✅ 存在 阶段4 模块设计篇:$MODS"
  if [ -z "$MODS" ]; then
    if present "15"; then
      echo "⚠️ 不判 阶段4 模块设计篇（$BB_MODULE 起）: 15 已在项目内，但入选清单按项目动态确定（backbone：由 15 §7 推导），脚本不取该清单 → 只提示，不判缺失"
    else
      echo "⚠️ 不判 阶段4 模块设计篇（$BB_MODULE 起）: 清单由 15 §7 按项目动态确定，未取到清单依据 → 不判缺失"
    fi
  else
    PREV=$((BB_MODULE - 1))
    GAPS=""
    for n in $(printf '%s\n' $MODS | LC_ALL=C sort); do
      cur=$((10#$n))
      if [ "$cur" -gt $((PREV + 1)) ]; then GAPS="$GAPS $((PREV + 1))"; fi
      PREV=$cur
    done
    [ -n "$GAPS" ] && echo "⚠️ 不判 阶段4 模块篇跳号:$GAPS（模块清单按项目动态确定，跳号仅提示）"
  fi
  [ -n "$OUTSIDE" ] && echo "⚠️ 表外 编号:$OUTSIDE（项目内实存，但不在 backbone 编号表的必选/可选/增量段内）"
  if [ "$FAILS" -gt 0 ]; then
    echo "❌ 存在缺失（$FAILS 篇必选/收尾文档）——先补齐再推进阶段门禁"
    exit 1
  fi
  echo "✅ 必选与收尾文档齐备（可选/增量/模块设计篇的未写项见上列 ➖/⚠️）"
  exit 0
fi

# ── 目标文档定位 ──
TARGET=""
if [ "$MODE" = "doc" ]; then
  TARGET="${2:-}"
  [ -z "$TARGET" ] && echo "validate.sh doc: 缺少文档路径" && exit 2
  [ ! -f "$TARGET" ] && echo "validate.sh doc: 文档不存在 $TARGET" && exit 2
elif [ "$MODE" = "posttool" ]; then
  # 扫描项目目录中最近修改的编号文档（文档即状态：写哪篇就校验哪篇）
  TARGET=$(list_docs "$PROJECT_DIR" | sed -n '1s/^[^ ]* //p')
fi
[ -z "$TARGET" ] && exit 0
[ ! -f "$TARGET" ] && exit 0

# doc 模式的项目目录兜底：参数与 state 都给不出可用目录时，用文档自身所在目录判引用存在性
# （与 gate.py doc 同口径）。改前这里是「目录取不到 → 静默 exit 0」，六项检查一条都没跑，
# 而 SKILL.md:252 教的正是 `validate.sh doc <文件>` 这种不带目录的写法。
if [ "$MODE" = "doc" ] && { [ -z "$PROJECT_DIR" ] || [ ! -d "$PROJECT_DIR" ]; }; then
  PROJECT_DIR="$(cd "$(dirname "$TARGET")" 2>/dev/null && pwd || echo "")"
  if [ -z "$PROJECT_DIR" ]; then
    echo "✘ doc 模式：既给不出项目目录，也进不去文档所在目录（$TARGET）" >&2
    exit 1
  fi
  echo "ℹ️ 未给项目目录：引用存在性改用文档自身目录 $PROJECT_DIR（与 gate.py doc 同口径）" >&2
fi

# 从文件名提取编号（00-立项简报.md → 00；0-产品全貌.md → 0）
BASENAME=$(basename "$TARGET")
DOC_NUM=$(echo "$BASENAME" | sed -E 's/^([0-9]{2}|0|C[12]|B[12])-.*/\1/')
[ "$DOC_NUM" = "$BASENAME" ] && DOC_NUM=""

# ── 校验 ──
FAIL=0
REPORT=""

check() { # check <通过?> <说明>；1=过 0=不过
  if [ "$1" -eq 1 ]; then REPORT="${REPORT}✅ $2\n"; else FAIL=1; REPORT="${REPORT}❌ $2\n"; fi
}

# 1. 决策记录头（前 15 行含 决策状态 与 证据口径）
# 注意: 不用 grep -q 管道（提前退出触发 SIGPIPE，pipefail 下误判）；用 grep -c 读完输入
HEAD=$(head -15 "$TARGET")
PASS=1
[ "$(echo "$HEAD" | grep -c "决策状态")" -gt 0 ] || PASS=0
[ "$(echo "$HEAD" | grep -c "证据口径\|证据规则")" -gt 0 ] || PASS=0
check $PASS "决策记录头（决策状态 + 证据口径）"

# 2. 至少 3 个真实章节标题
# grep -c 命中 0 行时自己就打印 0 并以 1 退出：写成 $(grep -c … || echo 0) 会再补一个 0，
# 变量成了 "0\n0"，下面 [ -ge ] 直接报 integer expression expected（doc 模式跑通后才暴露）。
SECTIONS=$(grep -c "^## " "$TARGET" 2>/dev/null) || SECTIONS=0
[ "$SECTIONS" -ge 3 ] && PASS=1 || PASS=0
check $PASS "章节数 ≥3（实际 $SECTIONS）"

# 3. 实证类文档：必须有来源编号或假设标注
if [ -n "$DOC_NUM" ] && echo "$EMPIRICAL_DOCS" | grep -qw "$DOC_NUM"; then
  PASS=1
  grep -q "S[0-9]\|R[0-9]\|假设\|未核验" "$TARGET" || PASS=0
  check $PASS "实证类（$DOC_NUM）来源/假设标注"
fi

# 4. 引用格式可解析：{编号}-{章节} 引用的文档在项目目录中存在（提示级，不阻断冻结）
if [ -n "$DOC_NUM" ]; then
  BROKEN=""
  for ref in $(sed -E 's/[0-9]{4}-[0-9]{2}-[0-9]{2}/ /g' "$TARGET" 2>/dev/null | grep -oE "\b([0-9]{2}|C[12]|B[12])-§?[0-9]" 2>/dev/null | sort -u); do
    REF_NUM=$(echo "$ref" | cut -d- -f1)
    # 排除自引与本篇（引用自己不算）
    [ "$REF_NUM" = "$DOC_NUM" ] && continue
    # 被引文档存在性（{编号}-*.md 或 C1-*.md 等）
    FOUND=$(find "$PROJECT_DIR" -maxdepth 2 -type f -name "${REF_NUM}-*.md" -print -quit 2>/dev/null)
    if [ -z "$FOUND" ]; then
      # 上游文档可能尚未写（前置缺失软提示场景）→ 记录不阻断
      BROKEN="${BROKEN}${ref} "
    fi
  done
  if [ -n "$BROKEN" ]; then
    REPORT="${REPORT}⚠️ 引用指向项目目录中不存在的文档: ${BROKEN}\n    （下游预告引用属正常；上游断链须停下处理——教练判断）\n"
  fi
fi

# 5. 阶段 1 附加判据（原 phase-gate 判据迁移）：02 影响汇总表 / 03 交接表的行带 O/T 标记
if [ "$DOC_NUM" = "02" ] || [ "$DOC_NUM" = "03" ]; then
  OT=$(grep -c "| *[OT] *|" "$TARGET" 2>/dev/null) || OT=0
  if [ "$OT" -gt 0 ]; then
    check 1 "O/T 标记行（$DOC_NUM）: $OT 行——05 的 O/T 引用锚点存在"
  else
    check 0 "O/T 标记行（$DOC_NUM）: 0 行——影响汇总/交接表需标 [O]影响/[T]威胁，05 引用方无锚"
  fi
fi

# 6. 表外编号提示（编号全集现读 backbone.md；解析不出表时不提示——与 gate.py 同口径）
if [ -n "$DOC_NUM" ] && type bb_parse >/dev/null 2>&1; then
  BB_DOC=$(bb_parse "$SKILL_DIR/references/backbone.md")
  if [ "$(bb_col "$BB_DOC" ok)" = "yes" ]; then
    BB_MOD=$(bb_col "$BB_DOC" module_start)
    DYN=""
    case "$DOC_NUM" in
      *[A-Za-z]*) ;;
      *) [ "$DOC_NUM" -ge "$BB_MOD" ] 2>/dev/null && DYN=yes ;;
    esac
    if [ -z "$DYN" ] && ! printf '%s\n' "$(bb_col "$BB_DOC" plan | cut -f3 | LC_ALL=C sort -u)" \
         | grep -qx -- "$DOC_NUM"; then
      REPORT="${REPORT}⚠️ 编号 ${DOC_NUM} 不在 backbone 编号表全集内（仅提示，不参与判定）\n"
    fi
  fi
fi

echo -e "📋 validate $TARGET\n$REPORT"
[ "$FAIL" -eq 1 ] && exit 1
exit 0
