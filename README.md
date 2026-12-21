# SurgCoach

Surgical Video Understanding Platform (V1: Two Structures Specialist + Rule-Based Coach).

## Quickstart
```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -e ".[dev]"
pytest tests/ -q
```

## Repo Layout
- `AGENTS.md` & `.agents/rules/data-contract.md`: Antigravity rules loaded automatically.
- `src/surgcoach/data/`: Data loaders, MP4 index parser, and `TwoStructuresDataset`.
- `manifests/v1.0/`: Frozen split and manifest metadata for Data Release v1.0.
- `docs/DATA_CONTRACT_v1.md`: Handoff guide for AI Engineers.
