"""Field scoring page: every field the parser returned, checked against the
record its stub was made from, and a report of what failed and why."""

import asyncio
import functools
import tempfile
from pathlib import Path

from fastapi import APIRouter, Request
from fastapi.responses import HTMLResponse
from fastapi.templating import Jinja2Templates

from app.asset_version import CSS_VERSION
from src.scoring import (BLANK, CORRECT, CUT_SHORT, NOT_PRINTED, WRONG, FIELD_LABELS, score_folder,
                         summarize)
from src.extraction.pdf_extractor import extract_stub
from src.stub_generator import generate_stubs_with_truth

router = APIRouter()

TEMPLATES_DIR = Path(__file__).parent.parent / "templates"
templates = Jinja2Templates(directory=str(TEMPLATES_DIR))
templates.env.globals["css_version"] = CSS_VERSION

# The stub shown beside its scored lines.
EXAMPLE_STUB = "club_retailer_stub_01.pdf"

# One plain sentence for each kind of miss: what happened, then what to do.
WHAT_HAPPENED = {
    (BLANK, NOT_PRINTED): "The stub does not print it, so the parser leaves it empty.",
    (WRONG, NOT_PRINTED): "The stub does not print it. It prints a different number in that column, and the parser files that number in its place.",
    (WRONG, CUT_SHORT): "The stub prints only the first part, and the parser returns what is printed.",
}
WHAT_TO_DO = {
    (BLANK, NOT_PRINTED): "Fill it from another record before anything depends on it. An empty field is easy to see, and nothing can match on it by mistake.",
    (WRONG, NOT_PRINTED): "Fix this one first. The field looks filled in, so nothing downstream will question it.",
    (WRONG, CUT_SHORT): "Match on the reason code, which is printed in full, and not on the description.",
}


@functools.cache
def _scored():
    """Write the seeded demo stubs to a scratch folder, parse them and score them.
    Cached: the stubs and the parser are fixed for the life of the process."""
    folder = Path(tempfile.mkdtemp(prefix="scoring-"))
    truth = generate_stubs_with_truth(folder)
    scores = score_folder(folder, truth)
    parsed = extract_stub(folder / EXAMPLE_STUB)
    references = {n + 1: d.reference_number or "" for n, d in enumerate(parsed.deductions)}
    return scores, summarize(scores), references


def _example_lines(scores, references) -> list[dict]:
    """The example stub's deduction lines: the correct value, what the parser
    returned, and the reference number the parser kept."""
    lines = {}
    for s in scores:
        if s.stub != EXAMPLE_STUB or s.line is None:
            continue
        lines.setdefault(s.line, {"line": s.line, "reference": references.get(s.line, "")})[s.field] = s
    return [lines[n] for n in sorted(lines)]


@router.get("/scoring", response_class=HTMLResponse)
async def scoring_page(request: Request):
    scores, summary, references = await asyncio.to_thread(_scored)
    failures = [
        {**f,
         "happened": WHAT_HAPPENED.get((f["outcome"], f["cause"]), "The value is printed in full and the parser read it wrong."),
         "todo": WHAT_TO_DO.get((f["outcome"], f["cause"]), "This is a parser fault. Fix the parser.")}
        for f in summary["failures"]
    ]
    return templates.TemplateResponse(
        request,
        "scoring.html",
        context={
            "s": summary,
            "failures": failures,
            "example_stub": EXAMPLE_STUB,
            "example_lines": _example_lines(scores, references),
            "labels": FIELD_LABELS,
            "CORRECT": CORRECT,
            "misread": summary["by_cause"]["misread"],
            "not_printed": summary["by_cause"][NOT_PRINTED],
            "cut_short": summary["by_cause"][CUT_SHORT],
        },
    )
