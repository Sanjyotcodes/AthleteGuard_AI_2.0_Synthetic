# AthleteGuard AI 2.0 — synthetic season
Read README.md, SUMMARY.md and docs/skills before editing.

This repository is synthetic-only. Do not add code, results or documents from the earlier real-data prototype (it has its own repository), and never read, write or run anything in D:\AthleteGuard-Claude.

Rules:
- Never invent predictions or metrics. Past-only features, separate future labels, frozen temporal/team splits. Classical ML only. Sandbox/what-if must not change history. Local-only defaults. Record actual test results and blockers in BUILD_STATUS.md.
- Source data is read-only and git-ignored: data/raw and data/processed (SoccerMon, built by `python -m ml.data_loader`), data/reference (third-party snapshots). `synth.common.assert_not_source_data` guards writes.
- Synthetic outputs go only in data/synthetic/; club datasets in data/datasets/ (git-ignored). Every synthetic row has is_synthetic=true. Only the default dataset folder data/synthetic/season_2025_26 is committed.
- Do not hand-edit committed dataset files: player_day_features.parquet, labels.parquet and dataset_protocol.json are hash-locked to the models in <dataset>/models; change them only by re-running the pipeline.
- Fictional IDs are `AG-SYN-######` with an explicit team_id column; never parse team from an ID.
- The generator is fitted on one SoccerMon team-season (TeamA 2020) only. The other SoccerMon data was used once (2026-12-06, archived in reports/archive) to evaluate pre-fixed models. Do not re-run that check to tune anything.
- Synthetic metrics are labelled synthetic and never presented as real-world accuracy.
- No Transfermarkt data from salimt without explicit permission; unverified links are ASSUMPTION-tagged, never presented as measured.
- API 127.0.0.1:8001, Vite 127.0.0.1:5174, DB data/athleteguard_<dataset>.sqlite.
- The website serves ONE dataset folder in the canonical format (default data/synthetic/season_2025_26). Select another with ATHLETEGUARD_DATASET=<folder>.
- Pipeline for any dataset: synth.ingest (club CSVs, contract in docs/DATA_CONTRACT.md) or synth.generate -> synth.features -> synth.train_bundle (locks models in <dataset>/models before evaluation). Never use synthetic-trained models for real athletes; retrain on the club dataset.
- The injury "Elevated" threshold is pre-registered (policy block, 90th percentile). Do not change thresholds after viewing holdout results.
