"""Client-mode tests for remittance-stub-parsing.

Adversarial fixtures per checklist §6 for a PDF + config intake: clean run
(parity with the demo golden), an unrecognized PDF (blocked), no PDFs (blocked),
a missing reference ledger (proceeds with a warning), a new-format config drop-in,
and the --final watermark.

Skipped if lailara_engagement isn't installed.
"""

from __future__ import annotations

import json
from decimal import Decimal
from pathlib import Path

import pytest

pytest.importorskip("lailara_engagement")

import client_mode  # noqa: E402
from src.stub_generator import generate_all_stubs  # noqa: E402

REPO = Path(__file__).resolve().parent.parent

_DEMO_CONFIG = f"""
client: {{name: "Cinderhaven Provisions (demo)"}}
engagement: {{id: CINDERHAVEN-DEMO}}
data_as_of: "2026-01-31"
report_date: "2026-07-30"
demo: true
basis: {{dispute_window_days: 90, window_label: "90-day dispute window"}}
reference_ledger: "{(REPO / 'data' / 'cinderhaven_reference.json').as_posix()}"
"""

_MERIDIAN_CONFIG = """
client: {name: Meridian Farms}
engagement: {id: MER-2026-08}
as_of_date: "2026-07-30"
demo: true
basis: {dispute_window_days: 90}
reference_ledger: "does-not-exist.json"
"""


def _cfg(tmp_path, text):
    p = tmp_path / "engagement.yml"
    p.write_text(text, encoding="utf-8")
    return str(p)


def _simple_pdf(path: Path, text: str):
    from fpdf import FPDF
    pdf = FPDF()
    pdf.add_page()
    pdf.set_font("Helvetica", size=12)
    pdf.multi_cell(0, 10, text)
    pdf.output(str(path))


@pytest.fixture(scope="module")
def demo_stub_dir(tmp_path_factory):
    d = tmp_path_factory.mktemp("stubs")
    generate_all_stubs(d)
    return d


def test_clean_run_parity_with_golden(demo_stub_dir, tmp_path):
    cfg = _cfg(tmp_path, _DEMO_CONFIG)
    out = str(tmp_path / "client-output")
    result = client_mode.run(cfg, str(demo_stub_dir), out)
    assert result["status"] == "ok"
    assert result["stub_count"] == 15
    assert Decimal(result["recoverable"]) == Decimal("7016.42")   # == demo golden total; this config reconciles six months later, so all of it is past-window

    s = json.load(open(result["summary_json"], encoding="utf-8"))
    assert s["within_window"] == "0"
    assert s["past_window"] == "7016.42"
    assert s["format_count"] == 4

    html = open(result["report"], encoding="utf-8").read()
    assert "Cinderhaven Provisions (demo)" in html
    assert "#f5f3ee" in html and "SHA-256" in html and "DRAFT" in html
    assert "90 days" in html                          # dispute window printed
    # 0.d split: the data-window end and the reconciliation date are distinct + labeled
    assert "2026-01-31" in html                        # data_as_of (data-window end)
    assert "2026-07-30" in html                        # report / reconciliation date
    assert "computed as of 2026-07-30" in html         # dispute windows keyed to report date


def test_as_of_date_only_config_still_renders_identically(demo_stub_dir, tmp_path):
    """Back-compat (ground rule 5): a config with only as_of_date (no data_as_of /
    report_date) keeps working and produces the SAME numbers — the dispute-window math
    falls back to as_of_date (config, not the removed AS_OF_DATE module constant)."""
    text = _DEMO_CONFIG.replace(
        'data_as_of: "2026-01-31"\nreport_date: "2026-07-30"', 'as_of_date: "2026-07-30"')
    result = client_mode.run(_cfg(tmp_path, text), str(demo_stub_dir), str(tmp_path / "out-bc"))
    assert result["status"] == "ok"
    s = json.load(open(result["summary_json"], encoding="utf-8"))
    assert s["within_window"] == "0"            # identical to the split config
    assert s["past_window"] == "7016.42"
    assert Decimal(result["recoverable"]) == Decimal("7016.42")
    html = open(result["report"], encoding="utf-8").read()
    assert "2026-07-30" in html                        # the single date still renders


def test_dispute_window_label_tracks_config_not_hardcoded(demo_stub_dir, tmp_path):
    """The rendered dispute window ('N days', 'N-day window') must come from
    basis.dispute_window_days, not a hardcoded 90. The parity test asserts only
    the demo's own '90 days' — a positive-only check a hardcoded 90 would also
    pass, the gap that let trade-spend quote 26 weeks as 'trailing 52 weeks'.

    Both halves: feed a distinctive window and assert it tracks, AND assert the
    demo default is absent."""
    text = (_DEMO_CONFIG.replace("dispute_window_days: 90", "dispute_window_days: 45")
                        .replace('window_label: "90-day dispute window"',
                                 'window_label: "45-day dispute window"'))
    result = client_mode.run(_cfg(tmp_path, text), str(demo_stub_dir), str(tmp_path / "out"))
    assert result["status"] == "ok"
    html = open(result["report"], encoding="utf-8").read()
    assert "45 days" in html and "45-day" in html
    assert "90 days" not in html and "90-day" not in html     # demo default must not survive


def test_dispute_window_split_tracks_config_end_to_end(demo_stub_dir, tmp_path):
    """End-to-end guard that client_mode passes the CONFIG window to
    reconcile_stub, so the within/past SPLIT responds to config — not a hardcoded
    90. (The caption test above only proves the label; a caption-only check
    passed while the split silently used 90 — the defect this closes.)

    Reconciled as of 2026-07-30 at 90 days, all $7,016.42 sits past-window; at a 10-year
    window every deduction is within it, so past-window collapses to $0 and the
    whole recoverable is 'within'. recoverable_total is invariant — the window
    re-partitions the same dollars, it doesn't change what's recoverable. If
    client_mode passed a literal 90 to reconcile, this split would NOT move."""
    text = _DEMO_CONFIG.replace("dispute_window_days: 90", "dispute_window_days: 3650")
    result = client_mode.run(_cfg(tmp_path, text), str(demo_stub_dir), str(tmp_path / "out"))
    assert result["status"] == "ok"
    assert Decimal(result["recoverable"]) == Decimal("7016.42")   # invariant total
    s = json.load(open(result["summary_json"], encoding="utf-8"))
    assert s["past_window"] == "0"              # at 90 days all 7016.42 was past-window
    assert s["within_window"] == "7016.42"    # a 10-year window makes it all disputable


def test_unrecognized_pdf_blocks(tmp_path):
    d = tmp_path / "stubs"
    d.mkdir()
    _simple_pdf(d / "not_a_remittance.pdf", "Just some random document, no retailer header here.")
    cfg = _cfg(tmp_path, _DEMO_CONFIG)
    result = client_mode.run(cfg, str(d), str(tmp_path / "out"))
    assert result["status"] == "blocked"
    rr = open(result["readiness_report"], encoding="utf-8").read()
    assert "not_a_remittance.pdf" in rr
    assert "format plugin" in rr.lower()


def test_no_pdfs_blocks(tmp_path):
    d = tmp_path / "empty"
    d.mkdir()
    cfg = _cfg(tmp_path, _DEMO_CONFIG)
    result = client_mode.run(cfg, str(d), str(tmp_path / "out"))
    assert result["status"] == "blocked"
    assert "no remittance pdfs" in open(result["readiness_report"], encoding="utf-8").read().lower()


def test_missing_ledger_proceeds_with_warning(demo_stub_dir, tmp_path):
    # Missing reference ledger -> warning (not a block); recoverable still computed
    # (all deductions unmatched), and provenance stamps "proceeded with warnings".
    cfg = _cfg(tmp_path, _MERIDIAN_CONFIG)
    result = client_mode.run(cfg, str(demo_stub_dir), str(tmp_path / "out"))
    assert result["status"] == "ok"
    html = open(result["report"], encoding="utf-8").read()
    assert "proceeded with warnings" in html
    notes = json.load(open(result["summary_json"], encoding="utf-8"))["data_notes"]
    assert notes == [
        "No reference AR ledger loaded from does-not-exist.json — no deduction can be "
        "matched, so every deduction counts as recoverable"
    ], notes


def test_lenient_ledger_rows_are_disclosed_when_ledger_csv_is_dirty(demo_stub_dir, tmp_path):
    # A tabular ledger with a non-numeric amount, a bad date and a repeated invoice
    # still runs, but each lenient read is named on the report, not hidden.
    ledger = tmp_path / "ar_ledger.csv"
    ledger.write_text(
        "invoice_number,amount,date\n"
        "A1,100.00,2026-01-02\n"
        "A2,n/a,2026-01-03\n"
        "A1,50.00,2026-01-05\n"
        "A3,10.00,01/05/2026\n",
        encoding="utf-8",
    )
    text = _MERIDIAN_CONFIG.replace("does-not-exist.json", ledger.as_posix())
    result = client_mode.run(_cfg(tmp_path, text), str(demo_stub_dir), str(tmp_path / "out"))
    assert result["status"] == "ok"

    notes = json.load(open(result["summary_json"], encoding="utf-8"))["data_notes"]
    assert len(notes) == 3, notes
    assert any(n.startswith("1 ledger row(s) had an amount") for n in notes), notes
    assert any(n.startswith("1 ledger row(s) had a date") for n in notes), notes
    assert any(n.startswith("1 ledger invoice number(s) appear more") for n in notes), notes
    html = open(result["report"], encoding="utf-8").read()
    assert "Data notes" in html and "read as $0" in html


def test_ledger_issues_count_the_kept_row_once_per_invoice_when_rows_repeat(tmp_path):
    # B1 repeats three times (one duplicate invoice, not two); its bad first amount is
    # replaced by a valid row, so it is not reported as read as $0. "NaN" and
    # "Infinity" parse as Decimals but are not amounts, so they count as bad.
    ledger = tmp_path / "ar_ledger.csv"
    ledger.write_text(
        "invoice_number,amount,date\n"
        "B1,abc,2026-01-02\n"
        "B1,10.00,2026-01-02\n"
        "B1,12.00,2026-01-02\n"
        "B2,NaN,2026-01-02\n"
        "B3,Infinity,2026-01-02\n",
        encoding="utf-8",
    )
    out, issues = client_mode._load_reference_ledger(ledger)
    assert issues == {"bad-amount": ["B2", "B3"], "bad-date": [], "duplicate": ["B1"]}, issues
    assert out["B1"]["amount"] == Decimal("12.00")
    assert out["B2"]["amount"] == Decimal("0") and out["B3"]["amount"] == Decimal("0")


def test_reports_no_data_notes_when_run_is_clean(demo_stub_dir, tmp_path):
    result = client_mode.run(_cfg(tmp_path, _DEMO_CONFIG), str(demo_stub_dir), str(tmp_path / "out"))
    assert json.load(open(result["summary_json"], encoding="utf-8"))["data_notes"] == []
    assert "Data notes" not in open(result["report"], encoding="utf-8").read()


def test_final_drops_watermark(demo_stub_dir, tmp_path):
    cfg = _cfg(tmp_path, _DEMO_CONFIG)
    result = client_mode.run(cfg, str(demo_stub_dir), str(tmp_path / "out"), final=True)
    assert "ll-draft" not in open(result["report"], encoding="utf-8").read()
