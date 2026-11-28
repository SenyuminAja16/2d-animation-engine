# Reference analysis -- three curiosity shorts named by the user (Studio v1.1)

Purpose: learn storytelling, pacing, camera and sound principles. Nothing is copied: no characters, scripts,
branding, assets or look. The studio keeps its own hybrid_cartoon identity.

Method (local, reproducible): ffmpeg frame grids every ~2 s; per-frame mean-absolute-difference cut detector on
72x128 grey frames (spike > max(18, 4 x local median)); transcripts with whisper-small (local). Measured values
below; qualitative notes come from the frame grids. Limits: the cut detector misses soft transitions and may count
flashes as cuts; whisper word counts are approximate (+-3 %).

| Video | Duration | Words | Narration pace | Hard cuts | Notes |
|---|---|---|---|---|---|
| "The Instinct That Makes You Crash" | 59.8 s | 218 | 3.6 w/s | 19 (first at 22.9 s) | first 23 s is one continuous travelling move |
| "The Prisoner Who Tunneled Into a Bank" | 55.1 s | 217 | 3.9 w/s | 1 (32.5 s) | almost entirely continuous camera through connected spaces |
| "Why Astronauts Can't Flush in Space" | 61.1 s | 203 | 3.3 w/s | 9 (first at 1.1 s) | cuts cluster in the payoff (52-60 s) |

Observed principles (what the studio adopts):
1. Structure is identical in all three: absurd claim as the first sentence (hook, 2.5-4.2 s) -> concrete setup ->
   escalating dramatized consequences -> spoken question / "You see," / "Well, it's called X" -> mechanism in plain
   words -> one-line twist that calls back to the hook.
2. The image changes every ~1-3 s even with few hard cuts: continuous camera travel, push-ins, settings that connect
   (cell -> tunnel -> vault), inserts. Cut count is not the measure; visual change cadence is.
3. Narration is dense (3.3-3.9 words/s) and starts on the first frame; no title card, no greeting.
4. Storytelling props and signage carry information (arrow sign, map, window view) -- the viewer reads the world.
5. Faces are always lit and readable, including night/space scenes; dark scenes use coloured practical light.
6. Captions are short pop phrases; ambience and a single SFX per visible event under the voice.

What the studio does NOT adopt: the reference characters, their designs, voices, scripts, music, branding,
logos, or exact compositions.

Engine limits that shape the adaptation (hybrid_cartoon): no continuous fly-through between sets (one location per
episode), so visual cadence comes from camera moves (push/dolly/crane), shot changes and inserts within one set;
props and signage from the asset catalog.
