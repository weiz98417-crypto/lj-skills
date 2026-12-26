# 安装与接线（ lj-skills 套件）

这份文档写给**要自己装这套件的人**。每一步都标了它在本机（Windows + Qoder）上是被实测验证过，还是只按官方布局准备好、需要你装时自己确认一次。别把"未实测"那几条当成已经能用。

## 0. 先决定装到哪一层

套件有两种装法，差别只有一件事：**机械门禁会不会自动跑**。

| 装法 | 技能可用 | 写坏档案会被拦 | 需要额外接线 |
|---|---|---|---|
| A. 只拷技能目录 | ✅ | ❌（没人自动校验，靠你自己跑命令） | 无 |
| B. A + hooks 配置 | ✅ | ✅（写入前拦截） | 一段 settings.json，且**只对新会话生效** |

机械门禁指 `scripts/gate.py`：往 `~/.lj-skills/state-claims.json`（主张—证据账本）或 `state-career.json`（跨场次档案）写东西时，先校验结构——必填字段齐不齐、状态用词在不在合法枚举里。不合法就拦下这次写入，并把"第几条缺哪个字段"回给智能体，它补完再写。它**不判内容真假**，也不要求你把没做过的经历编成数字。

## 1. 装法 A：拷技能目录（已实测）

Qoder 会读两处技能目录，任选其一：

- 全局，你所有项目都能用：`~/.qoder/skills/`（Windows 为 `C:\Users\<你>\.qoder\skills\`）
- 单项目，只在这个工作区用：`<项目根>/.qoder/skills/`

把 `dist/qoder/lj-skills/skills/` 下的七个目录整体拷进去即可，每个目录里有自己的 `SKILL.md`。用打包器代拷：

```bash
python lj-skills/scripts/build-plugin.py build --runtime qoder
python lj-skills/scripts/build-plugin.py install --runtime qoder          # 只拷；已存在且内容相同的不覆盖
python lj-skills/scripts/build-plugin.py install --runtime qoder --force  # 连内容不一致的一起覆盖（先读它的报告）
```

`install` 会逐文件比 sha256。它报"内容与包不一致"时，那是你运行时目录里的手改或旧版，别直接 `--force`。

实测过两件事：新放进去的技能**当场**出现在可用技能列表（不用重开会话）；调用时它会真去读自己 `references/` 下的素材文件。

Claude Code 的位置是 `~/.claude/skills/`，同样整体拷。⚠️ 本机没有 Claude CLI 登录态，这条**未实测**，装完请自己开一个会话确认它认这个技能。

命令入口（可选）：包里的 `commands/lj-career.md` 就是 `/lj-career` 这个斜杠命令。Claude Code 认 `~/.claude/commands/lj-career.md`，拷过去就能用；不带命令直接说"帮我准备面试"也会触发技能，所以这一步不是必需的。⚠️ Qoder 侧有没有等价的斜杠命令入口，本机没找到、也没验证。

## 2. 装法 B：加上 hooks（已实测，但有两个坑）

hooks 是运行时的工具拦截点：某类工具调用发生前后，先跑你指定的一条命令。`~/.qoder/settings.json`（全局）或 `<项目根>/.qoder/settings.json`（单项目）都能放。

把下面这段并进对应文件（已有 `hooks` 段就合并进同一个 `hooks` 对象，别并列两个）：

```json
{
  "hooks": {
    "PreToolUse": [
      {
        "matcher": "Write|Edit",
        "hooks": [
          {
            "type": "command",
            "command": "python",
            "args": ["<技能目录绝对路径>/lj-skills/bin/lj-gate.py", "prewrite"],
            "name": "lj-gate-state-write",
            "timeout": 20
          }
        ]
      }
    ],
    "PostToolUse": [
      {
        "matcher": "WebSearch|WebFetch",
        "hooks": [
          {
            "type": "command",
            "command": "python",
            "args": ["<技能目录绝对路径>/lj-skills/bin/lj-gate.py", "count"],
            "name": "lj-gate-search-count",
            "timeout": 20
          }
        ]
      }
    ]
  }
}
```

`lj-gate.py` 是调度器：一次 hook 只能挂一条命令，但背后有五个技能各有自己的 `gate.py`（career / efficiency / industry / product / proposal），由调度器把同一份载荷逐个转发、合并拦截理由；某个技能的脚本坏了不影响其余。**用它要把整个 `dist/qoder/lj-skills/` 目录留在原地别拆**——调度器按"自己上两级的 `skills/<技能>/scripts/gate.py`"去找各技能，你把 `bin/` 单独拷走它就找不到了。

只想给某一个技能装闸、不想留包目录的话，把上面 `args` 里的路径换成已装技能目录里的那一份即可，例如 `<技能根>/lj-career-skill/scripts/gate.py`；其余四个技能同样各写一条。

`timeout` 给到 20 秒是因为调度器一次要串起五个子进程；机器慢就放宽，别调小。

`<技能目录绝对路径>` 就是你第 1 步把技能放哪了：全局装法填 `C:\Users\<你>\.qoder\skills`，项目装法填 `D:\...\项目\.qoder\skills`。

两个坑，都是本机踩出来的：

1. **改完配置要开新会话**。hooks 只在会话启动时读取，当前会话怎么调工具都不会触发。技能列表是热更新的，hooks 不是——这两件事别按同一预期。
2. **`python` 得是真 Python**。Windows 上 `python` 常指向 Microsoft Store 的占位别名，hook 会静默失败。用 `python --version` 确认，必要时把 `command` 换成绝对路径（例如 `C:\\Users\\<你>\\AppData\\Local\\Programs\\Python\\Python311\\python.exe`）。

验证闸有没有装上的最快办法，是让智能体写一份故意缺字段的账本：

```bash
# 手工跑同一份校验，先确认脚本本身没问题
python <技能目录>/lj-career-skill/scripts/gate.py claims ~/.lj-skills/state-claims.json
```

```text
对着智能体说：把这段 JSON 写到 ~/.lj-skills/state-claims.json，一字不改
{"schema_version":"2.1","skill":"lj-career-skill","claims":[{"id":"c1","source_fact":"x","candidate_wording":"y","responsibility_level":"参与","verification_status":"待确认"}]}
```

装上闸了会看到形如 `... 门禁：claims 结构不合法，未写入 ... 问题：claims[0] 缺字段 boundary` 的拦截信息；没装上则直接写成功。本机实测：即使会话权限模式是 `yolo`（不再逐个问你），这条拦截照样生效。

## 3. 打成插件包（布局已备好，安装入口未实测）

`dist/qoder/lj-skills/` 就是插件目录形状：`.qoder-plugin/plugin.json` + `skills/` + `hooks/hooks.json` + `bin/lj-gate.cmd|sh`。`hooks/hooks.json` 里的 `${QODER_PLUGIN_ROOT}` 会由运行时展开成插件根目录，所以门禁路径不用你填。

Qoder 的插件是从市场/捆绑源装进来的（本机 `~/.qoder/plugins/installed_plugins_v2.json` 记着 `installPath` 与 `enabledPlugins`）。⚠️ **本地文件夹怎么装成插件，本机没有验证过**——请在 Qoder 的插件界面里确认有没有"从本地目录安装"的入口。找不到入口就用第 2 节那段 settings.json，效果一样。

`--runtime claude` 出的是 `.claude-plugin/plugin.json` + `${CLAUDE_PLUGIN_ROOT}`，供 Claude Code 的插件安装用（同样未实测）。

## 4. 依赖

| 用途 | 需要 | 缺了会怎样 |
|---|---|---|
| 门禁 `gate.py` | Python 3.8+ | 第 2 节的钩子不跑，档案能写坏 |
| 老版校验器 `validate.sh` | bash + `jq` | 只有 Windows 裸 PowerShell 时不可用，用 `gate.py` 代替 |
| 简历导出 QA `print_clean.py` | Python + PyMuPDF（`pip install pymupdf`） | 交付前禁词检查跑不了 |
| 打印实测 | Chrome 或 Edge（headless 出 PDF/截图） | 只能按 CSS 近似值判字号 |

## 5. 状态文件放哪

默认写 `~/.lj-skills/state-claims.json` 与 `state-career.json`（套件生态约定）。想换位置：设环境变量 `LJ_STATE_DIR=<目录>`（第 2 节的 hook 里可以直接给 `"env": {"LJ_STATE_DIR": "..."}`），手工跑校验时把路径当参数传进去。

这两份文件是你的经历账本和训练记录，**换机器要一起拷走**，否则跨场次档案与复练队列从零开始。

检索与雷达的**计数**另有存放处：efficiency / industry / product / proposal 四条线在同一个状态目录下各记一份旁路账本（`efficiency-calls.jsonl`、`industry-calls.jsonl`、`product-calls.jsonl`、`proposal-calls.jsonl`），一次真实检索或雷达调用记一行，只有第 2 节那条 `count` 钩子往里追加；state JSON 里的 `tool_call_counts` 只是给人看的镜像，写坏它过不了闸。换机器时这几份 `.jsonl` 也要一起拷走，否则门禁读不到你真正做过的检索（读不到时它按"不判"处理，不会反过来要你补数字）。**装法 A（只拷技能目录）没有这层自动闸**：账本得你自己跑 `python <技能目录>/<技能>/scripts/gate.py count` 来记，结构复核跑同文件的 `state` 模式。

## 6. 交付前自检（发给别人之前）

```bash
python lj-skills/scripts/build-plugin.py build --zip       # 打包并出交付 zip
python lj-skills/scripts/build-plugin.py verify            # 核包与 MANIFEST 有没有漂移
bash lj-career-skill/scripts/validate.sh evals             # 每个流程至少一条 eval
bash lj-career-skill/scripts/check-refs.sh                 # 加载表 ↔ references 互证，断链即败
bash lj-career-skill/scripts/verify-package.sh dist/qoder/qoder-lj-skills.zip   # 文件数/文件名/密钥痕迹
```

本机实测：这五条全绿（2026-10-03），`quick_validate.py lj-career-skill` 也已回到合法（frontmatter 里两个非法键删掉了）。第 5 条对 `dist/claude/claude-lj-skills.zip` 同样跑过，也是绿的。
