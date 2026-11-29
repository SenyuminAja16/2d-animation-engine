---
name: render-optimization
description: Spend render compute carefully -- estimates, stills before frames, Colab policy, frame reuse by fingerprint, resumable renders, stopping idle VMs.
---
# Render optimization

Covers: render planning, cost estimation, cache reuse, resumable rendering, remote GPU policy, preview modes

Tools: `render.estimate`, `render.still`, `render.contact_sheet`, `render.animatic`, `render.clip`, `render.shot`, `render.final`, `render.resume`, `render.cancel`, `cache.fingerprint`, `cache.reuse_frames`.
- Order: plan (free) -> `qc.geometry` (no render) -> `render.solid_preview` (Workbench, ~1 s/frame local) ->
  contact sheet (local stills) -> local temporal windows (3-5 consecutive full-res stills, small) -> clip of a risky
  range (Colab, approved) -> final.
- Eevee stability (2026-11-29, measured): film filter 1.5 px + indirect clamp 3.0 remove most sampling shimmer
  (graded sparkle 16.8 % -> 5.9 %) at no render cost; more samples is NOT the fix. Modes: draft,
  preview, standard, high_quality (project.yaml mode) set still/final samples.
- `qc.flicker --window` adds a Workbench depth pass (~1 s/frame, local, cached) to cancel camera parallax; it
  needs no extra Eevee frames. The remaining island/edge shimmer in motion_check is per-frame anti-aliasing jitter on
  high-contrast edges (unchanged by samples 64, raytracing, fast GI, shadow rays, light threshold): do not raise
  samples for it.
- Video frames render on Colab by policy; budget.gpu_remote_minutes must allow the estimate (`render.estimate`).
  Local video frames only with budget.allow_local_video. Always `render.cancel` afterwards (stops the VM).
- Reuse: after a change, `cache.reuse_frames` carries every frame whose scene fingerprint is identical (static
  scene hash + evaluated per-frame state); only changed frames render. Shifted timing can still reuse frames.
  Note: camera-dependent sprite keys interpolate across cuts, so a camera edit can also change frames near the cut.
- Throughput (measured): G4 ~0.8 s/frame, A100 ~2.3, L4 ~5, T4 ~37 (avoid T4 for final renders).
