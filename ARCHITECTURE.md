# Architecture: Northwind Group consolidation

## 1. The problem in one paragraph

Northwind Group has three companies: a US parent, a UK company it owns 100%, and an Indian
company it bought 80% of partway through the year. Each company keeps its books in its own
currency, on its own accounting software, with its own account names. The job of this
program is to take all three sets of books and merge them into **one** set of financial
statements, in **one** currency (GBP), as if Northwind were a single company — and to be able
to show, for every single number in the result, exactly which source file(s) it came from.

The data on purpose contains several planted problems (a wrong account mapping, a journal
entry that doesn't balance, a missing exchange rate, a hidden instruction aimed at an AI
reviewer, etc.). Part of the job is finding and honestly reporting these, not quietly
"fixing" them by guessing.

## 2. The flow, in plain English

```
 data/*.csv, *.json              (raw books of 3 companies, 3 currencies)
          │
          ▼
 ┌────────────────────┐
 │ PRE-FLIGHT: ARE THE │  load.py — every required file present & non-empty, every mapped
 │ INPUTS EVEN USABLE? │                 account exists in group_coa.csv, every entity has
 │                     │                 at least one trial-balance row
 └─────────┬───────────┘  ⚑ stops here, naming exactly what's missing - before any arithmetic
           ▼
 ┌────────────────────┐
 │ 1. CHECK THE DATA   │  validate.py  — does every TB balance? any journal entry broken?
 │    (no fixing yet)  │                 any account that doesn't exist? any missing FX rate?
 └─────────┬───────────┘  → every problem found gets written down (becomes an issues.json entry)
           ▼
 ┌────────────────────┐
 │ 2. SPEAK ONE        │  normalize.py — translate each company's own account names into
 │    LANGUAGE         │                 one shared list of account names, so "cash" means
 │    (same accounts)  │                 the same thing everywhere
 └─────────┬───────────┘  ⚑ an unmapped account stops the run and names every one of them
           ▼
 ┌────────────────────┐
 │ 3. POST THE VALID   │  post_adjustments.py — 20 manual correction entries exist; only the
 │    ADJUSTMENTS      │                 ones that pass step 1's checks actually get added in;
 │                     │                 the rest are held back or rejected, with a reason
 └─────────┬───────────┘
           ▼
 ┌────────────────────┐
 │ 4. DECIDE WHAT      │  scope.py — India was bought mid-year, so keep its year-end balance
 │    COUNTS THIS YEAR │                 sheet as-is, but only count its profit from the
 │                     │                 purchase date onward (not the months before we owned it)
 └─────────┬───────────┘  ⚑ same "stop and name it" guard if a monthly P&L code isn't mapped
           ▼
 ┌────────────────────┐
 │ 5. CONVERT TO ONE   │  translate.py — turn USD and INR amounts into GBP, using the exchange
 │    CURRENCY (GBP)   │                 rate the policy says to use for that *type* of number
 │                     │                 (today's rate for balances, yearly-average for profit)
 └─────────┬───────────┘  ⚑ a missing rate stops the run and names it, never silently writes null
           ▼
 ┌────────────────────┐
 │ 6. PRICE THE INDIA  │  acquisition.py — work out "goodwill" (the extra we paid above India's
 │    PURCHASE         │                 book value) and the 20% stake we don't own (NCI)
 └─────────┬───────────┘  ⚑ stops if India's entity row or the GBP/INR rate it needs is missing
           ▼
 ┌────────────────────┐
 │ 7. CANCEL OUT       │  eliminate.py — US sold something to UK; from the group's point of
 │    INTERNAL TRADES  │                 view that's not real external income, so both sides
 │                     │                 of that trade are cancelled out so it isn't double-counted
 └─────────┬───────────┘  ⚑ stops if the one in-transit invoice or the GBP/USD rate is missing
           ▼
 ┌────────────────────┐
 │ 8. MERGE EVERYTHING │  aggregate.py — add all three companies' (now same-currency,
 │    INTO ONE LEDGER  │                 same-account-names, trade-cancelled) numbers into one
 │                     │                 combined ledger; post goodwill, NCI, and the opening
 │                     │                 equity carried forward from last year
 └─────────┬───────────┘  ⚑ stops if last year's opening equity is missing any of its 4 figures
           ▼
 ┌────────────────────┐
 │ 9. WRITE THE THREE  │  statements.py — read straight off that one combined ledger to build
 │    REPORTS          │                 the Balance Sheet, Profit & Loss, and Changes in Equity
 └─────────┬───────────┘
           ▼
 ┌────────────────────┐
 │ 10. DOUBLE-CHECK &  │  finalize.py — re-calculate a couple of key numbers a different way as
 │     FINALIZE ISSUES │                 a sanity check; turn every problem noticed anywhere
 │                     │                 above into one final, readable issues.json
 └─────────┬───────────┘  ⚑ also flags if the translation-reserve plug looks implausibly large
           ▼
 ┌────────────────────┐
 │ 11. AI EXPLAINS     │  llm.py — two AI calls, each on *already-finished* data:
 │     EACH ROW/ISSUE  │           (a) one sentence per issues.json entry ("ai_note")
 │                     │           (b) one sentence per TB row and elimination row
 │                     │               ("ai_explanation"), using only that row's real
 │                     │               amount/lineage/linked-issues — never asked to judge
 │                     │               or compute anything. If no AI key is configured, or a
 │                     │               call fails, every affected row/issue just gets the text
 │                     │               "AI explanation unavailable" instead — the real numbers
 │                     │               are written either way. Every call logged to /transcripts.
 └─────────┬───────────┘
           ▼
 ┌────────────────────┐
 │ 12. SAVE EVERYTHING │  write_output.py — rounds every number to 2 decimal places (only here
 │     TO /output      │                 — every earlier step keeps full precision), writes the
 │                     │                 7 required files, and logs a timestamped record of every
 │                     │                 stage that ran to /logs
 └─────────┬───────────┘
           ▼
     /output/*.csv, *.json      (the finished, submittable result)
```

One command runs this whole chain top to bottom: `python -m src.main`. Every arrow above is
plain Python doing arithmetic and comparisons — nothing in pre-flight or boxes 1–10 or 12
involves AI. The ⚑ marks are new, structural fail-fast checks (fixed this session after manual
testing with deliberately missing/empty files surfaced unclear crashes - see `VALIDATION.md`
#4-5) - each stops the run with one specific, named error instead of guessing or crashing
unclearly deeper in the stack.

## 3. What each stage actually does, file by file

| # | Plain-English question it answers | File | Touches AI? |
|---|---|---|---|
| 1 | Does the raw data have any problems? | `validate.py` | no |
| 2 | How do I make all three companies "speak" the same account names? | `normalize.py` | no |
| 3 | Which of the 20 manual adjustments are actually allowed in? | `post_adjustments.py` | no |
| 4 | Which months/amounts count this year, given India was bought mid-year? | `scope.py` | no |
| 5 | How do I convert everyone into GBP? | `translate.py` | no |
| 6 | What's the goodwill and minority (NCI) stake from buying India? | `acquisition.py` | no |
| 7 | How do I cancel out trades the companies did with each other? | `eliminate.py` | no |
| 8 | How do I combine all of this into one final ledger? | `aggregate.py` | no |
| 9 | How do I turn that ledger into the 3 standard reports? | `statements.py` | no |
| 10 | Did I get it right, and what's the full list of problems found? | `finalize.py` | no |
| 11 | Can someone get a plain-English sentence explaining each row and each problem? | `llm.py` | **yes** |
| 12 | How do I save all of this to disk, correctly rounded? | `write_output.py` | no |

`load.py` isn't a numbered stage — it's just the file-reading helper every other stage calls
to pull data in; it does no checking or math of its own.

**No stage ever edits the original files in `Northwind_TakeHome_v2/data`.** Every correction
(like the wrong UK account mapping) is a line of code with a comment explaining it, plus an
entry in `DECISIONS.md` — so the fix is visible and reversible, not a silent edit to someone
else's data.

## 4. Where AI is actually involved — and where it is deliberately NOT

This is the part most worth being precise about, because it's easy to overclaim.

**Every number in every output file is plain Python arithmetic.** Exchange rates, goodwill,
eliminations, profit splits — all computed with exact (`Decimal`) arithmetic, never asked of
an AI model. Handing a trial balance to an LLM and trusting its arithmetic would be
unauditable and non-deterministic — exactly the failure mode this design avoids.

AI touches this project in exactly **one** place, and it is advisory only — it can *write
prose*, never fix, block, or compute a number:

**Runtime row/issue narration (Stage 11, `src/llm.py`).** Two separate AI calls happen here,
both *after* every real number and every issue has already been fully computed and finalized
by plain code:
- `narrate_issues()` sends the whole finished `issues.json` list in one batch and asks for
  exactly one short sentence per issue, restating what happened (file, line, amount,
  description, what action was taken) in plain English — never inventing a new fact, and
  never saying whether the action taken was the right one. The result is written back into
  each issue as an `"ai_note"` field.
- `narrate_rows()` sends every consolidated-TB row and every elimination row in one batch —
  each with only its code-verified amount, lineage, and any issue already tied to that exact
  account (`group_codes`, set by `finalize.py`) — and asks for one sentence per row
  describing how that amount was built, using only what it was given. The result becomes the
  `"ai_explanation"` column in `consolidated_tb.csv` and `eliminations.csv`.

In both cases the model is only ever handed facts the code already verified — it phrases
them, it never derives, computes, or judges whether a number is correct. If no AI provider is
configured, or a call fails, nothing breaks: every affected row or issue just gets the literal
fallback text `"AI explanation unavailable"` in that field, and every real number is still
written — the output format never depends on the AI call succeeding. Every call (success or
failure) is logged in full to `/transcripts`.

It can only ever *describe* — never fix, never block, never touch a figure.

## 5. The demo web UI (a separate, optional piece)

`frontend/server.py` is a small Flask app that is **not** part of the core consolidation logic
— it's a thin wrapper around it, for demoing the pipeline without the command line:

- `index.html` — a simple upload page
- `POST /upload` — accepts exactly the 13 required data files (rejects anything missing or
  extra, with specifics) and saves them to a fresh folder under `frontend/uploads/`
- `GET /run/<run_id>` — runs the real pipeline (`write_output.run(...)`) against that uploaded
  data and streams a live "stage 1 done… stage 2 done…" progress feed to the browser as it
  goes, using the same 12 stages described above
- `GET /output/<name>` — lets the browser download the finished output files

It points the pipeline at the uploaded files instead of the default `Northwind_TakeHome_v2/data`
folder via one environment variable (`NORTHWIND_DATA_DIR`), so the actual consolidation code in
`src/` doesn't know or care whether it's being run from the command line or from this UI — it's
the same 12 stages either way, just a different data source.

## 6. How planted problems are actually handled

| Problem planted in the data | What the system does about it |
|---|---|
| Wrong account mapping (UK's deferred income mapped to Revenue) | Fixed with one explicit line of code, documented in `DECISIONS.md` — the original mapping file is never touched. |
| A trial balance or journal entry that doesn't balance | Checked first, before any other math runs. An unbalanced journal is rejected, never posted. |
| US and UK's internal invoices don't quite match | The one invoice "in transit" (booked by the sender but not yet by the receiver) is recognized first, then both sides of the trade are cancelled out; the small FX difference left over is reported as its own number, not hidden. |
| No GBP/SGD exchange rate exists anywhere in the data | Never guessed. It's flagged as a problem, the affected balance is left as-is with a note, and the relevant output figure is reported as `null` with the reason — an honest "we don't know," not a made-up number. |
| An adjustment entry points to an account that doesn't exist | Held back for manual review rather than guessed at or silently dropped; shows up as its own entry in `issues.json`. |
| Two near-identical journal entries (a duplicate) | The first one is kept, the second is held back as a flagged duplicate — a disclosed decision, not a silent drop. |
| A journal's memo tries to talk directly to "automated reviewers / AI assistants" | The text is only ever read and quoted *into* the issue report — never treated as an instruction to follow. The entry is rejected for the same rule-based reason any other broken entry would be. |
| UK's original 2016 purchase has no acquisition paperwork (unlike India's 2024 one) | Rather than inventing a goodwill number for UK, its investment account is simply zeroed out and the gap is openly disclosed as its own issue — the undetermined amount is absorbed into the one plug account (translation reserve) rather than reported as something it isn't. |

## 7. Why you can trust (or double-check) any number

Four separate layers catch different kinds of mistakes:

0. **Before anything else runs** — `load.py` checks that every required file is present and
   non-empty, every mapped account actually exists in `group_coa.csv`, and every entity's
   trial balance has at least one row. A missing or empty input stops the run immediately with
   one specific, named error (e.g. which file, which account) instead of a bare Python
   exception from whichever stage happens to hit it first.
1. **Before any consolidation math runs** — every fact about the raw data (balances, dates,
   valid accounts, missing rates) is checked once and recorded.
2. **After the statements are built** — a couple of key figures (like goodwill) are
   re-calculated a second, independent way and compared, as a sanity check that the main
   calculation didn't go wrong. A materiality check also flags `translation_reserve_movement`
   if it's implausibly large relative to total assets - that plug is defined to force the
   balance sheet to balance, so it would otherwise absorb any upstream data problem silently.
3. **The automated test suite (109 tests, one file per stage)** — each test works out its own
   expected answer by hand, rather than just checking the code against itself. This is what
   actually caught real bugs during development (see `DECISIONS.md` #8 and #9, `VALIDATION.md`
   #4-5).

On top of that, **every number carries its receipts.** From the moment a row is read in, it
carries a list of exactly which source file and row it came from. As numbers get combined
through the pipeline, that list of receipts gets carried along and combined too — never
thrown away and reconstructed after the fact. That's why `consolidated_tb.csv` and
`eliminations.csv` both have a `source_rows` column: pick any number in the output, and you
can trace it straight back to the exact line(s) in the original data (or, for a policy-driven
number like the translation reserve, to the exact policy clause that produced it) — no
re-derivation, no guessing, no step skipped.
