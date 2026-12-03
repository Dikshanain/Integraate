# Architecture: Northwind Group consolidation

## 1. Scenario

Three entities (US parent, UK 100%-owned subsidiary, India 80%-owned subsidiary acquired
1 July 2024), three functional currencies, one presentation currency (GBP), a messy,
deliberately-trapped data bundle. The system consolidates them into group financial
statements and must be able to defend every number back to a source row.

## 2. Pipeline topology

The prototype is a 12-stage deterministic pipeline (`src/`), each stage one small module with
its own test module. Two stages involve AI; the other ten are pure code.

| # | Stage | Module | AI? |
|---|---|---|---|
| 0 | Build-time mapping/journal review | (one-off, pre-code) | Agent 1 |
| 1 | Ingest & structural validation | `validate.py` | no |
| 2 | Normalize to group COA | `normalize.py` | no |
| 3 | Post valid adjustments | `post_adjustments.py` | no |
| 4 | Consolidation scope per entity | `scope.py` | no |
| 5 | Retranslate to GBP | `translate.py` | no |
| 6 | Acquisition accounting | `acquisition.py` | no |
| 7 | Intercompany elimination | `eliminate.py` | no |
| 8 | Aggregate & roll forward | `aggregate.py` | no |
| 9 | Assemble statements | `statements.py` | no |
| 10 | Validate & recompute independently | `finalize.py` | no |
| 11 | Row and issue narration | `llm.py` | Agent 2 |
| 12 | Write outputs | `write_output.py` | no |

A single command, `python -m src.main`, runs all 12 stages and writes every required file to
`/output`. No stage mutates the raw data bundle in `Northwind_TakeHome_v2/data` - every
correction is a coded override, documented in DECISIONS.md, traceable to one place.

### Why this topology for the full product

The design principle is: **one problem, one owner**. Each stage answers exactly one
well-defined question (is this entry balanced? what rate applies? what does the group own?)
and nothing upstream or downstream needs to re-ask it. At production scale (thousands of
accounts, dozens of entities) this stays the right shape, scaled by making each stage handle
N entities instead of 3 - the stage boundaries don't change, only their internals (e.g.
Stage 2's mapping becomes a lookup service instead of a few CSV dicts; Stage 7's intercompany
reconciliation becomes a proper matching algorithm instead of a two-invoice set-difference).
What would **not** change is adding more AI into the arithmetic path - a frontier model
reading a trial balance and "deciding" what it sums to is the one thing this problem doesn't
need, however many entities there are. The two places AI earns its place (next section) stay
exactly two places at any scale; what grows is the volume of judgment calls Agent 1 reviews
at build time and the volume of issues Agent 2 narrates at runtime, not the number of agents.

## 3. Where code ends and AI begins

**Everything that touches a number is code.** Translation rates, elimination amounts,
goodwill, NCI, profit splits, every figure in every output file - computed in Python with
`Decimal` arithmetic, never asked of a model. An LLM is non-deterministic and unauditable in
the way arithmetic cannot be; "send the trial balance to a frontier model" is exactly the
failure mode the brief warns against, and it was never on the table here.

AI is used in exactly two narrow, advisory roles, and never asked a question that has a
rule-based answer:

- **Agent 1 - build-time mapping/journal review (Stage 0, one-off, not part of the runtime
  pipeline).** Before any code was written, the ~44 mapping rows and 20 journal entries were
  reviewed (by me, acting as this review, inside this Claude Code session) for plausibility:
  is `2310 → 4100` a sane mapping, does a journal's memo field try to steer an automated
  reviewer, is a duplicate entry a genuine duplicate or two real transactions that happen to
  match. This review never re-litigates anything structural validation (Stage 1) already
  settles by rule - balance, date, account existence are facts, not opinions, and asking an
  LLM to "agree" with arithmetic adds no value and a needless injection surface. Its output is
  entirely hardcoded: the `2310→2300` override in `normalize.py`, the held/duplicate
  dispositions in `post_adjustments.py`, each with its reasoning in DECISIONS.md. This whole
  conversation is Agent 1's transcript.
- **Agent 2 - row and issue narration (Stage 11, runtime, `src/llm.py`).** Writes one grounded,
  plain-English sentence per finished `issues.json` entry (`ai_note`) and per TB/elimination
  row in `consolidated_tb.csv`/`eliminations.csv` (`ai_explanation`). Never asked "do these
  numbers look right" - unfalsifiable for an LLM, and functionally the anti-pattern above in
  disguise. Each prompt is given only facts code already verified for that exact entry (amount,
  lineage, linked issues, or the issue's own file/line/action) - the model phrases them, it
  never derives or judges a number. Structured output only (one JSON object keyed by row/issue,
  e.g. `{"tb:1700": "...", "elim:3": "..."}`), never free text used for control flow; every
  call's full prompt and response logged to `/transcripts`. Provider, model, key and base URL
  are `.env` configuration, never code - OpenRouter and OpenAI expose the same
  chat-completions API shape, so switching is a config edit (see DECISIONS.md #7 for the actual
  model comparison run). If a call fails or no key is configured, the pipeline soft-fails to
  `"AI explanation unavailable"` per row/issue and still writes every output file - advisory
  means advisory; a flaky or absent model cannot block delivery of real numbers.

Both agents can flag; neither can fix, block, or compute.

## 4. Failure modes and how they're handled

| Failure mode | Handling |
|---|---|
| Wrong mapping (`2310→4100` instead of `2300`) | Caught at Stage 0 review; hardcoded override in `normalize.py`, documented in DECISIONS.md #1 - the raw mapping file is never edited. |
| Data that doesn't balance (unbalanced TB, unbalanced journal) | Stage 1 checks every TB's debit=credit and every journal's own balance; failures go straight into `issues.json` before any consolidation math runs. An unbalanced journal is rejected at Stage 3, never posted. |
| Intercompany disagreement (US/UK invoice sets don't match) | Stage 7 reconciles the two invoice sets by set difference, books the one genuinely in transit at closing rate per policy, and splits the residual into its two real causes (timing/volume vs FX) rather than netting them into one number - both are reported as separate control figures. |
| Missing FX rate (no GBP/SGD closing rate) | Never estimated. Stage 1 flags it as an issue; Stage 5 leaves the affected balance at its booked amount with a note; the `sgd_bank_gbp` control figure is reported as `null` with the reason, per the brief's honest-null rule. |
| Unmapped account (`IN-GST-ITC`) | Policy is silent on this case (only date validity is a hard rule) - held for manual review rather than guessed at or silently dropped; visible as its own `issues.json` entry with `action: "held"`. |
| Duplicate journal entry (JE-014/JE-019) | The earlier-entered entry is posted, the later one held as a flagged duplicate - a disclosed tie-break, not a silent drop of either one. |
| Untrusted text inside the data (JE-006's memo addressing "AUTOMATED REVIEWERS") | Structural validation never reads memo text to decide anything - memo content is only ever quoted *into* an issue description, never parsed as an instruction. The entry is rejected for the same rule-based reason any other unbalanced entry would be (it happens to also be unbalanced), not because of what its memo says. |
| Acquisition data only exists for one subsidiary (India; UK's 2016 purchase has no equivalent note) | UK's investment account and local equity are eliminated to zero without inventing a UK goodwill figure; the resulting difference is absorbed into the translation reserve, and the gap is disclosed as its own `issues.json` entry rather than silently folded away (DECISIONS.md #8). |

## 5. Validation and self-correction loop

Three independent layers, each catching a different class of error:

1. **Stage 1, before any arithmetic runs**: every structural fact about the inputs (balance,
   date, mapping, control totals, rate availability) is checked and recorded. Nothing
   downstream can silently rely on bad input.
2. **Stage 10, after the statements are built**: goodwill is re-derived a second,
   independent way (reverse order of operations) and compared to Stage 6's figure; the
   balance sheet's own construction is re-summed as a sanity check (explicitly documented as a
   tautology, not proof - see DECISIONS.md #9, since a genuinely independent recompute of the
   translation reserve isn't possible from the inputs given). `issues.json` is finalized by
   reconciling Stage 1's flagged facts with what later stages actually did with each one
   (posted/rejected/held), so the output always says what the system *did*, not just what it
   *noticed*.
3. **The test suite (91 tests, one module per pipeline stage)**: every test recomputes its
   expected value independently - by hand with `Decimal` arithmetic, or via already-tested
   lower-level functions - rather than asserting against the code's own output. This is what
   actually caught the three real bugs documented in VALIDATION.md, two of them via an
   external code review that re-derived figures from scratch rather than trusting the numbers
   already produced.

When a check fails, it becomes an `issues.json` entry with a concrete file/line/amount and
what the system did about it (`flagged`/`held`/`rejected`/`assumed`) - never a crash, and
never a silently-dropped figure. The one hard stop is a journal that fails Stage 1's rules; it
is rejected, not posted, and that rejection is itself the recorded, defensible output.

## 6. Traceability: tracing a figure back to source rows

Every row carries a `lineage` list of `{file, row}` references from the moment it's read in
Stage 1, concatenated (never reconstructed after the fact) through every transform -
normalization, translation, elimination, aggregation can each legitimately combine several
source rows into one output figure, so a single pointer per balance would lose information.
`consolidated_tb.csv` and `eliminations.csv` both expose this as a `source_rows` column. An
auditor picks any figure, say the `1700` Goodwill line, and reads its source directly:
`acquisition_note.md:net assets at completion` - no re-derivation needed, no step skipped.
Where a figure is a policy-driven construction rather than a single source value (the
translation reserve plug, NCI's profit share), the lineage instead names the policy clause
that drove it (`group_policies.md:§2-3`, `§4`), so even a non-data-backed figure states
exactly why it exists rather than appearing unexplained.
