# Operation guide

How Claude (or a person) runs the studio. The `studio-production` skill is the entry point. Below, each
natural-language request is followed by the tool sequence it should produce.

## "Make a 30-second short about two roommates sharing breakfast."
1. `style.list` confirms `hybrid_cartoon`. `style.inspect` shows breakfast staging: `modern_apartment` with layout
   kitchen, props kitchen_island and coffee_machine, actions pick/give/drink/eat/talk.
2. `project.create roommates_breakfast` → write production.yaml: about 75 words, 2 speakers with en-US voices,
   presets for looks, a shot list from `camera.suggest`, edited by hand.
3. `python -m studio plan roommates_breakfast` → fix validate findings and reach warnings (`scene.move`).
4. `creative.check`, then `python -m studio preview roommates_breakfast` (archived contact sheet) →
   `render.event_sheet` → look at both → `qc.review --evidence <archived> --frames ... [--window win:...]`.
5. `python -m studio qc roommates_breakfast` → `repair.suggest` → at most 2 scoped repairs per defect id →
   `repair.preview`. `qc.diff` shows what the repair changed.
6. `python -m studio preflight roommates_breakfast` must be ACCEPTED. Ask the user for Colab minutes; record their
   words with `render.authorize`; `render.estimate`; `python -m studio render roommates_breakfast`; `render.cancel`.
7. `qc --levels 4,5` → `delivery.check` → `video.export` → hand over the deliveries/ path and the QC summary
   (what passed, what's NOT_TESTED, voice rights).

## "Make it a stickman video."
`style.inspect stickman` returns **NOT_SUPPORTED**: Style 02 is reserved, and no stickman rig or renderer exists.
Offer hybrid_cartoon or stop. Never substitute silently.

## "They hug at the end and dance."
`story.validate` → BLOCKER `action_unsupported` for hug and dance, each with its fallback (a two-shot with both
smiling; a cut to a wave or celebration). Tell the user, restage, and re-validate.

## "Change shot 4 to a low angle and see if it looks better."
`camera.compare --shot 4 --candidates '[{"camera":"low"},{"angle":20}]'` → look at the sheet →
`camera.compare --shot 4 --apply 1`. It costs one local scene build plus one still per candidate.

## "The cup goes through the table in shot 2."
1. `qc.collision` → read the frames and the penetration depth.
2. Render a still of that frame and check whether it's visible.
3. `repair.interaction --action N --at <closer anchor>` or `repair.blocking` → `repair.preview --shots 2`.
4. Stop after 2 attempts. If the issue is invisible, record `qc.review` with the evidence still.

## "Re-render only what changed."
`repair.rerender_affected` rebuilds, then `cache.reuse_frames` proves which frames are unchanged by fingerprint,
and only the rest go to Colab.

## "Make an explainer about the history of coffee."
`content_type: factual`. Use the researcher agent or skill to fill `sources.yaml`, and add `claims:` per line.
`story.validate` FAILs unsourced claims. Never invent dates or numbers.

## "Publish it to YouTube."
Not done: `project.publish` is unsupported by design. Deliver the file. Also flag that edge-tts voices are not
cleared for commercial use (VOICE.md).

## Daily checks
- `python -m studio doctor`
- `python -m studio project status <id>`, which shows the next missing artifact and stale builds.
- After engine changes: the test suites, then stills of affected sets.

## Production states and gates (v1.1)

`python -m studio state <id>` derives the state from artifacts and records (never a stored flag):

CREATED → PLANNED → SCENE_READY → PREVIEW_READY → PREFLIGHT_PENDING → PREFLIGHT_ACCEPTED → RENDER_AUTHORIZED →
RENDERING → RENDERED → DELIVERY_QC_PENDING → DELIVERY_ACCEPTED → DELIVERED, or BLOCKED (with the reasons).

| Gate | Enforced by | Conditions |
|---|---|---|
| preflight | `preflight.run`, pipeline `render` preset | config valid; scene build current; every required level 1-2 check ran on this build (not NOT_TESTED, except allow-listed); critical interaction windows reviewed with archived evidence; no BLOCKER (incl. reviews); every MAJOR fixed or accepted by the user; archived contact sheet; no repair-policy violation; engine unchanged in production mode |
| final render | `render.final`, `render.resume`, `repair.rerender_affected` | preflight + remote budget + `render.authorize` record for THIS build id and production hash |
| diagnostic render | `render.shot`, `render.clip` | before preflight acceptance: at most 35 % of the episode's frames per build (style QC profile) |
| delivery | `video.export` (`delivery.check` reports) | video of the current build; delivery checks (levels 4-5) ran on THIS video; no BLOCKER; MAJOR fixed/accepted; preflight accepted; voice rights for the declared use |

`video.assemble` writes `<id>.status.json` with `delivery_approved: false`: an MP4 can exist without being approved.

## Operating modes (v1.1)

- **production** (default): edit episode configuration only (production.yaml, project.yaml via tools). Shared
  engine code, shared assets (`asset.register`, `asset.import`) and styles are off limits; a changed engine source
  hash in production mode blocks the render gate.
- **development**: only after the user authorizes it: `python -m studio mode development --by user --reason "..."`.
  Engine changes must be generic, deterministic, verified with stills and covered by tests; they invalidate builds.
  Return with `python -m studio mode production --by user --reason "..."` (records a new engine baseline).

## Repair budget (v1.1)

Defect ids are stable: `<check>@<scope>` (e.g. `interaction:handover_reach@actions[4]:kopi_sam_0`,
`framing@shot_005`). Any edit whose scope overlaps an open defect counts as an attempt, whichever tool (or hand)
makes it. Limit = `budget.max_repair_attempts` (2) + explicit per-defect approvals (`policy.approve_repair`, the
user's words recorded). Rollback keeps history. `policy.status` lists defects with attempts used.

## "Review the handover before we render."
`render.event_sheet --window win:actions[N]:<prop>` (uses rendered frames of the same build when present) → look →
`qc.review --window ... --evidence <sheet> --frames ...`; for an independent verdict, give the qc-reviewer agent
the archived sheet and frame paths without the expected verdict.
