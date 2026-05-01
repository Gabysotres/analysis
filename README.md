# Replication Study Analysis

This repository is the working environment for a replication study based on the paper stored in [docs/literature/Fazekas et al. - 2025 - The Impact of Emergencies on Corruption Risks Ita.pdf](/Users/gabysotres/Desktop/thesis/analysis/docs/literature/Fazekas%20et%20al.%20-%202025%20-%20The%20Impact%20of%20Emergencies%20on%20Corruption%20Risks%20Ita.pdf). The immediate goal is strict replication first: we want to reproduce the core analysis as faithfully as possible before adding any extensions or alternative specifications.

At the current stage, the project focuses only on earthquakes in Mexico. Before bringing in the Mexican contract data, we have built a first screening step that identifies which EM-DAT earthquake events are clean enough to carry forward into later analysis.

## Project Goals

- Reconstruct the empirical workflow described in the source paper.
- Use local notebooks for exploratory and replication analysis once specific notebook tasks are defined.
- Restrict the initial replication sample to earthquake events in Mexico.
- Keep reusable logic in `src/` so data access and common setup stay consistent across notebooks.
- Document assumptions, data preparation steps, and deviations from the paper as the project evolves.

## Current Project Assets

- Source paper: `docs/literature/Fazekas et al. - 2025 - The Impact of Emergencies on Corruption Risks Ita.pdf`
- Downloaded data: `data/emdat.xlsx`
  - Workbook sheets currently available:
    - `EM-DAT Data`
    - `EM-DAT Info`
- First analysis notebook: `notebooks/table_1.ipynb`
- Current event-selection outputs:
  - `outputs/viable_earthquakes_short.csv`
  - `outputs/non_viable_earthquakes_short.csv`
  - `outputs/viable_earthquakes_medium.csv`
  - `outputs/non_viable_earthquakes_medium.csv`
  - `outputs/viable_earthquakes_both.csv`

## Repository Layout

```text
analysis/
├── data/
├── docs/
│   └── literature/
├── notebooks/
├── outputs/
└── src/
```

- `data/` stores raw downloaded datasets.
- `docs/` stores papers and related background material.
- `notebooks/` stores analysis notebooks.
- `outputs/` stores intermediate screening outputs that are reused in later steps.
- `src/` stores helper utilities shared by notebooks and scripts.

## Python Environment

This project uses [`uv`](https://docs.astral.sh/uv/) with a `pyproject.toml` for environment and dependency management.

Create the environment and install dependencies:

```bash
uv sync
```

Launch Jupyter Lab when you are ready to work in notebooks:

```bash
uv run jupyter lab
```

If you want to register a dedicated kernel for this project later, you can do that from the synced environment:

```bash
uv run python -m ipykernel install --user --name replication-study-analysis
```

## Helper Modules

The initial helper layer is intentionally small:

- `src.paths` exposes canonical project paths such as the data, docs, and notebooks directories.
- `src.load_emdat` provides:
  - `load_emdat_data()`
  - `load_emdat_info()`
- `src.select_earthquakes` provides helper functions for:
  - filtering EM-DAT to Mexico earthquakes
  - exploding earthquakes into state-level observations
  - selecting viable and non-viable events for short-term and medium-term analysis

These functions load the two sheets from `data/emdat.xlsx` without hardcoding file paths in future notebooks.

## Current Screening Workflow

The first implemented notebook is `notebooks/table_1.ipynb`. Its purpose is to build the earthquake event sample before the Mexican contract data is added.

The workflow is:

- Load EM-DAT and keep only earthquake events in Mexico.
- Parse affected Mexican states from EM-DAT geographic fields.
- Treat each `earthquake x state` combination as a separate candidate observation.
- Use exact event dates.
- Evaluate two horizons:
  - short term: 2 years before and 1 year after
  - medium term: 2 years before and 3 years after
- Mark an event as non-viable if:
  - it does not have enough pre-period coverage within 2010-2023
  - it does not have enough post-period coverage within 2010-2023
  - another earthquake hits the same state during the post-treatment window
  - it is later than the first eligible earthquake in that state
  - it cannot be mapped to a state

For simplicity, the main event sample for future analysis is the intersection of the short-term and medium-term viable disaster sets.

## Current Main Disaster Sample

The file `outputs/viable_earthquakes_both.csv` is the current main list of earthquakes to carry forward. It includes the earthquakes that are viable in both the short-term and medium-term screens.

At the moment, this common sample contains 5 unique earthquakes:

- `2012-0124-MEX`
- `2014-0127-MEX`
- `2014-0234-MEX`
- `2017-0382-MEX`
- `2017-0387-MEX`

## Working Convention

Notebook creation remains intentional: new notebooks should only be added when a specific analysis task is defined.

## Next Steps

- Add the Mexican contract data once it is available.
- Merge the contract data with the earthquake sample defined in `outputs/viable_earthquakes_both.csv`.
- Use the common viable disaster set as the starting point for the next replication step.
