# The Moved Mug — CLOSED validation experiment

Status: completed fresh-session validation + one guided repair pass. **Production acceptance: FAILED.** Not to be repaired or rendered.

- Build P4-7e3bd37ec6 (fresh session, unguided): QC FAIL, 3 MAJOR. Frozen copy + SHA256SUMS: `studio/fresh_session_baseline/`.
- Build P4-d4c924244c (one coordinated repair, mutation M-b0c63645a9): QC FAIL, 2 MAJOR; independent qc-reviewer: 3 BLOCKER (pickup, shot 3, story) — `studio/qc/P4-d4c924244c/reviews.json`.
- Evidence: `studio/evidence/<build>/`, `output/repair_pass1/` (REPORT.md, before/after sheet, pick event sheets). Machine-local (gitignored).
- Demonstrated: project creation, skills, tools, configuration-driven production, independent QC and gates work.
- Limited: creative planning of critical physical interactions; 2.5D card occlusion of arms by foreground geometry.
