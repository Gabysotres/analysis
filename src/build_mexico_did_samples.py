"""Build regression-ready Mexico DiD samples for one-year and three-year windows."""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd

from src.build_mexico_table3_cucop import classify_contracts
from src.paths import OUTPUTS_DIR

ANALYSIS_DIR = OUTPUTS_DIR / "mexico_paper_analysis_2010_2023"
CONTRACT_MASTER_DIR = OUTPUTS_DIR / "contracts_master_2010_2023"
DISASTER_CATALOG_PATH = OUTPUTS_DIR / "mexico_disaster_catalog_common.csv"

ONE_YEAR_PATH = OUTPUTS_DIR / "mexico_did_oneyear.parquet"
THREE_YEAR_PATH = OUTPUTS_DIR / "mexico_did_threeyear.parquet"
AUDIT_PATH = OUTPUTS_DIR / "mexico_did_sample_audit.csv"

OUTCOME_SPECS = [
    {
        "indicator_column": "tender_indicator_INTEGRITY_PROCEDURE_TYPE",
        "risk_column": "procedureintegrity",
        "mean_column": "meanprocedureintegrity",
    },
    {
        "indicator_column": "tender_indicator_INTEGRITY_CALL_FOR_TENDER_PUBLICATION",
        "risk_column": "callintegrity",
        "mean_column": "meancallintegrity",
    },
    {
        "indicator_column": "tender_indicator_INTEGRITY_ADVERTISEMENT_PERIOD",
        "risk_column": "advertintegrity",
        "mean_column": "meanadvertintegrity",
    },
]

WINDOW_SPECS = [
    {"label": "oneyear", "years_before": 1, "years_after": 1, "output_path": ONE_YEAR_PATH},
    {"label": "threeyear", "years_before": 3, "years_after": 3, "output_path": THREE_YEAR_PATH},
]


def load_aligned_base() -> pd.DataFrame:
    """Load the aligned analysis and contract-master columns needed for DiD preprocessing."""

    analysis_files = sorted(ANALYSIS_DIR.glob("contract_year=*/data.parquet"))
    if not analysis_files:
        raise ValueError("The Mexico paper-compatible analysis layer does not exist yet.")

    analysis_columns = [
        "tender_id",
        "buyer_id",
        "buyer_name",
        "buyer_buyerType",
        "buyer_nuts",
        "buyer_geo_proxy_state",
        "buyer_geo_proxy_source",
        "buyer_geo_proxy_quality",
        "buyer_geo_proxy_cluster",
        "tender_addressOfImplementation_nuts",
        "tender_supplyType",
        "tender_procedureType",
        "tender_publications_firstCallForTenderDate",
        "tender_publications_firstdContractAwardDate",
        "treatcon",
        "disnumber",
        "treatment_anchor_at",
        "disaster_event_date",
        "emdat_disno",
        "contract_year",
        "cucop_code",
        "normalized_state",
        "tender_finalPrice_MXN",
        "tender_estimatedPrice_MXN",
        "tender_indicator_INTEGRITY_PROCEDURE_TYPE",
        "tender_indicator_INTEGRITY_CALL_FOR_TENDER_PUBLICATION",
        "tender_indicator_INTEGRITY_ADVERTISEMENT_PERIOD",
    ]
    master_columns = ["contract_title", "contract_description"]

    frames: list[pd.DataFrame] = []
    for analysis_path in analysis_files:
        year_partition = analysis_path.parent.name
        master_path = CONTRACT_MASTER_DIR / year_partition / "data.parquet"
        if not master_path.exists():
            raise ValueError(f"Missing contract master partition for {year_partition}.")

        analysis = pd.read_parquet(analysis_path, columns=analysis_columns)
        master = pd.read_parquet(master_path, columns=master_columns)
        if len(analysis) != len(master):
            raise ValueError(f"Partition row mismatch for {year_partition}.")

        frames.append(
            pd.concat(
                [
                    analysis.reset_index(drop=True),
                    master.reset_index(drop=True),
                ],
                axis=1,
            )
        )

    return pd.concat(frames, ignore_index=True)


def enrich_common_fields(df: pd.DataFrame) -> pd.DataFrame:
    """Add dates, values, outcomes, and sector controls shared across all events."""

    enriched = df.copy()
    enriched["buyer_name"] = enriched["buyer_name"].astype("string").str.strip().str.lower()
    enriched["contract_date"] = pd.to_datetime(enriched["treatment_anchor_at"], errors="coerce")
    enriched["contract_year_event"] = enriched["contract_date"].dt.year.astype("Int64")
    enriched["contract_month"] = enriched["contract_date"].dt.month.astype("Int64")
    enriched["contract_day"] = enriched["contract_date"].dt.day.astype("Int64")

    contract_value = enriched["tender_finalPrice_MXN"].where(
        enriched["tender_finalPrice_MXN"].notna(), enriched["tender_estimatedPrice_MXN"]
    )
    enriched["contract_value_mxn"] = contract_value.astype("Float64")
    enriched["log_contractvalue"] = pd.Series(pd.NA, index=enriched.index, dtype="Float64")
    positive_value = enriched["contract_value_mxn"].gt(0)
    enriched.loc[positive_value, "log_contractvalue"] = (
        enriched.loc[positive_value, "contract_value_mxn"].astype(float).map(np.log)
    )

    for spec in OUTCOME_SPECS:
        indicator = enriched[spec["indicator_column"]]
        risk = pd.Series(pd.NA, index=enriched.index, dtype="Int8")
        risk.loc[indicator.eq(0)] = 1
        risk.loc[indicator.eq(100)] = 0
        enriched[spec["risk_column"]] = risk

    sector_input = enriched[["treatcon", "cucop_code", "contract_title", "contract_description"]]
    sector_classified = classify_contracts(sector_input)
    enriched["main_sector_code"] = sector_classified["concept_code"].astype("string")
    enriched["main_sector_name"] = sector_classified["sector_name"].astype("string")
    enriched.loc[enriched["main_sector_code"].eq("UNKNOWN"), ["main_sector_code", "main_sector_name"]] = pd.NA

    return enriched


def keep_balanced_buyers(group: pd.DataFrame) -> pd.DataFrame:
    """Keep only buyers that appear in both pre and post periods within one loc group."""

    pre_buyers = set(group.loc[group["timing"].eq(0), "buyer_name"].dropna().unique().tolist())
    post_buyers = set(group.loc[group["timing"].eq(1), "buyer_name"].dropna().unique().tolist())
    common_buyers = pre_buyers & post_buyers
    if not common_buyers:
        return group.iloc[0:0].copy()
    return group[group["buyer_name"].isin(common_buyers)].copy()


def attach_pre_means(group: pd.DataFrame) -> pd.DataFrame:
    """Attach buyer-level pre-period means for each supported outcome."""

    pre_period = group[group["timing"].eq(0)]
    result = group.copy()
    for spec in OUTCOME_SPECS:
        means = pre_period.groupby("buyer_name")[spec["risk_column"]].mean()
        result[spec["mean_column"]] = result["buyer_name"].map(means).astype("Float64")
    return result


def build_event_stack(base: pd.DataFrame, catalog: pd.DataFrame) -> pd.DataFrame:
    """Build the event-stacked DiD base sample before window filtering."""

    event_frames: list[pd.DataFrame] = []
    for _, event in catalog.iterrows():
        disnumber = event["disnumber"]
        event_date = pd.to_datetime(event["event_date"])
        event_disno = event["disno"]

        event_df = base[
            base["contract_date"].notna()
            & (base["disnumber"].eq(disnumber) | base["treatcon"].eq(0))
        ].copy()
        if event_df.empty:
            continue

        event_df["event_disnumber"] = disnumber
        event_df["event_disno"] = event_disno
        event_df["event_date"] = event_date
        event_df["event_year"] = int(event_date.year)
        event_df["loc"] = pd.Series(0, index=event_df.index, dtype="Int8")
        event_df.loc[event_df["disnumber"].eq(disnumber), "loc"] = 1
        event_df["timing"] = pd.Series(0, index=event_df.index, dtype="Int8")
        event_df.loc[event_df["contract_date"].ge(event_date), "timing"] = 1
        event_df["days_from_disaster"] = (
            event_df["contract_date"].dt.normalize() - event_date.normalize()
        ).dt.days.astype("Int64")

        balanced_parts = []
        for loc_value in [0, 1]:
            loc_group = event_df[event_df["loc"].eq(loc_value)].copy()
            if loc_group.empty:
                continue
            loc_group = keep_balanced_buyers(loc_group)
            if loc_group.empty:
                continue
            balanced_parts.append(attach_pre_means(loc_group))

        if not balanced_parts:
            continue

        event_frames.append(pd.concat(balanced_parts, ignore_index=True))

    if not event_frames:
        raise ValueError("No event-specific DiD sample could be built from the Mexico analysis layer.")

    stacked = pd.concat(event_frames, ignore_index=True)
    stacked["loc_timing"] = (stacked["loc"] * stacked["timing"]).astype("Int8")
    return stacked


def filter_window(df: pd.DataFrame, years_before: int, years_after: int) -> pd.DataFrame:
    """Filter a stacked event sample to the requested calendar-year window."""

    lower = df["event_year"] - years_before
    upper = df["event_year"] + years_after
    in_window = df["contract_year_event"].ge(lower) & df["contract_year_event"].le(upper)
    return df.loc[in_window].copy()


def build_audit(window_label: str, df: pd.DataFrame) -> pd.DataFrame:
    """Summarize the regression-ready sample by event, loc, and timing."""

    grouped = (
        df.groupby(["event_disnumber", "event_disno", "event_date", "loc", "timing"], dropna=False)
        .agg(
            rows=("tender_id", "size"),
            unique_buyers=("buyer_name", "nunique"),
            procedure_non_missing=("procedureintegrity", lambda s: int(s.notna().sum())),
            call_non_missing=("callintegrity", lambda s: int(s.notna().sum())),
            advert_non_missing=("advertintegrity", lambda s: int(s.notna().sum())),
        )
        .reset_index()
    )
    grouped.insert(0, "window", window_label)
    return grouped


def validate_window(df: pd.DataFrame, years_before: int, years_after: int) -> None:
    """Validate basic invariants for a regression-ready DiD sample."""

    if df.empty:
        raise ValueError("A requested DiD window is empty.")

    if not set(df["loc"].dropna().astype(int).unique().tolist()).issubset({0, 1}):
        raise ValueError("loc must be binary in the DiD sample.")
    if not set(df["timing"].dropna().astype(int).unique().tolist()).issubset({0, 1}):
        raise ValueError("timing must be binary in the DiD sample.")

    treated_ok = df.loc[df["loc"].eq(1), "disnumber"].eq(df.loc[df["loc"].eq(1), "event_disnumber"])
    if not treated_ok.all():
        raise ValueError("loc == 1 rows must belong to the corresponding event_disnumber.")
    untreated_ok = df.loc[df["loc"].eq(0), "treatcon"].eq(0)
    if not untreated_ok.all():
        raise ValueError("loc == 0 rows must come from treatcon == 0 controls.")

    lower = df["event_year"] - years_before
    upper = df["event_year"] + years_after
    in_window = df["contract_year_event"].ge(lower) & df["contract_year_event"].le(upper)
    if not in_window.all():
        raise ValueError("A DiD sample row falls outside its requested year window.")


def build_mexico_did_samples() -> dict[str, object]:
    """Build the one-year and three-year Mexico DiD samples and their audit."""

    base = enrich_common_fields(load_aligned_base())
    catalog = pd.read_csv(DISASTER_CATALOG_PATH, parse_dates=["event_date"])
    stacked = build_event_stack(base, catalog)

    audit_frames: list[pd.DataFrame] = []
    summary: dict[str, object] = {}

    for spec in WINDOW_SPECS:
        window_df = filter_window(stacked, spec["years_before"], spec["years_after"])
        validate_window(window_df, spec["years_before"], spec["years_after"])
        window_df.to_parquet(spec["output_path"], index=False)
        audit_frames.append(build_audit(spec["label"], window_df))
        summary[f"{spec['label']}_rows"] = int(len(window_df))
        summary[f"{spec['label']}_buyers"] = int(window_df["buyer_name"].nunique())

    audit = pd.concat(audit_frames, ignore_index=True)
    audit.to_csv(AUDIT_PATH, index=False)

    summary["events"] = int(stacked["event_disnumber"].nunique())
    summary["audit_rows"] = int(len(audit))
    return summary


def main() -> None:
    """CLI entrypoint."""

    summary = build_mexico_did_samples()
    print("Built Mexico DiD samples successfully.")
    for key, value in summary.items():
        print(f"{key}: {value}")


if __name__ == "__main__":
    main()
