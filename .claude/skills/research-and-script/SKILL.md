---
name: research-and-script
description: Write short-form English narration/dialogue (hooks, beats, 30-60 s pacing) and, for factual topics, collect and record sources so no fact is invented.
---
# Research & script

Covers: topic research, fact checking, source recording, scriptwriting, hook writing, narration writing, dialogue writing, pacing, localization

- Length: ~2.6-2.9 spoken words/s with en-US TTS at +0 % (reference shorts run 3.3-3.9; use rate +10-15 % for
  dense narration). 20 s ~ 50 words, 45 s ~ 115 words. `story.validate` estimates; the real
  duration comes after TTS (`timeline.inspect`).
- Shape (creative profile cinematic_narrative, see creative_profiles/cinematic_narrative/): line 1 is an absurd or
  counter-intuitive claim stated as fact (<= 4.5 s, no greeting/title); setup; 2+ escalating consequences; the
  viewer's question aloud; "You see," / "Well, it's called X." with the real mechanism; a payoff line that calls
  back to the hook with a twist. Label lines with `beats:` in production.yaml; `creative.check` verifies it.
- Original scripts only. Reference shorts teach structure and pacing; never reuse their stories, lines, characters
  or branding.
  Each line should map to something the camera can show with supported actions (style.inspect).
- Dialogue: `speaker:` on a narration line + a `voices:` entry. Keep lines short (<= 12 words) so cuts can land
  on word cues (`n3:word`). Avoid words the TTS mangles; check with `timeline.inspect`.
- Pronouns/names: characters are fictional; do not base anyone on a real private person.
- Factual content (`content_type: factual` or `dramatization`): every claim line gets `claims: [c1, ...]` and
  projects/<id>/sources.yaml lists `{id, claim, source, url, accessed, confidence}`. `story.validate` FAILs a factual
  line without a recorded source. If you cannot verify a claim, cut it or mark the script as opinion/fiction. Never
  invent statistics, quotes or dates.
- Locale: defaults en-US. Other locales are a deferred tool (`video.localize`): change voices + narration and re-run
  voice/audio/subtitles.
- TTS: provider edge-tts (unofficial client of Microsoft's read-aloud service; commercial-use terms are NOT granted
  -- see docs/studio/VOICE.md). Flag this to the user before any commercial delivery.
