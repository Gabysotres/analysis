"""Build a CUCOP-based Mexico analogue of the paper's Table 3."""

from __future__ import annotations

import re
import unicodedata
from pathlib import Path

import pandas as pd

from src.paths import OUTPUTS_DIR

ANALYSIS_DIR = OUTPUTS_DIR / "mexico_paper_analysis_2010_2023"
CONTRACT_MASTER_DIR = OUTPUTS_DIR / "contracts_master_2010_2023"
OUTPUT_PATH = OUTPUTS_DIR / "table_3_mexico_cucop_composition.csv"

UNKNOWN_CODE = "UNKNOWN"
UNKNOWN_LABEL = "Unknown / no CUCOP sector"
TOTAL_CODE = "TOTAL"
TOTAL_LABEL = "Total"

REFERENCE_SPECS = [
    {
        "path": Path("data/contract_definitions/CUCOP.xlsx"),
        "sheet": "cucop",
        "generic_code_col": "PARTIDA GENÉRICA",
        "generic_desc_col": "DESC. PARTIDA GENÉRICA",
        "parent_concept_code_col": "CONCEPTO",
        "parent_concept_name_col": "DESC. CONCEPTO",
        "chapter_code_col": "CAPÍTULO",
        "chapter_name_col": "DESC. CAPÍTULO",
    },
    {
        "path": Path("data/contract_definitions/catalogocucop.xlsx"),
        "sheet": "CUCoP 2019",
        "generic_code_col": "Partida Especifica",
        "generic_desc_col": "Descripcion",
        "parent_concept_code_col": None,
        "parent_concept_name_col": None,
        "chapter_code_col": None,
        "chapter_name_col": None,
    },
    {
        "path": Path("data/contract_definitions/3) Punto 4 Clasificador Único de Contrataciones Públicas.xlsx"),
        "sheet": "CUCoP 2017",
        "generic_code_col": "Part. Especif",
        "generic_desc_col": "Descripcion",
        "parent_concept_code_col": None,
        "parent_concept_name_col": None,
        "chapter_code_col": None,
        "chapter_name_col": None,
    },
]

ITEM_REFERENCE_SPECS = [
    {
        "path": Path("data/contract_definitions/material-autorizado-detallado.xlsx"),
        "sheet": "cucop",
        "code_col": "PARTIDA ESPECÍFICA",
        "desc_col": "DESC. PARTIDA ESPECÍFICA",
    },
    {
        "path": Path("data/contract_definitions/CUCOP.xlsx"),
        "sheet": "cucop",
        "code_col": "PARTIDA ESPECÍFICA",
        "desc_col": "DESC. PARTIDA ESPECÍFICA",
    },
    {
        "path": Path("data/contract_definitions/catalogocucop.xlsx"),
        "sheet": "CUCoP 2019",
        "code_col": "Partida Especifica",
        "desc_col": "Descripcion",
    },
    {
        "path": Path("data/contract_definitions/3) Punto 4 Clasificador Único de Contrataciones Públicas.xlsx"),
        "sheet": "CUCoP 2017",
        "code_col": "Part. Especif",
        "desc_col": "Descripcion",
    },
]


def normalize_text(value: object) -> str | None:
    """Normalize free text for conservative exact matching."""

    if pd.isna(value):
        return None

    text = str(value).strip().lower()
    text = "".join(
        char for char in unicodedata.normalize("NFKD", text) if not unicodedata.combining(char)
    )
    text = re.sub(r"[^a-z0-9 ]+", " ", text)
    text = re.sub(r"\s+", " ", text).strip()
    return text or None


def normalize_code_series(series: pd.Series) -> pd.Series:
    """Normalize raw code series to a 4-digit generic code when possible."""

    normalized = series.astype("string").str.replace(r"\.0$", "", regex=True).str.strip()
    return normalized.str[:4].where(normalized.str[:4].str.fullmatch(r"\d{4}"))


def load_master_analysis_columns() -> pd.DataFrame:
    """Load aligned contract-master and analysis columns year by year."""

    analysis_files = sorted(ANALYSIS_DIR.glob("contract_year=*/data.parquet"))
    if not analysis_files:
        raise ValueError("The Mexico paper-compatible analysis layer does not exist yet.")

    frames: list[pd.DataFrame] = []
    for analysis_path in analysis_files:
        year_partition = analysis_path.parent.name
        master_path = CONTRACT_MASTER_DIR / year_partition / "data.parquet"
        if not master_path.exists():
            raise ValueError(f"Missing contract master partition for {year_partition}.")

        analysis = pd.read_parquet(analysis_path, columns=["treatcon", "cucop_code"])
        master = pd.read_parquet(
            master_path,
            columns=["contract_title", "contract_description"],
        )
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


def load_cucop_concepts() -> pd.DataFrame:
    """Load combined 4-digit sector definitions from the available CUCOP workbooks."""

    frames: list[pd.DataFrame] = []
    for spec in REFERENCE_SPECS:
        reference = pd.read_excel(spec["path"], sheet_name=spec["sheet"])
        temp = pd.DataFrame(
            {
                "concept_code": normalize_code_series(reference[spec["generic_code_col"]]),
                "sector_name": reference[spec["generic_desc_col"]].astype("string"),
                "parent_concept_code": (
                    normalize_code_series(reference[spec["parent_concept_code_col"]])
                    if spec["parent_concept_code_col"]
                    else pd.Series(pd.NA, index=reference.index, dtype="string")
                ),
                "parent_concept_name": (
                    reference[spec["parent_concept_name_col"]].astype("string")
                    if spec["parent_concept_name_col"]
                    else pd.Series(pd.NA, index=reference.index, dtype="string")
                ),
                "chapter_code": (
                    normalize_code_series(reference[spec["chapter_code_col"]])
                    if spec["chapter_code_col"]
                    else pd.Series(pd.NA, index=reference.index, dtype="string")
                ),
                "chapter_name": (
                    reference[spec["chapter_name_col"]].astype("string")
                    if spec["chapter_name_col"]
                    else pd.Series(pd.NA, index=reference.index, dtype="string")
                ),
            }
        )
        frames.append(temp.dropna(subset=["concept_code", "sector_name"]))

    concepts = pd.concat(frames, ignore_index=True)
    concepts["sector_name_norm"] = concepts["sector_name"].map(normalize_text)
    concepts = concepts.sort_values(
        ["concept_code", "parent_concept_name", "chapter_name"],
        na_position="last",
        kind="stable",
    )
    concepts = concepts.drop_duplicates(subset=["concept_code"], keep="first")
    return concepts.drop(columns=["sector_name_norm"])


def build_exact_text_mapping() -> pd.Series:
    """Build a conservative exact-text backfill map from the available CUCOP references."""

    frames: list[pd.DataFrame] = []
    for spec in ITEM_REFERENCE_SPECS:
        reference = pd.read_excel(spec["path"], sheet_name=spec["sheet"])
        temp = pd.DataFrame(
            {
                "concept_code": normalize_code_series(reference[spec["code_col"]]),
                "description_norm": reference[spec["desc_col"]].map(normalize_text),
            }
        )
        frames.append(temp.dropna())

    mapping_frame = pd.concat(frames, ignore_index=True).drop_duplicates()
    code_counts = mapping_frame.groupby("description_norm")["concept_code"].nunique()
    unique_descriptions = code_counts[code_counts.eq(1)].index
    unique_mapping = (
        mapping_frame[mapping_frame["description_norm"].isin(unique_descriptions)]
        .drop_duplicates(subset=["description_norm"])
        .set_index("description_norm")["concept_code"]
    )
    return unique_mapping


def extract_first_cucop_code(raw_code: pd.Series) -> pd.Series:
    """Extract the first 4-digit generic code from the contract CUCOP field."""

    first_code = raw_code.astype("string").str.split(",").str[0].str.strip()
    return first_code.where(first_code.str.fullmatch(r"\d{4}"))


def classify_contracts(df: pd.DataFrame) -> pd.DataFrame:
    """Apply structured CUCOP codes first and exact-text backfill second."""

    concepts = load_cucop_concepts()
    exact_text_mapping = build_exact_text_mapping()

    classified = df.copy()
    classified["structured_code"] = extract_first_cucop_code(classified["cucop_code"])
    classified["title_code"] = classified["contract_title"].map(normalize_text).map(exact_text_mapping)
    classified["description_code"] = (
        classified["contract_description"].map(normalize_text).map(exact_text_mapping)
    )
    classified["backfill_code"] = classified["title_code"].fillna(classified["description_code"])
    classified["concept_code"] = classified["structured_code"].fillna(classified["backfill_code"])
    classified["classification_source"] = "unknown"
    classified.loc[classified["structured_code"].notna(), "classification_source"] = "structured_cucop"
    classified.loc[
        classified["structured_code"].isna() & classified["backfill_code"].notna(),
        "classification_source",
    ] = "exact_text_backfill"

    merged = classified.merge(concepts, on="concept_code", how="left")
    merged["concept_code"] = merged["concept_code"].fillna(UNKNOWN_CODE)
    merged["sector_name"] = merged["sector_name"].fillna(UNKNOWN_LABEL)
    merged["parent_concept_code"] = merged["parent_concept_code"].fillna(pd.NA)
    merged["parent_concept_name"] = merged["parent_concept_name"].fillna(pd.NA)
    merged["chapter_code"] = merged["chapter_code"].fillna(pd.NA)
    merged["chapter_name"] = merged["chapter_name"].fillna(pd.NA)
    return merged


def summarize_counts(df: pd.DataFrame) -> pd.DataFrame:
    """Aggregate contract counts by sector for treated and untreated areas."""

    grouped = (
        df.groupby(
            [
                "concept_code",
                "sector_name",
                "parent_concept_code",
                "parent_concept_name",
                "chapter_code",
                "chapter_name",
                "treatcon",
            ],
            dropna=False,
        )
        .size()
        .unstack(fill_value=0)
        .rename(columns={0: "disaster_unaffected_areas", 1: "disaster_affected_areas"})
        .reset_index()
    )
    for column in ["disaster_affected_areas", "disaster_unaffected_areas"]:
        if column not in grouped.columns:
            grouped[column] = 0

    grouped["total_contracts"] = (
        grouped["disaster_affected_areas"] + grouped["disaster_unaffected_areas"]
    )
    return grouped.sort_values("total_contracts", ascending=False, kind="stable").reset_index(drop=True)


def append_summary_rows(table: pd.DataFrame) -> pd.DataFrame:
    """Append total and coverage summary rows to the sector table."""

    covered_mask = table["concept_code"].ne(UNKNOWN_CODE)

    total_row = pd.DataFrame(
        [
            {
                "concept_code": TOTAL_CODE,
                "sector_name": TOTAL_LABEL,
                "parent_concept_code": pd.NA,
                "parent_concept_name": pd.NA,
                "chapter_code": pd.NA,
                "chapter_name": pd.NA,
                "disaster_affected_areas": int(table["disaster_affected_areas"].sum()),
                "disaster_unaffected_areas": int(table["disaster_unaffected_areas"].sum()),
                "total_contracts": int(table["total_contracts"].sum()),
                "affected_share_of_covered": pd.NA,
                "unaffected_share_of_covered": pd.NA,
                "covered_sample_flag": "all_rows",
            }
        ]
    )

    covered_affected = int(table.loc[covered_mask, "disaster_affected_areas"].sum())
    covered_unaffected = int(table.loc[covered_mask, "disaster_unaffected_areas"].sum())
    coverage_row = pd.DataFrame(
        [
            {
                "concept_code": "COVERED",
                "sector_name": "Covered by structured or exact-match CUCOP mapping",
                "parent_concept_code": pd.NA,
                "parent_concept_name": pd.NA,
                "chapter_code": pd.NA,
                "chapter_name": pd.NA,
                "disaster_affected_areas": covered_affected,
                "disaster_unaffected_areas": covered_unaffected,
                "total_contracts": covered_affected + covered_unaffected,
                "affected_share_of_covered": 1.0,
                "unaffected_share_of_covered": 1.0,
                "covered_sample_flag": "covered_rows_only",
            }
        ]
    )

    return pd.concat([table, coverage_row, total_row], ignore_index=True)


def build_mexico_table3_cucop() -> pd.DataFrame:
    """Build and write the Mexico Table 3 analogue using all usable CUCOP references."""

    analysis = load_master_analysis_columns()
    merged = classify_contracts(analysis)
    table = summarize_counts(merged)

    covered_mask = table["concept_code"].ne(UNKNOWN_CODE)
    covered_affected_total = table.loc[covered_mask, "disaster_affected_areas"].sum()
    covered_unaffected_total = table.loc[covered_mask, "disaster_unaffected_areas"].sum()

    table["affected_share_of_covered"] = table["disaster_affected_areas"].div(covered_affected_total)
    table["unaffected_share_of_covered"] = table["disaster_unaffected_areas"].div(covered_unaffected_total)
    table.loc[~covered_mask, ["affected_share_of_covered", "unaffected_share_of_covered"]] = pd.NA
    table["covered_sample_flag"] = "covered_rows_only"
    table.loc[~covered_mask, "covered_sample_flag"] = "not_covered"

    table = append_summary_rows(table)
    table.to_csv(OUTPUT_PATH, index=False)
    return table


def main() -> None:
    """CLI entrypoint."""

    table = build_mexico_table3_cucop()
    print(table.head(20).to_string(index=False))


if __name__ == "__main__":
    main()
