---
name: post-production
description: Voice, music, ambience, SFX, subtitles, assembly and export -- with loudness/sync checks and honest TTS licensing notes.
---
# Post-production

Covers: voice generation, music selection, sound design, audio mixing, subtitles, video assembly, export, deliverables

Tools: `audio.generate`, `audio.mix`, `audio.inspect`, `subtitle.generate`, `video.assemble`, `video.export`, `qc.audio`, `qc.lip_sync`.
- Voices: edge-tts en-US neural voices (no API key, network). Commercial-use rights are not granted by this
  provider -- docs/studio/VOICE.md lists alternatives (deferred).
- Music moods: warm, happy, tense, mystery, none -- synthesized procedurally in engine/audio.py (project-original,
  no third-party music). Ambience (also synthesized): city, rain, birds,
  crickets, crowd, traffic. SFX on cues.
- Subtitles: word-highlight ASS, burned at assembly; position/size/max_words in production.yaml subtitles. `position`
  is px from the bottom, or a fraction <= 1 of the height from the top (0.72 used to be truncated to 0 px). With a
  platform (style default youtube_shorts) the margins keep every line above the bottom UI, left of the action rail
  and inside the 9:21 crop; check with `qc.safe_area` (subtitle_clip / subtitle_overlay, FAIL on any device).
- `video.assemble` refuses frames from another build (provenance); `video.export` writes deliveries/ with checksum.
- Never upload/publish; deliver files to the user.
