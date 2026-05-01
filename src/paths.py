"""Project path helpers shared by notebooks and scripts."""

from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = PROJECT_ROOT / "data"
DOCS_DIR = PROJECT_ROOT / "docs"
LITERATURE_DIR = DOCS_DIR / "literature"
NOTEBOOKS_DIR = PROJECT_ROOT / "notebooks"
SRC_DIR = PROJECT_ROOT / "src"
OUTPUTS_DIR = PROJECT_ROOT / "outputs"
CONTRACTS_DIR = DATA_DIR / "contracts"
CONTRACT_DEFINITIONS_DIR = DATA_DIR / "contract_definitions"

EMDAT_FILE = DATA_DIR / "emdat.xlsx"
