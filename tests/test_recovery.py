"""The Case Study's ledger section, checked against its answer key.

data/planted_differences.json lists the differences planted in the demo ledger.
The reconciliation never reads that file; these tests do, to check that it
finds every planted difference and nothing else.
"""

import json
import sys
import tempfile
from datetime import date
from decimal import Decimal
from pathlib import Path

import pytest

import app.routes.report as report
from src.stub_generator import generate_all_stubs

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import build_reference_ledger  # noqa: E402


@pytest.fixture(scope="module")
def demo():
    tmp = Path(tempfile.mkdtemp()) / "stubs"
    tmp.mkdir(parents=True)
    generate_all_stubs(tmp)
    original = report.STUBS_DIR
    report.STUBS_DIR = tmp
    try:
        yield report._process_stubs(sorted(p.name for p in tmp.glob("*.pdf")))
    finally:
        report.STUBS_DIR = original


@pytest.fixture(scope="module")
def planted():
    return json.loads((ROOT / "data" / "planted_differences.json").read_text())["planted"]


def test_committed_ledger_and_key_are_what_the_script_builds(planted):
    ledger, key = build_reference_ledger.build()
    assert json.loads((ROOT / "data" / "cinderhaven_reference.json").read_text()) == ledger
    assert planted == key


def test_report_finds_every_planted_difference_and_nothing_else(demo, planted):
    expected = {}
    for p in planted:
        expected[p["stub"]] = expected.get(p["stub"], Decimal("0")) + Decimal(p["not_supported"])
    found = {sd["filename"]: sd["reconciliation"].unmatched_amount
             for sd in demo["stubs_data"] if sd["reconciliation"].unmatched_amount}
    assert found == expected
    assert demo["unsupported_lines"] == len(planted) == 14
    assert demo["recoverable_total"] == sum(expected.values())


def test_lines_without_an_invoice_number_are_not_called_unsupported(demo):
    for sd in demo["stubs_data"]:
        rec = sd["reconciliation"]
        if sd["stub"].retailer.value == "costco":
            assert rec.unchecked_lines == len(sd["stub"].deductions)
            assert rec.unmatched_amount == 0 and rec.matched_amount == 0
        else:
            assert rec.unchecked_lines == 0


def test_no_reconciliation_code_reads_the_answer_key():
    for folder in ("src", "app"):
        for path in (ROOT / folder).rglob("*.py"):
            assert "planted_differences" not in path.read_text(), path
    assert "planted_differences" not in (ROOT / "client_mode.py").read_text()


def test_demo_stubs_are_paid_inside_the_data_window(demo):
    as_of = date(2026, 1, 31)
    ages = [(as_of - sd["stub"].payment_date).days for sd in demo["stubs_data"]]
    assert min(ages) >= 0 and max(ages) < 180
    assert any(a < 90 for a in ages) and any(a >= 90 for a in ages)
