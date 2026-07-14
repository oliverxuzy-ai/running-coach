---
name: recalibrate-running-paces
description: "依据正式比赛、标准化 time trial、同协议实验室或现场测试，以及近期同域训练反馈，审查并动态校准成年跑者的当前能力锚点与 hard-session 训练处方配速。用于判断某一配速域应保持、进入试调、确认、回退或标记过期，并生成可供跑步计划生成器消费的已验证配速补丁；不用于生成周计划、计算强制 easy pace、把目标成绩或设备估算当作当前能力、跨配速域自动外推、伤后回跑、医疗诊断或康复处方。"
---

# Recalibrate Running Paces

把 benchmark 与同域训练反馈转换成可审计的配速决策。始终分开“当前能力测量”和“训练处方是否已经耐受”；一次更好的测试不会直接改动整套训练配速。

## 选择模式

- `assess`：判断新证据是否足以保持当前处方、建立候选处方、直接保守降档，或把旧锚点标记为过期。
- `validate`：检查一次 provisional 配速试调，决定确认、继续观察或回退。
- `audit`：只检查既有输入或结果；除非用户明确要求，不改写其记录。

本 skill 不生成训练周表、训练量、训练课结构或比赛 taper。需要这些内容时，把已验证 handoff 交给独立的计划生成流程。

## 先执行范围门槛

先读取 [references/input-contract.md](references/input-contract.md)。遇到步态改变的疼痛、伤后回跑、全身性疾病、胸痛、晕厥或异常呼吸困难时，停止普通配速校准，不能用一次训练失败来给出新配速。将结果标为 `STALE` 或安全性 `HOLD`，并转向合适的医疗或 return-to-run 流程。

仅以目标成绩、App 预测、手表估算或不可比环境下的一次结果为依据时，维持 `HOLD`。不要猜测缺失的测试条件、RPE、恢复情况或个人典型误差。

## 运行环境与数据隔离

使用 Python 3.11 或更高版本；运行脚本只需要 Python 标准库。

把 `SKILL_ROOT` 解析为当前已加载 `SKILL.md` 所在的绝对目录，把 `RUNTIME_DIR` 解析为整个 running-coach plugin repo 之外的临时工作目录，把 `PACE_STATE` 解析为 athlete workspace 内的 `athlete/pace-state.json`。下文 `<PYTHON>`、`<SKILL_ROOT>`、`<RUNTIME_DIR>` 与 `<PACE_STATE>` 均为运行前必须替换的占位符。

用户的成绩、日期、配速、训练历史、健康信号、输入 JSON、结果 JSON 和持久配速状态只能保存在对话、`RUNTIME_DIR` 或 athlete workspace。不要把运行时用户数据、绝对本地路径或来源运动员样本写入整个 plugin repo。脚本会拒绝位于 plugin repo 内的 runtime 输入、结果和状态路径。

## 建立校准输入

按 [references/calibration-input.schema.json](references/calibration-input.schema.json) 和 [references/input-contract.md](references/input-contract.md) 在临时目录建立输入。只审查一个 `review_domain`，并记录：

1. 当前能力锚点与当前训练处方；
2. 候选处方及其来源；
3. benchmark 或训练证据的协议、场地、环境、完成质量、RPE 量表与 24/48 小时观察；
4. 是否有伤病、疾病、显著停训，及本次同时改变了哪些负荷轴。

能力锚点使用测试自己的定义，例如 `pace_5k`、`lt2`、`critical_speed` 或 `field_threshold_30min`。不要把 LT2、MLSS、critical speed、VT2、设备阈值与 30 分钟 TT 默认为同一个锚点。跑步机与户外也默认分开维护。

所有 easy、recovery 和普通 long-run 执行要求只写 **conversational pace**；本 skill 不产生强制数值 easy pace。

## 运行确定性评估

读取 [references/calibration-rules.md](references/calibration-rules.md)，然后运行：

```bash
<PYTHON> "<SKILL_ROOT>/scripts/calibrate.py" \
  --input "<RUNTIME_DIR>/calibration-input.json" \
  --output "<RUNTIME_DIR>/calibration-result.json"
```

脚本负责格式校验、证据筛选、GREEN/YELLOW/RED 分类和状态机，不负责臆造一个更快的数值。没有直接同域锚点或明确候选配速时，输出 `HOLD` 并要求补充证据。

决策含义：

- `HOLD`：继续使用仍有效的当前处方，或因证据不足不作更新。
- `PROVISIONAL`：只允许在一个明确的同域验证课中试用候选配速。
- `VALIDATED`：候选配速已被可信 benchmark 的保守降档或同域训练验证确认。
- `ROLLED_BACK`：试调失败，恢复到先前已验证处方。
- `STALE`：旧锚点因显著停训、伤病/疾病变化或其他材料性变化不再适合数值处方。

## 人工复核结果

按 [references/output-contract.md](references/output-contract.md) 检查脚本结果，并补全对用户有用的解释：

- benchmark 是否真的测量了请求的能力域；
- 证据是否同协议、同表面且环境足够可比；
- 能力锚点和训练处方为何可能处于不同状态；
- 哪些证据被采用、降权或拒绝；
- 哪些配速域明确不变；
- 下一次验证课保持哪些负荷轴不变，以及成功、继续观察和回退条件。

不要用单次坏训练下调所有配速域。炎热、湿度、强风、爬升、海拔、疲劳或不一致测试协议只用于降低可比性，不使用通用的秒/公里修正公式。

## 与计划生成器交接

只有 `generator_handoff.ready: true` 的处方才能进入普通计划生成流程。

- `VALIDATED`：交接新处方及其同域能力锚点。
- 无安全问题的 `HOLD`：可继续交接原有 validated 处方。
- `ROLLED_BACK`：只交接恢复后的先前 validated 处方。
- `PROVISIONAL`：候选不得铺入普通或多周计划，只可用于结果指定的验证课；若原有 validated 处方仍有效，正常计划 handoff 继续输出该旧处方。
- `STALE` 或安全门槛触发：不得交接数值 hard-session 配速，改用合适的评估或 return-to-run 流程。

交接只包含匿名、当前、已验证的字段，不复制用户完整训练历史，也不在本 skill 内硬编码任何计划生成器路径或格式。

## 原子更新 workspace 配速状态

先读取 [references/pace-state.schema.json](references/pace-state.schema.json)。新 workspace 从 [references/pace-state-template.json](references/pace-state-template.json) 的 revision 0 结构开始；不要把该模板直接改成某位运动员的状态。

在读取 `PACE_STATE` 并构建本次 calibration input **之前** 捕获当前 revision。完成结果审计后，把同一个 revision 用于乐观并发检查并原子应用；不要在结果生成后重读最新 revision 再传入，否则会掩盖基于陈旧状态生成的输入：

```bash
<PYTHON> "<SKILL_ROOT>/scripts/apply_state.py" \
  --state "<PACE_STATE>" \
  --result "<RUNTIME_DIR>/calibration-result.json" \
  --expected-revision <CURRENT_REVISION>
```

状态以 `domain + surface` 为唯一键，分别保存 capability、当前 active validated 处方、可选 provisional 候选和 rollback 点。应用器只更新本次 review 的键，拒绝旧 revision，使用原子替换，且不会在 plugin repo 内创建个人状态。

- `HOLD`：保留仍有效的 active validated 处方；按本次结果更新 handoff 可用性。
- `PROVISIONAL`：保留 active validated 与 rollback，另存候选；普通计划仍只消费 active validated。
- `VALIDATED`：把候选激活并清除 provisional；先前 active validated 成为 rollback。
- `ROLLED_BACK`：恢复 rollback 并清除 provisional。
- `STALE`：停止 active 数值 handoff，保留最后一个 validated 值作为历史 rollback。

## 审计

先审计静态 bundle，再审计具体结果：

```bash
<PYTHON> "<SKILL_ROOT>/scripts/audit.py" bundle
<PYTHON> "<SKILL_ROOT>/scripts/audit.py" result \
  --input "<RUNTIME_DIR>/calibration-input.json" \
  --result "<RUNTIME_DIR>/calibration-result.json"
```

发现不一致时，修正临时输入或解释后重新运行；不要静默绕过校验。

用户询问 benchmark 操作方式时读取 [references/benchmark-protocols.md](references/benchmark-protocols.md)。用户询问依据或规则是否属于科学定律时读取 [references/science-boundaries.md](references/science-boundaries.md)，并明确区分研究结论、个体测量不确定性和保守产品规则。
