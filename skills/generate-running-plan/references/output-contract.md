# Output contract

Return one self-contained Week 1–12 plan in the user's preferred language and unit. Do not create twelve `plan/week-*.md` files and do not present a candidate skeleton as the final plan.

## Required opening

State:

- Primary goal, plan start date, schedule mode, and race intent.
- Stable weekly target, effort setting, and baseline from the last four weeks.
- Planned hard-session count and any reduction from the user's request.
- Available validated pace anchors and sessions that use RPE-only guidance.
- Material assumptions, unavailable inputs, and infeasible requests.

## Twelve complete weeks

Show exactly Week 1 through Week 12. Every week must contain prescribed sessions, not placeholders or deferred choices.

| Field | Requirement |
|:---|:---|
| Phase | build, deload, race-specific, taper, or assessment |
| Planned distance | Exclude formal race distance from taper-training calculations |
| Sessions | Exact role order; map to weekdays when `schedule_mode` is `weekday_scheduled` |
| Hard workout | Catalog template name and ID, scaled structure, work minutes, work distance, pace/RPE |
| Long run | Conversational or structured, total distance, and any structured blocks |
| Conversational runs | Distance and `conversational pace`; never force a computed easy pace |
| Weekly non-low estimate | Minutes when possible; otherwise a clearly labeled distance proxy |
| Execution guardrail | Normal-recovery continuation condition and a concrete Amber fallback |

An execution guardrail does not make a week incomplete. Define the normal-recovery session and its fallback in the original plan; do not say that the workout will be chosen later.

## Hard and structured-long session presentation

For every hard or structured-long-run session include:

```yaml
template_id:
template_name:
total_distance:
warmup: conversational pace
work_segments:
recovery:
cooldown: conversational pace
work_minutes:
numeric_pace_available: true | false
anchor_used:
rpe_guardrail:
environment_override:
fallback_if_not_recovered:
```

Do not expose internal formulas unless the user asks. Always expose the practical pace or RPE, repeat split, recovery, and total distance.

Never deliver an unresolved `selected_template_id: null`, a shortlist, or an unscaled catalog session. Resolve it with confirmed familiar-session evidence, use an allowed RPE fallback, or replace the slot with conversational running and recalculate the week.

## Plan-level notes

- State the normal-recovery assumption used to define future weeks and explain when the user should switch to each included fallback.
- Distinguish routine deload from race taper.
- Show formal race distance separately from pre-race training volume.
- State that this standalone plan does not automatically update through `weekly-retro` or `weekly-plan-gen`.
- State that the plan is training guidance, not diagnosis or medical clearance.
- Do not mention any source athlete, copied account, local file path, or private example.

## Audit mode

When the user asks only for an audit, report violations by week and rule, identify the minimum safe correction, and leave the supplied plan unchanged. Generate a replacement only after a separate explicit request.
