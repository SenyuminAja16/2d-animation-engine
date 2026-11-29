# PROGRESS: Style 01 stick-limb transformation (awaiting approval)

Branch `studio-visual-overhaul`. Updated 2026-11-29.
Final Free Coffee Tomorrow render: **PAUSED**. 0 Colab minutes, no VM. It needs explicit approval.

## Done (one pass, verified with stills, a short motion clip, an audit and QC)
- **Stick limbs as the Style 01 default** (`look.limbs` / production `character_limbs`: `stick`; `sleeve` = previous
  Slim Hybrid, kept as the legacy option; chibi keeps its own drawings)
  - Each arm and leg is one ink stroke of constant width. Blender bends it as a soft rubber-hose curve (wide
    skinning zone `limb_bend`).
  - Simple mitten hands (the same 9 shapes) and small rounded shoes. The arms hang clear of the torso.
  - The seated, 3/4-seated and back views are redrawn the same way.
  - Joints, anchors, IK, grip hands and interaction solvers are unchanged.
- **Cheek blush** removed from every rigged face (chars VERSION 23).
- **Flicker sources**
  - The blush's semi-transparent alpha was a per-sample dither on the face layer.
  - The sheer curtain used DITHERED alpha 0.55 plus transmission. It is now BLENDED with no transmission.
- **Sit-to-stand** (`bl_rig._sit_transition`):
  - anticipation lean while seated;
  - knee-flex dip and push-up with planted feet (3/4 view: two-bone IK, knees forward);
  - eased rise and upright settle;
  - then an automatic step out of the seat footprint along the seat's facing vector (`plan.STEP_OUT`), turning
    back to the previous facing afterwards.
- **Chair occlusion:** the cause was that the character stayed inside the chair after standing, and the
  in-front-of-seat presentation ended at once. It now lasts until the character is clear of the seat, then eases
  out. The chair stays solid; it is never forced behind anything.

## Evidence (`output/stick/`, gitignored)
- Comparisons:
  - `A_vs_B_stills.png`: six actions (standing, walking, pointing, cup, sitting, standing up);
  - `joint_closeups_A_vs_B.png`;
  - `sit_stand_step_B.png`.
- Clips and flicker:
  - `motion_preview_A_vs_B.mp4` (4.1 s);
  - `flicker_curtain.mp4`, `flicker_face.mp4`, `flicker_before_after.png`;
  - `flicker_metric.json` (curtain −63 %, face −32 %, control unchanged).
- `hero_frames_cafe_B.png`; joint audit in `audit/`.

## Known limitations / open findings
- **slim_check `transisi_kepemilikan` FAIL:** at f180 the cup moves 2.23 cm against a 2.0 cm tolerance. This is the
  last frame of the decelerating carry (5.5 → 2.2 → 0 cm/frame), not a pop. Screen residual is 0 px.
  `cabang_siku` WARN at Sam f174.
- **Dark-stroke contrast:** a thin dark arm crossing a dark background (the dark kitchen island) has low contrast.
- **Remaining speckle** on sunlit floors and windows is Eevee light/shadow sampling at 32 samples (in both
  versions), not alpha.
- **Elbow jumps:** fast talk-gesture swings reach 25–38°/frame. They are continuous; there are no flips or
  hyperextension in the new builds apart from Priya's drink (~150°, near the limit, unchanged).
- **Perceptual checks** (aesthetics, lip-sync) are NOT_TESTED. This pass had a self-review only, not an independent
  one.
