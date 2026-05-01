"""Build a harmonized Mexico contract master with Table 4 readiness fields."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
import csv
import re

import pandas as pd

from src.mexico_states import normalize_mexico_state_name
from src.paths import CONTRACTS_DIR, OUTPUTS_DIR

TARGET_START_YEAR = 2010
TARGET_END_YEAR = 2023

MASTER_OUTPUT_DIR = OUTPUTS_DIR / "contracts_master_2010_2023"
SCHEMA_AUDIT_PATH = OUTPUTS_DIR / "contracts_schema_audit_2010_2023.csv"
TABLE4_AUDIT_PATH = OUTPUTS_DIR / "contracts_table4_audit_2010_2023.csv"

COMPETITIVE_FAMILIES = {"licitacion_publica", "invitacion"}
MISSING_TEXT = {"", "nan", "none", "<na>"}


@dataclass(frozen=True)
class ContractFileSpec:
    source_file: str
    source_schema: str
    source_year_hint: int | None
    column_map: dict[str, str]


LEGACY_CONTRACT_MAP = {
    "GOBIERNO": "government_order",
    "SIGLAS": "institution_siglas",
    "DEPENDENCIA": "institution_name",
    "CLAVEUC": "uc_code",
    "NOMBRE_DE_LA_UC": "uc_name",
    "RESPONSABLE": "uc_responsible",
    "CODIGO_EXPEDIENTE": "expediente_id",
    "TITULO_EXPEDIENTE": "expediente_title",
    "PLANTILLA_EXPEDIENTE": "expediente_template",
    "NUMERO_PROCEDIMIENTO": "procedure_number",
    "EXP_F_FALLO": "award_at",
    "PROC_F_PUBLICACION": "contract_publication_at",
    "FECHA_APERTURA_PROPOSICIONES": "contract_opening_at",
    "CARACTER": "procedure_character",
    "TIPO_CONTRATACION": "procurement_type",
    "TIPO_PROCEDIMIENTO": "procedure_type_raw",
    "FORMA_PROCEDIMIENTO": "participation_form",
    "CODIGO_CONTRATO": "contract_code",
    "TITULO_CONTRATO": "contract_title",
    "FECHA_INICIO": "contract_start_at",
    "FECHA_FIN": "contract_end_at",
    "IMPORTE_CONTRATO": "contract_amount",
    "MONEDA": "contract_currency",
    "ESTATUS_CONTRATO": "contract_status",
    "ARCHIVADO": "archived",
    "CONVENIO_MODIFICATORIO": "modification_agreement",
    "RAMO": "branch_code",
    "CLAVE_PROGRAMA": "federal_program_code",
    "APORTACION_FEDERAL": "federal_contribution",
    "FECHA_CELEBRACION": "contract_signature_at",
    "CONTRATO_MARCO": "framework_contract_raw",
    "IDENTIFICADOR_CM": "framework_contract_id",
    "COMPRA_CONSOLIDADA": "consolidated_purchase",
    "PLURIANUAL": "contract_plurianual",
    "CLAVE_CARTERA_SHCP": "shcp_portfolio_code",
    "ESTRATIFICACION_MUC": "uc_stratification",
    "FOLIO_RUPC": "rupc_folio",
    "PROVEEDOR_CONTRATISTA": "supplier_name",
    "ESTRATIFICACION_MPC": "supplier_stratification",
    "SIGLAS_PAIS": "supplier_country_code",
    "ESTATUS_EMPRESA": "supplier_status",
    "CUENTA_ADMINISTRADA_POR": "account_managed_by",
    "C_EXTERNO": "external_credit",
    "ORGANISMO": "financial_organization",
    "ANUNCIO": "announcement_url",
}

MID_CONTRACT_MAP = {
    "Orden de gobierno": "government_order",
    "Siglas de la Institución": "institution_siglas",
    "Institución": "institution_name",
    "Clave de la UC": "uc_code",
    "Nombre de la UC": "uc_name",
    "Responsable de la UC": "uc_responsible",
    "Código del expediente": "expediente_id",
    "Referencia del expediente": "expediente_reference",
    "Clave CUCOP": "cucop_code",
    "Título del expediente": "expediente_title",
    "Plantilla del expediente": "expediente_template",
    "Fundamento legal": "legal_basis",
    "Número del procedimiento": "procedure_number",
    "Fecha de fallo": "award_at",
    "Fecha de publicación": "contract_publication_at",
    "Fecha de apertura": "contract_opening_at",
    "Carácter del procedimiento": "procedure_character",
    "Tipo de contratación": "procurement_type",
    "Tipo de procedimiento": "procedure_type_raw",
    "Forma de participación": "participation_form",
    "Código del contrato": "contract_code",
    "Núm. de control del contrato": "contract_control_number",
    "Título del contrato": "contract_title",
    "Descripción del contrato": "contract_description",
    "Fecha de inicio del contrato": "contract_start_at",
    "Fecha de fin del contrato": "contract_end_at",
    "Importe del contrato": "contract_amount",
    "Moneda del contrato": "contract_currency",
    "Estatus del contrato": "contract_status",
    "Convenio modificatorio": "modification_agreement",
    "Clave del programa federal": "federal_program_code",
    "Fecha de firma del contrato": "contract_signature_at",
    "Contrato marco": "framework_contract_raw",
    "Compra consolidada": "consolidated_purchase",
    "Contrato plurianual": "contract_plurianual",
    "Clave de cartera SHCP": "shcp_portfolio_code",
    "Folio en el RUPC": "rupc_folio",
    "RFC": "supplier_rfc",
    "Proveedor o contratista": "supplier_name",
    "Estratificación de la empresa": "supplier_stratification",
    "Clave del país de la empresa": "supplier_country_code",
    "RFC verificado en el SAT": "supplier_rfc_verified",
    "Crédito externo": "external_credit",
    "Organismo financiero": "financial_organization",
    "Dirección del anuncio": "announcement_url",
}

MODERN_CONTRACT_MAP = {
    "Orden de gobierno": "government_order",
    "Clave Ramo": "branch_code",
    "Descripción Ramo": "branch_description",
    "Tipo de Institución": "institution_type",
    "Clave Institución": "institution_code",
    "Siglas de la Institución": "institution_siglas",
    "Institución": "institution_name",
    "Clave de la UC": "uc_code",
    "Nombre de la UC": "uc_name",
    "Código del expediente": "expediente_id",
    "Referencia del expediente": "expediente_reference",
    "Título del expediente": "expediente_title",
    "Partida específica": "specific_budget_item",
    "Ley": "law_name",
    "Tipo Procedimiento": "procedure_type_raw",
    "Artículo de excepción": "exception_article",
    "Descripción excepción": "exception_description",
    "Contrato marco": "framework_contract_raw",
    "Compra consolidada": "consolidated_purchase",
    "Núm. Proc. Consolidación": "consolidation_procedure_number",
    "Nombre Proc. Consolidación": "consolidation_procedure_name",
    "Tipo Proc. Consolidación": "consolidation_procedure_type",
    "Art. EXC. Proc. Consolidación": "consolidation_exception_article",
    "Número de procedimiento": "procedure_number",
    "Tipo de contratación": "procurement_type",
    "Carácter del procedimiento": "procedure_character",
    "Forma de participación": "participation_form",
    "La contratación es por Caso fortuito o fuerza mayor": "force_majeure_case",
    "Crédito externo": "external_credit",
    "Organismo financiero": "financial_organization",
    "Clave del programa federal": "federal_program_code",
    "Clave de cartera SHCP": "shcp_portfolio_code",
    "Fecha de publicación": "contract_publication_at",
    "Fecha de apertura": "contract_opening_at",
    "Fecha de fallo": "award_at",
    "Código del contrato": "contract_code",
    "Núm. del contrato": "contract_control_number",
    "Título del contrato": "contract_title",
    "Descripción del contrato": "contract_description",
    "Contrato plurianual": "contract_plurianual",
    "Estatus DRC": "drc_status",
    "Fecha de inicio del contrato": "contract_start_at",
    "Fecha de fin del contrato": "contract_end_at",
    "Fecha de firma del contrato": "contract_signature_at",
    "Importe DRC": "contract_amount",
    "Moneda": "contract_currency",
    "Convenio modificatorio": "modification_agreement",
    "Código Ref. Contrato": "contract_reference_code",
    "Estatus Contrato": "contract_status",
    "Fecha firma contrato": "contract_signature_alt_at",
    "Tipo de contrato": "contract_type_raw",
    "Monto sin imp./mínimo": "amount_min_without_tax",
    "Monto mínimo con imp.": "amount_min_with_tax",
    "Monto sin imp./máximo": "amount_max_without_tax",
    "Monto máximo con imp.": "amount_max_with_tax",
    "Moneda.1": "amount_range_currency",
    "Convenio modificatorio.1": "last_modification_agreement",
    "Código Ref. último convenio": "last_contract_reference_code",
    "Fecha fin último conv": "last_modification_end_at",
    "Monto sin imp./mínimo último conv": "last_amount_min_without_tax",
    "Monto mínimo con imp. último conv": "last_amount_min_with_tax",
    "Monto sin imp./máximo último conv": "last_amount_max_without_tax",
    "Monto máximo con imp. último conv": "last_amount_max_with_tax",
    "Fecha firma último conv": "last_modification_signature_at",
    "rfc": "supplier_rfc",
    "Proveedor o contratista": "supplier_name",
    "Folio en el RUPC": "rupc_folio",
    "País de la empresa": "supplier_country_name",
    "Nacionalidad proveedor o contratista": "supplier_nationality",
    "Proveedor/contratista con auto registro en CompraNet": "supplier_auto_registered",
    "Estratificación": "supplier_stratification",
    "origen": "platform_origin",
    "Dirección del anuncio": "announcement_url",
}

CONTRACT_SPECS = [
    ContractFileSpec(
        source_file="Contratos2010_2011_2012.csv",
        source_schema="contracts_legacy_2010_2017",
        source_year_hint=None,
        column_map=LEGACY_CONTRACT_MAP,
    ),
    ContractFileSpec(
        source_file="Contratos2013.csv",
        source_schema="contracts_legacy_2010_2017",
        source_year_hint=2013,
        column_map=LEGACY_CONTRACT_MAP,
    ),
    ContractFileSpec(
        source_file="Contratos2014.csv",
        source_schema="contracts_legacy_2010_2017",
        source_year_hint=2014,
        column_map=LEGACY_CONTRACT_MAP,
    ),
    ContractFileSpec(
        source_file="Contratos2015.csv",
        source_schema="contracts_legacy_2010_2017",
        source_year_hint=2015,
        column_map=LEGACY_CONTRACT_MAP,
    ),
    ContractFileSpec(
        source_file="Contratos2016.csv",
        source_schema="contracts_legacy_2010_2017",
        source_year_hint=2016,
        column_map=LEGACY_CONTRACT_MAP,
    ),
    ContractFileSpec(
        source_file="Contratos2017 (2).csv",
        source_schema="contracts_legacy_2010_2017",
        source_year_hint=2017,
        column_map=LEGACY_CONTRACT_MAP,
    ),
    ContractFileSpec(
        source_file="Contratos2018.csv",
        source_schema="contracts_mid_2018_2022",
        source_year_hint=2018,
        column_map=MID_CONTRACT_MAP,
    ),
    ContractFileSpec(
        source_file="Contratos2019_241106101737.csv",
        source_schema="contracts_mid_2018_2022",
        source_year_hint=2019,
        column_map=MID_CONTRACT_MAP,
    ),
    ContractFileSpec(
        source_file="Contratos2020_241106100537.csv",
        source_schema="contracts_mid_2018_2022",
        source_year_hint=2020,
        column_map=MID_CONTRACT_MAP,
    ),
    ContractFileSpec(
        source_file="Contratos2021_241102110130.csv",
        source_schema="contracts_mid_2018_2022",
        source_year_hint=2021,
        column_map=MID_CONTRACT_MAP,
    ),
    ContractFileSpec(
        source_file="Contratos2022_2310241123-2.csv",
        source_schema="contracts_mid_2018_2022",
        source_year_hint=2022,
        column_map=MID_CONTRACT_MAP,
    ),
    ContractFileSpec(
        source_file="contratos_compranet_2023.csv",
        source_schema="contracts_modern_2023",
        source_year_hint=2023,
        column_map=MODERN_CONTRACT_MAP,
    ),
]

EXPEDIENTE_STANDARD_COLUMNS = [
    "expediente_id",
    "procedure_number",
    "expediente_reference",
    "expediente_title",
    "expediente_template",
    "expediente_procedure_type_raw",
    "law_name_exp",
    "announcement_name",
    "announcement_reference",
    "announcement_description",
    "announcement_operator",
    "announcement_email",
    "raw_entidad_federativa",
    "procurement_type_exp",
    "announcement_character",
    "announcement_participation_form",
    "announcement_exception_article",
    "announcement_created_at",
    "announcement_modified_at",
    "expediente_type_element",
    "expediente_procedure_status",
    "announcement_clarification_at",
    "announcement_fallo_at",
    "expediente_publication_at",
    "expediente_deadline_at",
    "announcement_url_exp",
    "expediente_source_file",
    "expediente_source_schema",
    "expediente_source_year",
    "is_report_row",
]

EXACT_PAYLOAD_COLUMNS = [
    "expediente_reference",
    "expediente_title",
    "expediente_template",
    "expediente_procedure_type_raw",
    "law_name_exp",
    "announcement_name",
    "announcement_reference",
    "announcement_description",
    "announcement_operator",
    "announcement_email",
    "raw_entidad_federativa",
    "procurement_type_exp",
    "announcement_character",
    "announcement_participation_form",
    "announcement_exception_article",
    "announcement_created_at",
    "announcement_modified_at",
    "expediente_type_element",
    "expediente_procedure_status",
    "announcement_clarification_at",
    "announcement_fallo_at",
    "expediente_publication_at",
    "expediente_deadline_at",
    "announcement_url_exp",
    "expediente_source_file",
    "expediente_source_schema",
    "expediente_source_year",
    "is_report_row",
]

CONTRACT_OUTPUT_COLUMNS = [
    "source_file",
    "source_schema",
    "source_contract_year",
    "contract_year",
    "contract_id",
    "expediente_id",
    "procedure_number",
    "expediente_match_strategy",
    "expediente_source_file",
    "expediente_source_schema",
    "expediente_source_year",
    "government_order",
    "branch_code",
    "branch_description",
    "institution_type",
    "institution_code",
    "institution_siglas",
    "institution_name",
    "uc_code",
    "uc_name",
    "uc_responsible",
    "expediente_reference",
    "cucop_code",
    "expediente_title",
    "expediente_template",
    "law_name",
    "legal_basis",
    "procurement_type",
    "procedure_type_raw",
    "procedure_family",
    "exception_article",
    "exception_description",
    "procedure_character",
    "participation_form",
    "consolidated_purchase",
    "framework_contract_raw",
    "framework_contract_id",
    "contract_plurianual",
    "external_credit",
    "financial_organization",
    "federal_program_code",
    "shcp_portfolio_code",
    "specific_budget_item",
    "consolidation_procedure_number",
    "consolidation_procedure_name",
    "consolidation_procedure_type",
    "consolidation_exception_article",
    "force_majeure_case",
    "contract_code",
    "contract_control_number",
    "contract_reference_code",
    "last_contract_reference_code",
    "contract_title",
    "contract_description",
    "contract_type_raw",
    "contract_status",
    "drc_status",
    "archived",
    "modification_agreement",
    "last_modification_agreement",
    "federal_contribution",
    "supplier_rfc",
    "supplier_name",
    "rupc_folio",
    "supplier_stratification",
    "uc_stratification",
    "supplier_country_code",
    "supplier_country_name",
    "supplier_nationality",
    "supplier_status",
    "supplier_rfc_verified",
    "supplier_auto_registered",
    "platform_origin",
    "account_managed_by",
    "contract_amount",
    "contract_currency",
    "amount_min_without_tax",
    "amount_min_with_tax",
    "amount_max_without_tax",
    "amount_max_with_tax",
    "amount_range_currency",
    "last_amount_min_without_tax",
    "last_amount_min_with_tax",
    "last_amount_max_without_tax",
    "last_amount_max_with_tax",
    "contract_publication_at",
    "contract_opening_at",
    "award_at",
    "contract_start_at",
    "contract_end_at",
    "contract_signature_at",
    "contract_signature_alt_at",
    "last_modification_end_at",
    "last_modification_signature_at",
    "expediente_procedure_type_raw",
    "expediente_type_element",
    "expediente_procedure_status",
    "announcement_reference",
    "announcement_name",
    "announcement_description",
    "announcement_operator",
    "announcement_email",
    "announcement_character",
    "announcement_participation_form",
    "announcement_exception_article",
    "announcement_created_at",
    "announcement_modified_at",
    "announcement_clarification_at",
    "announcement_fallo_at",
    "expediente_publication_at",
    "expediente_deadline_at",
    "announcement_url",
    "raw_entidad_federativa",
    "normalized_state",
    "state_normalization_status",
    "proceduretype",
    "call_publication_at",
    "call_publication_observed",
    "tendercall_eligible",
    "tendercall_table4_strict",
    "tendercall_competitive_only",
    "advertperiod_eligible",
    "advert_start_at",
    "advert_end_at",
    "advert_duration_days",
    "advert_duration_invalid",
    "singlebid",
    "singlebid_status",
]

CONTRACT_DATE_COLUMNS = [
    "award_at",
    "contract_publication_at",
    "contract_opening_at",
    "contract_start_at",
    "contract_end_at",
    "contract_signature_at",
    "contract_signature_alt_at",
    "last_modification_end_at",
    "last_modification_signature_at",
]

CONTRACT_NUMERIC_COLUMNS = [
    "contract_amount",
    "amount_min_without_tax",
    "amount_min_with_tax",
    "amount_max_without_tax",
    "amount_max_with_tax",
    "last_amount_min_without_tax",
    "last_amount_min_with_tax",
    "last_amount_max_without_tax",
    "last_amount_max_with_tax",
]

BOOLEANISH_COLUMNS = [
    "archived",
    "modification_agreement",
    "last_modification_agreement",
    "consolidated_purchase",
    "contract_plurianual",
    "external_credit",
    "supplier_rfc_verified",
    "supplier_auto_registered",
    "force_majeure_case",
]


def present(series: pd.Series) -> pd.Series:
    """Return a boolean mask for non-empty values."""

    text = series.astype("string").str.strip().str.lower()
    return series.notna() & ~text.isin(MISSING_TEXT)


def normalize_text(value: object) -> str:
    """Return a lowercase, accent-free normalized text key."""

    if value is None:
        return ""
    return re.sub(r"\s+", " ", str(value).strip().lower()).replace("ó", "o").replace(
        "í", "i"
    ).replace("á", "a").replace("é", "e").replace("ú", "u").replace("ñ", "n")


def parse_year_from_name(name: str) -> int | None:
    """Extract the first 4-digit year from a source filename."""

    match = re.search(r"(20\d{2})", name)
    if match is None:
        return None
    return int(match.group(1))


def parse_mixed_datetime(series: pd.Series) -> pd.Series:
    """Parse mixed date strings into timezone-safe naive datetimes."""

    parsed = pd.to_datetime(series, errors="coerce", format="mixed", utc=True)
    return parsed.dt.tz_localize(None)


def parse_numeric(series: pd.Series) -> pd.Series:
    """Parse numerics while tolerating blank values and commas."""

    text = series.astype("string").str.replace(",", "", regex=False).str.strip()
    text = text.where(~text.isin(MISSING_TEXT), pd.NA)
    return pd.to_numeric(text, errors="coerce")


def parse_booleanish(series: pd.Series) -> pd.Series:
    """Coerce mixed yes/no fields to pandas nullable booleans."""

    mapping = {
        "1": True,
        "si": True,
        "sí": True,
        "yes": True,
        "true": True,
        "0": False,
        "no": False,
        "false": False,
    }
    text = series.astype("string").str.strip().str.lower()
    return text.map(mapping).astype("boolean")


def repair_legacy_contract_row(row: list[str], expected_count: int) -> list[str] | None:
    """Repair a small number of malformed legacy contract rows without dropping them."""

    if len(row) == expected_count:
        return row

    if len(row) < expected_count and row:
        pieces_needed = expected_count - len(row) + 1
        pieces = row[-1].rsplit(",", pieces_needed - 1)
        if len(pieces) == pieces_needed:
            pieces[0] = pieces[0].replace('\\"', '"').strip('"')
            repaired = row[:-1] + pieces
            if len(repaired) == expected_count:
                return repaired

    if len(row) == expected_count + 1 and len(row) > 9 and row[9].startswith("Z"):
        title_left = row[7].replace('\\"', '"').rstrip('"')
        title_right = row[8].replace('\\"', '"').strip('"')
        repaired_title = f"{title_left}, {title_right}".strip(", ")
        repaired = row[:7] + [repaired_title] + row[9:]
        if len(repaired) == expected_count:
            return repaired

    if len(row) > expected_count and len(row) >= 45:
        prefix = row[:18]
        suffix_length = expected_count - 19
        if suffix_length > 0 and len(row) > 18 + suffix_length:
            overflow = row[18 : len(row) - suffix_length]
            suffix = row[len(row) - suffix_length :]
            repaired_title = ",".join(part.strip() for part in overflow if part is not None)
            repaired = prefix + [repaired_title] + suffix
            if len(repaired) == expected_count:
                return repaired

    return None


def read_contract_csv(path: Path, source_schema: str) -> pd.DataFrame:
    """Read one raw contract CSV, falling back to a row repair parser when needed."""

    try:
        return pd.read_csv(path, encoding="latin-1", low_memory=False)
    except pd.errors.ParserError:
        if source_schema != "contracts_legacy_2010_2017":
            raise

    with path.open("r", encoding="latin-1", newline="") as handle:
        header_line = handle.readline()
        header = next(csv.reader([header_line]))
        expected_count = len(header)
        rows: list[list[str]] = []
        buffer = ""
        buffer_start_line = 2

        for raw_line_number, raw_line in enumerate(handle, start=2):
            if not buffer:
                buffer_start_line = raw_line_number
            buffer += raw_line

            row = next(csv.reader([buffer]))
            if len(row) == expected_count:
                rows.append(row)
                buffer = ""
                continue

            repaired = repair_legacy_contract_row(row, expected_count)
            if repaired is not None:
                rows.append(repaired)
                buffer = ""
                continue

            if len(row) < expected_count:
                continue

            raise ValueError(
                f"Could not repair malformed row {buffer_start_line} in {path.name}."
            )

        if buffer.strip():
            row = next(csv.reader([buffer]))
            repaired = repair_legacy_contract_row(row, expected_count)
            if len(row) == expected_count:
                rows.append(row)
            elif repaired is not None:
                rows.append(repaired)
            else:
                raise ValueError(
                    f"Could not repair malformed final row {buffer_start_line} in {path.name}."
                )

    return pd.DataFrame(rows, columns=header)


def combine_prefer_left(left: pd.Series, right: pd.Series) -> pd.Series:
    """Prefer left values and fill blanks with right values."""

    return left.where(present(left), right)


def classify_procedure_family(value: object) -> str:
    """Map raw procedure labels to a shared procedure family."""

    key = normalize_text(value)
    if "adjudic" in key:
        return "adjudicacion_directa"
    if "invit" in key:
        return "invitacion"
    if "licit" in key:
        return "licitacion_publica"
    if "entes public" in key or "entre entes" in key:
        return "entes_publicos"
    if not key:
        return "desconocido"
    return "otras"


def derive_contract_year(df: pd.DataFrame, source_year_hint: int | None) -> pd.Series:
    """Derive a row-level contract year for partitioning."""

    year = df["contract_start_at"].dt.year.astype("Int64")
    for column in (
        "contract_signature_at",
        "contract_signature_alt_at",
        "award_at",
        "contract_publication_at",
    ):
        year = year.fillna(df[column].dt.year.astype("Int64"))

    proc_year = pd.to_numeric(
        df["procedure_number"].astype("string").str.extract(r"(20\d{2})(?!.*20\d{2})")[0],
        errors="coerce",
    ).astype("Int64")
    year = year.fillna(proc_year)

    if source_year_hint is not None:
        year = year.fillna(pd.Series(source_year_hint, index=df.index, dtype="Int64"))

    return year


def standardize_contracts(spec: ContractFileSpec) -> pd.DataFrame:
    """Load and standardize one raw contract file."""

    path = CONTRACTS_DIR / spec.source_file
    df = read_contract_csv(path, spec.source_schema)
    df = df.rename(columns=spec.column_map)

    for column in CONTRACT_OUTPUT_COLUMNS:
        if column not in df.columns:
            df[column] = pd.NA

    for column in CONTRACT_DATE_COLUMNS:
        df[column] = parse_mixed_datetime(df[column])
    for column in CONTRACT_NUMERIC_COLUMNS:
        df[column] = parse_numeric(df[column])
    for column in BOOLEANISH_COLUMNS:
        df[column] = parse_booleanish(df[column])

    df["expediente_id"] = df["expediente_id"].astype("string").str.strip()
    df["procedure_number"] = df["procedure_number"].astype("string").str.strip()

    df["source_file"] = spec.source_file
    df["source_schema"] = spec.source_schema
    df["contract_id"] = [
        f"{spec.source_file}::{row_number:07d}" for row_number in range(1, len(df) + 1)
    ]
    df["procedure_family"] = df["procedure_type_raw"].map(classify_procedure_family)
    df["contract_year"] = derive_contract_year(df, spec.source_year_hint)
    df["source_contract_year"] = df["contract_year"]
    if spec.source_year_hint is not None:
        df["source_contract_year"] = pd.Series(
            spec.source_year_hint, index=df.index, dtype="Int64"
        )

    return df


def standardize_expediente_file(path: Path) -> pd.DataFrame:
    """Load and standardize one expediente file."""

    columns = list(pd.read_csv(path, nrows=0, encoding="latin-1").columns)

    if "Tipo elemento" in columns:
        schema = "expedientes_modern_2023"
        usecols = [
            "Código del expediente",
            "Referencia del expediente",
            "Título del expediente",
            "Ley",
            "Tipo elemento",
            "Tipo Procedimiento",
            "Artículo de excepción",
            "Número de procedimiento/proyecto",
            "Referencia anuncio",
            "Nombre anuncio",
            "Descripción anuncio",
            "Operador anuncio",
            "Correo anuncio",
            "Tipo de contratación",
            "Carácter del anuncio",
            "Forma de participación",
            "Entidad Federativa",
            "Fecha publicación",
            "Estatus procedimiento",
            "Fecha apertura",
            "Fecha y hora junta de aclaraciones",
            "Fecha de fallo",
            "Dirección del anuncio",
        ]
        rename = {
            "Código del expediente": "expediente_id",
            "Referencia del expediente": "expediente_reference",
            "Título del expediente": "expediente_title",
            "Ley": "law_name_exp",
            "Tipo elemento": "expediente_type_element",
            "Tipo Procedimiento": "expediente_procedure_type_raw",
            "Artículo de excepción": "announcement_exception_article",
            "Número de procedimiento/proyecto": "procedure_number",
            "Referencia anuncio": "announcement_reference",
            "Nombre anuncio": "announcement_name",
            "Descripción anuncio": "announcement_description",
            "Operador anuncio": "announcement_operator",
            "Correo anuncio": "announcement_email",
            "Tipo de contratación": "procurement_type_exp",
            "Carácter del anuncio": "announcement_character",
            "Forma de participación": "announcement_participation_form",
            "Entidad Federativa": "raw_entidad_federativa",
            "Fecha publicación": "expediente_publication_at",
            "Estatus procedimiento": "expediente_procedure_status",
            "Fecha apertura": "expediente_deadline_at",
            "Fecha y hora junta de aclaraciones": "announcement_clarification_at",
            "Fecha de fallo": "announcement_fallo_at",
            "Dirección del anuncio": "announcement_url_exp",
        }
    elif "Plantilla del expediente" in columns and "Número del procedimiento" in columns:
        schema = "expedientes_mid_2019_2022"
        usecols = [
            "Código del expediente",
            "Número del procedimiento",
            "Carácter del procedimiento",
            "Forma del procedimiento",
            "Artículo de excepción",
            "REFERENCIA_EXPEDIENTE"
            if "REFERENCIA_EXPEDIENTE" in columns
            else "Referencia del expediente",
            "Título del expediente",
            "Plantilla del expediente",
            "Descripción del Anuncio",
            "Operador",
            "Correo electrónico",
            "Entidad federativa",
            "Tipo de contratación",
            "Publicación del anuncio",
            "Vigencia del anuncio",
            "Clave COG",
            "Fecha de creación",
            "Fecha de última modificacion",
            "Dirección del anuncio",
        ]
        rename = {
            "Código del expediente": "expediente_id",
            "Número del procedimiento": "procedure_number",
            "Carácter del procedimiento": "announcement_character",
            "Forma del procedimiento": "announcement_participation_form",
            "Artículo de excepción": "announcement_exception_article",
            "REFERENCIA_EXPEDIENTE": "expediente_reference",
            "Referencia del expediente": "expediente_reference",
            "Título del expediente": "expediente_title",
            "Plantilla del expediente": "expediente_template",
            "Descripción del Anuncio": "announcement_description",
            "Operador": "announcement_operator",
            "Correo electrónico": "announcement_email",
            "Entidad federativa": "raw_entidad_federativa",
            "Tipo de contratación": "procurement_type_exp",
            "Publicación del anuncio": "expediente_publication_at",
            "Vigencia del anuncio": "expediente_deadline_at",
            "Fecha de creación": "announcement_created_at",
            "Fecha de última modificacion": "announcement_modified_at",
            "Dirección del anuncio": "announcement_url_exp",
        }
    elif "Plantilla del expediente" in columns:
        schema = "expedientes_2018"
        usecols = [
            "Código del expediente",
            "Referencia del expediente",
            "Título del expediente",
            "Plantilla del expediente",
            "Descripción del Anuncio",
            "Operador",
            "Correo electrónico",
            "Entidad federativa",
            "Tipo de contratación",
            "Publicación del anuncio",
            "Vigencia del anuncio",
            "Dirección del anuncio",
        ]
        rename = {
            "Código del expediente": "expediente_id",
            "Referencia del expediente": "expediente_reference",
            "Título del expediente": "expediente_title",
            "Plantilla del expediente": "expediente_template",
            "Descripción del Anuncio": "announcement_description",
            "Operador": "announcement_operator",
            "Correo electrónico": "announcement_email",
            "Entidad federativa": "raw_entidad_federativa",
            "Tipo de contratación": "procurement_type_exp",
            "Publicación del anuncio": "expediente_publication_at",
            "Vigencia del anuncio": "expediente_deadline_at",
            "Dirección del anuncio": "announcement_url_exp",
        }
    else:
        schema = "expedientes_legacy_2010_2017"
        usecols = [
            "CODIGO_EXPEDIENTE",
            "NUMERO_PROCEDIMIENTO",
            "REFERENCIA_EXPEDIENTE",
            "TIPO_EXPEDIENTE",
            "DESCRIPCION_EXPEDIENTE",
            "DESCRIPCION_ANUNCIO",
            "OPERADOR",
            "CORREO",
            "ENTIDAD_FEDERATIVA",
            "TIPO_CONTRATACION",
            "PUBLICACION_ANUNCIO",
            "VIGENCIA_ANUNCIO",
            "LIGA_ANUNCIO",
        ]
        rename = {
            "CODIGO_EXPEDIENTE": "expediente_id",
            "NUMERO_PROCEDIMIENTO": "procedure_number",
            "REFERENCIA_EXPEDIENTE": "expediente_reference",
            "TIPO_EXPEDIENTE": "expediente_template",
            "DESCRIPCION_EXPEDIENTE": "expediente_title",
            "DESCRIPCION_ANUNCIO": "announcement_description",
            "OPERADOR": "announcement_operator",
            "CORREO": "announcement_email",
            "ENTIDAD_FEDERATIVA": "raw_entidad_federativa",
            "TIPO_CONTRATACION": "procurement_type_exp",
            "PUBLICACION_ANUNCIO": "expediente_publication_at",
            "VIGENCIA_ANUNCIO": "expediente_deadline_at",
            "LIGA_ANUNCIO": "announcement_url_exp",
        }

    df = pd.read_csv(path, usecols=usecols, encoding="latin-1", low_memory=False)
    df = df.rename(columns=rename)

    for column in EXPEDIENTE_STANDARD_COLUMNS:
        if column not in df.columns:
            df[column] = pd.NA

    # Older files use the template as the closest procedure-type indicator.
    if "expediente_template" in df.columns:
        df["expediente_procedure_type_raw"] = combine_prefer_left(
            df["expediente_procedure_type_raw"], df["expediente_template"]
        )

    for column in (
        "announcement_created_at",
        "announcement_modified_at",
        "announcement_clarification_at",
        "announcement_fallo_at",
        "expediente_publication_at",
        "expediente_deadline_at",
    ):
        df[column] = parse_mixed_datetime(df[column])

    df["expediente_source_file"] = path.name
    df["expediente_source_schema"] = schema
    df["expediente_source_year"] = pd.Series(
        parse_year_from_name(path.name), index=df.index, dtype="Int64"
    )
    df["is_report_row"] = df["expediente_template"].map(
        lambda value: "reporte de otras contrataciones" in normalize_text(value)
    ).astype("boolean")

    return df[EXPEDIENTE_STANDARD_COLUMNS]


def build_expediente_match_tables(expedientes: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Create ranked exact and fallback lookup tables from expediente rows."""

    ranked = expedientes.copy()
    ranked["has_both_announcement_dates"] = (
        ranked["expediente_publication_at"].notna() & ranked["expediente_deadline_at"].notna()
    )
    ranked["has_any_announcement_dates"] = (
        ranked["expediente_publication_at"].notna() | ranked["expediente_deadline_at"].notna()
    )
    ranked["publication_sort_at"] = ranked["expediente_publication_at"].fillna(
        pd.Timestamp.max
    )

    sort_columns = [
        "expediente_id",
        "procedure_number",
        "is_report_row",
        "has_both_announcement_dates",
        "has_any_announcement_dates",
        "publication_sort_at",
        "expediente_source_file",
    ]
    ranked = ranked.sort_values(
        sort_columns,
        ascending=[True, True, True, False, False, True, True],
        na_position="last",
    )

    exact = ranked[present(ranked["procedure_number"])].drop_duplicates(
        ["expediente_id", "procedure_number"], keep="first"
    )
    fallback = ranked.sort_values(
        [
            "expediente_id",
            "is_report_row",
            "has_both_announcement_dates",
            "has_any_announcement_dates",
            "publication_sort_at",
            "expediente_source_file",
        ],
        ascending=[True, True, False, False, True, True],
        na_position="last",
    ).drop_duplicates("expediente_id", keep="first")

    exact_lookup = exact[
        ["expediente_id", "procedure_number", *EXACT_PAYLOAD_COLUMNS]
    ].rename(columns={column: f"exact_{column}" for column in EXACT_PAYLOAD_COLUMNS})
    fallback_lookup = fallback[
        ["expediente_id", "procedure_number", *EXACT_PAYLOAD_COLUMNS]
    ].rename(
        columns={
            "procedure_number": "fallback_procedure_number",
            **{column: f"fallback_{column}" for column in EXACT_PAYLOAD_COLUMNS},
        }
    )

    return exact_lookup, fallback_lookup


def match_expedientes(
    contracts: pd.DataFrame, exact_lookup: pd.DataFrame, fallback_lookup: pd.DataFrame
) -> pd.DataFrame:
    """Attach ranked expediente information to standardized contracts."""

    merged = contracts.merge(
        exact_lookup, on=["expediente_id", "procedure_number"], how="left"
    )
    merged = merged.merge(fallback_lookup, on="expediente_id", how="left")

    exact_matched = present(merged["exact_expediente_source_file"])
    contract_proc_missing = ~present(merged["procedure_number"])
    fallback_proc_missing = ~present(merged["fallback_procedure_number"])
    fallback_allowed = (~exact_matched) & present(merged["expediente_id"]) & (
        contract_proc_missing | fallback_proc_missing
    )
    fallback_matched = fallback_allowed & present(merged["fallback_expediente_source_file"])

    merged["expediente_match_strategy"] = pd.Series("unmatched", index=merged.index)
    merged.loc[exact_matched, "expediente_match_strategy"] = "exact_procedure_number"
    merged.loc[fallback_matched, "expediente_match_strategy"] = "fallback_expediente_id"

    for column in EXACT_PAYLOAD_COLUMNS:
        exact_column = f"exact_{column}"
        fallback_column = f"fallback_{column}"
        merged[column] = merged[exact_column]
        merged.loc[fallback_matched, column] = merged.loc[fallback_matched, fallback_column]
        merged.loc[~(exact_matched | fallback_matched), column] = pd.NA

    return merged


def add_state_columns(df: pd.DataFrame) -> pd.DataFrame:
    """Normalize raw state names into the shared earthquake-compatible convention."""

    df = df.copy()
    normalized = df["raw_entidad_federativa"].map(normalize_mexico_state_name)
    raw_present = present(df["raw_entidad_federativa"])

    status = pd.Series("missing", index=df.index, dtype="string")
    status.loc[raw_present] = "unmapped"
    status.loc[normalized.notna()] = "mapped"

    df["normalized_state"] = pd.Series(normalized, index=df.index, dtype="string")
    df["state_normalization_status"] = status
    return df


def finalize_contract_chunk(df: pd.DataFrame) -> pd.DataFrame:
    """Derive final analytic fields from matched contract rows."""

    df = add_state_columns(df)

    df["announcement_url"] = combine_prefer_left(
        df["announcement_url"], df["announcement_url_exp"]
    )
    df["law_name"] = combine_prefer_left(df["law_name"], df["law_name_exp"])
    df["procurement_type"] = combine_prefer_left(
        df["procurement_type"], df["procurement_type_exp"]
    )
    df["procedure_character"] = combine_prefer_left(
        df["procedure_character"], df["announcement_character"]
    )
    df["participation_form"] = combine_prefer_left(
        df["participation_form"], df["announcement_participation_form"]
    )
    df["exception_article"] = combine_prefer_left(
        df["exception_article"], df["announcement_exception_article"]
    )
    df["procedure_type_raw"] = combine_prefer_left(
        df["procedure_type_raw"], df["expediente_procedure_type_raw"]
    )
    df["procedure_family"] = df["procedure_type_raw"].map(classify_procedure_family)

    df["call_publication_at"] = combine_prefer_left(
        df["contract_publication_at"], df["expediente_publication_at"]
    )
    df["advert_start_at"] = df["call_publication_at"]
    df["advert_end_at"] = combine_prefer_left(
        df["contract_opening_at"], df["expediente_deadline_at"]
    )
    df["advert_duration_days"] = (
        df["advert_end_at"] - df["advert_start_at"]
    ).dt.total_seconds() / 86400
    df["advert_duration_invalid"] = (
        df["advert_start_at"].notna()
        & df["advert_end_at"].notna()
        & (df["advert_duration_days"] < 0)
    ).astype("boolean")

    df["call_publication_observed"] = df["call_publication_at"].notna().astype("boolean")
    df["tendercall_eligible"] = df["procedure_family"].isin(COMPETITIVE_FAMILIES).astype(
        "boolean"
    )
    df["advertperiod_eligible"] = df["tendercall_eligible"].copy()

    df["proceduretype"] = pd.Series(1, index=df.index, dtype="Int8")
    df.loc[df["procedure_family"] == "licitacion_publica", "proceduretype"] = 0

    df["tendercall_table4_strict"] = pd.Series(1, index=df.index, dtype="Int8")
    competitive_with_call = df["tendercall_eligible"].fillna(False) & df[
        "call_publication_observed"
    ].fillna(False)
    df.loc[competitive_with_call, "tendercall_table4_strict"] = 0

    df["tendercall_competitive_only"] = pd.Series(pd.NA, index=df.index, dtype="Int8")
    competitive_mask = df["tendercall_eligible"].fillna(False)
    df.loc[competitive_mask, "tendercall_competitive_only"] = 1
    df.loc[competitive_with_call, "tendercall_competitive_only"] = 0

    df["singlebid"] = pd.Series(pd.NA, index=df.index, dtype="Int8")
    df["singlebid_status"] = "unavailable_in_uploaded_structured_files"

    return df[CONTRACT_OUTPUT_COLUMNS].copy()


def build_schema_audit(
    df: pd.DataFrame, same_year_match_strategy: pd.Series
) -> dict[str, object]:
    """Summarize schema and enrichment coverage for one contract-year chunk."""

    same_year_match_rate = (
        same_year_match_strategy.ne("unmatched").mean() if len(same_year_match_strategy) else 0.0
    )
    competitive_mask = df["procedure_family"].isin(COMPETITIVE_FAMILIES)
    advert_dates = df["advert_start_at"].notna() & df["advert_end_at"].notna()

    return {
        "contract_year": int(df["contract_year"].iat[0]),
        "source_file": df["source_file"].iat[0],
        "source_schema": df["source_schema"].iat[0],
        "raw_row_count": int(len(df)),
        "canonical_row_count": int(len(df)),
        "same_year_expediente_match_rate": same_year_match_rate,
        "all_year_expediente_match_rate": df["expediente_match_strategy"]
        .ne("unmatched")
        .mean(),
        "exact_match_rate": df["expediente_match_strategy"]
        .eq("exact_procedure_number")
        .mean(),
        "fallback_match_rate": df["expediente_match_strategy"]
        .eq("fallback_expediente_id")
        .mean(),
        "normalized_state_rate": df["state_normalization_status"].eq("mapped").mean(),
        "missing_state_rate": df["state_normalization_status"].eq("missing").mean(),
        "unmapped_state_rate": df["state_normalization_status"].eq("unmapped").mean(),
        "competitive_row_rate": competitive_mask.mean(),
        "call_publication_observed_rate": df["call_publication_observed"].fillna(False).mean(),
        "advert_dates_available_rate": advert_dates.mean(),
        "advert_duration_invalid_rate": df["advert_duration_invalid"].fillna(False).mean(),
    }


def build_table4_audit(df: pd.DataFrame) -> dict[str, object]:
    """Summarize Table 4 variable readiness for one contract-year chunk."""

    competitive_mask = df["tendercall_eligible"].fillna(False)
    advert_dates = df["advert_start_at"].notna() & df["advert_end_at"].notna()
    contract_pub_present = df["contract_publication_at"].notna()
    contract_open_present = df["contract_opening_at"].notna()
    exp_pub_fallback = (
        df["call_publication_at"].notna()
        & df["contract_publication_at"].isna()
        & df["expediente_publication_at"].notna()
    )
    exp_end_fallback = (
        df["advert_end_at"].notna()
        & df["contract_opening_at"].isna()
        & df["expediente_deadline_at"].notna()
    )

    return {
        "contract_year": int(df["contract_year"].iat[0]),
        "rows": int(len(df)),
        "proceduretype_non_missing_rate": df["proceduretype"].notna().mean(),
        "tendercall_table4_strict_non_missing_rate": df[
            "tendercall_table4_strict"
        ].notna().mean(),
        "tendercall_competitive_only_non_missing_rate": df[
            "tendercall_competitive_only"
        ].notna().mean(),
        "tendercall_eligible_rate": competitive_mask.mean(),
        "call_publication_observed_rate_all": df["call_publication_observed"]
        .fillna(False)
        .mean(),
        "call_publication_observed_rate_competitive": df.loc[
            competitive_mask, "call_publication_observed"
        ]
        .fillna(False)
        .mean()
        if competitive_mask.any()
        else 0.0,
        "contract_publication_present_rate": contract_pub_present.mean(),
        "expediente_publication_fallback_rate": exp_pub_fallback.mean(),
        "advertperiod_eligible_rate": df["advertperiod_eligible"].fillna(False).mean(),
        "advert_dates_available_rate_all": advert_dates.mean(),
        "advert_dates_available_rate_competitive": advert_dates.loc[competitive_mask].mean()
        if competitive_mask.any()
        else 0.0,
        "contract_opening_present_rate": contract_open_present.mean(),
        "expediente_deadline_fallback_rate": exp_end_fallback.mean(),
        "advert_duration_invalid_rate": df["advert_duration_invalid"].fillna(False).mean(),
        "singlebid_non_missing_rate": df["singlebid"].notna().mean(),
        "singlebid_status": "unavailable_in_uploaded_structured_files",
    }


def write_partition(df: pd.DataFrame, contract_year: int) -> None:
    """Write one Parquet partition for a single contract year."""

    partition_dir = MASTER_OUTPUT_DIR / f"contract_year={contract_year}"
    partition_dir.mkdir(parents=True, exist_ok=True)
    df.to_parquet(partition_dir / "data.parquet", index=False)


def load_all_expedientes() -> pd.DataFrame:
    """Load all expediente files through 2023 into one standardized table."""

    expediente_paths = sorted(CONTRACTS_DIR.glob("ExpedientesPublicados*.csv")) + sorted(
        CONTRACTS_DIR.glob("expedientes_compranet_2023.csv")
    )
    frames = [standardize_expediente_file(path) for path in expediente_paths]
    expedientes = pd.concat(frames, ignore_index=True)
    expedientes = expedientes[
        expedientes["expediente_source_year"].between(TARGET_START_YEAR, TARGET_END_YEAR)
    ].copy()
    expedientes["expediente_id"] = expedientes["expediente_id"].astype("string").str.strip()
    expedientes["procedure_number"] = expedientes["procedure_number"].astype("string").str.strip()
    return expedientes


def validate_outputs(
    raw_rows_processed: int, schema_audit: pd.DataFrame, table4_audit: pd.DataFrame
) -> dict[str, object]:
    """Run lightweight validation checks over the generated outputs."""

    partition_files = sorted(MASTER_OUTPUT_DIR.glob("contract_year=*/data.parquet"))
    if not partition_files:
        raise ValueError("No Parquet partition files were written to the master output.")

    master = pd.concat(
        [
            pd.read_parquet(
                path,
                columns=["contract_year", "state_normalization_status"],
            )
            for path in partition_files
        ],
        ignore_index=True,
    )
    if len(master) != raw_rows_processed:
        raise ValueError(
            f"Row preservation failed: expected {raw_rows_processed}, found {len(master)}."
        )

    if set(master["state_normalization_status"].dropna()) - {"mapped", "missing", "unmapped"}:
        raise ValueError("Unexpected state normalization status values found.")

    if not schema_audit["all_year_expediente_match_rate"].ge(
        schema_audit["same_year_expediente_match_rate"]
    ).all():
        raise ValueError("All-year expediente matching underperformed same-year matching.")

    focus_years = schema_audit["contract_year"].between(2013, 2017)
    if focus_years.any() and not (
        schema_audit.loc[focus_years, "all_year_expediente_match_rate"]
        > schema_audit.loc[focus_years, "same_year_expediente_match_rate"]
    ).any():
        raise ValueError("Expected cross-year expediente improvement was not observed for 2013-2017.")

    return {
        "master_rows": int(len(master)),
        "audit_rows": int(len(schema_audit)),
        "table4_audit_rows": int(len(table4_audit)),
        "contract_years": sorted(master["contract_year"].dropna().astype(int).unique().tolist()),
    }


def build_contract_master() -> dict[str, object]:
    """Build the contract master dataset and audit outputs."""

    MASTER_OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

    expedientes = load_all_expedientes()
    all_year_exact, all_year_fallback = build_expediente_match_tables(expedientes)
    same_year_lookup_cache: dict[int, tuple[pd.DataFrame, pd.DataFrame]] = {}

    raw_rows_processed = 0
    schema_rows: list[dict[str, object]] = []
    table4_rows: list[dict[str, object]] = []

    for spec in CONTRACT_SPECS:
        print(f"Loading contracts from {spec.source_file}...", flush=True)
        contracts = standardize_contracts(spec)
        contracts = contracts[
            contracts["contract_year"].between(TARGET_START_YEAR, TARGET_END_YEAR)
        ].copy()

        for contract_year, chunk in contracts.groupby("contract_year", sort=True):
            contract_year = int(contract_year)
            print(
                f"Processing contract_year={contract_year} from {spec.source_file} "
                f"({len(chunk):,} rows)...",
                flush=True,
            )
            raw_rows_processed += len(chunk)

            matched_all_year = match_expedientes(chunk, all_year_exact, all_year_fallback)

            if contract_year not in same_year_lookup_cache:
                year_expedientes = expedientes[
                    expedientes["expediente_source_year"] == contract_year
                ].copy()
                same_year_lookup_cache[contract_year] = build_expediente_match_tables(
                    year_expedientes
                )

            same_year_exact, same_year_fallback = same_year_lookup_cache[contract_year]
            matched_same_year = match_expedientes(
                chunk, same_year_exact, same_year_fallback
            )

            finalized = finalize_contract_chunk(matched_all_year)
            write_partition(finalized, contract_year)
            print(
                f"Wrote partition contract_year={contract_year} "
                f"({len(finalized):,} rows).",
                flush=True,
            )
            schema_rows.append(
                build_schema_audit(
                    finalized, matched_same_year["expediente_match_strategy"]
                )
            )
            table4_rows.append(build_table4_audit(finalized))

    schema_audit = pd.DataFrame(schema_rows).sort_values("contract_year")
    table4_audit = pd.DataFrame(table4_rows).sort_values("contract_year")
    schema_audit.to_csv(SCHEMA_AUDIT_PATH, index=False)
    table4_audit.to_csv(TABLE4_AUDIT_PATH, index=False)

    return validate_outputs(raw_rows_processed, schema_audit, table4_audit)


def main() -> None:
    """CLI entrypoint."""

    summary = build_contract_master()
    print("Built contract master successfully.")
    for key, value in summary.items():
        print(f"{key}: {value}")


if __name__ == "__main__":
    main()
