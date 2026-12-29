# lj-ui-copy-skill

前端 UI 微文案减法审查技能（Critic Pass，快捷入口 `/lj-ui-copy`）：针对 AI 爱加的冗余小字、无意义行内注释、AI 味交互提示与凑数编号词，按“删字测试 + 信息信道分离 + 无障碍树回归”执行审查与改造。

## 定位与边界

- **与常驻规则分工**：全局规则 / 项目 `AGENTS.md` 放短红线，防“写的时候乱加”；本技能按需激活，做“写完后的独立审查与改造”。
- **不挂全局 hook**：不加入 `lj-gate.py` 的 PreToolUse/PostToolUse，避免每次编辑文件额外起子进程。
- **脚本定位**：`scripts/gate.py scan` 只列候选与覆盖数，不做死板报错终判，防止模型通过 `13.5px`、`text-sm`、`placeholder`、`title` 或注释污染逃逸。

## 常用命令

```bash
# 规则契约与正反夹具自检（要求 misses=0，退出码 0）
python scripts/gate.py --selfcheck

# 扫描目录或单文件（提示模式，默认退出码 0；HTML/Vue/Svelte 自动跳过 <style> 与 <script> 块）
python scripts/gate.py scan ./src/components
python scripts/gate.py scan --diff . --staged            # 或 --base HEAD~1
python scripts/gate.py scan --no-info ./src/components   # 忽略 info 级 AI 凑数编号词提示

# 运行态 DOM 探测与无障碍树前后对比（可选依赖 playwright，自动识别 Edge/Chrome）
python scripts/gate.py dom ./before.html --save-aria before.yml
python scripts/gate.py dom ./after.html --compare-aria before.yml

# 审计 git diff 是否存在逃逸（支持 --staged）
python scripts/gate.py anti-escape . --base HEAD

# 幂等写入或更新目标项目 AGENTS.md（标记块管理 + 200 行预算检查）
python scripts/gate.py inject-agents ./my-app --lang zh

# 跨项目 UI 微文案避坑经验管理
python scripts/gate.py lessons list

# 校验规则文件
python scripts/gate.py rules
```
