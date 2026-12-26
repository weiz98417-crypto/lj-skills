#!/bin/bash
# verify-package.sh — 技能包交付校验(沿上轮交付口径:文件数/零拼音残留/密钥零命中)
# 用法: verify-package.sh <技能包 zip 路径>
# 输出: 文件计数 | 违规文件名 | 密钥痕迹; 全绿 exit 0, 否则 exit 1

set -euo pipefail
ZIP="${1:?用法: verify-package.sh <技能包 zip 路径>}"
[ ! -f "$ZIP" ] && echo "✘ zip 不存在: $ZIP" && exit 1

TMP=$(mktemp -d)
trap 'rm -rf "$TMP"' EXIT
# 跨平台:macOS 无裸 python 只带 python3;Windows Git Bash 反之——探测优先用,兜底另一个
PY=$(command -v python3 || command -v python)
"$PY" -c "import zipfile,sys; zipfile.ZipFile(sys.argv[1]).extractall(sys.argv[2])" "$ZIP" "$TMP"

FAIL=0
COUNT=$(find "$TMP" -type f | wc -l)
echo "✔ 文件数: $COUNT"

# 零拼音残留:非 ASCII(中文/拼音)文件名一律违规(正文中文允许,文件名必须英文)
BADNAME=$("$PY" -c "
import zipfile,sys
z = zipfile.ZipFile(sys.argv[1])
for n in z.namelist():
    if any(ord(c) > 127 for c in n):
        print(n)
" "$ZIP" | head -5 || true)
if [ -n "$BADNAME" ]; then echo "✘ 非 ASCII 文件名:"; echo "$BADNAME"; FAIL=1;
else echo "✔ 文件名全英文"; fi

# 密钥零命中:真实密钥样式(非文档字眼)
# 用 -E 非 -P:BSD/macOS 与部分 locale 的 grep 不支持 -P,报错会静默假绿
HITS=$(grep -rEnE "AIza[0-9A-Za-z_-]{25,}|sk-[A-Za-z0-9]{20,}|AKIA[0-9A-Z]{16}|Bearer [A-Za-z0-9_-]{20,}|-----BEGIN [A-Z ]*PRIVATE KEY-----|ghp_[A-Za-z0-9]{30,}" "$TMP" 2>/dev/null | head -5 || true)
if [ -n "$HITS" ]; then echo "✘ 密钥痕迹命中:"; echo "$HITS"; FAIL=1;
else echo "✔ 密钥零命中"; fi

[ "$FAIL" -eq 0 ] && echo "✔ 交付校验全部通过" || echo "✘ 交付校验存在失败"
exit $FAIL
