# 个人档案(跨场次追踪)

> 位置:`~/.lj-skills/state-career.json`(生态 state-{skill}.json 协议,schema_version 2.1)。
> 隐私边界:只存训练数据(题目/回答/评分);**无身份字段,不存简历内容**;v1 用户传入的简历仅会话内使用。

## 协议根字段(复用生态)

```json
{
  "schema_version": "2.1",
  "skill": "lj-career-skill",
  "session_id": "...",
  "started_at": "...",
  "current_phase": "entrance|training|predict|retry|retro",
  "search_required": false,
  "tool_call_counts": {"search": 0}
}
```

- `search_required`:命中公司特例 / 进入预测题集模式时置 `true`(开场即写;`gate.py state` 显式校验时要求该场 search ≥1),结束后复位
- `tool_call_counts.search`:只增不改。以插件方式安装时由检索类 hook 自动累加;散装安装(只拷技能目录)没有这层自动闸,由你在每次真实检索后 +1。计数为 0 而 `search_required=true` 会被判失败——那就去补一次**真有信息量的**检索,不要为凑数空跑一次

## 个人档案扩展(本 skill 独有)

```json
"profiles": [
  {
    "date": "2026-08-24",
    "direction": "大厂|中小|小微",
    "role_track": "ai-algorithm|ai-application|ai-product|ai-solution|data|fallback",
    "questions_done": ["Q...", "..."],
    "scores": {"技术": 7.2, "行为": 5.5},
    "weak_points": ["项目无数字", "行为题STAR比例失衡"],
    "death_chains": [{"type": "技术深挖", "depth": 2, "question": "..."}]
  }
]
```

## 跨场次规则

1. 训练开始(入场后)加载:上次 `weak_points` / `death_chains` / `questions_done` → 本场开场提示"上次死在这类追问,本场重点观察"
2. 本场结束→四象限复盘→写回 profiles.push → 覆盖趋势汇总
3. 只追加,不删记录;同 session_id 多条 = 一场训练多段恢复
4. 写回后跑 `python scripts/gate.py verbatim <本场对话记录> <本档案>`:核 `questions_done` 的题号本场真问过、`death_chains` 的 `question` 是本场原话。对不上时的合法出口是把这条不写进档案,或在该条 death_chain 里加 `"verbatim": false`(也可写 `"非本场原句": true` / `"verbatim_note": "未逐字取自本场,按两层追问概括"`)明说它不是原话——校验接受标注,不接受编造

## 会话内状态(单场对话推进)

- 训练中不落盘(只在结束复盘时写档案),避免中途断电丢失
- 若用户中断(如"下次继续"),立即把 current_phase+已完成题写回,恢复时按字段续场
