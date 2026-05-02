"""Build a descriptive outcome-composition table for supported Mexico corruption-risk outcomes."""

from __future__ import annotations

from pathlib import Path

import pandas as pd

from src.paths import OUTPUTS_DIR

ANALYSIS_DIR = OUTPUTS_DIR / "mexico_paper_analysis_2010_2023"
OUTPUT_PATH = OUTPUTS_DIR / "table_3_mexico_outcome_composition.csv"

OUTCOME_SPECS = [
    {
        "outcome_name": "Non-open procedure type",
        "analysis_column": "tender_indicator_INTEGRITY_PROCEDURE_TYPE",
        "risk_label": "Non-open procedure",
    },
    {
        "outcome_name": "Non-publication of tender call",
        "analysis_column": "tender_indicator_INTEGRITY_CALL_FOR_TENDER_PUBLICATION",
        "risk_label": "No call published",
    },
    {
        "outcome_name": "Too-short advertisement period",
        "analysis_column": "tender_indicator_INTEGRITY_ADVERTISEMENT_PERIOD",
        "risk_label": "Too-short advertisement period",
    },
]


def load_analysis_columns() -> pd.DataFrame:
    """Load the minimum columns needed from the paper-compatible analysis layer."""

    partition_files = sorted(ANALYSIS_DIR.glob("contract_year=*/data.parquet"))
    if not partition_files:
        raise ValueError("The Mexico paper-compatible analysis layer does not exist yet.")

    needed_columns = ["treatcon"] + [spec["analysis_column"] for spec in OUTCOME_SPECS]
    frames = [pd.read_parquet(path, columns=needed_columns) for path in partition_files]
    return pd.concat(frames, ignore_index=True)


def summarize_outcome(df: pd.DataFrame, spec: dict[str, str]) -> dict[str, object]:
    """Summarize one supported outcome for affected and unaffected areas."""

    column = spec["analysis_column"]
    eligible = df[column].notna()
    risk_flag = df[column].eq(0)
    clean_flag = df[column].eq(100)

    affected = df["treatcon"].eq(1)
    unaffected = df["treatcon"].eq(0)

    affected_eligible = int((eligible & affected).sum())
    unaffected_eligible = int((eligible & unaffected).sum())

    affected_risk = int((risk_flag & affected).sum())
    unaffected_risk = int((risk_flag & unaffected).sum())

    affected_clean = int((clean_flag & affected).sum())
    unaffected_clean = int((clean_flag & unaffected).sum())

    return {
        "Outcome": spec["outcome_name"],
        "Risk definition": spec["risk_label"],
        "Eligible contracts in disaster-affected areas": affected_eligible,
        "Risk-flagged contracts in disaster-affected areas": affected_risk,
        "Clean contracts in disaster-affected areas": affected_clean,
        "Risk share in disaster-affected areas": affected_risk / affected_eligible
        if affected_eligible
        else pd.NA,
        "Eligible contracts in disaster-unaffected areas": unaffected_eligible,
        "Risk-flagged contracts in disaster-unaffected areas": unaffected_risk,
        "Clean contracts in disaster-unaffected areas": unaffected_clean,
        "Risk share in disaster-unaffected areas": unaffected_risk / unaffected_eligible
        if unaffected_eligible
        else pd.NA,
    }


def build_mexico_table3_outcomes() -> pd.DataFrame:
    """Build and write the supported-outcome composition table."""

    analysis = load_analysis_columns()
    rows = [summarize_outcome(analysis, spec) for spec in OUTCOME_SPECS]
    output = pd.DataFrame(rows)
    output.to_csv(OUTPUT_PATH, index=False)
    return output


def main() -> None:
    """CLI entrypoint."""

    table = build_mexico_table3_outcomes()
    print(table.to_string(index=False))


if __name__ == "__main__":
    main()
