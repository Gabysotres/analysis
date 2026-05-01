"""Utilities for normalizing Mexico state names across datasets."""

from __future__ import annotations

import unicodedata

CANONICAL_MEXICO_STATES = {
    "aguascalientes": "Aguascalientes",
    "baja california": "Baja California",
    "baja california sur": "Baja California Sur",
    "campeche": "Campeche",
    "chiapas": "Chiapas",
    "chihuahua": "Chihuahua",
    "ciudad de mexico": "Distrito Federal",
    "coahuila": "Coahuila",
    "coahuila de zaragoza": "Coahuila",
    "colima": "Colima",
    "durango": "Durango",
    "guanajuato": "Guanajuato",
    "guerrero": "Guerrero",
    "hidalgo": "Hidalgo",
    "jalisco": "Jalisco",
    "mexico": "Mexico",
    "estado de mexico": "Mexico",
    "michoacan": "Michoacan",
    "michoacan de ocampo": "Michoacan",
    "morelos": "Morelos",
    "nayarit": "Nayarit",
    "nuevo leon": "Nuevo Leon",
    "oaxaca": "Oaxaca",
    "puebla": "Puebla",
    "queretaro": "Queretaro",
    "queretaro de arteaga": "Queretaro",
    "quintana roo": "Quintana Roo",
    "san luis potosi": "San Luis Potosi",
    "sinaloa": "Sinaloa",
    "sonora": "Sonora",
    "tabasco": "Tabasco",
    "tamaulipas": "Tamaulipas",
    "tlaxcala": "Tlaxcala",
    "veracruz": "Veracruz",
    "veracruz de ignacio de la llave": "Veracruz",
    "yucatan": "Yucatan",
    "zacatecas": "Zacatecas",
    "distrito federal": "Distrito Federal",
}

MISSING_STATE_TOKENS = {
    "",
    "no especificado",
    "no especificado por la uc",
    "sin definir",
    "nan",
    "none",
}


def normalize_state_key(value: object) -> str:
    """Return a normalized lookup key for a state-like string."""

    if value is None:
        return ""

    normalized = unicodedata.normalize("NFKD", str(value))
    ascii_text = "".join(
        character for character in normalized if not unicodedata.combining(character)
    )
    return " ".join(ascii_text.strip().lower().split())


def normalize_mexico_state_name(value: object) -> str | None:
    """Map a raw state value to the shared canonical naming convention."""

    key = normalize_state_key(value)
    if key in MISSING_STATE_TOKENS:
        return None
    return CANONICAL_MEXICO_STATES.get(key)
