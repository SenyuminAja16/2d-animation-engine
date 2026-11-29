# Studio documentation

| Doc | What |
|---|---|
| [OPERATION_GUIDE.md](OPERATION_GUIDE.md) | Natural-language requests → tool sequences (start here) |
| [ARCHITECTURE.md](ARCHITECTURE.md) | Layers A–F, data flow, decisions, folder structure |
| [CLI.md](CLI.md) | `python -m studio` commands |
| [PRODUCTION_SCHEMA.md](PRODUCTION_SCHEMA.md) | production.yaml keys and vocabularies *(generated)* |
| [TOOL_REGISTRY.md](TOOL_REGISTRY.md) / tools.json | Every tool with status, cost and limits *(generated)* |
| [SKILL_REGISTRY.md](SKILL_REGISTRY.md) | Skills and agents *(generated)* |
| [STYLE_REGISTRY.md](STYLE_REGISTRY.md) | Style packs *(generated)* |
| [ASSET_REGISTRY.md](ASSET_REGISTRY.md) | Assets with source and licence *(generated)* |
| [ACTION_CATALOG.md](ACTION_CATALOG.md) | Actions, compositions, fallbacks and cameras *(generated)* |
| [QC_MATRIX.md](QC_MATRIX.md) | QC levels, checks, kinds and the delivery gate |
| [KNOWN_LIMITATIONS.md](KNOWN_LIMITATIONS.md) | Engine, style and studio limits and their mitigations |
| [DIRECTIONS_AND_DEVICES.md](DIRECTIONS_AND_DEVICES.md) | Directional turns, multi-angle preflight, mobile safe areas |
| [BUDGET_AND_CACHE.md](BUDGET_AND_CACHE.md) | Budgets, modes, Colab policy, fingerprint frame reuse |
| [VOICE.md](VOICE.md) | TTS provider and commercial-use status |
| [BASELINE_INVENTORY.md](BASELINE_INVENTORY.md) | Phase 4.2 capability classification and the engine changes made |
| [MIGRATION.md](MIGRATION.md) | Compatibility and moving stories to projects |
| [PILOT_REPORT.md](PILOT_REPORT.md) | Pilot + second brief: results, QC, blockers |

Regenerate the generated docs with `.venv/bin/python -m studio.gendocs`.
