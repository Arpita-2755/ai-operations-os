"""File reading, entity detection and column-mapping suggestions (WP-064, Data Science).

Matching combines (a) header similarity against canonical names and synonyms and (b) value profiling (does the
column look like dates / numbers / codes?). Each suggestion carries a confidence so the wizard can ask the user to
confirm low-confidence mappings instead of guessing silently.
"""

from __future__ import annotations

import csv
import io
import re
from dataclasses import dataclass
from difflib import SequenceMatcher

import pandas as pd

from data.pipeline.schemas import ENTITIES, EntitySchema, FieldSpec

MAX_ROWS = 200_000


class FileFormatError(ValueError):
    """Raised for unreadable / unsupported uploads (message is safe to show to the user)."""


def read_table(content: bytes, filename: str) -> pd.DataFrame:
    """Read CSV/TSV/XLSX into a DataFrame of *strings* (typing happens later, with explicit rules)."""
    name = filename.lower()
    if name.endswith((".xlsx", ".xlsm")):
        if not content.startswith(b"PK"):
            raise FileFormatError("File extension is .xlsx but the content is not an Excel workbook")
        try:
            df = pd.read_excel(io.BytesIO(content), dtype=str, engine="openpyxl")
        except Exception as exc:  # noqa: BLE001 - openpyxl raises many types
            raise FileFormatError(f"Could not read Excel file: {type(exc).__name__}") from exc
    elif name.endswith((".csv", ".tsv", ".txt")):
        text = _decode(content)
        try:
            dialect = csv.Sniffer().sniff(text[:20_000], delimiters=",;\t|")
            sep = dialect.delimiter
        except csv.Error:
            sep = ","
        df = pd.read_csv(io.StringIO(text), dtype=str, sep=sep, keep_default_na=False, skipinitialspace=True)
    else:
        raise FileFormatError("Unsupported file type (use .csv, .tsv or .xlsx)")
    if len(df) > MAX_ROWS:
        raise FileFormatError(f"Too many rows ({len(df)}); the limit per upload is {MAX_ROWS}")
    df.columns = [str(c).strip() for c in df.columns]
    df = df.loc[:, [c for c in df.columns if c and not c.lower().startswith("unnamed")]]
    return df.fillna("")


def _decode(content: bytes) -> str:
    for enc in ("utf-8-sig", "utf-16", "cp1252", "latin-1"):
        try:
            text = content.decode(enc)
            if enc == "utf-16" and "\x00" in text:
                continue
            return text
        except UnicodeDecodeError:
            continue
    raise FileFormatError("Could not decode the file text")


def norm(s: str) -> str:
    s = re.sub(r"[_\-./()#]+", " ", s.lower())
    return re.sub(r"\s+", " ", s).strip()


_DATE_RE = re.compile(r"^\s*(\d{1,4}[-/.]\d{1,2}[-/.]\d{1,4}|\d{1,2}[ -][A-Za-z]{3,9}[ -,]+\d{2,4}|[A-Za-z]{3,9} \d{1,2},? \d{4})")
_NUM_RE = re.compile(r"^\s*[-+]?(?:₹|rs\.?|inr|\$)?\s*[\d,]*\.?\d+\s*(?:[a-z]{0,6})?\s*$", re.I)


def profile_column(values: pd.Series) -> dict[str, float]:
    sample = [v for v in values.astype(str).head(300) if v.strip()]
    if not sample:
        return {"date": 0.0, "number": 0.0, "fill": 0.0}
    return {
        "date": sum(bool(_DATE_RE.match(v)) for v in sample) / len(sample),
        "number": sum(bool(_NUM_RE.match(v)) for v in sample) / len(sample),
        "fill": len(sample) / min(len(values), 300),
    }


def _header_score(header: str, spec: FieldSpec) -> float:
    h = norm(header)
    candidates = [norm(spec.name), *(norm(s) for s in spec.synonyms)]
    if h in candidates:
        return 1.0
    return max(SequenceMatcher(None, h, c).ratio() for c in candidates) * 0.9


def _type_score(prof: dict[str, float], spec: FieldSpec) -> float:
    if spec.type == "date":
        return prof["date"]
    if spec.type in ("float", "int"):
        return prof["number"]
    if spec.type == "bool":
        return 0.5
    return 1.0 - 0.5 * prof["date"]  # strings: penalise date-looking columns


@dataclass
class MappingSuggestion:
    entity: str
    mapping: dict[str, str]  # canonical field -> source column
    confidence: dict[str, float]
    missing_required: list[str]
    unmapped_columns: list[str]
    entity_scores: dict[str, float]


def suggest_mapping(df: pd.DataFrame, entity: str | None = None) -> MappingSuggestion:
    profiles = {c: profile_column(df[c]) for c in df.columns}
    scores: dict[str, tuple[float, dict[str, str], dict[str, float]]] = {}
    for name, schema in ENTITIES.items():
        scores[name] = _assign(schema, list(df.columns), profiles)
    chosen = entity or max(scores, key=lambda n: scores[n][0])
    _, mapping, conf = scores[chosen]
    schema = ENTITIES[chosen]
    return MappingSuggestion(
        entity=chosen,
        mapping=mapping,
        confidence=conf,
        missing_required=[f for f in schema.required if f not in mapping],
        unmapped_columns=[c for c in df.columns if c not in mapping.values()],
        entity_scores={n: round(s[0], 3) for n, s in scores.items()},
    )


def _assign(
    schema: EntitySchema, columns: list[str], profiles: dict[str, dict[str, float]]
) -> tuple[float, dict[str, str], dict[str, float]]:
    """Greedy one-to-one assignment of source columns to fields by combined score."""
    pairs = []
    for spec in schema.fields:
        for col in columns:
            h = _header_score(col, spec)
            t = _type_score(profiles[col], spec)
            pairs.append((0.75 * h + 0.25 * t, h, spec, col))
    pairs.sort(key=lambda p: p[0], reverse=True)
    mapping: dict[str, str] = {}
    conf: dict[str, float] = {}
    used: set[str] = set()
    for score, h, spec, col in pairs:
        if spec.name in mapping or col in used or h < 0.55:
            continue
        mapping[spec.name] = col
        conf[spec.name] = round(score, 3)
        used.add(col)
    required = schema.required
    coverage = sum(1 for f in required if f in mapping) / len(required)
    quality = sum(conf.values()) / max(len(schema.fields), 1)
    return coverage * 0.7 + quality * 0.3, mapping, conf
