# lj-ui-copy-skill

前端 UI 微文案减法审查技能（Critic Pass）：针对 AI 爱加的冗余小字、无意义 JSX 注释与 AI 味微文案，按“删字测试 + 信息信道分离 + 无障碍树复核”执行审查与改造。

## 定位与边界

- **与常驻规则分工**：全局规则 / 项目 `AGENTS.md` 放短红线，防“写的时候乱加”；本技能按需激活，做“写完后的独立审查与改造”。
- **不挂全局 hook**：不加入 `lj-gate.py` 的 PreToolUse/PostToolUse，避免每次编辑文件额外起子进程。
- **脚本定位**：`scripts/gate.py scan` 只列候选与覆蓋数，不做死板报错终判，防止模型通过 `13.5px`、`placeholder` 或注释污染逃逸。

## 常用命令

```bash
# 规则契约与正反夹具自检（要求 misses=0，退出码 0）
python scripts/gate.py --selfcheck

# 扫描目录或单文件（提示模式，默认退出码 0；HTML/Vue/Svelte 自动跳过 <style> 块）
python scripts/gate.py scan ./src/components

# 单文件 HTML / JS 动态渲染页运行态探测（可选依赖 playwright，自动识别 Edge/Chrome）
python scripts/gate.py dom ./index.html

# 仅扫描 git 改动新增行
python scripts/gate.py scan --diff .

# 校验规则文件
python scripts/gate.py rules
```
