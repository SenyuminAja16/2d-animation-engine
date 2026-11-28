# Migration notes (Phase 4.2 → studio)

## Nothing breaks
- `make.py`, `engine/` APIs and `story.yaml` (Indonesian keys) are unchanged for existing stories. All 89 legacy
  tests pass.
- Legacy characters are pixel-identical. 9 benchmark characters were compared layer by layer, so chars.VERSION was
  not bumped.
- Stored Phase build IDs still reproduce from their recorded inputs, because the git commit is now excluded from the
  hash.

## What changes for existing builds
- The engine source changed: modern props/sets, chars.py additions and the kit.py stable seed. A rebuild of an old
  story therefore gets a **new build id**, and its old frames are reported as "inputs changed" (`project.status`,
  `qc.provenance` inputs_current = WARN). Finished deliveries are unaffected. Do not re-render the benchmarks.
- kit.py prop decoration now uses a stable seed. A rebuilt old scene can therefore differ slightly in randomized
  prop details (fruit colours, rubbish, flower pots) from its Phase render. Before this fix those details differed
  between any two builds anyway, because Python's `hash()` is randomized per process.

## Moving a story to a studio project
1. `python -m studio project create <id> --title "…"`
2. Translate story.yaml → production.yaml (English keys, docs/studio/PRODUCTION_SCHEMA.md). The engine names are
   still accepted as values: `lokasi: dalam_rumah` → `location: dalam_rumah`, and actions like `bicara` pass through.
3. Copy assets the story references and run `story.validate`.
4. Or just run tools against the legacy path: `--project stories/<x>`. Studio state is then written to
   `stories/<x>/studio/`.

## New conventions
- Studio projects compile `story.yaml`; don't edit it. `compile_if_stale` refuses to overwrite a hand-edited
  story.yaml while production.yaml exists.
- Every tool edit snapshots project.yaml, production.yaml and story.yaml first (`studio/snapshots/`, restored with
  `repair.rollback`). YAML comments in production.yaml are dropped by tool edits (PyYAML). Keep long notes in
  `notes.md`.
- Language: English for production files, docs and tool output. Engine log lines are still Indonesian (legacy).
