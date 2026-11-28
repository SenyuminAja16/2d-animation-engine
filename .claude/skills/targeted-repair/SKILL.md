---
name: targeted-repair
description: Fix QC defects with the smallest scoped change, preview it, and stop after two attempts per defect.
---
# Targeted repair

Covers: defect triage, targeted repair, rollback, re-render of affected frames

Tools: `repair.suggest`, `repair.camera`, `repair.blocking`, `repair.lighting`, `repair.interaction`, `repair.preview`, `repair.rollback`, `repair.rerender_affected`.
1. `repair.suggest` lists open defects by stable id (`<check>@<scope>`) with recipes (incl. the finding's own
   recovery), attempts used and the limit.
2. Apply ONE scoped change, passing `--defect <id>`. ANY edit that touches the defect's scope counts -- repair.*,
   camera.*, scene.*, a direct ProductionEdit or a hand edit (detected by hash). The 3rd attempt is refused before
   writing; it needs the user's explicit approval for that defect id (`policy.approve_repair`). Otherwise report
   the defect as unresolved with evidence (the stills/event sheet you looked at).
3. `repair.preview --shots N` (rebuild + still), look, re-run the failing qc tool.
4. If worse: `repair.rollback`. If better: `repair.rerender_affected` (fingerprint reuse; Colab policy applies).
- Never change engine code inside a repair; never hide a defect by removing the check.
- Rollback restores files but never refunds attempts. A hand edit beyond the limit becomes a policy violation that
  blocks the render gate until the user decides (`policy.waive_violation`).
