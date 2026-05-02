"""Build a paper-like presentation version of the Mexico CUCOP Table 3."""

from __future__ import annotations

import pandas as pd

from src.paths import OUTPUTS_DIR

DETAIL_PATH = OUTPUTS_DIR / "table_3_mexico_cucop_composition.csv"
OUTPUT_PATH = OUTPUTS_DIR / "table_3_mexico_cucop_presentation.csv"

TOP_N = 6


def build_presentation_table() -> pd.DataFrame:
    """Collapse the detailed CUCOP table into top sectors, Other, Unknown, and Total."""

    detailed = pd.read_csv(DETAIL_PATH)

    excluded_codes = {"UNKNOWN", "COVERED", "TOTAL"}
    covered = detailed.loc[~detailed["concept_code"].isin(excluded_codes)].copy()
    covered = covered.sort_values("total_contracts", ascending=False, kind="stable")

    top = covered.head(TOP_N).copy()
    other = covered.iloc[TOP_N:].copy()
    unknown = detailed.loc[detailed["concept_code"].eq("UNKNOWN")].copy()
    total = detailed.loc[detailed["concept_code"].eq("TOTAL")].copy()

    rows: list[dict[str, object]] = []
    for _, row in top.iterrows():
        rows.append(
            {
                "Main sector of the product": f"{row['concept_code']} - {row['sector_name']}",
                "Number of contracts / Disaster-affected areas": int(
                    row["disaster_affected_areas"]
                ),
                "Number of contracts / Disaster-unaffected areas": int(
                    row["disaster_unaffected_areas"]
                ),
                "Total contracts": int(row["total_contracts"]),
                "Affected share within covered CUCOP sample": row["affected_share_of_covered"],
                "Unaffected share within covered CUCOP sample": row["unaffected_share_of_covered"],
                "Coverage status": "covered_sector",
            }
        )

    rows.append(
        {
            "Main sector of the product": "Other covered CUCOP sectors",
            "Number of contracts / Disaster-affected areas": int(
                other["disaster_affected_areas"].sum()
            ),
            "Number of contracts / Disaster-unaffected areas": int(
                other["disaster_unaffected_areas"].sum()
            ),
            "Total contracts": int(other["total_contracts"].sum()),
            "Affected share within covered CUCOP sample": float(
                other["affected_share_of_covered"].sum()
            ),
            "Unaffected share within covered CUCOP sample": float(
                other["unaffected_share_of_covered"].sum()
            ),
            "Coverage status": "covered_sector",
        }
    )

    if not unknown.empty:
        row = unknown.iloc[0]
        rows.append(
            {
                "Main sector of the product": "Unknown / no CUCOP sector",
                "Number of contracts / Disaster-affected areas": int(
                    row["disaster_affected_areas"]
                ),
                "Number of contracts / Disaster-unaffected areas": int(
                    row["disaster_unaffected_areas"]
                ),
                "Total contracts": int(row["total_contracts"]),
                "Affected share within covered CUCOP sample": pd.NA,
                "Unaffected share within covered CUCOP sample": pd.NA,
                "Coverage status": "not_covered",
            }
        )

    if not total.empty:
        row = total.iloc[0]
        rows.append(
            {
                "Main sector of the product": "Total",
                "Number of contracts / Disaster-affected areas": int(
                    row["disaster_affected_areas"]
                ),
                "Number of contracts / Disaster-unaffected areas": int(
                    row["disaster_unaffected_areas"]
                ),
                "Total contracts": int(row["total_contracts"]),
                "Affected share within covered CUCOP sample": pd.NA,
                "Unaffected share within covered CUCOP sample": pd.NA,
                "Coverage status": "all_rows",
            }
        )

    output = pd.DataFrame(rows)
    output.to_csv(OUTPUT_PATH, index=False)
    return output


def main() -> None:
    """CLI entrypoint."""

    table = build_presentation_table()
    print(table.to_string(index=False))


if __name__ == "__main__":
    main()
