"""Excel/CSV import met validatie conform PRD §8."""

from __future__ import annotations

import csv
import re
from dataclasses import dataclass, field
from typing import List, Optional
from openpyxl import load_workbook


@dataclass
class RowResult:
    row_num: int
    sku: str
    ean: str
    prijs: float
    ok: bool
    errors: list = field(default_factory=list)


def _normalize_ean(raw) -> str:
    """Zero-pad EAN to 13 digits."""
    s = str(raw).strip().split(".")[0]  # drop decimals if read as float
    return s.zfill(13)


def _normalize_prijs(raw) -> float | None:
    """Convert price: comma→dot, validate range."""
    if raw is None:
        return None
    if isinstance(raw, str):
        raw = raw.strip().replace(",", ".").replace("€", "").replace(" ", "")
    try:
        return float(raw)
    except (ValueError, TypeError):
        return None


def _detect_columns(header_row) -> dict:
    """Auto-detect column indexes from header names."""
    mapping = {"sku": None, "ean": None, "prijs": None}
    sku_names = {"sku", "artikelnummer", "article", "product_id", "item"}
    ean_names = {"ean", "ean13", "ean_code", "barcode", "gtin"}
    prijs_names = {"prijs", "prijs_ikwillem", "price", "verkoopprijs", "prijs ikwillem"}

    for idx, cell in enumerate(header_row):
        val = str(cell.value).strip().lower() if cell.value else ""
        if val in sku_names:
            mapping["sku"] = idx
        elif val in ean_names:
            mapping["ean"] = idx
        elif val in prijs_names or "prijs" in val or "price" in val:
            mapping["prijs"] = idx

    return mapping


def _detect_columns_csv(header_row: list[str]) -> dict:
    """Auto-detect column indexes from CSV header strings."""
    mapping = {"sku": None, "ean": None, "prijs": None}
    sku_names = {"sku", "artikelnummer", "article", "product_id", "item"}
    ean_names = {"ean", "ean13", "ean_code", "barcode", "gtin"}
    prijs_names = {"prijs", "prijs_ikwillem", "price", "verkoopprijs", "prijs ikwillem"}

    for idx, val in enumerate(header_row):
        val = val.strip().lower() if val else ""
        if val in sku_names:
            mapping["sku"] = idx
        elif val in ean_names:
            mapping["ean"] = idx
        elif val in prijs_names or "prijs" in val or "price" in val:
            mapping["prijs"] = idx

    return mapping


def _validate_row(row_num: int, raw_sku, raw_ean, raw_prijs) -> RowResult:
    """Validate a single row and return a RowResult."""
    errors = []

    # SKU
    sku = str(raw_sku).strip() if raw_sku else ""
    if not sku:
        errors.append("SKU is leeg")

    # EAN
    ean = _normalize_ean(raw_ean) if raw_ean is not None else ""
    if not re.match(r"^\d{13}$", ean):
        errors.append(f"EAN '{raw_ean}' is geen geldige 13-cijferige EAN")

    # Prijs
    prijs = _normalize_prijs(raw_prijs)
    if prijs is None:
        errors.append(f"Prijs '{raw_prijs}' is niet geldig")
    elif prijs == 0:
        errors.append("Prijs = 0 is niet toegestaan")
    elif prijs < 0:
        errors.append(f"Negatieve prijs ({prijs}) overgeslagen")
    elif prijs > 50_000:
        errors.append(f"Prijs > €50.000 ({prijs}) overgeslagen")

    ok = len(errors) == 0
    return RowResult(
        row_num=row_num,
        sku=sku,
        ean=ean,
        prijs=prijs if prijs and prijs > 0 and prijs <= 50_000 else 0,
        ok=ok,
        errors=errors,
    )


def parse_csv(file_path: str) -> list[RowResult]:
    """Parse CSV file and return validation results per row."""
    results = []

    # Detect delimiter (comma or semicolon)
    with open(file_path, "r", encoding="utf-8-sig") as f:
        sample = f.read(2048)
    delimiter = ";" if sample.count(";") > sample.count(",") else ","

    with open(file_path, "r", encoding="utf-8-sig") as f:
        reader = csv.reader(f, delimiter=delimiter)
        all_rows = list(reader)

    if not all_rows:
        return results

    # Detect columns from header
    col_map = _detect_columns_csv(all_rows[0])
    sku_idx = col_map["sku"] if col_map["sku"] is not None else 0
    ean_idx = col_map["ean"] if col_map["ean"] is not None else 1
    prijs_idx = col_map["prijs"] if col_map["prijs"] is not None else 2

    for i, row in enumerate(all_rows[1:], start=2):
        if not row or all(c.strip() == "" for c in row):
            continue

        raw_sku = row[sku_idx] if sku_idx < len(row) else None
        raw_ean = row[ean_idx] if ean_idx < len(row) else None
        raw_prijs = row[prijs_idx] if prijs_idx < len(row) else None

        results.append(_validate_row(i, raw_sku, raw_ean, raw_prijs))

    return results


def parse_excel(file_path: str) -> list[RowResult]:
    """Parse Excel file and return validation results per row."""
    wb = load_workbook(file_path, read_only=True)
    ws = wb.active
    results = []

    all_rows = list(ws.iter_rows(min_row=1, values_only=False))
    if not all_rows:
        wb.close()
        return results

    # Detect columns from header
    col_map = _detect_columns(all_rows[0])
    sku_idx = col_map["sku"] if col_map["sku"] is not None else 0
    ean_idx = col_map["ean"] if col_map["ean"] is not None else 1
    prijs_idx = col_map["prijs"] if col_map["prijs"] is not None else 2

    rows = all_rows[1:]  # skip header

    for i, row in enumerate(rows, start=2):
        cells = [c.value for c in row]
        if all(c is None for c in cells):
            continue

        raw_sku = cells[sku_idx] if sku_idx < len(cells) else None
        raw_ean = cells[ean_idx] if ean_idx < len(cells) else None
        raw_prijs = cells[prijs_idx] if prijs_idx < len(cells) else None

        results.append(_validate_row(i, raw_sku, raw_ean, raw_prijs))

    wb.close()
    return results


def parse_file(file_path: str) -> list[RowResult]:
    """Parse Excel or CSV file based on extension."""
    if file_path.lower().endswith(".csv"):
        return parse_csv(file_path)
    else:
        return parse_excel(file_path)
