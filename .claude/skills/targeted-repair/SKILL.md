---
name: targeted-repair
description: Fix QC defects with the smallest scoped change, preview it, and stop after two attempts per defect.
---
# Targeted repair

Covers: defect triage, targeted repair, rollback, re-render of affected frames

Tools: `repair.suggest`, `repair.camera`, `repair.blocking`, `repair.lighting`, `repair.interaction`, `repair.preview`, `repair.rollback`, `repair.rerender_affected`.
1. `repair.suggest` lists BLOCKER/MAJOR findings with recipes and attempts used.
2. Apply ONE scoped change (repair.camera for a shot, repair.blocking for a character...). Each repair tool counts
   an attempt; the ledger blocks a third attempt on the same defect -> report it as unresolved with evidence.
3. `repair.preview --shots N` (rebuild + still), look, re-run the failing qc tool.
4. If worse: `repair.rollback`. If better: `repair.rerender_affected` (fingerprint reuse; Colab policy applies).
- Never change engine code inside a repair; never hide a defect by removing the check.
