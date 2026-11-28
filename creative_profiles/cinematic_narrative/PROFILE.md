# Creative profile: cinematic_narrative

How to tell a 25-60 s curiosity story (true stories, history, science, experiments, engineering, mysteries) in
original English. The profile decides story shape, pacing, camera intent, light and sound; the style pack
(hybrid_cartoon) decides the look. See profile.yaml for the machine-readable rules and REFERENCE_ANALYSIS.md for
the measured basis.

Write the script in six beats (hook, setup, escalation, question, explanation, payoff); label them in
production.yaml with `beats: {hook: [n1], setup: [n2], ...}` so `creative.check` can verify order and timing.
Every factual claim needs a sources.yaml record (research-and-script). Never invent facts; dramatized scenes are
labelled as dramatization.

Cheap verification before any render: `python -m studio tools run creative.check --project <id>` (hook length,
narration pace, beat order, visual change cadence, interaction visibility, factual sources).
