"""Field-by-field scoring of the parser against the records the stubs were made from.

Every demo stub is written from a known record, so each field the parser returns
can be checked against the correct answer. A miss is then sorted by what the
parser returned (nothing, or a different value) and by why, which is read off the
stub's own text: the value is not printed there, it is printed cut short, or it
is printed in full and was read wrong.
"""

from dataclasses import dataclass
from pathlib import Path

import pdfplumber

from src.extraction.pdf_extractor import extract_stub
from src.models import RemittanceStub, retailer_display_name

HEADER_FIELDS = [
    ("check_number", "Check number"),
    ("payment_date", "Payment date"),
    ("payer_name", "Payer name"),
    ("gross_invoice", "Gross invoice"),
    ("net_cash", "Net cash"),
]
LINE_FIELDS = [
    ("invoice_number", "Invoice number"),
    ("reason_code", "Reason code"),
    ("reason_description", "Reason description"),
    ("amount", "Deduction amount"),
    ("deduction_date", "Deduction date"),
]
FIELD_LABELS = dict(HEADER_FIELDS + LINE_FIELDS)

# What the parser returned.
CORRECT, BLANK, WRONG = "correct", "blank", "wrong"
# Why a miss happened, read off the stub's text.
NOT_PRINTED, CUT_SHORT, MISREAD = "not_printed", "cut_short", "misread"

# The shortest printed piece that still counts as the start of a longer value.
_MIN_PREFIX = 10


@dataclass(frozen=True)
class FieldScore:
    stub: str
    fmt: str            # the format's public label
    field: str          # key in FIELD_LABELS
    line: int | None    # deduction line number from 1, or None for a header field
    expected: str
    got: str
    outcome: str        # CORRECT, BLANK or WRONG
    cause: str | None   # None when correct


def _printed(value) -> list[str]:
    """Every way a value could appear on a stub."""
    if value is None:
        return []
    if hasattr(value, "isoformat"):
        return [value.isoformat(), value.strftime("%m/%d/%Y"), value.strftime("%m/%d/%y")]
    if hasattr(value, "quantize"):
        return [f"{value:,.2f}"]
    return [str(value)]


def _show(value) -> str:
    if value is None or value == "":
        return ""
    if hasattr(value, "quantize"):
        return f"${value:,.2f}"
    return str(value)


def _cause(expected, got, page_text: str) -> str:
    if any(form in page_text for form in _printed(expected)):
        return MISREAD
    text = str(expected)
    got_text = str(got or "")
    if len(got_text) >= _MIN_PREFIX and text.startswith(got_text) and got_text in page_text:
        return CUT_SHORT
    return NOT_PRINTED


def _score(stub, fmt, field, line, expected, got, page_text) -> FieldScore:
    if got == expected:
        outcome, cause = CORRECT, None
    else:
        outcome = BLANK if got in (None, "") else WRONG
        cause = _cause(expected, got, page_text)
    return FieldScore(stub, fmt, field, line, _show(expected), _show(got), outcome, cause)


def score_stub(name: str, truth: RemittanceStub, parsed: RemittanceStub, page_text: str) -> list[FieldScore]:
    """Score every field of one stub. A line the parser did not return scores blank."""
    fmt = retailer_display_name(truth.retailer)
    scores = [
        _score(name, fmt, key, None, getattr(truth, key), getattr(parsed, key), page_text)
        for key, _ in HEADER_FIELDS
    ]
    for n, line in enumerate(truth.deductions):
        got_line = parsed.deductions[n] if n < len(parsed.deductions) else None
        for key, _ in LINE_FIELDS:
            got = getattr(got_line, key) if got_line is not None else None
            scores.append(_score(name, fmt, key, n + 1, getattr(line, key), got, page_text))
    return scores


def score_folder(folder: Path, truth: dict[str, RemittanceStub]) -> list[FieldScore]:
    """Parse each stub in the folder and score it against its record."""
    scores = []
    for name in sorted(truth):
        path = folder / name
        with pdfplumber.open(path) as pdf:
            page_text = "\n".join(page.extract_text() or "" for page in pdf.pages)
        scores.extend(score_stub(name, truth[name], extract_stub(path), page_text))
    return scores


def summarize(scores: list[FieldScore]) -> dict:
    """The figures the scoring page shows, all counted from the scores."""
    formats = sorted({s.fmt for s in scores})
    total = len(scores)
    correct = sum(s.outcome == CORRECT for s in scores)

    grid = []
    for key, label in HEADER_FIELDS + LINE_FIELDS:
        cells = []
        for fmt in formats:
            mine = [s for s in scores if s.field == key and s.fmt == fmt]
            right = sum(s.outcome == CORRECT for s in mine)
            cells.append({"fmt": fmt, "right": right, "of": len(mine),
                          "state": "all" if right == len(mine) else "none" if right == 0 else "some"})
        mine = [s for s in scores if s.field == key]
        grid.append({"field": label, "cells": cells,
                     "right": sum(s.outcome == CORRECT for s in mine), "of": len(mine)})

    # One row per kind of miss, with the layouts it happens in.
    failures = {}
    for s in scores:
        if s.outcome == CORRECT:
            continue
        key = (s.field, s.outcome, s.cause)
        entry = failures.setdefault(key, {
            "field": FIELD_LABELS[s.field], "outcome": s.outcome, "cause": s.cause,
            "count": 0, "formats": [], "example": s,
        })
        entry["count"] += 1
        if s.fmt not in entry["formats"]:
            entry["formats"].append(s.fmt)
    for entry in failures.values():
        entry["everywhere"] = sorted(entry["formats"]) == formats
    failure_rows = sorted(failures.values(), key=lambda f: (-f["count"], f["field"]))

    by_cause = {c: sum(s.cause == c for s in scores) for c in (NOT_PRINTED, CUT_SHORT, MISREAD)}
    return {
        "stubs": len({s.stub for s in scores}),
        "formats": formats,
        "total": total,
        "correct": correct,
        "missed": total - correct,
        "blank": sum(s.outcome == BLANK for s in scores),
        "wrong": sum(s.outcome == WRONG for s in scores),
        "by_cause": by_cause,
        "grid": grid,
        "failures": failure_rows,
    }
