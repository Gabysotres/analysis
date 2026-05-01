"""Utilities for selecting viable earthquake events for later analysis."""

from __future__ import annotations

import json
import unicodedata
from typing import Iterable

import pandas as pd

STATE_NAME_MAP = {
    "baja california": "Baja California",
    "chiapas": "Chiapas",
    "colima": "Colima",
    "distrito federal": "Distrito Federal",
    "guerrero": "Guerrero",
    "jalisco": "Jalisco",
    "mexico": "Mexico",
    "michoacan": "Michoacan",
    "morelos": "Morelos",
    "oaxaca": "Oaxaca",
    "puebla": "Puebla",
    "tabasco": "Tabasco",
}


def filter_mexico_earthquakes(df: pd.DataFrame) -> pd.DataFrame:
    """Return only Mexico earthquake rows from the EM-DAT workbook."""

    filtered = df.loc[
        (df["Country"] == "Mexico") & (df["Disaster Type"] == "Earthquake")
    ].copy()
    return filtered.sort_values(["Start Year", "Start Month", "Start Day", "DisNo."])


def explode_earthquake_states(df: pd.DataFrame) -> pd.DataFrame:
    """Expand each earthquake into state-level rows using geographic metadata."""

    rows = []
    for _, row in df.iterrows():
        event_date = pd.to_datetime(
            {
                "year": [row["Start Year"]],
                "month": [row["Start Month"] if pd.notna(row["Start Month"]) else 1],
                "day": [row["Start Day"] if pd.notna(row["Start Day"]) else 1],
            },
            errors="coerce",
        )[0]

        states = _extract_states(row)
        base_row = {
            "disno": row["DisNo."],
            "event_name": row["Event Name"],
            "country": row["Country"],
            "disaster_type": row["Disaster Type"],
            "disaster_subtype": row["Disaster Subtype"],
            "event_date": event_date,
            "start_year": row["Start Year"],
            "start_month": row["Start Month"],
            "start_day": row["Start Day"],
            "location": row["Location"],
            "admin_units": row["Admin Units"],
            "gadm_admin_units": row["GADM Admin Units"],
        }

        if not states:
            rows.append({**base_row, "state": pd.NA})
            continue

        for state in states:
            rows.append({**base_row, "state": state})

    state_events = pd.DataFrame(rows)
    return state_events.sort_values(["state", "event_date", "disno"], na_position="last")


def select_viable_earthquakes(
    state_events: pd.DataFrame,
    *,
    pre_years: int,
    post_years: int,
    start_bound: str | pd.Timestamp,
    end_bound: str | pd.Timestamp,
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Split state-level earthquakes into viable and non-viable samples."""

    start_bound = pd.Timestamp(start_bound)
    end_bound = pd.Timestamp(end_bound)
    horizon_name = _horizon_name(post_years)
    evaluations = []

    missing_state = state_events[state_events["state"].isna()].copy()
    for _, row in missing_state.iterrows():
        evaluations.append(
            _build_result_row(
                row,
                horizon_name=horizon_name,
                viability_status="non_viable",
                exclusion_reason="missing_state_mapping",
                pre_years=pre_years,
                post_years=post_years,
            )
        )

    valid_state_events = state_events[state_events["state"].notna()].copy()
    for state, group in valid_state_events.groupby("state", sort=True):
        viable_found = False
        ordered = group.sort_values(["event_date", "disno"]).reset_index(drop=True)

        for index, row in ordered.iterrows():
            window_start = row["event_date"] - pd.DateOffset(years=pre_years)
            window_end = row["event_date"] + pd.DateOffset(years=post_years)
            later_events = ordered.iloc[index + 1 :]
            has_post_window_overlap = later_events["event_date"].le(window_end).any()

            if window_start < start_bound:
                status = "non_viable"
                reason = "insufficient_pre_period"
            elif window_end > end_bound:
                status = "non_viable"
                reason = "insufficient_post_period"
            elif has_post_window_overlap:
                status = "non_viable"
                reason = "another_earthquake_in_post_period"
            elif viable_found:
                status = "non_viable"
                reason = "later_than_first_eligible_earthquake_in_state"
            else:
                status = "viable"
                reason = pd.NA
                viable_found = True

            evaluations.append(
                _build_result_row(
                    row,
                    horizon_name=horizon_name,
                    viability_status=status,
                    exclusion_reason=reason,
                    pre_years=pre_years,
                    post_years=post_years,
                    window_start=window_start,
                    window_end=window_end,
                )
            )

    result = pd.DataFrame(evaluations).sort_values(
        ["analysis_horizon", "state", "event_date", "disno"],
        na_position="last",
    )
    viable = result[result["viability_status"] == "viable"].reset_index(drop=True)
    non_viable = result[result["viability_status"] == "non_viable"].reset_index(drop=True)
    return viable, non_viable


def _build_result_row(
    row: pd.Series,
    *,
    horizon_name: str,
    viability_status: str,
    exclusion_reason: str | pd._libs.missing.NAType,
    pre_years: int,
    post_years: int,
    window_start: pd.Timestamp | pd.NaT = pd.NaT,
    window_end: pd.Timestamp | pd.NaT = pd.NaT,
) -> dict:
    return {
        "state": row.get("state", pd.NA),
        "disno": row["disno"],
        "event_date": row["event_date"],
        "location": row["location"],
        "analysis_horizon": horizon_name,
        "viability_status": viability_status,
        "exclusion_reason": exclusion_reason,
        "window_start": window_start,
        "window_end": window_end,
        "pre_years": pre_years,
        "post_years": post_years,
    }


def _extract_states(row: pd.Series) -> list[str]:
    states = set()
    for column in ("GADM Admin Units", "Admin Units"):
        states.update(_extract_states_from_json(row.get(column)))
    return sorted(states)


def _extract_states_from_json(raw_value: object) -> set[str]:
    if not isinstance(raw_value, str) or not raw_value.strip().startswith("["):
        return set()

    try:
        items = json.loads(raw_value)
    except json.JSONDecodeError:
        return set()

    names = set()
    for item in items:
        if not isinstance(item, dict):
            continue
        for key in ("name_1", "adm1_name"):
            value = item.get(key)
            if value:
                names.add(_normalize_state_name(value))
    return names


def _normalize_state_name(value: str) -> str:
    normalized = unicodedata.normalize("NFKD", value)
    ascii_text = "".join(char for char in normalized if not unicodedata.combining(char))
    key = ascii_text.strip().lower()
    return STATE_NAME_MAP.get(key, value.strip())


def _horizon_name(post_years: int) -> str:
    if post_years == 1:
        return "short"
    if post_years == 3:
        return "medium"
    return f"post_{post_years}y"
