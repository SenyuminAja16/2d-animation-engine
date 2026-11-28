# Studio v1.1 regression fixtures (copied from real scene builds -- no re-render; only absolute paths made repo-relative)

| Folder | Source | Build | Purpose |
|---|---|---|---|
| pilot_spare_cup_f390/ | projects/pilot_spare_cup/build + production.yaml | P4-ac73423d85 | the failed handover f390-402 (cup floats; v1.0 QC said PASS) + v1.0 QC reports (before) |
| uji3_kopi_sore_f398/ | stories/uji3_kopi_sore/build | P4-b1767c3b5e | known valid handover (both hands measured, max 1.2 px) |
| uji_phase4_rumah_f325/ | stories/_uji_phase4_rumah/build | P4-2d0645d14d | known valid handover with tight path clearance ('mepet') |

interaksi.json is written by engine/bl_interact.py for every frame of the build; plan.json by engine/plan.py.
