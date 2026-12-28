"""Field scoring: the rules for a match and a miss, and the figures the page shows."""

import re
from datetime import date
from decimal import Decimal

import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient

from app.main import app
from app.routes.scoring import _scored
from src.models import DeductionEntry, RemittanceStub, RetailerFormat
from src.scoring import BLANK, CORRECT, CUT_SHORT, MISREAD, NOT_PRINTED, WRONG, score_stub, summarize


def _stub(**changes) -> RemittanceStub:
    line = DeductionEntry(
        invoice_number="WM-123456", reason_code="22",
        reason_description="Shortage - quantities received differ from invoice",
        amount=Decimal("120.50"), deduction_date=date(2025, 3, 4),
    )
    base = dict(
        retailer=RetailerFormat.WALMART, check_number="10000001", payment_date=date(2025, 3, 10),
        gross_invoice=Decimal("1120.50"), net_cash=Decimal("1000.00"), payer_name="National Mass Retailer",
        deductions=[line],
    )
    base.update(changes)
    return RemittanceStub(**base)


def _by_field(scores, field):
    return next(s for s in scores if s.field == field)


def test_scores_every_field_correct_when_parsed_equals_truth():
    scores = score_stub("a.pdf", _stub(), _stub(), "anything")
    assert len(scores) == 10
    assert all(s.outcome == CORRECT and s.cause is None for s in scores)


def test_scores_blank_and_not_printed_when_value_is_missing_from_the_stub():
    parsed = _stub()
    parsed.deductions[0].deduction_date = None
    s = _by_field(score_stub("a.pdf", _stub(), parsed, "WM-123456 22 120.50"), "deduction_date")
    assert (s.outcome, s.cause, s.got) == (BLANK, NOT_PRINTED, "")


def test_scores_wrong_and_not_printed_when_a_different_value_is_filed():
    parsed = _stub()
    parsed.deductions[0].invoice_number = "R55555"
    s = _by_field(score_stub("a.pdf", _stub(), parsed, "R55555 22 120.50"), "invoice_number")
    assert (s.outcome, s.cause, s.got) == (WRONG, NOT_PRINTED, "R55555")


def test_scores_cut_short_when_the_stub_prints_only_the_start():
    parsed = _stub()
    parsed.deductions[0].reason_description = "Shortage - quantities received differ fr"
    text = "WM-123456 22 Shortage - quantities received differ fr 120.50"
    s = _by_field(score_stub("a.pdf", _stub(), parsed, text), "reason_description")
    assert (s.outcome, s.cause) == (WRONG, CUT_SHORT)


def test_scores_misread_when_the_value_is_printed_in_full_and_returned_wrong():
    parsed = _stub(net_cash=Decimal("100.00"))
    s = _by_field(score_stub("a.pdf", _stub(), parsed, "Net Cash: $1,000.00"), "net_cash")
    assert (s.outcome, s.cause) == (WRONG, MISREAD)


def test_scores_a_line_the_parser_dropped_as_blank_fields():
    parsed = _stub(deductions=[])
    scores = score_stub("a.pdf", _stub(), parsed, "WM-123456 22 120.50 2025-03-04")
    line_scores = [s for s in scores if s.line == 1]
    assert len(line_scores) == 5
    assert all(s.outcome == BLANK for s in line_scores)


def test_summary_counts_add_up():
    scores, summary, _ = _scored()
    assert summary["correct"] + summary["missed"] == summary["total"] == len(scores)
    assert summary["blank"] + summary["wrong"] == summary["missed"]
    assert sum(summary["by_cause"].values()) == summary["missed"]
    assert sum(f["count"] for f in summary["failures"]) == summary["missed"]
    assert sum(row["of"] for row in summary["grid"]) == summary["total"]
    assert summarize(scores) == summary


def test_demo_figures_are_the_ones_the_page_was_written_around():
    """The page's wording (none misread, every miss traces to the stub) holds only
    while these hold. If the parser or the stubs change, reread the page."""
    _, summary, references = _scored()
    assert summary["stubs"] == 15
    assert (summary["total"], summary["correct"], summary["missed"]) == (850, 660, 190)
    assert (summary["blank"], summary["wrong"]) == (187, 3)
    assert summary["by_cause"] == {NOT_PRINTED: 187, CUT_SHORT: 3, MISREAD: 0}
    top_wrong = next(f for f in summary["failures"] if f["outcome"] == WRONG)
    assert (top_wrong["field"], top_wrong["formats"], top_wrong["count"]) == ("Reason description", ["National mass retailer"], 3)
    club = next(f for f in summary["failures"] if f["field"] == "Invoice number")
    assert (club["outcome"], club["formats"], club["count"]) == (BLANK, ["Club retailer"], 32)
    assert len(references) == 8 and all(r.startswith("R") for r in references.values())
    top = summary["failures"][0]
    assert (top["field"], top["count"], top["everywhere"]) == ("Deduction date", 155, True)
    assert len(summary["failures"]) == 3


@pytest_asyncio.fixture
async def client():
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as c:
        yield c


@pytest.mark.asyncio
async def test_scoring_page_shows_the_counted_figures(client):
    response = await client.get("/scoring")
    assert response.status_code == 200
    text = re.sub(r"\s+", " ", response.text)
    assert "190 of 850 fields did not match the correct answer. The parser misread none of them." in text
    assert "660 fields matched" in text
    assert "187 came back empty and 3 came back holding a different value" in text
    assert "0 of 32" in text
    assert "155</strong> · Deduction date · Every layout" in text
    assert "32</strong> · Invoice number · Club retailer" in text
    assert "/stubs/pdf/club_retailer_stub_01.pdf" in text


@pytest.mark.asyncio
async def test_scoring_page_follows_the_public_copy_rules(client):
    text = (await client.get("/scoring")).text
    assert not re.search(r"walmart|costco|unfi|kehe", text, re.I)
    assert "—" not in text and "–" not in text
    assert "invented" in text and "synthetic dataset" in text
    assert "style=" not in text  # the site's content policy blocks inline styles


@pytest.mark.asyncio
async def test_every_page_links_to_scoring(client):
    assert 'href="/scoring"' in (await client.get("/")).text


def test_parser_keeps_a_reference_number_apart_from_the_invoice_number(tmp_path):
    """The club retailer layout prints the payer's reference where other layouts
    print the invoice number. It must never be filed as the invoice number."""
    from src.extraction.pdf_extractor import extract_stub
    from src.stub_generator import generate_stubs_with_truth

    truth = generate_stubs_with_truth(tmp_path)
    club = extract_stub(tmp_path / "club_retailer_stub_01.pdf")
    assert club.deductions
    assert all(d.invoice_number == "" for d in club.deductions)
    assert all(d.reference_number and d.reference_number.startswith("R") for d in club.deductions)

    mass = extract_stub(tmp_path / "mass_retailer_stub_01.pdf")
    wanted = [d.invoice_number for d in truth["mass_retailer_stub_01.pdf"].deductions]
    assert [d.invoice_number for d in mass.deductions] == wanted
    assert all(d.reference_number is None for d in mass.deductions)


@pytest.mark.asyncio
async def test_scoring_page_shows_the_reference_the_parser_kept(client):
    text = (await client.get("/scoring")).text
    assert "Reference kept" in text
    assert re.search(r'data-label="Reference kept">R\d{5}<', text)


@pytest.mark.asyncio
async def test_home_page_names_no_ai(client):
    text = (await client.get("/")).text
    assert not re.search(r"\bLLM\b|\bAI\b|language model|machine learning", text)


@pytest.mark.asyncio
async def test_home_page_headline_number_is_the_counted_line_total(client):
    """The home page says 155 deduction lines. That is every line on the demo stubs."""
    scores, _, _ = _scored()
    lines = len({(s.stub, s.line) for s in scores if s.line is not None})
    text = (await client.get("/")).text
    assert f"{lines} Deduction Lines From Four Stub Layouts, Read Into One Table" in text
    assert "dispute window" not in text
    assert 'href="/scoring"' in text
