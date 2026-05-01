"""Helpers for loading the local EM-DAT workbook."""

from pathlib import Path
from typing import Union

import pandas as pd

from src.paths import EMDAT_FILE

PathLike = Union[str, Path]

DATA_SHEET = "EM-DAT Data"
INFO_SHEET = "EM-DAT Info"


def load_emdat_data(path: PathLike = EMDAT_FILE) -> pd.DataFrame:
    """Load the main EM-DAT worksheet."""

    return pd.read_excel(Path(path), sheet_name=DATA_SHEET)


def load_emdat_info(path: PathLike = EMDAT_FILE) -> pd.DataFrame:
    """Load the EM-DAT workbook information worksheet."""

    return pd.read_excel(Path(path), sheet_name=INFO_SHEET)
