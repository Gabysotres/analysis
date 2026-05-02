"""Build a paper-compatible Mexico analysis layer for Table 1."""

from __future__ import annotations

import re

import pandas as pd

from src.mexico_states import normalize_mexico_state_name, normalize_state_key
from src.paths import CONTRACTS_DIR, OUTPUTS_DIR

CONTRACT_MASTER_DIR = OUTPUTS_DIR / "contracts_master_2010_2023"
SHORT_VIABLE_PATH = OUTPUTS_DIR / "viable_earthquakes_short.csv"
MEDIUM_VIABLE_PATH = OUTPUTS_DIR / "viable_earthquakes_medium.csv"

ANALYSIS_OUTPUT_DIR = OUTPUTS_DIR / "mexico_paper_analysis_2010_2023"
DISASTER_CATALOG_PATH = OUTPUTS_DIR / "mexico_disaster_catalog_common.csv"
TABLE1_PATH = OUTPUTS_DIR / "table_1_mexico_contract_counts.csv"
COLUMN_STATUS_PATH = OUTPUTS_DIR / "mexico_paper_column_status.csv"

PAPER_COLUMNS = [
    "tender_id",
    "tender_size",
    "tender_supplyType",
    "tender_procedureType",
    "tender_addressOfImplementation_nuts",
    "tender_bidDeadline",
    "tender_publications_firstCallForTenderDate",
    "tender_publications_lastCallForTenderDate",
    "tender_publications_firstdContractAwardDate",
    "buyer_buyerType",
    "buyer_nuts",
    "buyer_city",
    "tender_mainCpv",
    "lot_bidsCount",
    "tender_estimatedPrice_EUR",
    "tender_finalPrice_EUR",
    "buyer_id",
    "buyer_name",
    "tender_indicator_INTEGRITY_SINGLE_BID",
    "tender_indicator_INTEGRITY_CALL_FOR_TENDER_PUBLICATION",
    "tender_indicator_INTEGRITY_ADVERTISEMENT_PERIOD",
    "tender_indicator_INTEGRITY_PROCEDURE_TYPE",
    "tender_indicator_INTEGRITY_TAX_HAVEN",
    "treatcon",
    "disnumber",
]

COMPANION_COLUMNS = [
    "source_file",
    "source_schema",
    "source_contract_year",
    "contract_year",
    "normalized_state",
    "buyer_geo_proxy_state",
    "buyer_geo_proxy_source",
    "buyer_geo_proxy_quality",
    "buyer_geo_proxy_cluster",
    "treatment_anchor_at",
    "disaster_event_date",
    "emdat_disno",
    "cucop_code",
    "tender_finalPrice_MXN",
    "tender_estimatedPrice_MXN",
    "tender_price_currency",
]

ALL_OUTPUT_COLUMNS = PAPER_COLUMNS + COMPANION_COLUMNS

RISK_LOW_VALUE = 100
RISK_HIGH_VALUE = 0
ADVERTISEMENT_THRESHOLD_DAYS = 48

MEXICO_STATE_TO_CODE = {
    "Aguascalientes": "MX-AGU",
    "Baja California": "MX-BCN",
    "Baja California Sur": "MX-BCS",
    "Campeche": "MX-CAM",
    "Chiapas": "MX-CHP",
    "Chihuahua": "MX-CHH",
    "Coahuila": "MX-COA",
    "Colima": "MX-COL",
    "Distrito Federal": "MX-CMX",
    "Durango": "MX-DUR",
    "Guanajuato": "MX-GUA",
    "Guerrero": "MX-GRO",
    "Hidalgo": "MX-HID",
    "Jalisco": "MX-JAL",
    "Mexico": "MX-MEX",
    "Michoacan": "MX-MIC",
    "Morelos": "MX-MOR",
    "Nayarit": "MX-NAY",
    "Nuevo Leon": "MX-NLE",
    "Oaxaca": "MX-OAX",
    "Puebla": "MX-PUE",
    "Queretaro": "MX-QUE",
    "Quintana Roo": "MX-ROO",
    "San Luis Potosi": "MX-SLP",
    "Sinaloa": "MX-SIN",
    "Sonora": "MX-SON",
    "Tabasco": "MX-TAB",
    "Tamaulipas": "MX-TAM",
    "Tlaxcala": "MX-TLA",
    "Veracruz": "MX-VER",
    "Yucatan": "MX-YUC",
    "Zacatecas": "MX-ZAC",
}

PAPER_COLUMN_SPECS = [
    {
        "paper_column": "tender_id",
        "status": "direct",
        "source_columns": "contract_id",
        "notes": "Direct rename from the harmonized contract identifier.",
    },
    {
        "paper_column": "tender_size",
        "status": "unavailable",
        "source_columns": "",
        "notes": "The uploaded Mexico contract files do not carry an above/below threshold field.",
    },
    {
        "paper_column": "tender_supplyType",
        "status": "derived",
        "source_columns": "procurement_type",
        "notes": "Mapped to the paper taxonomy SUPPLIES, SERVICES, WORKS, and OTHER.",
    },
    {
        "paper_column": "tender_procedureType",
        "status": "derived",
        "source_columns": "procedure_family",
        "notes": "Mapped to OPEN, RESTRICTED, NEGOTIATED_WITHOUT_PUBLICATION, and OTHER.",
    },
    {
        "paper_column": "tender_addressOfImplementation_nuts",
        "status": "derived",
        "source_columns": "normalized_state",
        "notes": "Mexico state mapped to a fixed ISO-like state code.",
    },
    {
        "paper_column": "tender_bidDeadline",
        "status": "derived",
        "source_columns": "advert_end_at,contract_opening_at,expediente_deadline_at",
        "notes": "Best-available deadline using the agreed fallback order.",
    },
    {
        "paper_column": "tender_publications_firstCallForTenderDate",
        "status": "direct",
        "source_columns": "call_publication_at",
        "notes": "Direct rename from the contract master call publication field.",
    },
    {
        "paper_column": "tender_publications_lastCallForTenderDate",
        "status": "proxy",
        "source_columns": "call_publication_at",
        "notes": "The raw Mexico files do not expose a separate last call date, so the first call date is reused.",
    },
    {
        "paper_column": "tender_publications_firstdContractAwardDate",
        "status": "direct",
        "source_columns": "award_at",
        "notes": "Direct rename from the contract master award date.",
    },
    {
        "paper_column": "buyer_buyerType",
        "status": "proxy",
        "source_columns": "government_order,institution_type",
        "notes": "Mapped from Mexico government order and entity type into the paper taxonomy.",
    },
    {
        "paper_column": "buyer_nuts",
        "status": "proxy",
        "source_columns": "Clave de la UC,Nombre de la UC,Entidad federativa",
        "notes": "Proxy state code inferred from expediente UC-state mappings and explicit buyer-name geography where available.",
    },
    {
        "paper_column": "buyer_city",
        "status": "unavailable",
        "source_columns": "",
        "notes": "The uploaded Mexico files do not carry a clean buyer-city field across years.",
    },
    {
        "paper_column": "tender_mainCpv",
        "status": "unavailable",
        "source_columns": "",
        "notes": "Mexico uses CUCOP rather than CPV; the CUCOP code is kept as a companion field instead.",
    },
    {
        "paper_column": "lot_bidsCount",
        "status": "unavailable",
        "source_columns": "",
        "notes": "Bidder counts are not available in the uploaded structured Mexico files.",
    },
    {
        "paper_column": "tender_estimatedPrice_EUR",
        "status": "unavailable",
        "source_columns": "",
        "notes": "MXN amounts are retained in companion fields rather than mislabeled as EUR.",
    },
    {
        "paper_column": "tender_finalPrice_EUR",
        "status": "unavailable",
        "source_columns": "",
        "notes": "MXN amounts are retained in companion fields rather than mislabeled as EUR.",
    },
    {
        "paper_column": "buyer_id",
        "status": "direct",
        "source_columns": "uc_code",
        "notes": "Direct rename from the contracting unit code.",
    },
    {
        "paper_column": "buyer_name",
        "status": "direct",
        "source_columns": "uc_name",
        "notes": "Direct rename from the contracting unit name.",
    },
    {
        "paper_column": "tender_indicator_INTEGRITY_SINGLE_BID",
        "status": "unavailable",
        "source_columns": "",
        "notes": "Single-bid indicators remain unavailable until bidder counts are recovered from a real source.",
    },
    {
        "paper_column": "tender_indicator_INTEGRITY_CALL_FOR_TENDER_PUBLICATION",
        "status": "derived",
        "source_columns": "call_publication_at",
        "notes": "Uses the paper convention 0 for risk and 100 for clean cases.",
    },
    {
        "paper_column": "tender_indicator_INTEGRITY_ADVERTISEMENT_PERIOD",
        "status": "derived",
        "source_columns": "call_publication_at,advert_end_at,contract_opening_at,expediente_deadline_at",
        "notes": "Uses the paper convention 0 for periods under 48 days and 100 for periods of 48 days or more.",
    },
    {
        "paper_column": "tender_indicator_INTEGRITY_PROCEDURE_TYPE",
        "status": "derived",
        "source_columns": "procedure_family",
        "notes": "Uses the paper convention 0 for non-open procedures and 100 for open procedures.",
    },
    {
        "paper_column": "tender_indicator_INTEGRITY_TAX_HAVEN",
        "status": "unavailable",
        "source_columns": "",
        "notes": "Tax haven indicators are not available in the uploaded Mexico files.",
    },
    {
        "paper_column": "treatcon",
        "status": "derived",
        "source_columns": "normalized_state,viable_earthquakes_short.csv,viable_earthquakes_medium.csv",
        "notes": "Treatment equals 1 when the contract state is one of the 8 common viable disaster-state pairs.",
    },
    {
        "paper_column": "disnumber",
        "status": "derived",
        "source_columns": "normalized_state,viable_earthquakes_short.csv,viable_earthquakes_medium.csv",
        "notes": "Paper-style disaster labels assigned chronologically across the 5 selected Mexico events.",
    },
]

BUYER_GEO_DOMINANT_SHARE_THRESHOLD = 0.9
BUYER_GEO_MULTI_CLUSTER = "MX-MULTI"
BUYER_GEO_UNKNOWN_CLUSTER = "MX-UNK"

BUYER_NAME_PREFIX_TO_STATE = {
    "AGU": "Aguascalientes",
    "BCS": "Baja California Sur",
    "BCN": "Baja California",
    "CAM": "Campeche",
    "CHP": "Chiapas",
    "CHH": "Chihuahua",
    "CMX": "Distrito Federal",
    "COA": "Coahuila",
    "COL": "Colima",
    "DUR": "Durango",
    "GRO": "Guerrero",
    "GTO": "Guanajuato",
    "HGO": "Hidalgo",
    "JAL": "Jalisco",
    "MEX": "Mexico",
    "MIC": "Michoacan",
    "MOR": "Morelos",
    "NAY": "Nayarit",
    "NLE": "Nuevo Leon",
    "NL": "Nuevo Leon",
    "OAX": "Oaxaca",
    "PUE": "Puebla",
    "QRO": "Queretaro",
    "QUE": "Queretaro",
    "QROO": "Quintana Roo",
    "ROO": "Quintana Roo",
    "SLP": "San Luis Potosi",
    "SIN": "Sinaloa",
    "SON": "Sonora",
    "TAB": "Tabasco",
    "TAM": "Tamaulipas",
    "TLA": "Tlaxcala",
    "VER": "Veracruz",
    "YUC": "Yucatan",
    "ZAC": "Zacatecas",
}

BUYER_NAME_STATE_ALIASES = [
    ("baja california sur", "Baja California Sur"),
    ("baja california", "Baja California"),
    ("ciudad de mexico", "Distrito Federal"),
    ("distrito federal", "Distrito Federal"),
    ("estado de mexico", "Mexico"),
    ("aguascalientes", "Aguascalientes"),
    ("campeche", "Campeche"),
    ("chiapas", "Chiapas"),
    ("chihuahua", "Chihuahua"),
    ("coahuila", "Coahuila"),
    ("colima", "Colima"),
    ("durango", "Durango"),
    ("guanajuato", "Guanajuato"),
    ("guerrero", "Guerrero"),
    ("hidalgo", "Hidalgo"),
    ("jalisco", "Jalisco"),
    ("michoacan", "Michoacan"),
    ("morelos", "Morelos"),
    ("nayarit", "Nayarit"),
    ("nuevo leon", "Nuevo Leon"),
    ("oaxaca", "Oaxaca"),
    ("puebla", "Puebla"),
    ("queretaro", "Queretaro"),
    ("quintana roo", "Quintana Roo"),
    ("san luis potosi", "San Luis Potosi"),
    ("sinaloa", "Sinaloa"),
    ("sonora", "Sonora"),
    ("tabasco", "Tabasco"),
    ("tamaulipas", "Tamaulipas"),
    ("tlaxcala", "Tlaxcala"),
    ("veracruz", "Veracruz"),
    ("yucatan", "Yucatan"),
    ("zacatecas", "Zacatecas"),
]


def coalesce_series(*series_list: pd.Series) -> pd.Series:
    """Return the first non-missing value across the provided series."""

    if not series_list:
        raise ValueError("At least one series is required.")

    combined = series_list[0].copy()
    for series in series_list[1:]:
        combined = combined.where(combined.notna(), series)
    return combined


def normalize_text_series(series: pd.Series) -> pd.Series:
    """Normalize a text series for rule-based mappings."""

    return series.astype("string").map(normalize_state_key)


def map_tender_supply_type(procurement_type: pd.Series) -> pd.Series:
    """Map Mexico procurement type labels to the paper supply-type taxonomy."""

    normalized = normalize_text_series(procurement_type)
    result = pd.Series(pd.NA, index=procurement_type.index, dtype="string")

    result.loc[normalized.str.contains("adquis", na=False)] = "SUPPLIES"
    result.loc[normalized.str.contains("servicios relacionados", na=False)] = "WORKS"
    result.loc[normalized.str.contains("obra publica", na=False)] = "WORKS"
    services_mask = normalized.str.contains("servicios", na=False) & result.isna()
    result.loc[services_mask] = "SERVICES"
    other_mask = normalized.str.contains("arrend", na=False) & result.isna()
    result.loc[other_mask] = "OTHER"
    remaining_mask = normalized.ne("") & result.isna()
    result.loc[remaining_mask] = "OTHER"
    return result


def map_tender_procedure_type(procedure_family: pd.Series) -> pd.Series:
    """Map Mexico procedure families to the paper procedure taxonomy."""

    result = pd.Series("OTHER", index=procedure_family.index, dtype="string")
    result.loc[procedure_family == "licitacion_publica"] = "OPEN"
    result.loc[procedure_family == "invitacion"] = "RESTRICTED"
    negotiated_mask = procedure_family.isin(["adjudicacion_directa", "entes_publicos"])
    result.loc[negotiated_mask] = "NEGOTIATED_WITHOUT_PUBLICATION"
    result.loc[procedure_family.isna()] = pd.NA
    return result


def map_buyer_buyer_type(
    government_order: pd.Series, institution_type: pd.Series
) -> pd.Series:
    """Map Mexico government/entity types into the paper buyer taxonomy."""

    result = pd.Series(pd.NA, index=government_order.index, dtype="string")
    institution_text = institution_type.astype("string").str.upper()
    government_text = government_order.astype("string").str.upper()

    result.loc[institution_text == "EPP"] = "UTILITIES"
    result.loc[institution_text == "EPEM"] = "PUBLIC_BODY"
    result.loc[institution_text == "CI"] = "OTHER"

    national_mask = government_text.isin(["APF", "GF"]) & result.isna()
    result.loc[national_mask] = "NATIONAL_AUTHORITY"

    regional_mask = government_text.isin(["GE", "GEM", "GM"]) & result.isna()
    result.loc[regional_mask] = "REGIONAL_AUTHORITY"

    other_mask = government_text.notna() & result.isna()
    result.loc[other_mask] = "OTHER"
    return result


def map_state_code(normalized_state: pd.Series) -> pd.Series:
    """Map canonical Mexico state names to fixed state codes."""

    return normalized_state.astype("string").map(MEXICO_STATE_TO_CODE).astype("string")


def normalize_buyer_geo_text(value: object) -> str:
    """Normalize buyer text into a token-friendly form for geography extraction."""

    key = normalize_state_key(value)
    key = re.sub(r"[^a-z0-9]+", " ", key)
    return " ".join(key.split())


def extract_state_from_buyer_name_value(value: object) -> str | None:
    """Extract an explicit state mention from one buyer name when possible."""

    normalized = normalize_buyer_geo_text(value)
    if not normalized:
        return None

    padded = f" {normalized} "
    for alias, state in BUYER_NAME_STATE_ALIASES:
        if f" {alias} " in padded:
            return state

    first_token = normalized.split(" ", 1)[0].upper()
    return BUYER_NAME_PREFIX_TO_STATE.get(first_token)


def load_buyer_geo_lookup() -> pd.DataFrame:
    """Build a UC-level buyer-geo lookup from all expediente files."""

    expediente_paths = sorted(CONTRACTS_DIR.glob("ExpedientesPublicados*.csv")) + sorted(
        CONTRACTS_DIR.glob("expedientes_compranet_2023.csv")
    )
    frames: list[pd.DataFrame] = []

    for path in expediente_paths:
        header = pd.read_csv(path, nrows=0, encoding="latin-1")
        columns = list(header.columns)
        uc_code_column = next(
            (
                column
                for column in columns
                if column.strip().upper() in {"CLAVE_UC", "CLAVE DE LA UC"}
            ),
            None,
        )
        uc_name_column = next(
            (
                column
                for column in columns
                if column.strip().upper() in {"UC", "NOMBRE DE LA UC"}
            ),
            None,
        )
        state_column = next((column for column in columns if "ENTIDAD" in column.upper()), None)
        if uc_code_column is None or state_column is None:
            continue

        usecols = [uc_code_column, state_column]
        if uc_name_column is not None:
            usecols.append(uc_name_column)

        df = pd.read_csv(path, usecols=usecols, encoding="latin-1", low_memory=False)
        frame = pd.DataFrame(
            {
                "uc_code": df[uc_code_column].astype("string").str.strip(),
                "buyer_name_raw": (
                    df[uc_name_column].astype("string").str.strip()
                    if uc_name_column is not None
                    else pd.Series(pd.NA, index=df.index, dtype="string")
                ),
                "raw_state": df[state_column].astype("string").str.strip(),
            }
        )
        frame = frame[frame["uc_code"].notna() & frame["raw_state"].notna()].copy()
        frame["buyer_geo_state"] = frame["raw_state"].map(normalize_mexico_state_name)
        frame = frame[frame["buyer_geo_state"].notna()].copy()
        frames.append(frame)

    if not frames:
        raise ValueError("No expediente UC/state information was available to build the buyer-geo lookup.")

    all_rows = pd.concat(frames, ignore_index=True)
    counts = (
        all_rows.groupby(["uc_code", "buyer_geo_state"], dropna=False)
        .size()
        .rename("state_rows")
        .reset_index()
    )
    counts["uc_rows"] = counts.groupby("uc_code")["state_rows"].transform("sum")
    counts["uc_state_share"] = counts["state_rows"] / counts["uc_rows"]
    counts["uc_state_count"] = counts.groupby("uc_code")["buyer_geo_state"].transform("nunique")
    ranked = counts.sort_values(
        ["uc_code", "uc_state_share", "state_rows", "buyer_geo_state"],
        ascending=[True, False, False, True],
    )
    lookup = ranked.groupby("uc_code", as_index=False).first()
    lookup = lookup.rename(columns={"buyer_geo_state": "buyer_geo_mode_state"})
    lookup["buyer_geo_unique_state"] = lookup["buyer_geo_mode_state"].where(
        lookup["uc_state_count"].eq(1)
    )
    return lookup[
        [
            "uc_code",
            "buyer_geo_unique_state",
            "buyer_geo_mode_state",
            "uc_state_share",
            "uc_state_count",
        ]
    ].copy()


def build_buyer_geo_proxy(
    buyer_id: pd.Series, buyer_name: pd.Series, buyer_geo_lookup: pd.DataFrame
) -> pd.DataFrame:
    """Build a buyer-geo proxy from UC-state mappings and explicit buyer-name geography."""

    lookup = buyer_geo_lookup.set_index("uc_code")
    uc_code = buyer_id.astype("string").str.strip()
    buyer_name_state = buyer_name.map(extract_state_from_buyer_name_value).astype("string")
    unique_state = uc_code.map(lookup["buyer_geo_unique_state"]).astype("string")
    mode_state = uc_code.map(lookup["buyer_geo_mode_state"]).astype("string")
    mode_share = pd.to_numeric(uc_code.map(lookup["uc_state_share"]), errors="coerce")
    state_count = pd.to_numeric(uc_code.map(lookup["uc_state_count"]), errors="coerce")

    proxy_state = pd.Series(pd.NA, index=buyer_id.index, dtype="string")
    proxy_source = pd.Series("unresolved_unknown", index=buyer_id.index, dtype="string")
    proxy_quality = pd.Series("unresolved", index=buyer_id.index, dtype="string")

    unique_mask = unique_state.notna()
    proxy_state.loc[unique_mask] = unique_state.loc[unique_mask]
    proxy_source.loc[unique_mask] = "uc_code_unique_state"
    proxy_quality.loc[unique_mask] = "high"

    buyer_name_mask = proxy_state.isna() & buyer_name_state.notna()
    proxy_state.loc[buyer_name_mask] = buyer_name_state.loc[buyer_name_mask]
    proxy_source.loc[buyer_name_mask] = "buyer_name_explicit_state"
    proxy_quality.loc[buyer_name_mask] = "medium"

    dominant_mask = (
        proxy_state.isna()
        & mode_state.notna()
        & mode_share.ge(BUYER_GEO_DOMINANT_SHARE_THRESHOLD)
    )
    proxy_state.loc[dominant_mask] = mode_state.loc[dominant_mask]
    proxy_source.loc[dominant_mask] = "uc_code_dominant_state"
    proxy_quality.loc[dominant_mask] = "medium"

    multi_mask = proxy_state.isna() & state_count.gt(1)
    proxy_source.loc[multi_mask] = "unresolved_multi_state"

    cluster = map_state_code(proxy_state)
    cluster.loc[multi_mask] = BUYER_GEO_MULTI_CLUSTER
    cluster = cluster.fillna(BUYER_GEO_UNKNOWN_CLUSTER).astype("string")

    return pd.DataFrame(
        {
            "buyer_geo_proxy_state": proxy_state,
            "buyer_geo_proxy_source": proxy_source,
            "buyer_geo_proxy_quality": proxy_quality,
            "buyer_geo_proxy_cluster": cluster,
            "buyer_nuts": map_state_code(proxy_state),
        },
        index=buyer_id.index,
    )


def build_common_disaster_catalog() -> tuple[pd.DataFrame, pd.DataFrame]:
    """Build the event-level catalog and state-level treatment map for the common sample."""

    short = pd.read_csv(SHORT_VIABLE_PATH, parse_dates=["event_date"])
    medium = pd.read_csv(MEDIUM_VIABLE_PATH, parse_dates=["event_date"])

    common = short.merge(
        medium[["state", "disno"]],
        on=["state", "disno"],
        how="inner",
    ).copy()
    common = common.drop_duplicates(["state", "disno"]).copy()
    common["normalized_state"] = common["state"].map(normalize_mexico_state_name)

    if common["normalized_state"].isna().any():
        missing_states = sorted(common.loc[common["normalized_state"].isna(), "state"].unique())
        raise ValueError(f"Could not normalize common viable states: {missing_states}")

    state_map = common[
        ["normalized_state", "disno", "event_date", "location"]
    ].drop_duplicates().copy()
    state_map = state_map.sort_values(["event_date", "disno", "normalized_state"]).reset_index(
        drop=True
    )

    if len(state_map) != 8:
        raise ValueError(f"Expected 8 common disaster-state rows, found {len(state_map)}.")

    if state_map["disno"].nunique() != 5:
        raise ValueError(
            f"Expected 5 unique common disaster events, found {state_map['disno'].nunique()}."
        )

    if state_map["normalized_state"].duplicated().any():
        duplicates = sorted(
            state_map.loc[state_map["normalized_state"].duplicated(), "normalized_state"].unique()
        )
        raise ValueError(
            "Each treated state must map to exactly one selected disaster; duplicates found for "
            f"{duplicates}."
        )

    catalog = (
        state_map.groupby("disno", as_index=False)
        .agg(
            event_date=("event_date", "first"),
            location=("location", "first"),
            treated_state_count=("normalized_state", "size"),
            affected_states=("normalized_state", lambda values: "; ".join(sorted(values))),
        )
        .sort_values(["event_date", "disno"])
        .reset_index(drop=True)
    )

    catalog["disnumber"] = [f"Disaster_{index:03d}" for index in range(1, len(catalog) + 1)]
    catalog["Group"] = [f"Disaster {index}" for index in range(1, len(catalog) + 1)]

    state_map = state_map.merge(
        catalog[["disno", "disnumber", "Group"]], on="disno", how="left"
    ).rename(columns={"event_date": "disaster_event_date", "Group": "group_label"})

    catalog = catalog[
        [
            "disnumber",
            "Group",
            "disno",
            "event_date",
            "treated_state_count",
            "affected_states",
            "location",
        ]
    ]

    return catalog, state_map


def build_analysis_chunk(
    df: pd.DataFrame, state_map: pd.DataFrame, buyer_geo_lookup: pd.DataFrame
) -> pd.DataFrame:
    """Project one harmonized contract chunk into the paper-compatible schema."""

    state_lookup = state_map.set_index("normalized_state")
    disnumber_map = state_lookup["disnumber"].to_dict()
    disno_map = state_lookup["disno"].to_dict()
    disaster_date_map = state_lookup["disaster_event_date"].to_dict()

    output = pd.DataFrame(index=df.index)

    tender_first_call = df["call_publication_at"]
    tender_award = df["award_at"]
    tender_bid_deadline = coalesce_series(
        df["advert_end_at"],
        df["contract_opening_at"],
        df["expediente_deadline_at"],
    )
    treatment_anchor = coalesce_series(tender_first_call, tender_award)

    tender_price_currency = coalesce_series(
        df["contract_currency"].astype("string"),
        df["amount_range_currency"].astype("string"),
    )
    estimated_price_currency = coalesce_series(
        df["amount_range_currency"].astype("string"),
        df["contract_currency"].astype("string"),
    )
    estimated_price_raw = coalesce_series(
        df["amount_max_with_tax"],
        df["amount_min_with_tax"],
        df["amount_max_without_tax"],
        df["amount_min_without_tax"],
    )

    tender_final_price_mxn = df["contract_amount"].where(
        df["contract_currency"].astype("string").str.upper() == "MXN"
    )
    tender_estimated_price_mxn = estimated_price_raw.where(
        estimated_price_currency.astype("string").str.upper() == "MXN"
    )

    treat_disnumber = df["normalized_state"].map(disnumber_map).astype("string")
    treat_emdat_disno = df["normalized_state"].map(disno_map).astype("string")
    treat_disaster_date = pd.to_datetime(df["normalized_state"].map(disaster_date_map))
    buyer_geo_proxy = build_buyer_geo_proxy(df["uc_code"], df["uc_name"], buyer_geo_lookup)

    output["tender_id"] = df["contract_id"].astype("string")
    output["tender_size"] = pd.Series(pd.NA, index=df.index, dtype="string")
    output["tender_supplyType"] = map_tender_supply_type(df["procurement_type"])
    output["tender_procedureType"] = map_tender_procedure_type(df["procedure_family"])
    output["tender_addressOfImplementation_nuts"] = map_state_code(df["normalized_state"])
    output["tender_bidDeadline"] = tender_bid_deadline
    output["tender_publications_firstCallForTenderDate"] = tender_first_call
    output["tender_publications_lastCallForTenderDate"] = tender_first_call
    output["tender_publications_firstdContractAwardDate"] = tender_award
    output["buyer_buyerType"] = map_buyer_buyer_type(
        df["government_order"], df["institution_type"]
    )
    output["buyer_nuts"] = buyer_geo_proxy["buyer_nuts"].astype("string")
    output["buyer_city"] = pd.Series(pd.NA, index=df.index, dtype="string")
    output["tender_mainCpv"] = pd.Series(pd.NA, index=df.index, dtype="Float64")
    output["lot_bidsCount"] = pd.Series(pd.NA, index=df.index, dtype="Float64")
    output["tender_estimatedPrice_EUR"] = pd.Series(pd.NA, index=df.index, dtype="Float64")
    output["tender_finalPrice_EUR"] = pd.Series(pd.NA, index=df.index, dtype="Float64")
    output["buyer_id"] = df["uc_code"].astype("string")
    output["buyer_name"] = df["uc_name"].astype("string")
    output["tender_indicator_INTEGRITY_SINGLE_BID"] = pd.Series(
        pd.NA, index=df.index, dtype="Float64"
    )

    output["tender_indicator_INTEGRITY_CALL_FOR_TENDER_PUBLICATION"] = pd.Series(
        RISK_HIGH_VALUE, index=df.index, dtype="Int16"
    )
    output.loc[tender_first_call.notna(), "tender_indicator_INTEGRITY_CALL_FOR_TENDER_PUBLICATION"] = (
        RISK_LOW_VALUE
    )

    advert_days = (
        tender_bid_deadline.dt.normalize() - tender_first_call.dt.normalize()
    ).dt.days
    advert_valid = tender_first_call.notna() & tender_bid_deadline.notna() & advert_days.ge(0)
    output["tender_indicator_INTEGRITY_ADVERTISEMENT_PERIOD"] = pd.Series(
        pd.NA, index=df.index, dtype="Int16"
    )
    short_advert_mask = advert_valid & advert_days.lt(ADVERTISEMENT_THRESHOLD_DAYS)
    long_advert_mask = advert_valid & advert_days.ge(ADVERTISEMENT_THRESHOLD_DAYS)
    output.loc[short_advert_mask, "tender_indicator_INTEGRITY_ADVERTISEMENT_PERIOD"] = (
        RISK_HIGH_VALUE
    )
    output.loc[long_advert_mask, "tender_indicator_INTEGRITY_ADVERTISEMENT_PERIOD"] = (
        RISK_LOW_VALUE
    )

    output["tender_indicator_INTEGRITY_PROCEDURE_TYPE"] = pd.Series(
        RISK_HIGH_VALUE, index=df.index, dtype="Int16"
    )
    open_mask = output["tender_procedureType"] == "OPEN"
    output.loc[open_mask, "tender_indicator_INTEGRITY_PROCEDURE_TYPE"] = RISK_LOW_VALUE
    output.loc[output["tender_procedureType"].isna(), "tender_indicator_INTEGRITY_PROCEDURE_TYPE"] = (
        pd.NA
    )

    output["tender_indicator_INTEGRITY_TAX_HAVEN"] = pd.Series(
        pd.NA, index=df.index, dtype="Float64"
    )
    output["treatcon"] = pd.Series(0, index=df.index, dtype="Int8")
    output.loc[treat_disnumber.notna(), "treatcon"] = 1
    output["disnumber"] = treat_disnumber

    output["source_file"] = df["source_file"].astype("string")
    output["source_schema"] = df["source_schema"].astype("string")
    output["source_contract_year"] = df["source_contract_year"].astype("Int64")
    output["contract_year"] = df["contract_year"].astype("Int64")
    output["normalized_state"] = df["normalized_state"].astype("string")
    output["buyer_geo_proxy_state"] = buyer_geo_proxy["buyer_geo_proxy_state"].astype("string")
    output["buyer_geo_proxy_source"] = buyer_geo_proxy["buyer_geo_proxy_source"].astype("string")
    output["buyer_geo_proxy_quality"] = buyer_geo_proxy["buyer_geo_proxy_quality"].astype("string")
    output["buyer_geo_proxy_cluster"] = buyer_geo_proxy["buyer_geo_proxy_cluster"].astype("string")
    output["treatment_anchor_at"] = treatment_anchor
    output["disaster_event_date"] = treat_disaster_date
    output["emdat_disno"] = treat_emdat_disno
    output["cucop_code"] = df["cucop_code"].astype("string")
    output["tender_finalPrice_MXN"] = tender_final_price_mxn.astype("Float64")
    output["tender_estimatedPrice_MXN"] = tender_estimated_price_mxn.astype("Float64")
    output["tender_price_currency"] = tender_price_currency.astype("string")

    return output[ALL_OUTPUT_COLUMNS]


def write_partition(df: pd.DataFrame, contract_year: int) -> None:
    """Write one analysis partition for a single contract year."""

    partition_dir = ANALYSIS_OUTPUT_DIR / f"contract_year={contract_year}"
    partition_dir.mkdir(parents=True, exist_ok=True)
    df.to_parquet(partition_dir / "data.parquet", index=False)


def build_column_status_audit(
    total_rows: int, non_missing_counts: dict[str, int]
) -> pd.DataFrame:
    """Build the paper-column status audit with observed non-missing coverage."""

    rows = []
    for spec in PAPER_COLUMN_SPECS:
        column = spec["paper_column"]
        non_missing = int(non_missing_counts.get(column, 0))
        rows.append(
            {
                **spec,
                "non_missing_rows": non_missing,
                "non_missing_rate": non_missing / total_rows if total_rows else 0.0,
            }
        )
    return pd.DataFrame(rows)


def build_table_1(
    catalog: pd.DataFrame, table_counts: dict[str, int], treated_rows: int
) -> pd.DataFrame:
    """Build the Mexico Table 1 contract-count output."""

    counts = pd.DataFrame(
        {
            "disnumber": list(table_counts.keys()),
            "Number of contracts": list(table_counts.values()),
        }
    )
    table = catalog.merge(counts, on="disnumber", how="left")
    table["Number of contracts"] = table["Number of contracts"].fillna(0).astype(int)
    table = table[["Group", "disnumber", "disno", "event_date", "affected_states", "Number of contracts"]]

    total_row = pd.DataFrame(
        [
            {
                "Group": "Total",
                "disnumber": pd.NA,
                "disno": pd.NA,
                "event_date": pd.NaT,
                "affected_states": pd.NA,
                "Number of contracts": int(treated_rows),
            }
        ]
    )
    return pd.concat([table, total_row], ignore_index=True)


def validate_outputs(
    disaster_catalog: pd.DataFrame,
    state_map: pd.DataFrame,
    expected_rows: int,
) -> dict[str, object]:
    """Run the agreed validation checks on the generated outputs."""

    partition_files = sorted(ANALYSIS_OUTPUT_DIR.glob("contract_year=*/data.parquet"))
    if not partition_files:
        raise ValueError("No Mexico paper-analysis partitions were written.")

    analysis_frames = []
    for path in partition_files:
        analysis_frames.append(
            pd.read_parquet(
                path,
                columns=[
                    "treatcon",
                    "disnumber",
                    "treatment_anchor_at",
                    "tender_publications_firstCallForTenderDate",
                    "tender_publications_firstdContractAwardDate",
                    "tender_bidDeadline",
                    "tender_indicator_INTEGRITY_CALL_FOR_TENDER_PUBLICATION",
                    "tender_indicator_INTEGRITY_ADVERTISEMENT_PERIOD",
                    "tender_indicator_INTEGRITY_PROCEDURE_TYPE",
                    "contract_year",
                ],
            )
        )

    analysis = pd.concat(analysis_frames, ignore_index=True)
    if len(analysis) != expected_rows:
        raise ValueError(
            f"Analysis row preservation failed: expected {expected_rows}, found {len(analysis)}."
        )

    if len(state_map) != 8 or state_map["disno"].nunique() != 5:
        raise ValueError("The common disaster-state map does not match the expected 8 rows / 5 events.")

    if state_map["normalized_state"].duplicated().any():
        raise ValueError("A treated state was assigned to more than one selected disaster.")

    disnumber_matches = analysis["disnumber"].notna().eq(analysis["treatcon"].eq(1))
    if not disnumber_matches.all():
        raise ValueError("disnumber must be non-missing if and only if treatcon equals 1.")

    expected_anchor = analysis["tender_publications_firstCallForTenderDate"].where(
        analysis["tender_publications_firstCallForTenderDate"].notna(),
        analysis["tender_publications_firstdContractAwardDate"],
    )
    anchor_matches = analysis["treatment_anchor_at"].eq(expected_anchor) | (
        analysis["treatment_anchor_at"].isna() & expected_anchor.isna()
    )
    if not anchor_matches.all():
        raise ValueError("treatment_anchor_at does not match the agreed first-call / award fallback rule.")

    for column in [
        "tender_indicator_INTEGRITY_CALL_FOR_TENDER_PUBLICATION",
        "tender_indicator_INTEGRITY_ADVERTISEMENT_PERIOD",
        "tender_indicator_INTEGRITY_PROCEDURE_TYPE",
    ]:
        observed_values = set(analysis[column].dropna().astype(int).unique().tolist())
        if observed_values - {RISK_HIGH_VALUE, RISK_LOW_VALUE}:
            raise ValueError(f"Unexpected indicator values found in {column}: {observed_values}.")

    advert_days = (
        analysis["tender_bidDeadline"].dt.normalize()
        - analysis["tender_publications_firstCallForTenderDate"].dt.normalize()
    ).dt.days
    advert_indicator = analysis["tender_indicator_INTEGRITY_ADVERTISEMENT_PERIOD"]
    valid_advert = (
        analysis["tender_bidDeadline"].notna()
        & analysis["tender_publications_firstCallForTenderDate"].notna()
        & advert_days.ge(0)
    )
    if not advert_indicator.loc[valid_advert & advert_days.lt(ADVERTISEMENT_THRESHOLD_DAYS)].eq(
        RISK_HIGH_VALUE
    ).all():
        raise ValueError("Advert-period indicator failed the under-48-days rule.")
    if not advert_indicator.loc[valid_advert & advert_days.ge(ADVERTISEMENT_THRESHOLD_DAYS)].eq(
        RISK_LOW_VALUE
    ).all():
        raise ValueError("Advert-period indicator failed the 48-days-or-more rule.")
    if advert_indicator.loc[~valid_advert].notna().any():
        raise ValueError("Advert-period indicator should be missing when dates are unavailable or invalid.")

    table_1 = pd.read_csv(TABLE1_PATH, parse_dates=["event_date"])
    non_total_sum = int(table_1.loc[table_1["Group"] != "Total", "Number of contracts"].sum())
    total_value = int(
        table_1.loc[table_1["Group"] == "Total", "Number of contracts"].iloc[0]
    )
    treated_rows = int(analysis["treatcon"].sum())
    if non_total_sum != treated_rows or total_value != treated_rows:
        raise ValueError("Table 1 counts do not sum to the treated-row total in the analysis file.")

    column_status = pd.read_csv(COLUMN_STATUS_PATH)
    expected_unavailable = {
        "lot_bidsCount",
        "tender_indicator_INTEGRITY_SINGLE_BID",
        "tender_indicator_INTEGRITY_TAX_HAVEN",
    }
    unavailable_rows = set(
        column_status.loc[column_status["status"] == "unavailable", "paper_column"].tolist()
    )
    if not expected_unavailable.issubset(unavailable_rows):
        raise ValueError("The column-status audit does not flag all required unavailable paper columns.")

    return {
        "analysis_rows": int(len(analysis)),
        "analysis_years": sorted(analysis["contract_year"].dropna().astype(int).unique().tolist()),
        "treated_rows": treated_rows,
        "disasters": int(disaster_catalog["disnumber"].nunique()),
        "treated_states": int(state_map["normalized_state"].nunique()),
    }


def build_mexico_paper_analysis() -> dict[str, object]:
    """Build the paper-compatible Mexico analysis layer and Table 1 outputs."""

    ANALYSIS_OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

    disaster_catalog, state_map = build_common_disaster_catalog()
    buyer_geo_lookup = load_buyer_geo_lookup()
    disaster_catalog.to_csv(DISASTER_CATALOG_PATH, index=False)

    table_counts = {disnumber: 0 for disnumber in disaster_catalog["disnumber"]}
    non_missing_counts = {column: 0 for column in PAPER_COLUMNS}
    total_rows = 0

    master_partitions = sorted(CONTRACT_MASTER_DIR.glob("contract_year=*/data.parquet"))
    if not master_partitions:
        raise ValueError("The harmonized contract master does not exist yet.")

    for path in master_partitions:
        contract_year = int(path.parent.name.split("=")[1])
        print(f"Reading harmonized master contract_year={contract_year}...", flush=True)
        contracts = pd.read_parquet(path)
        print(
            f"Projecting paper-compatible analysis contract_year={contract_year} "
            f"({len(contracts):,} rows)...",
            flush=True,
        )
        analysis_chunk = build_analysis_chunk(contracts, state_map, buyer_geo_lookup)
        write_partition(analysis_chunk, contract_year)

        total_rows += len(analysis_chunk)
        for column in PAPER_COLUMNS:
            non_missing_counts[column] += int(analysis_chunk[column].notna().sum())

        counts = (
            analysis_chunk.loc[analysis_chunk["treatcon"].eq(1), "disnumber"]
            .value_counts(dropna=True)
            .to_dict()
        )
        for disnumber, count in counts.items():
            table_counts[disnumber] = table_counts.get(disnumber, 0) + int(count)

        print(
            f"Wrote paper-compatible partition contract_year={contract_year} "
            f"({len(analysis_chunk):,} rows).",
            flush=True,
        )

    column_status = build_column_status_audit(total_rows, non_missing_counts)
    column_status.to_csv(COLUMN_STATUS_PATH, index=False)

    treated_rows = sum(table_counts.values())
    table_1 = build_table_1(disaster_catalog, table_counts, treated_rows)
    table_1.to_csv(TABLE1_PATH, index=False)

    return validate_outputs(disaster_catalog, state_map, total_rows)


def main() -> None:
    """CLI entrypoint."""

    summary = build_mexico_paper_analysis()
    print("Built Mexico paper-compatible analysis layer successfully.")
    for key, value in summary.items():
        print(f"{key}: {value}")


if __name__ == "__main__":
    main()
