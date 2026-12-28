# Remittance Stub Parsing — Current Work Plan

The current arc of work. Updated when the arc changes, not every
session. For session-by-session state, see HANDOFF.md.

---

## Active arc: Improvement pass 2026-12-16 (done on branch claude/improve-2026-12-16)

**Goal:** Improvement pass: fresh-clone test run, bounded /report work, review-queue
isolation and event-loop safety, honest client-mode ledger disclosures, stale CI and
doc text.

**Why this arc, why now:** Scheduled /improve on 2026-12-16 (audit of 2026-09-23 set
the next review for 2026-12-22). Owner concerns, taken from that audit's open items:
unbounded /report work, synchronous /review extraction with a shared edit cache,
client mode silently coercing ledger amounts and overwriting duplicates. Audit found:
62 of 234 tests fail on a fresh clone (stubs/ not generated), CLAUDE.md stack still
TBD, client-mode CI hint points at a repo-level secret, HANDOFF stops at 2026-06-25.

**Tasks:**
- [x] Tests generate demo stubs when stubs/ is empty (tests/conftest.py)
- [x] /report?stubs= de-duplicated and limited to the PDFs in stubs/
- [x] /review extraction runs in asyncio.to_thread
- [x] Revalidate no longer writes visitor edits into the shared cache
- [x] Client mode warns on bad ledger amounts/dates and duplicate invoices; summary prints Data notes
- [x] No-ledger warning states the real behavior and names only the file
- [x] client-mode.yml token hint and version labels; CLAUDE.md stack; README clone URL
- [x] Code review (ce-code-review, report-only) and its confirmed fixes

**Out of scope:**
- Cache extraction for /report?show_all=true (still re-extracts 15 PDFs per request; bounded, not cached). Needs a cache design; not a one-sitting fix.
- _ensure_processed holds one lock for the whole extraction; a cold-cache burst queues threads. Warm the cache at startup in a later pass.
- README data-contract line names real retailers beside a Cinderhaven figure: owner ruling (Needs you).
- client-mode.yml install URL owner and the shared hint text: fix at engagement-template.
- /report/pdf tests for filtered ?stubs= (WeasyPrint absent locally; route is skipped here).

**Definition of done:** `pytest` passes from a clean clone with no setup step (239 passed,
1 skipped locally); a repeated ?stubs= name renders the same report as one; a revalidate
leaves the cached result and the queue unchanged; a dirty CSV ledger produces one Data
note per issue type; both CI gates green locally.

---

## Arc: Field scoring and failure report (2026-12-27, done)

**Goal:** Score every field the parser returns against the record its stub was made
from, and report what failed and why. From the 2027 plan's later list (data and
process hygiene), picked by Shawn on 2026-12-27.

**Tasks:**
- [x] Stub generators keep the record each PDF was written from (`generate_stubs_with_truth`)
- [x] `src/scoring.py`: match or miss per field; a miss is empty or a different value; the cause is read off the stub's text
- [x] `/scoring` page: field by layout grid, ranked failure report, one stub beside its scored lines
- [x] Tests: the scoring rules, the counted figures, the page copy rules

**Follow-up, done 2026-12-27 on Shawn's word ("do all 3"):**
- [x] The parser keeps the club retailer's reference number as `reference_number` and leaves the invoice number empty
- [x] 2027 look: Source Serif 4 at weight 600, Chicago-10 headings, Hong Kong evergreen, dark forest dark card, brand tab icon, header label "Remittance Parser"
- [x] The home page no longer mentions an LLM pass

**Out of scope:**
- Alternating cream and light blue section bands. The page is still one cream canvas.
- The home page headline and body. They promise catching deductions "before the dispute window closes", and the scoring page shows no stub prints a deduction date. Owner call.

---

No other active arc. Project is built, deployed, and reviewed.

---

## Arc history

When an arc completes, archive its goal, completion date, and outcome
here. Then start a new arc above. Provides continuity without bloating
the active plan.

### 2026-06-04 to 2026-06-08 — Initial build (all 5 deliverables)

**Goal:** Build all five deliverables for the remittance stub parsing
portfolio piece: extraction engine, SQLite ledger, case study
(HTML+PDF), FastAPI+HTMX demo with review queue, and synthetic stubs
in four retailer/distributor formats.

**Why:** First published piece to demonstrate document AI / OCR to
structured data. Closes the intake loop with Deduction Recovery
(shipped) and Trade Spend Leakage (shipped).

**Outcome:** All 9 units built, 206 tests passing, deployed to
Fly.io at remittance.lailarallc.com. 12-reviewer code review
completed, 17/18 findings fixed (P0 path traversal, async safety,
container hardening). First /improve pass run 2026-06-08.

---

## Improvement history

Track when this project was reviewed and improved via /improve.
Each entry records what was found, what was fixed, and when to
check again.

### 2026-06-08 — Improvement pass

- **Trigger:** First /improve on the project (user-initiated after build + code review)
- **What was reviewed:** Code quality, security (full-project scan), dependencies (pip-audit), workflow files, README, git hygiene, test suite
- **Findings:** 2 critical, 4 important, 2 nice-to-have
- **What was fixed:**
  - README.md rewritten from "scaffolded, not yet built" to actual state
  - htmx + sse-ext self-hosted from unpkg CDN into static/js/
  - Content-Security-Policy middleware added (script/style/font/img/connect/frame all 'self')
  - Error messages in report.py no longer leak internal paths (logged server-side instead)
  - source_file field stores filename only, not absolute path (extractor + 4 generators)
  - Completed arc archived in PLAN.md
- ~~**Deferred:** Refactor inline onclick handlers to event listeners so CSP can drop 'unsafe-inline'~~ — Resolved 2026-06-08
- **Dependencies:** 12 CVEs found by pip-audit, all in transitive packages from other projects sharing this venv (flask, aiohttp, pyjwt, werkzeug, diskcache) — none are direct deps of this project
- **Next review:** 2026-07-08

### 2026-09-23 — Audit (health check only)
- **Findings:** 0 critical, 7 important, 6 nice-to-have
- **Top concerns:** Branch client-mode-2026-08 holds 17 unmerged commits (last Aug 8), so main and the live Fly deploy lag it, and HANDOFF.md (last entry 2026-06-25) and this PLAN never recorded the client-mode/CI work. The public demo has unbounded work per request (/report?stubs= accepts any repeat count and re-extracts every PDF uncached; /review extracts synchronously on the event loop and shares one mutable edit cache across all visitors). Demo stub payment dates run to 2026-07-30 while engagement.demo.yml says data_as_of 2026-01-31, and client_mode silently coerces bad ledger amounts to 0 and overwrites duplicate invoices.
- **Action taken:** Audit only — no fixes this session
- **Next review:** 2026-12-22

### 2026-12-16 — Improvement pass
- **Trigger:** Scheduled review (/improve due batch 2026-12-16)
- **What was reviewed:** Code (routes, client mode), tests, CI workflows, workflow files, README/INPUT-SPEC, git hygiene, secrets (gitleaks history + tree: clean), ce-code-review (4 reviewers)
- **What was fixed:** fresh-clone test run (conftest), /report ?stubs= dedupe + bound, /review off the event loop, revalidate no longer shares edits, client-mode ledger disclosures (bad amount incl. NaN/Infinity, bad date, duplicates) + Data notes, no-ledger warning text, client-mode.yml hint/labels, CLAUDE.md stack, README clone URL
- **Deferred:** /report show_all extraction cache; startup cache warm for /review; README partner names beside figures (owner); engagement-template copy of client-mode.yml; /report/pdf filtered-stub tests
- **Next review:** 2027-01-13
