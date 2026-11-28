# Studio v1.1 report: operational hardening

- Branch `studio-v1.1`, implementation commit `de0bb311d958b1296cc664bd4ce0deca8de7a252`. The report is in the next commit.
- Baseline `df93850` (tag `v1.0-studio-baseline`). Local checkpoint: `backups/studio_v1.0_state_20261128_1227.tar.gz`, gitignored.
- Code: https://github.com/SenyuminAja16/2d-animation-engine/tree/studio-v1.1
- Commit: https://github.com/SenyuminAja16/2d-animation-engine/commit/de0bb311d958b1296cc664bd4ce0deca8de7a252
- No engine code was changed. No GPU was used, nothing was rendered remotely, and nothing was purchased or published. The pilot's build and output were not modified: validation ran on a gitignored replay copy, `projects/_replay_pilot_spare_cup`, whose frames are symlinks.

## Changed files (56: 26 added, of which 10 are fixtures; 30 modified)

| Area | Files |
|---|---|
| New core modules | `studio/core/{policy,gate,qcstore,evidence,identity,voice}.py` |
| New tools | `studio/tools/{qc_interaction,gates,event_sheet,creative}.py` |
| Modified code | `studio/{cli.py, core/compile.py, core/edit.py, core/project.py, registry/tools.py}`, `studio/tools/{qc,render,repair,camera,environment,pipeline,project}.py` |
| Data | `styles/hybrid_cartoon/qc/profile.yaml` (the single list of required checks and the gate settings), `creative_profiles/cinematic_narrative/*` |
| AI interface | 8 skills, `.claude/agents/qc-reviewer.md` |
| Docs | ARCHITECTURE, OPERATION_GUIDE, KNOWN_LIMITATIONS, VOICE; regenerated registries; `docs/studio/v1.1/*` |
| Tests | `tests/test_studio_v11.py` (37 tests), `tests/fixtures/v11/` (real engine records, 576 KB) |

## Tests (actual results)

`.venv/bin/python -m unittest discover -s tests -t .` ran 147 tests: **OK** in 25 s. That is 110 existing tests plus 37 new ones. No test uses a GPU, the network or a paid call.

| §18 acceptance area | Test(s) | Result |
|---|---|---|
| 1. Pilot handover f390-402 rejected, with actionable findings | `test_pilot_handover_f390_is_rejected_with_actionable_findings` | PASS |
| 2. Severity follows criticality | `test_non_critical_handover_is_fail_major_not_blocker` | PASS |
| 3. Valid handovers not rejected (uji3 f398, rumah f325) | `test_valid_handovers_are_accepted` | PASS |
| 4. An empty or missing sample set is never success | `test_missing_measurement_is_never_success` | PASS |
| 5. Shot 5 repair-bypass regression | `test_shot5_pattern_cannot_reach_three_attempts_while_recording_one`, `test_direct_production_edit_counts`, `test_hand_edit_is_detected_counted_and_blocks_after_limit` | PASS |
| 6. Third attempt needs per-defect approval; rollback keeps history | `test_explicit_approval_is_per_defect`, `test_rollback_keeps_attempt_history`, `test_mutation_record_fields` | PASS |
| 7. Final render blocked at every entry point, without a GPU | `test_final_render_blocked_without_preflight` (`render.final`, `render.resume`, `repair.rerender_affected`; backend mocked and asserted not called) | PASS |
| 8. Gate conditions, authorization binding, diagnostic cap | `test_preflight_lists_every_condition`, `test_authorization_is_bound_to_build_and_production`, `test_render_authorize_refuses_unaccepted_build`, `test_diagnostic_render_is_bounded`, `test_blocker_blocks_and_cannot_be_accepted`, `test_major_needs_explicit_acceptance` | PASS |
| 9. Delivery export cannot bypass QC | `test_delivery_export_cannot_bypass_gate` | PASS |
| 10. QC coverage, tool errors, partial runs, evidence integrity | `test_every_required_check_is_listed_and_errors_are_not_acceptance`, `test_missing_inputs_are_not_tested_with_reason`, `test_evidence_is_immutable_and_review_needs_it` | PASS |
| 11. Commercial audio readiness | 5 `VoicePolicy` tests, `test_user_narration_feeds_engine_without_network` | PASS |
| 12. Mode and engine change, logging, compile, discovery, event sheet, Colab fix | `ModeLoggingIdentity` (5), `EventsAndDiscovery` (2), `ColabTransportLocal` (3) | PASS |

The identity unit test only checks the transport/render split. The equivalence proof itself was demonstrated on the real pilot build, below.

## Handover QC before and after (same build P4-ac73423d85, same engine records)

| Check | v1.0 (`qc/report_P4-ac73423d85.json`) | v1.1 (replay) |
|---|---|---|
| `collision:handover` | PASS (clearance 0.54 m) | PASS. It is reported as path clearance only, not as a handover check |
| `grip:melayang` | PASS (0/166) | PASS. This is a layering check |
| `interaction:handover_reach` | – | **FAIL / BLOCKER**. Transfer at f390 is not reachable: giver 8.3 px, receiver 13.1 px, tolerance 6 px |
| `interaction:ik_critical` | – | **FAIL / BLOCKER**. Sam's IK misses by 17.8, 28.8 and 36.2 px at f387–389 |
| `interaction:giver_contact` | – | **FAIL / BLOCKER**. Max 36.2 px over 14/14 measured frames |
| `interaction:receiver_contact` | – | **FAIL / BLOCKER**. 13.1 px at f390 |
| `interaction:ownership_transition` | – | **FAIL / BLOCKER**. carry:sam → carry:priya without contact |
| `interaction:contact_continuity` | – | NOT_TESTED. 0/13 frames measured because Priya is in back view |
| `interaction:action_contact` (pick, drink) | – | PASS: 0.3 px over 13/13 frames, 0.0 px over 39/39 frames |

The findings carry the recovery in order:
1. End Priya's walk. It has no `until`: she walks f225–642 and is 2.3 m from Sam at f390.
2. Use the other hand.
3. Use a two-shot instead of the back-view over-the-shoulder shot.
4. Move the characters closer.
5. Fall back to put + pick.

v1.1 replay QC levels 1, 2, 4 and 5 (24 required checks):
- All 24 ran; 1 is NOT_TESTED (`qc.lip_sync`, perceptual).
- Counts: BLOCKER 5, MAJOR 1, MINOR 4.
- Preflight: **BLOCKED**.
- `state`: BLOCKED with 6 open defects. All five handover defects show 0/2 attempts used.

## Repair-bypass regression

- **Before (v1.0 pilot records):** shot 5 was edited 3 times. The snapshots show `repair_shot5_continuity:180_line`, `shot5_compose` at 09:31 and `shot5_compose` at 09:50. The ledger recorded 1 attempt (`shot_005:continuity:180_line: 1`); `camera.compose` was never counted.
- **After:**
  - Attempts are attributed by edit scope to stable defect ids.
  - `repair.camera` and `camera.compose` on shot 5 count as 2/2. A 3rd `camera.compose` is refused (BLOCKED_BUDGET) before anything is written. An unrelated shot stays editable.
  - Direct `ProductionEdit` raises `RepairLimit` on the 3rd attempt.
  - Hand edits are detected by hash and counted. The 3rd becomes a violation, which makes preflight BLOCKED.
  - Approval is per defect: approving another defect, or saying "continue", does not unlock this one.

## Gate regression

Every final-render entry point re-checks the gate:
- `render.final`, `render.resume` and `repair.rerender_affected` return BLOCKED_BUDGET with the failing conditions, and the backend is never called (tested).
- The `render` pipeline preset stops at the new `preflight` stage.
- `render.authorize` refuses a build that hasn't been accepted.
- An authorization is void once `production.yaml` changes.
- `render.shot` and `render.clip` before acceptance are capped at 35 % of the episode's frames per build.
- `video.export` refuses unless the delivery gate is ACCEPTED.
- `video.assemble` writes a `delivery_approved: false` sidecar.

## Commercial audio readiness

- **Implemented providers:** `edge_tts` (internal use only; commercial use is **never** cleared) and `user_narration` (offline; rights come from the narrator's contract).
- **Documented but deferred, never silently substituted:** Azure, Piper and Kokoro.
- **Blocks:** `delivery.use: commercial` blocks delivery unless the provider can grant commercial use and a verified licence record with evidence exists.
- **Current projects:** they are internal and use edge_tts. **Not cleared for commercial delivery.**
- **Offline test:** user narration was exercised end to end through the engine's TTS stage with edge-tts mocked to fail.

## Fresh-session and agent evidence

**§16 fresh session: PENDING.** It was not run, because a prompt inside the development session is not a fresh session. The exact command, a neutral brief (a 25 s apartment mystery at night, plan and previews only) and a metrics script are in `docs/studio/v1.1/FRESH_SESSION_VALIDATION.md` and `scripts/dev/fresh_session_metrics.py`.

**§17 independent review:**
- **Setup:** the `qc-reviewer` agent got neutral evidence only: the archived contact sheet, the event sheet built from the existing final frames (0 new renders), and the full-resolution frames f386–402. It was not told the expected verdict.
- **Output:** 21 `qc.review` records with `independent: true` and archived SHA-256 evidence.
- **Cost:** 75.6 k tokens, 33 tool calls, 233 s.

| Scope | v1.0 self-review | Independent agent (v1.1) | Automatic v1.1 |
|---|---|---|---|
| Give f386–402 | not reviewed; `final_video` PASS ("all shots read") | **FAIL / BLOCKER**: the cup leaves Sam's hand at f390 and floats; Priya never reaches; the over-the-shoulder head covers the transfer zone | 5 × FAIL / BLOCKER (agrees) |
| Pick (shot 2) | PASS / MINOR (2.7 cm overlap hidden) | WARN / MAJOR: the cup appears in the hand with no visible source or grasp | contact PASS 0.3 px. Compatible: contact is fine but the staging doesn't read |
| Shot 5 / cut 4–5 | PASS after the 3rd (approved) attempt | WARN / MAJOR: a counter now sits between the characters (geography break); a bright out-of-focus orb | continuity PASS |
| Cut 5–6 | – | WARN / MAJOR: setting appears to change mid-drink | – |
| Shots 6 and 7 | PASS after the distance repair | WARN / MINOR: labelled MCU but framed head-to-feet | framing WARN / MINOR on shots 1 and 8 |
| Lighting | sleeve blotches (fixed) | no blown highlights or crushed blacks; floor speckle MINOR | black_crush WARN / MINOR on shot 7 |

- **Conclusion:** the independent reviewer reached the same BLOCKER the new automatic check reports, and the v1.0 self-review missed it.
- **Unconfirmed:** the agent's other MAJORs (pick staging, shot 5 geography, cut 5–6) are its own judgement. They were not checked by a second reviewer and remain open on the replay.

## Other implemented items

- **Event sheets (§9):** windows before, at and after interactions; cuts, walks, sit/stand, expressions. Critical windows come first. Frames are extracted from the same build when possible.
- **Objective-driven `camera.suggest` (§10):** profile beats, interaction-visibility framings, neighbour variation.
- **Skills (§11):** pilot lessons added, including the rule never to change skin tone, a note to confirm blank-face previews, and labels for deferred tools.
- **Tool tiers (§12):** 152 tools: core 51, specialist 44, advanced 23, deferred 34. The default list shows core tools only, with filters.
- **Logging (§13):** registry invocation log with parent, build, time, status, QC status, resource class, sanitized args and errors, and mutation ids. Compact CLI by default, plus `qc.diff`.
- **Identity (§14):** studio-side split into source, scene/render, execution and delivery.
- **Transport-only equivalence (§14):** the pilot build differs from the current source only in `engine/colab/remote.py`. Proof: rebuilding the full-source hash with `remote.py` at the manifest's commit reproduces `33ed4af9…` exactly. The build therefore stays current without weakening any checksum; the proof is recorded under `studio/identity/`.
- **Fingerprints (§14):** skipped when no frames exist. The Colab timeout and idempotency fix is verified by 3 local tests.
- **Modes (§15):** production by default; development needs who and why; `asset.register` and `asset.import` need development mode.
- **Creative profile:** `cinematic_narrative`, based on measured analysis of the 3 reference videos (`REFERENCE_ANALYSIS.md`: 3.3–3.9 words/s, 1–19 hard cuts per minute, the hook → explanation → payoff structure). It is used by `creative.check` and `camera.suggest`. Nothing from the references was copied.

## Resource usage

| Item | Usage |
|---|---|
| Replay QC (levels 1, 2, 4, 5) | Local CPU, 4 min 17 s |
| Event sheet | 28 frames extracted, 0 rendered |
| Remote GPU | 0 min. No Colab VM was started, so there was none to stop |
| Paid API calls | 0 |

## Remaining blockers and deferred items

- **Pilot handover:** still BLOCKER on the replay. It needs a production fix: end the walk and stage a two-shot. This is a new preview, not done here (§20: stop after hardening).
- **Fresh-session validation:** PENDING; the user has to run it.
- **Deferred:** Azure, Piper and Kokoro voice providers; `lighting.compare`.
- **Not characterised:** blank profile and 3/4 faces on CPU previews.
- **Known gap:** defects that nobody reported can't be counted. Event sheets and independent review narrow the gap.
- **Engine-side identity split:** not done; the studio-side proof covers it without an engine change.
- **Commercial delivery:** blocked until verified voice rights exist.
