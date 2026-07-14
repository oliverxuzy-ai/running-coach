---
name: generate-running-plan
description: "为已有连续跑步基础且没有当前伤病或疾病红旗的成年人一次性生成或审计完整的 Week 1–12 跑步计划。仅在用户明确要求创建一份独立、完整的 12 周计划，或明确要求审计这种计划时使用；生成前必须让用户补充或确认起始日期、主要目标、比赛意图、近期四周训练、L30、频率与可跑日、稳定周量、单课上限、难度、可用能力锚点、近期质量课耐受和安全约束。不要把它用于 onboarding、下周动态计划、周复盘、滚动改写、伤后回跑、当前疼痛或疾病、临床康复、孕产期、青少年训练或医疗决策。"
---

# Generate Running Plan

一次性生成一份独立、完整的 Week 1–12 跑步计划。先建立受约束的 12 周骨架，再从匿名训练库选择和缩放每周训练，最后审计并交付一个自包含计划。

## 保持独立边界

- 仅支持 `generate` 和 `audit`。`generate` 创建一份新的完整计划；`audit` 只报告问题，除非用户另外明确要求重做计划。
- 不替代或扩展 `coach-init`，也不要从 `coach-init`、`weekly-retro` 或 `weekly-plan-gen` 自动调用本 skill。
- 用户只要求下一周或动态调整时，改用 `weekly-plan-gen`；不要在这里实现 rolling revise。
- 不要创建十二个现有格式的 `plan/week-*.md`。默认在回复中交付一份计划；只有用户明确给出 skill/plugin repo 之外的目标位置时，才写成一个独立文件。
- 不从 athlete workspace 静默继承计划偏好。可以用已有资料预填事实，但必须让用户确认本次 12 周计划专属的输入。
- 从既有 athlete workspace 预填数值 hard-session pace 时，只能读取 `athlete/pace-state.json` 中与目标 `domain + surface` 匹配的 `active validated` prescription。不得用 profile/retro 快照或 provisional candidate 预填普通 12 周处方；合法预填值也仍需用户确认。

## 收集并确认输入

完整读取 [references/input-contract.md](references/input-contract.md)，按主题向用户补问。至少显式确认：

1. 完整 12 周计划意图、主要目标、起始日期、是否有比赛及排期方式。
2. 最近四周跑量与 hard-session 次数、L30、连续跑步周数和当前质量课频率。
3. 目标频率、可跑日、长跑偏好、稳定周量、三类单课上限、hard-session 请求和难度。
4. 当前可验证的 hard-session 配速锚点、近期同类质量课耐受，以及全部 readiness 字段。

缺少必填信息时先补问；不要猜测个人数据，也不要把 goal pace 当作当前能力。即使已有 running-coach profile，也必须获得 `planning_preferences.load_constraints_confirmed: true` 对应的用户确认后再运行生成器。

遇到步态改变的疼痛、伤后回跑、全身性疾病、胸痛、晕厥或异常呼吸困难时，停止普通强度计划生成，并说明应转向合适的医疗或 return-to-run 流程。不要提供诊断、康复处方或医疗许可。

仅有既往伤病且当前无症状时，可以继续，但首个训练块最多安排一次普通 hard session/周，并排除 structured long run。

## 运行环境与数据隔离

使用 Python 3.11 或更高版本；运行时仅依赖 Python 标准库，不需要网络或第三方 Python 包。

将 `SKILL_ROOT` 解析为当前已加载 `SKILL.md` 所在的绝对目录，将 `PLUGIN_ROOT` 解析为包含 `skills/` 的 running-coach plugin repo，将 `PYTHON` 解析为当前环境可用的 Python 3.11+ 启动方式。始终通过 `SKILL_ROOT` 下的绝对路径运行脚本。下文的 `<PYTHON>`、`<SKILL_ROOT>` 和 `<RUNTIME_DIR>` 是必须替换的占位符。

把用户资料、比赛日期、训练历史、配速、生成骨架和最终计划只保存在对话或 `PLUGIN_ROOT` 之外的运行时位置。`RUNTIME_DIR` 必须位于整个 plugin repo 之外；不能只移出本 skill 目录。不要把任何个人训练数据、生成计划、凭证或绝对本地路径写进 plugin repo。

按 [references/athlete-input.schema.json](references/athlete-input.schema.json) 组织临时输入。运行：

```bash
<PYTHON> "<SKILL_ROOT>/scripts/plan.py" --input "<RUNTIME_DIR>/profile.json" --output "<RUNTIME_DIR>/skeleton.json"
```

`plan.py` 会拒绝位于整个 plugin repo 内的运行时输入和输出，并生成确定性的完整 12 周约束骨架。骨架是精炼过程的机器输入，不是最终交付物。

## 从训练库完成全部十二周

读取 [references/plan-rules.md](references/plan-rules.md)，依次处理：

1. 确认每周跑量、频率、hard-session 数量、deload 或比赛 taper。
2. 确认每周训练角色；有固定可跑日时，安排到星期并检查 hard stimuli 间隔。
3. 对每个 hard 或 structured-long slot，使用骨架 shortlist 中的 ID，只读取 [references/workout-catalog.json](references/workout-catalog.json) 对应条目。
4. 按 dose family、近期同类成功训练、单课上限、计划内 L30 假设与强度预算缩放训练。
5. 每次只推进一个负荷轴；缩放破坏训练含义时换模板。
6. 为 Week 1–12 的每个 slot 写出确定的训练内容，并重新计算单课与每周距离闭合。

需要逐课人工审阅时，按 ID 打开 [references/workouts/](references/workouts/) 中对应 Markdown；不要一次加载全部训练文档。

不要交付 `selected_template_id: null`、未解决的候选列表或“以后再决定”的 hard session。若没有符合上限的训练，使用允许的熟悉 RPE fallback，或把该 slot 明确替换为 conversational running，再闭合周量和 hard/quality-stimulus count。

仅 hard effort 可出现 structured long run，并严格执行资格、频率和质量刺激限制。没有明确比赛时不添加 taper。把正式比赛距离与赛前训练量分开显示。

## 指定配速

读取 [references/pace-rules.md](references/pace-rules.md)。使用当前能力决定 hard-session 配速，使用训练历史和 effort 决定剂量；目标比赛配速不能替代当前能力锚点。

所有 easy run、recovery jog、warm-up、cool-down 和普通 long run 一律写为 **conversational pace**；walking/standing recovery 仍按模板标注。不要计算、推导或强制数值 easy pace。

缺少可靠的同域配速锚点时，使用明确允许的 RPE/form fallback，或更换训练；不要从单一比赛成绩臆造精确配速。热、湿度、风、海拔、睡眠、疲劳、动作质量和 RPE 可以覆盖手表数值。

只有选定正确的当前能力域后，才使用 `scripts/pace.py` 换算平均配速与重复段 split；它只做单位和时间算术，不能选择训练强度域。

## 审计并交付

先验证静态训练库，再审计临时骨架：

```bash
<PYTHON> "<SKILL_ROOT>/scripts/audit.py" bundle
<PYTHON> "<SKILL_ROOT>/scripts/audit.py" skeleton --profile "<RUNTIME_DIR>/profile.json" --plan "<RUNTIME_DIR>/skeleton.json"
```

随后按 [references/plan-rules.md](references/plan-rules.md) 手工复核最终计划：周距离闭合、单课与计划内 L30 上限、build/deload、hard stimuli、强度预算、结构化长跑资格、间隔、taper 和每个 catalog workout 的完整结构。发现违规时先缩放或换模板，再次审计；不要静默放宽约束。

按 [references/output-contract.md](references/output-contract.md) 输出一个自包含的 12 周计划。Week 1–12 都必须有确定内容；未来周可附正常恢复假设和 Amber fallback，但不能因此省略训练。明确假设、不可满足的输入、配速锚点与 RPE-only 训练，并说明这属于训练指导而非医疗建议。

仅在用户询问科学依据、规则出处或 guardrail 与证据的区别时读取 [references/science-boundaries.md](references/science-boundaries.md)。把产品 guardrail 称为保守生成规则，不要声称适用于所有人的科学最优值。
