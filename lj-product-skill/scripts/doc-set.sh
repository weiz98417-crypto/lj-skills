#!/bin/bash
# doc-set.sh — 文档编号全集的机械解析器（bash 侧唯一实现，供 validate.sh / progress.sh source；v2.8.5 起 phase-gate.sh 已删除，不要再把它当消费者写进来）
#
# 为什么要这个文件：编号表的**唯一事实源**是 references/backbone.md 的「一、全局编号表」
# （progress.sh 的旧注释也这么声明，但脚本里另抄了 4 份镜像：validate.sh 的 DOC_PREFIX、
#  progress.sh 的 STAGE1..STAGE4OPT、phase-gate.sh 的 case 分支、export.sh 的注释）。
# 镜像会漂移——DOC_PREFIX 就是漂移到「定义后无人引用、且只列到 29」的那一份。
# 本文件不再另立表，只**读 backbone.md**；Python 侧的对照实现在 scripts/gate.py 的
# parse_backbone()，两侧解析结果由 lj-product-skill-workspace/_gate_test.py 的
# 「编号全集一致」用例逐字段比对（改 backbone.md 的排版前，先看下面那份规则）。
#
# 用法:
#   . "$SCRIPT_DIR/doc-set.sh"                            # 只定义函数，无副作用
#   BB=$(bb_parse "$SKILL_DIR/references/backbone.md")    # 拿 TSV
#
# 解析规则（与 gate.py 的 parse_backbone 逐条对齐）:
#   1. `### ` 标题行切阶段上下文：标题含「阶段」时取**第一个数字**为阶段号，否则阶段号清空
#   2. 表格行 `| [+]编号 | …`：编号 = 行首单元格（两位数字 / 一位数字 / C1 C2 B1 B2）
#        行内含「收尾汇编」或编号是一位数字 → overview（收尾汇编，归阶段 5）
#        行首带 `+` → addon（增量包，用户可显式跳过）
#        其余 → core（该阶段必选）
#   3. 阶段 4 是散文不是表格，按标记行取数：含「基建件（固定）」起 → core；
#      含「基建件（可选）」起 → optional；含「模块设计篇」的那一行，第一个两位数字 = 动态起始编号
#   4. 任一构造缺失（00、阶段 1–4 各有 core、收尾汇编、模块起始号）→ 整表判不可用，
#      只出 degraded 行：调用方**一律降级为提示、不做 FAIL**（宁漏判不误拦）
#
# 输出（每行 4 列，制表符分隔，两侧顺序一致）:
#   PLAN    <阶段号>  <编号>  <core|optional|addon|overview>
#   MODULE  <编号>    -       -          动态模块设计篇的起始编号（backbone「30 起」）
#   BB      ok|degraded  <原因>  -
#
# 退出码恒为 0：解析失败是 degraded 行不是错误——hook 环境里不能让门禁自己先崩。

bb_parse() {
  local bb_file="${1:-}"
  local out
  if [ -z "$bb_file" ] || [ ! -f "$bb_file" ]; then
    printf 'BB\tdegraded\tbackbone.md 不存在: %s\t-\n' "$bb_file"
    return 0
  fi
  out=$(LC_ALL=C awk '
function has(s, k,   j) {
  for (j = 1; j <= NP; j++)
    if (PSTG[j] + 0 == s + 0 && (k == "" || PKIND[j] == k)) return 1
  return 0
}
function toks2(l,   t, n, a, i, o) {
  t = l; gsub(/[^0-9]+/, " ", t); n = split(t, a, " ")
  o = ""
  for (i = 1; i <= n; i++) if (length(a[i]) == 2) o = o " " a[i]
  return o
}
function put(num, stg, kind) {
  if (num in SEEN) return
  SEEN[num] = 1; NP++
  PNUM[NP] = num; PSTG[NP] = stg; PKIND[NP] = kind
}
BEGIN { stage = ""; prose = ""; NP = 0; ms = "" }
/^#/ {
  prose = ""
  if ($0 ~ /^### / && index($0, STG) > 0) {
    t = $0; gsub(/[^0-9]+/, " ", t); n = split(t, a, " ")
    stage = (n >= 1) ? a[1] + 0 : ""
  } else stage = ""
  next
}
/^[|]/ {
  if (stage == "") next
  c = $0
  gsub(/^[|][ ]*/, "", c)
  plus = (c ~ /^[+]/) ? 1 : 0
  if (plus) gsub(/^[+][ ]*/, "", c)
  num = ""
  if (c ~ /^[0-9][0-9]*/) { match(c, /^[0-9][0-9]*/); num = substr(c, 1, RLENGTH) }
  else if (c ~ /^[A-Z][0-9]/) num = substr(c, 1, 2)
  if (num == "") next
  rest = substr(c, RLENGTH + 1)
  gsub(/^[ ]+/, "", rest)
  if (substr(rest, 1, 1) != "|") next
  kind = "core"
  if (index($0, OVW) > 0 || (length(num) == 1 && num ~ /^[0-9]$/)) kind = "overview"
  else if (plus) kind = "addon"
  put(num, (kind == "overview") ? 5 : stage, kind)
  next
}
{
  l = $0
  if (index(l, FIX) > 0) prose = "core"
  else if (index(l, OPT) > 0) prose = "optional"
  else if (index(l, MOD) > 0) {
    split(toks2(l), m, " ")
    if (m[1] != "") ms = m[1]
    prose = ""
    next
  }
  if (prose == "" || stage == "") next
  n = split(toks2(l), b, " ")
  for (i = 1; i <= n; i++) put(b[i], stage, prose)
}
END {
  miss = ""
  if (!has(0, "core"))  miss = miss " 00"
  if (!has(1, ""))      miss = miss " 阶段1必选"
  if (!has(2, ""))      miss = miss " 阶段2必选"
  if (!has(3, ""))      miss = miss " 阶段3必选"
  if (!has(4, ""))      miss = miss " 阶段4必选"
  if (!has(5, ""))      miss = miss " 收尾汇编"
  if (ms == "")         miss = miss " 模块起始号"
  for (i = 1; i <= NP; i++) printf "PLAN\t%s\t%s\t%s\n", PSTG[i], PNUM[i], PKIND[i]
  if (ms != "") printf "MODULE\t%s\t-\t-\n", ms
  if (miss == "") printf "BB\tok\t-\t-\n"
  else printf "BB\tdegraded\t缺: %s\t-\n", substr(miss, 2)
}
' STG="$bb_stage_kw" OVW="$bb_overview_kw" FIX="$bb_fixed_kw" OPT="$bb_opt_kw" MOD="$bb_module_kw" \
     "$bb_file" 2>/dev/null) || out=""
  if [ -z "$out" ]; then
    printf 'BB\tdegraded\tawk 解析失败\t-\n'
    return 0
  fi
  printf '%s\n' "$out"
  return 0
}

# 关键词常量（放在变量里，免得 awk 源码里塞中文转义）
bb_stage_kw='阶段'
bb_overview_kw='收尾汇编'
bb_fixed_kw='基建件（固定）'
bb_opt_kw='基建件（可选）'
bb_module_kw='模块设计篇'

# bb_col <TSV> <字段名 core|optional|addon|overview|module_start|ok|why|plan>
# 编号按 LC_ALL=C 字节序排序，Python 侧 sorted() 同序，两侧可比对。
bb_col() {
  tsv="$1"; field="$2"
  case "$field" in
    module_start) printf '%s\n' "$tsv" | LC_ALL=C awk -F'\t' '$1 == "MODULE" { print $2 }' ;;
    ok)           printf '%s\n' "$tsv" | LC_ALL=C awk -F'\t' '$1 == "BB" && $2 == "ok" { print "yes" }' ;;
    why)          printf '%s\n' "$tsv" | LC_ALL=C awk -F'\t' '$1 == "BB" && $2 != "ok" { print $3 }' ;;
    plan)         printf '%s\n' "$tsv" | LC_ALL=C awk -F'\t' '$1 == "PLAN"' ;;
    *)            printf '%s\n' "$tsv" | LC_ALL=C awk -F'\t' -v k="$field" \
                    '$1 == "PLAN" && $4 == k { print $2 "\t" $3 }' | LC_ALL=C sort -u ;;
  esac
  return 0
}

# bb_stage_nums <TSV> <阶段号> <字段名> — 某阶段某类的编号串（空格分隔，无则空串）
bb_stage_nums() {
  bb_col "$1" "$3" | LC_ALL=C awk -F'\t' -v s="$2" '$1 == s + 0 { printf "%s ", $2 }' \
    | LC_ALL=C sed 's/ $//'
  return 0
}

# ── 每篇模板头部的「前置/下游」依赖（bb_deps）──────────────────────────────
# 为什么要有这一段：`validate.sh docs` 与 `gate.py docs` 只报「缺 09」的话，使用者照抄下来
# 得到的就是门禁级答案——知道少了两篇，不知道是谁要用 09 的结论。消费关系每篇模板第 4 行
# 本来就写了（`> 性质：…｜前置：…｜下游：…`），这里把它读出来，照 bb_parse 的老规矩：
# **不在脚本里另抄一份依赖表**，模板改了脚本不用改。
#
# 解析规则（与 gate.py 的 parse_template_deps() 逐条对齐，改动请同时改两边）:
#   1. 首行 `# [编号] 篇名 — 模板蒸馏稿 …` → 编号（去掉前导 `+`）与篇名（砍掉「模板蒸馏稿」
#      及其后面的内容，去掉 `*`，再去掉尾部的空格与连接号）
#   2. 前 12 行里第一个含「前置：」（或「下游：」）的行，取关键词之后、到下一个 ｜ 为止的原文
#   3. 取编号前先清洗：`§+数字` 整段抹掉、3 位以上的数字串抹掉（防节号与日期混进来）
#   4. 区间展开：`NN<连接号>NN` 展开成 NN、NN+1…NN（backbone 侧只有 18 的「11–17 全部」这一处）
#   5. 编号 = 两位数字 或 C1 C2 B1 B2；紧跟其后的全角括号里的文字 = 该篇向上游取什么
#      （同一个编号出现两次时，第一次带内容的标注为准）
#
# 输出（每行 4 列，制表符分隔）:
#   TITLE    <编号>  <篇名>                -
#   DOWN     <编号>  <该篇「下游：」点名的编号>  -
#   PRE      <编号>  <该篇「前置：」点名的编号>  <全角括号里的取用内容，可为空>
#   RAWDOWN  <编号>  <「下游：」原文（未清洗）>  -
#   DEP      ok|degraded  <原因>  -
# 退出码恒为 0：模板目录读不到时只出 degraded 行，调用方降级为「点不出消费篇，人工核对」。

bd_kw_pre='前置：'
bd_kw_down='下游：'
bd_cut='模板蒸馏稿'
bd_lpr='（'
bd_rpr='）'
bd_dun='、'
bd_vbar='｜'
bd_sep1='-'
bd_sep2='–'
bd_sep3='—'
bd_sep4='~'
bd_sep5='～'

# bd_deps <模板目录> → TSV（同上）
bd_deps() {
  local dir="${1:-}" out
  if [ -z "$dir" ] || [ ! -d "$dir" ]; then
    printf 'DEP\tdegraded\t模板目录不存在: %s\t-\n' "$dir"
    return 0
  fi
  out=$(LC_ALL=C awk '
function after(line, key,   p, s, q) {
  p = index(line, key)
  if (p == 0) return ""
  s = substr(line, p + length(key))
  q = index(s, VBAR); if (q > 0) s = substr(s, 1, q - 1)
  q = index(s, "|");  if (q > 0) s = substr(s, 1, q - 1)
  return s
}
function clean(s) {
  gsub(/§[0-9][0-9]*/, " ", s)
  gsub(/[0-9][0-9][0-9][0-9]*/, " ", s)
  return s
}
function expand1(s, sep,   out, a, b, i, rep) {
  out = ""
  while (match(s, TWO sep TWO)) {
    a = substr(s, RSTART, 2) + 0
    b = substr(s, RSTART + RLENGTH - 2, 2) + 0
    out = out substr(s, 1, RSTART - 1)
    if (b < a) { out = out substr(s, RSTART, RLENGTH) }
    else {
      rep = ""
      for (i = a; i <= b; i++) rep = rep sprintf("%02d", i) DUN
      out = out substr(rep, 1, length(rep) - length(DUN))
    }
    s = substr(s, RSTART + RLENGTH)
  }
  return out s
}
function expand(s,   pass, prev) {
  for (pass = 1; pass <= 4; pass++) {
    prev = s
    s = expand1(s, S1); s = expand1(s, S2); s = expand1(s, S3)
    s = expand1(s, S4); s = expand1(s, S5)
    if (s == prev) break
  }
  return s
}
function toks(s, arr,   t, tok, rest, note, e) {
  t = s
  while (match(t, TOKRE)) {
    tok = substr(t, RSTART, RLENGTH)
    rest = substr(t, RSTART + RLENGTH)
    if (!(tok in arr)) arr[tok] = ""
    if (substr(rest, 1, length(LPR)) == LPR) {
      e = index(rest, RPR)
      if (e > length(LPR) && arr[tok] == "") {
        note = substr(rest, length(LPR) + 1, e - length(LPR) - 1)
        if (note != "") arr[tok] = note
      }
    }
    t = rest
  }
}
function trim(s) {
  gsub(/\*/, "", s)
  gsub(/^[ \t]+|[ \t]+$/, "", s)
  gsub(/([ \t]|–|—)+$/, "", s)
  gsub(/[ \t]+$/, "", s)
  return s
}
function flush(   k) {
  if (own == "") return
  printf "TITLE\t%s\t%s\t-\n", own, title_txt
  printf "RAWDOWN\t%s\t%s\t-\n", own, down_raw
  delete DA; delete PA
  toks(expand(clean(down_raw)), DA)
  for (k in DA) printf "DOWN\t%s\t%s\t-\n", own, k
  toks(expand(clean(pre_raw)), PA)
  for (k in PA) printf "PRE\t%s\t%s\t%s\n", own, k, PA[k]
}
FNR == 1 {
  flush()
  own = ""; title_txt = ""; pre_raw = ""; down_raw = ""
}
{ gsub(/\r/, "", $0) }
FNR == 1 && substr($0, 1, 3) == "# [" {
  rest = substr($0, 3)
  p = index(rest, "] ")
  if (p > 1) {
    own = substr(rest, 2, p - 2)
    if (substr(own, 1, 1) == "+") own = substr(own, 2)
    title_txt = trim(substr(rest, p + 2))
    c = index(title_txt, CUT)
    if (c > 0) title_txt = trim(substr(title_txt, 1, c - 1))
  }
}
FNR <= 12 && own != "" {
  if (pre_raw == "")  pre_raw = after($0, KP)
  if (down_raw == "") down_raw = after($0, KD)
}
END {
  flush()
  if (NR == 0) printf "DEP\tdegraded\t模板目录里没有可读的 .md\t-\n"
  else printf "DEP\tok\t-\t-\n"
}
' TWO="[0-9][0-9]" TOKRE="[0-9][0-9]|[CB][0-9]" KP="$bd_kw_pre" KD="$bd_kw_down" CUT="$bd_cut" \
  LPR="$bd_lpr" RPR="$bd_rpr" DUN="$bd_dun" VBAR="$bd_vbar" \
  S1="$bd_sep1" S2="$bd_sep2" S3="$bd_sep3" S4="$bd_sep4" S5="$bd_sep5" \
  "$dir"/*.md 2>/dev/null) || out=""
  if [ -z "$out" ]; then
    printf 'DEP\tdegraded\tawk 解析模板依赖失败\t-\n'
    return 0
  fi
  printf '%s\n' "$out"
  return 0
}

# bd_ok <TSV> → 依赖表可用时打印 yes（不可用时什么都不印，调用方按空串判）
bd_ok() {
  printf '%s\n' "$1" | LC_ALL=C awk -F'\t' '$1 == "DEP" && $2 == "ok" { print "yes" }'
  return 0
}

# bd_why <TSV> → 不可用的原因
bd_why() {
  printf '%s\n' "$1" | LC_ALL=C awk -F'\t' '$1 == "DEP" && $2 != "ok" { print $3 }'
  return 0
}

# bd_title <TSV> <编号> → 篇名（模板缺失时为空串）
#   BEGIN 里的 `n = n ""` 是必需的：awk 会把「长得像数字」的比较值当数值用，
#   收尾汇编的单数字 0 与阶段 0 的 00 在数值上相等 → 不加这句，查 0 会命中 00 的行（反之也是）。
bd_title() {
  printf '%s\n' "$1" | LC_ALL=C awk -F'\t' -v n="$2" \
    'BEGIN { n = n "" } $1 == "TITLE" && $2 == n { print $3 }' | LC_ALL=C sed -n '1p'
  return 0
}

# bd_rawdown <TSV> <编号> → 该篇「下游：」原文
bd_rawdown() {
  printf '%s\n' "$1" | LC_ALL=C awk -F'\t' -v n="$2" \
    'BEGIN { n = n "" } $1 == "RAWDOWN" && $2 == n { print $3 }' | LC_ALL=C sed -n '1p'
  return 0
}

# bd_consumers <TSV> <编号> → 每行「消费编号<TAB>取用内容」，去重后按 C 字节序排
#   两个方向都算：该篇「下游：」点名的编号 + 把该篇写进自己「前置：」的编号
bd_consumers() {
  printf '%s\n' "$1" | LC_ALL=C awk -F'\t' -v n="$2" '
    BEGIN { n = n "" }
    $1 == "DOWN" && $2 == n { if (!($3 in seen)) { seen[$3] = 1; note[$3] = "" } }
    $1 == "PRE"  && $3 == n {
      if (!($2 in seen)) { seen[$2] = 1; note[$2] = $4 }
      else if (note[$2] == "" && $4 != "") note[$2] = $4
    }
    END { for (k in seen) printf "%s\t%s\n", k, note[k] }
  ' | LC_ALL=C sort -u
  return 0
}
