# Operation guide

How Claude (or a person) runs the studio. The `studio-production` skill is the entry point. Below, each
natural-language request is followed by the tool sequence it should produce.

## "Make a 30-second short about two roommates sharing breakfast."
1. `style.list` confirms `hybrid_cartoon`. `style.inspect` shows breakfast staging: `modern_apartment` with layout
   kitchen, props kitchen_island and coffee_machine, actions pick/give/drink/eat/talk.
2. `project.create roommates_breakfast` → write production.yaml: about 75 words, 2 speakers with en-US voices,
   presets for looks, a shot list from `camera.suggest`, edited by hand.
3. `python -m studio plan roommates_breakfast` → fix validate findings and reach warnings (`scene.move`).
4. `python -m studio preview roommates_breakfast` → look at `output/<id>_cek.png` → `qc.review`.
5. `python -m studio qc roommates_breakfast` → `repair.suggest` → at most 2 scoped repairs per defect →
   `repair.preview`.
6. Ask the user for Colab minutes. Then `render.estimate`, then `python -m studio render roommates_breakfast`,
   then `render.cancel`.
7. `video.export` → hand over the deliveries/ path and the QC summary (what passed, what's NOT_TESTED).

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
