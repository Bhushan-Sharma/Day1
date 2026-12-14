"""Offline evaluations of the model-driven steps (Phase 8).

Run against the configured provider:  uv run python -m app.evals [--suite triage] [--min 0.85]
Each case is scored deterministically; the run fails if accuracy is below the threshold.
"""
