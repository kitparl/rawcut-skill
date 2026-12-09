# Orchestration — roles, state, batches

Roles are performed sequentially by you with persisted state (no parallel agents are implied):
Producer (intake) → Footage analyst (analyze) → Reference analyst → Creative director (creative plan) →
Editor / Motion designer / Sound designer / Colorist (edit plan) → Finishing engineer (render) →
**Independent reviewer** (review: a separate pass that judges the render, not your plan) → Learning curator.

State machine (`.studio/projects/P/state.json`, events in `events.jsonl`):
DISCOVER → INTAKE → INVENTORY → ANALYZE → CREATIVE_PLAN → EDIT_PLAN → ASSEMBLE → MOTION_AUDIO_COLOR →
PREVIEW_RENDER → REVIEW → REVISE (bounded) → FINAL_RENDER → FINAL_QC → DELIVER → LEARN.
Statuses: pending, running, complete, failed, blocked, needs_approval, partial, cancelled, skipped.
`$R status -p P` / `$R resume -p P` show the next action. Cached stages are reused by content hash (analysis
per asset sha, segments per clip parameters, audio mix per audio inputs).

## Batch / multiple deliverables
"Three distinct 45 s reels from 40 minutes": analyze once; write three plans with different hooks/angles
(different ids/notes), build each (separate versions), render previews, review each against its own brief.
For separate deliverables that must stay isolated, use separate projects. Render sequentially (the machine's
CPU is the budget); report each result.

## Modes in practice
- DIRECTED: stop after the creative plan and after the first preview for approval (`needs_approval`).
- PRECISION: exact timestamps from the user → plan times as given; QC + report any frame rounding.
- ANALYZE: no build/render; deliver the A–H analysis (`modules/story-and-retention.md`).
- REVISION: smallest diff; protect untouched elements.
