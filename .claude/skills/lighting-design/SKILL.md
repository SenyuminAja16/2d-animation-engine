---
name: lighting-design
description: Set time of day, weather and lighting presets, and grade the image without over-bloom or crushed blacks.
---
# Lighting design

Covers: lighting design, time of day, weather, mood lighting, color grading, exposure control

Tools: `lighting.list`, `lighting.inspect`, `lighting.apply_preset`, `lighting.set_time`, `lighting.set_weather`, `grade.inspect`, `grade.apply`.
- Presets: morning_clear, day_clear, day_overcast, golden_hour, night_clear, night_rain, indoor_warm, indoor_cool.
- Motivate light: window sun in interiors by day; practicals (pendants, floor lamp, shop windows, LED street
  lamps) at night. Modern sets keep emissive strengths low to avoid excessive bloom.
- Check after changes: still of the affected shot (`camera.preview`), then `qc.highlights`, `qc.black_crush`,
  `qc.flicker` on rendered frames. `lighting.compare` is DEFERRED (not available): compare presets with one
  `camera.preview` still each instead.
- Faces must read in every shot that shows one (pilot lesson: dark faces). Fix with key/fill/character light,
  exposure or grade. NEVER change a character's skin tone to compensate for lighting.
- Night (cinematic_narrative): coloured practicals + rim on the subject, never a black face.
