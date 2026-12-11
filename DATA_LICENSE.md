# Data sources and attribution

All player records in this repository are **synthetic**: fictional players, teams and events produced by `synth/generate.py`. No real athlete's record, name or identity is included.

The generator's parameters (`data/synthetic/fitted_params.json`) are aggregate statistics derived from the following public sources. The source files themselves are not included in this repository (`data/raw/`, `data/processed/` and `data/reference/` are git-ignored).

## SoccerMon (CC BY 4.0)

Zenodo record 10033832, DOI https://doi.org/10.5281/zenodo.10033832, published under Creative Commons Attribution 4.0 International: https://creativecommons.org/licenses/by/4.0/ .

Credit: Midoglu, C., Winther, A. K., Boeker, M., et al. (2024). A large-scale multivariate soccer athlete health, performance, and position monitoring dataset. Scientific Data 11, 553. https://doi.org/10.1038/s41597-024-03386-x . See the original source for the complete creator list.

Changes: subjective wellness and training tables were reshaped into athlete-day records, and only aggregate distributions, correlations and reporting patterns were extracted to parameterise the simulator. These transformations, the synthetic data, models and results are this project's work, not results endorsed by the dataset authors.

## dcaribou/transfermarkt-datasets (CC0-1.0)

https://github.com/dcaribou/transfermarkt-datasets, snapshot 2026-09-05 (SHA-256 values in `data/synthetic/source_manifest.json`). Aggregate fixture density, starting roles and minutes for Danish Superliga clubs 2020–2023 were used as exposure templates.

Third-party Python/JavaScript package licences remain those of their respective authors. Keep club data and staff review notes local and private.
