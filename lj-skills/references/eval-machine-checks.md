# eval 断言的两种形状与机械断言的跑法

`evals/evals.json` 里一条用例的 `assertions` 可以混用两种形状，两种都合法：

- **字符串**（现状，绝大多数）：靠判分员读正文判。
- **对象**：`{"text": "断言原文", "machine": true, "checker": "scripts/gate.py",
  "checker_args": ["doc", "{artifact}"], "class": "structural"}`。

对象形状只多干一件事：**把「这条由谁判」写成一条可执行的命令**。判据就是那条命令的退出码，
0 为满足、非 0 为不满足。跑法是：

```
python $SUITE_ROOT/lj-skills/scripts/machine_checks.py --skill lj-proposal-skill --case 1 \
       --artifact <这一轮产出的文件路径>
python $SUITE_ROOT/lj-skills/scripts/machine_checks.py --skill lj-proposal-skill --list   # 只看有哪些
```

`checker` 相对技能目录解析，也可以写 `$SUITE_ROOT/...`；`{artifact}` 换成产物路径。
退出码：0 全部机械断言通过 / 1 有不满足或 checker 跑不了 / 2 用法错、用例或技能不存在。

## 为什么借这个形状

这一轮的假绿灯里最贵的一类，是「断言写得很具体，判分员却只能凭印象说它过了」。
凡是有现成脚本已经能判的事，就不该继续靠印象——所以 `checker` 一律指向**套件里已经在跑的脚本**
（`gate.py doc|state|atoms`、`atoms_check.py`、`refcheck.py`），不新写一套判据。
借的是「断言自带可执行判据」这个形，不引进 pytest 或任何外部 runner：本套件要装到使用者机器上，
多一个依赖就多一次「装不上然后照旧报绿」。

## 三条不许退化的口径

- `machine: true` 但没写 `checker`，或 `checker` 指到一个不存在的文件 → `eval_consistency.py` 直接报
  problem。这种断言一旦放行，等于把「机械判定」写成一个装饰，判分员照旧凭印象，而台账里它看着像硬证据。
- 对象里的键只允许 `text / machine / checker / checker_args / class`。多余键报 problem。
- 对象里若也写了 `class`，必须与 `eval_metadata.json` 里那条的 `class` 一致；不一致就双臂读到的
  类别不同，structural/quality 的差值口径会随机取决于哪份文件先被读。

`eval_consistency.py` 每个技能一行会打印 `machine=N`：某条用例的断言从字符串改成对象之后 N 应当 +1，
这个数字是「这条线有多少实跑证据」的读数，不是装饰。

## 双臂跑的时候怎么读

机械断言与判分员断言要**分开看**：前者是二值的、可重跑的，后者是印象的、同一份产物两次判可能不同。
一个 run 里机械断言全过而整体分数低，说明剩下的问题都在判分员那一侧；反过来机械断言红了，
不需要读正文就知道产物没通过哪一道现成校验——先看 checker 打印的那几行，再决定改技能还是改断言。
