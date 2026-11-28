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
- Subtitles: word-highlight ASS, burned at assembly; position/size/max_words in production.yaml subtitles.
- `video.assemble` refuses frames from another build (provenance); `video.export` writes deliveries/ with checksum.
- Never upload/publish; deliver files to the user.
