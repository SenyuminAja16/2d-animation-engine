# Voice (TTS) provider notes

**Current provider: edge-tts** (engine/tts.py), used for every narration and dialogue line.
- It is an open-source Python client that calls Microsoft Edge's online "Read aloud" neural voices.
- It needs no API key and no payment, but it does need network access.
- It returns word boundary timestamps, which drive cue timing, mouth events and subtitles.

**Commercial use: NOT cleared.** edge-tts is not an official Microsoft SDK. Microsoft does not grant a commercial
licence through it, and the service's terms are written for the browser feature, not for producing distributed media.
The library's own licence covers its code, not the voices. Treat edge-tts output as acceptable for prototypes,
internal previews and pilots. It is **not verified for commercial publication.** Before any commercial or monetized
delivery, tell the user and switch to a provider whose terms allow it.

Licence facts below are from the providers' published terms as known when this was written -- re-verify before switching.

| Option | Commercial terms | Cost | Word timestamps | Status in studio |
|---|---|---|---|---|
| edge-tts | Not granted | Free | Yes | Implemented (default) |
| Azure AI Speech (official SDK, same neural voices) | Yes, under Azure terms | Paid per character (free tier exists) | Yes | Deferred (provider interface) |
| Piper (local; code MIT in rhasspy/piper, GPL-3.0 in the newer piper1-gpl; per-voice dataset licences vary) | Depends on the voice model licence | Free, offline | Via forced alignment | Deferred |
| Kokoro-82M (Apache-2.0 weights) | Apache-2.0 | Free, local | Via alignment | Deferred |
| Human voice actor | Contract | Paid | Via alignment | Not automated |

Requirements for adding a provider are recorded in `audio.generate` limits:
- implement synthesize(line, voice, rate, pitch) → wav + word timestamps in ms;
- record provider, voice and licence per line in the timeline;
- keep cues working.

No paid API is mandatory: the studio runs end to end on free components.

## Studio v1.1: usage-rights policy (enforced)

project.yaml declares the use and the provider; `voice.check` and the delivery gate enforce it:

```yaml
delivery: {use: internal}          # internal (default) | commercial
voice:
  provider: edge_tts               # edge_tts | user_narration | azure_speech* | piper_local* | kokoro_local*   (*deferred)
  license:                         # required for commercial use; recorded by the user, never assumed
    status: verified
    terms: "narrator work-for-hire agreement 2026-11"
    evidence: "projects/<id>/rights/narrator_release.pdf"   # path or URL
    verified_by: "user"
    verified_at: "2026-11-30"
```

| Provider | Implemented | Commercial | How rights are established |
|---|---|---|---|
| edge_tts | yes | **never** (not granted) | -- internal previews, pilots, permitted tests only |
| user_narration | yes (no network) | per contract | the narrator's release/contract as licence evidence |
| azure_speech | deferred | per Azure terms | user's own subscription + terms reference (never bought by the studio) |
| piper_local | deferred | per voice model | the chosen voice model card / dataset licence |
| kokoro_local | deferred | per model licence | the model card of the chosen version and voice pack |

- `delivery.use: commercial` + edge_tts -> BLOCKED with the alternatives listed.
- Any commercial provider without `license.status: verified`, `verified_by` and existing evidence -> BLOCKED.
- A deferred provider returns "not implemented"; the studio never silently substitutes edge-tts.
- `user_narration`: narration lines get `audio: <file>` (optional `<file>.words.json` = [{w,t0,t1}]); the voice stage
  converts them into the engine's TTS cache, so cues, mouths and subtitles work without network. Without a words
  sidecar the word timing is estimated (flagged in the cache as `timing_estimated`).
- No paid API is called, no credentials are required, nothing is purchased. Tests run without network.
