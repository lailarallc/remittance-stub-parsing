"""Build the demo's reference ledger and its answer key from the seeded stubs.

The ledger (data/cinderhaven_reference.json) is what Cinderhaven's own records
say should come off each invoice. It holds one entry for every invoice the demo
stubs deduct against, with the deduction amount, EXCEPT for a planted set:

  over_deducted   the ledger supports less than the stub took
  not_on_file     the ledger has no entry for the invoice at all

The planted set is written to data/planted_differences.json. The reconciliation
never reads that file. tests/test_recovery.py checks that the reconciliation
finds every planted difference and nothing else.

Run from the project root:  python scripts/build_reference_ledger.py
"""

import json
import random
import sys
import tempfile
from decimal import Decimal
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from src.stub_generator import generate_stubs_with_truth  # noqa: E402

SEED = 20261227
OVER_DEDUCTED = 9
NOT_ON_FILE = 5
CENT = Decimal("0.01")


def build() -> tuple[dict, list[dict]]:
    truth = generate_stubs_with_truth(Path(tempfile.mkdtemp(prefix="ledger-")))
    lines = [(name, n, line) for name in sorted(truth) for n, line in enumerate(truth[name].deductions, start=1)]
    numbers = [line.invoice_number for _, _, line in lines]
    assert len(set(numbers)) == len(numbers), "an invoice number repeats across the demo stubs"

    # Only lines whose stub prints the invoice number can be planted: a line the
    # reconciliation cannot look up could never be found.
    printed = [x for x in lines if truth[x[0]].retailer.value != "costco"]
    rng = random.Random(SEED)
    chosen = rng.sample(printed, OVER_DEDUCTED + NOT_ON_FILE)
    over = {(name, n) for name, n, _ in chosen[:OVER_DEDUCTED]}
    missing = {(name, n) for name, n, _ in chosen[OVER_DEDUCTED:]}

    invoices, planted = {}, []
    for name, n, line in lines:
        key = (name, n)
        if key in missing:
            planted.append({"stub": name, "line": n, "invoice_number": line.invoice_number,
                            "kind": "not_on_file", "deducted": str(line.amount),
                            "supported": "0.00", "not_supported": str(line.amount)})
            continue
        supported = line.amount
        if key in over:
            share = Decimal(rng.randint(10, 40)) / 100
            supported = (line.amount * (1 - share)).quantize(CENT)
            planted.append({"stub": name, "line": n, "invoice_number": line.invoice_number,
                            "kind": "over_deducted", "deducted": str(line.amount),
                            "supported": str(supported), "not_supported": str(line.amount - supported)})
        invoices[line.invoice_number] = {"amount": str(supported), "date": line.deduction_date.isoformat()}

    ledger = {
        "_comment": ("Synthetic. What Cinderhaven's own records say should come off each invoice the demo "
                     "stubs deduct against. Built by scripts/build_reference_ledger.py; do not edit by hand."),
        "invoices": invoices,
    }
    planted.sort(key=lambda p: (p["stub"], p["line"]))
    return ledger, planted


if __name__ == "__main__":
    ledger, planted = build()
    (ROOT / "data" / "cinderhaven_reference.json").write_text(json.dumps(ledger, indent=2) + "\n")
    (ROOT / "data" / "planted_differences.json").write_text(json.dumps(
        {"_comment": "Answer key for the demo ledger. The reconciliation never reads this file.",
         "planted": planted}, indent=2) + "\n")
    total = sum(Decimal(p["not_supported"]) for p in planted)
    print(f"{len(ledger['invoices'])} invoices in the ledger, {len(planted)} planted differences, ${total} not supported")
