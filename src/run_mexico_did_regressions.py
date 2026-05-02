"""Run Mexico DiD regressions with paper-style two-stage matching and geographic clustering."""

from __future__ import annotations

from pathlib import Path

import pandas as pd
import pyfixest as pf

from src.paths import OUTPUTS_DIR

WINDOW_INPUTS = {
    "oneyear": OUTPUTS_DIR / "mexico_did_oneyear.parquet",
    "threeyear": OUTPUTS_DIR / "mexico_did_threeyear.parquet",
}

RESULTS_PATH = OUTPUTS_DIR / "mexico_did_regression_results.csv"
MODEL_SUMMARY_DIR = OUTPUTS_DIR / "mexico_did_model_summaries"

OUTCOME_SPECS = [
    {
        "outcome": "procedureintegrity",
        "label": "Procedure integrity risk",
        "mean_column": "meanprocedureintegrity",
    },
    {
        "outcome": "callintegrity",
        "label": "Call-for-tender publication risk",
        "mean_column": "meancallintegrity",
    },
    {
        "outcome": "advertintegrity",
        "label": "Advertisement-period risk",
        "mean_column": "meanadvertintegrity",
    },
]


def quantile_bin(series: pd.Series, q: int = 5) -> pd.Series:
    """Create stable quantile bins, falling back gracefully when variation is limited."""

    non_missing = series.dropna()
    if non_missing.nunique() <= 1:
        return pd.Series("all", index=series.index, dtype="string")

    bins = min(q, int(non_missing.nunique()))
    categorized = pd.qcut(non_missing, q=bins, duplicates="drop")
    labels = categorized.astype("string")
    output = pd.Series(pd.NA, index=series.index, dtype="string")
    output.loc[non_missing.index] = labels
    return output.fillna("missing")


def prepare_sample(df: pd.DataFrame, outcome: str, mean_column: str) -> pd.DataFrame:
    """Prepare one regression sample with consistent controls and a geographic cluster."""

    sample = df.copy()
    sample["buyer_type_reg"] = sample["buyer_buyerType"].astype("string").fillna("UNKNOWN")
    sample["sector_reg"] = sample["main_sector_code"].astype("string").fillna("UNKNOWN")
    sample["event_reg"] = sample["event_disnumber"].astype("string")
    sample["cluster_geo"] = sample["buyer_geo_proxy_cluster"].astype("string")
    sample["cluster_geo"] = sample["cluster_geo"].fillna(sample["buyer_nuts"].astype("string"))
    sample["cluster_geo"] = sample["cluster_geo"].fillna("UNKNOWN")

    required = [
        outcome,
        mean_column,
        "loc",
        "timing",
        "event_reg",
        "contract_year_event",
        "contract_month",
        "buyer_type_reg",
        "sector_reg",
        "log_contractvalue",
        "cluster_geo",
    ]
    sample = sample.dropna(subset=required).copy()
    sample["loc"] = sample["loc"].astype(int)
    sample["timing"] = sample["timing"].astype(int)
    sample["contract_year_event"] = sample["contract_year_event"].astype(int)
    sample["contract_month"] = sample["contract_month"].astype(int)
    sample[outcome] = sample[outcome].astype(float)
    sample[mean_column] = sample[mean_column].astype(float)
    sample["log_contractvalue"] = sample["log_contractvalue"].astype(float)
    return sample.reset_index(drop=True)


def assign_cem_weights(
    df: pd.DataFrame,
    treatment_column: str,
    mean_column: str,
    weight_column: str,
) -> pd.DataFrame:
    """Approximate CEM weights by exact matching on discrete covariates and coarsening continuous ones."""

    work = df.copy()
    helper_columns = ["cem_log_bin", "cem_mean_bin", "stratum", "n0", "n1", weight_column]
    existing_helpers = [column for column in helper_columns if column in work.columns]
    if existing_helpers:
        work = work.drop(columns=existing_helpers)
    if work[treatment_column].nunique() < 2:
        return work.iloc[0:0].copy()

    work["cem_log_bin"] = quantile_bin(work["log_contractvalue"])
    work["cem_mean_bin"] = quantile_bin(work[mean_column])
    work["stratum"] = (
        work["buyer_type_reg"]
        + "|"
        + work["sector_reg"]
        + "|m"
        + work["contract_month"].astype(str)
        + "|v"
        + work["cem_log_bin"].astype(str)
        + "|o"
        + work["cem_mean_bin"].astype(str)
    )

    counts = (
        work.groupby(["stratum", treatment_column], dropna=False)
        .size()
        .unstack(fill_value=0)
    )
    for level in [0, 1]:
        if level not in counts.columns:
            counts[level] = 0
    counts = counts.rename(columns={0: "n0", 1: "n1"})
    matched = counts[(counts["n0"] > 0) & (counts["n1"] > 0)].copy()
    if matched.empty:
        return work.iloc[0:0].copy()

    work = work[work["stratum"].isin(matched.index)].copy()
    work = work.merge(matched[["n0", "n1"]], left_on="stratum", right_index=True, how="left")
    work[weight_column] = 1.0
    control_mask = work[treatment_column].eq(0)
    work.loc[control_mask, weight_column] = (
        work.loc[control_mask, "n1"] / work.loc[control_mask, "n0"]
    ).astype(float)
    return work


def build_matched_sample(df: pd.DataFrame, mean_column: str) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Replicate the paper's sequence: timing match in treated sample, then loc match in pre and post."""

    matched_events: list[pd.DataFrame] = []
    event_audit_rows: list[dict[str, object]] = []

    for event_reg, event_df in df.groupby("event_reg", sort=False):
        treated = event_df[event_df["loc"].eq(1)].copy()
        controls = event_df[event_df["loc"].eq(0)].copy()
        if treated.empty or controls.empty:
            continue

        treated_timing_matched = assign_cem_weights(
            treated,
            treatment_column="timing",
            mean_column=mean_column,
            weight_column="timing_match_weight",
        )
        if treated_timing_matched.empty:
            continue

        event_parts: list[pd.DataFrame] = []
        for timing_value in [0, 1]:
            treated_slice = treated_timing_matched[treated_timing_matched["timing"].eq(timing_value)].copy()
            control_slice = controls[controls["timing"].eq(timing_value)].copy()
            if treated_slice.empty or control_slice.empty:
                continue

            combined = pd.concat([control_slice, treated_slice], ignore_index=True, sort=False)
            combined["loc"] = combined["loc"].astype(int)
            loc_matched = assign_cem_weights(
                combined,
                treatment_column="loc",
                mean_column=mean_column,
                weight_column="aftermatchweight",
            )
            if loc_matched.empty:
                continue

            loc_matched["event_reg"] = event_reg
            loc_matched["match_stage"] = "post" if timing_value == 1 else "pre"
            event_parts.append(loc_matched)

            event_audit_rows.append(
                {
                    "event_reg": event_reg,
                    "timing": timing_value,
                    "treated_rows_before_timing_match": int(len(treated[treated["timing"].eq(timing_value)])),
                    "treated_rows_after_timing_match": int(len(treated_slice)),
                    "control_rows_before_loc_match": int(len(control_slice)),
                    "matched_rows_after_loc_match": int(len(loc_matched)),
                    "matched_treated_rows": int(loc_matched["loc"].eq(1).sum()),
                    "matched_control_rows": int(loc_matched["loc"].eq(0).sum()),
                }
            )

        if event_parts:
            matched_events.append(pd.concat(event_parts, ignore_index=True, sort=False))

    if not matched_events:
        raise ValueError("No matched event samples were found for the requested regression sample.")

    matched = pd.concat(matched_events, ignore_index=True, sort=False)
    audit = pd.DataFrame(event_audit_rows)
    return matched, audit


def fit_one_model(df: pd.DataFrame, outcome: str):
    """Fit one weighted linear DiD model with absorbed fixed effects and geographic clustering."""

    formula = (
        f"{outcome} ~ loc * timing + log_contractvalue | "
        "event_reg + contract_year_event + contract_month + buyer_type_reg + sector_reg"
    )
    return pf.feols(
        formula,
        data=df,
        vcov={"CRV1": "cluster_geo"},
        weights="aftermatchweight",
    )


def tidy_result(
    window: str,
    label: str,
    outcome: str,
    sample: pd.DataFrame,
    matched: pd.DataFrame,
    match_audit: pd.DataFrame,
    model,
) -> dict[str, object]:
    """Extract the main DiD estimate and sample metadata."""

    term = "loc:timing"
    return {
        "window": window,
        "outcome": outcome,
        "outcome_label": label,
        "term": term,
        "coefficient": float(model.coef()[term]),
        "std_error": float(model.se()[term]),
        "t_value": float(model.tstat()[term]),
        "p_value": float(model.pvalue()[term]),
        "conf_low_95": float(model.confint().loc[term, "2.5%"]),
        "conf_high_95": float(model.confint().loc[term, "97.5%"]),
        "n_obs": int(model._N),
        "n_clusters": int(matched["cluster_geo"].nunique()),
        "r_squared": float(model._r2),
        "mean_outcome": float(matched[outcome].mean()),
        "treated_post_rows": int(matched["loc"].eq(1).mul(matched["timing"].eq(1)).sum()),
        "treated_pre_rows": int(matched["loc"].eq(1).mul(matched["timing"].eq(0)).sum()),
        "control_post_rows": int(matched["loc"].eq(0).mul(matched["timing"].eq(1)).sum()),
        "control_pre_rows": int(matched["loc"].eq(0).mul(matched["timing"].eq(0)).sum()),
        "matched_rows": int(len(matched)),
        "matched_share_of_prepared_sample": float(len(matched) / len(sample)),
        "total_match_weight": float(matched["aftermatchweight"].sum()),
        "events_with_matches": int(match_audit["event_reg"].nunique()),
    }


def write_model_summary(
    window: str,
    outcome: str,
    model,
    matched: pd.DataFrame,
    match_audit: pd.DataFrame,
) -> None:
    """Write a compact text summary for one fitted model."""

    MODEL_SUMMARY_DIR.mkdir(parents=True, exist_ok=True)
    target = MODEL_SUMMARY_DIR / f"{window}_{outcome}.txt"
    parts = [
        f"window={window}",
        f"outcome={outcome}",
        f"n_obs={int(model._N)}",
        f"n_geo_clusters={matched['cluster_geo'].nunique()}",
        f"matched_rows={len(matched)}",
        f"events_with_matches={match_audit['event_reg'].nunique()}",
        "",
        "match_audit",
        match_audit.to_string(index=False),
        "",
        "coefficients",
        model.coef().to_string(),
        "",
        "std_errors",
        model.se().to_string(),
        "",
        "confidence_intervals",
        model.confint().to_string(),
    ]
    target.write_text("\n".join(parts))


def run_mexico_did_regressions() -> pd.DataFrame:
    """Run the DiD regressions with paper-style matching and geographic clustering."""

    MODEL_SUMMARY_DIR.mkdir(parents=True, exist_ok=True)
    rows: list[dict[str, object]] = []

    for window, path in WINDOW_INPUTS.items():
        if not path.exists():
            raise ValueError(f"Missing DiD sample: {path}")
        window_df = pd.read_parquet(path)

        for spec in OUTCOME_SPECS:
            outcome = spec["outcome"]
            sample = prepare_sample(window_df, outcome, spec["mean_column"])
            if sample.empty:
                raise ValueError(f"Regression sample is empty for {window} / {outcome}.")
            matched, match_audit = build_matched_sample(sample, spec["mean_column"])
            model = fit_one_model(matched, outcome)
            rows.append(tidy_result(window, spec["label"], outcome, sample, matched, match_audit, model))
            write_model_summary(window, outcome, model, matched, match_audit)

    results = pd.DataFrame(rows)
    results.to_csv(RESULTS_PATH, index=False)
    return results


def main() -> None:
    """CLI entrypoint."""

    results = run_mexico_did_regressions()
    print(results.to_string(index=False))


if __name__ == "__main__":
    main()
