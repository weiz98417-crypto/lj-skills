#!/usr/bin/env bash
# lj-skills 环境检测脚本
# Phase 0 启动时运行，检测 CLI 工具和 MCP Server 配置

set -e

echo "🔍 诊断能力检测"
echo ""

# ── CLI 工具检测 ──
echo "── CLI 工具 ──"
for tool in git python3 jq curl; do
  if command -v "$tool" >/dev/null 2>&1; then
    echo "✅ $tool"
  else
    echo "❌ $tool（建议安装）"
  fi
done

# ── 增强工具（可选）──
echo ""
echo "── 增强工具（可选）──"
for tool in repowise abyss archaeo-cli; do
  if command -v "$tool" >/dev/null 2>&1; then
    echo "✅ $tool"
  fi
done
echo "  repowise → pip install repowise（代码健康度分析）"
echo "  abyss → 下载二进制 https://github.com/telagod/abyss（调用图）"
echo "  archaeo-cli → npm install -g archaeo-cli（Git 知识图谱）"

# ── MCP Server 检测 ──
echo ""
echo "── MCP Server（配置里声明的，不代表本次会话已挂载）──"

MCP_COUNT=0
MCP_LIST=""

if command -v jq >/dev/null 2>&1; then
  CLAUDE_JSON="$HOME/.claude.json"
  if [ -f "$CLAUDE_JSON" ]; then
    MCP_KEYS=$(jq -r '.mcpServers | keys[]' "$CLAUDE_JSON" 2>/dev/null || echo "")
    if [ -n "$MCP_KEYS" ]; then
      for key in $MCP_KEYS; do
        echo "· $key（配置文件里有，本次会话是否真挂载本脚本查不到）"
        MCP_COUNT=$((MCP_COUNT + 1))
        MCP_LIST="$MCP_LIST $key"
      done
    fi
  fi
fi
[ "$MCP_COUNT" -eq 0 ] && echo "（无已配置的 MCP Server）"
if [ "$MCP_COUNT" -gt 0 ]; then
  echo "提示：要引用某个 MCP 通道，先在本次会话可用的工具清单里核到它；配置存在≠已挂载。"
fi

# ── MCP 建议 ──
echo ""
echo "── 建议接入 ──"
suggest() {
  if echo "$MCP_LIST" | grep -qi "$1" 2>/dev/null; then
    echo "✅ $1 — 已配置"
  else
    echo "⚠️ $1 — $2"
    echo "   收益：$3"
  fi
}
suggest "飞书"   "npm install -g cc-lark"                    "文档、多维表格、日历、审批、通讯录"
suggest "钉钉"   "npx mcp-dingtalk-bridge"                    "文档、审批、日历、待办、通讯录"
suggest "企业微信" "npm install -g cc-wecom && wrc init"        "文档、日程、通讯录"
suggest "GitHub" "npx -y @modelcontextprotocol/server-github"  "PR/Issue/Code Search"
suggest "数据库" "npm install -g @adevguide/mcp-database-server" "PostgreSQL/MySQL/SQL Server/Oracle"

# ── 深度评估 ──
echo ""
echo "──────────────────"
DEPTH="L2"; [ "$MCP_COUNT" -ge 1 ] && DEPTH="L3"; [ "$MCP_COUNT" -ge 3 ] && DEPTH="L4"
echo "诊断深度：$DEPTH"
echo "📋 接入方法：跟我说"帮我配置 XX MCP""
