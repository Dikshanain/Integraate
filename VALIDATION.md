# Validation

## Checks coded into the pipeline itself

- **Stage 1 (`src/validate.py`)**: every trial balance's debits=credits before any adjustment
  is posted; every journal entry's own debit/credit balance, FY2024 date validity, and
  account-code existence against the mapping files; subledger AR/AP control totals tie to the
  TB; every FX rate pair/type the pipeline needs is actually present in `fx_rates.csv`. All
  failures are recorded as facts in `issues.json` before any consolidation arithmetic runs -
  nothing downstream can silently skip a check that failed.
- **Stage 10 (`src/finalize.py`)**: `recheck_goodwill` recomputes goodwill via a different
  order of operations (translate consideration and net assets to GBP separately, then
  subtract - the reverse of `acquisition.py`'s subtract-then-translate) and compares the two;
  this is a genuine independent cross-check, since a transcription or sign error in either
  path would make them disagree. `recheck_balance_sheet_construction` is kept but explicitly
  documented as a tautology, not an independent check (see DECISIONS.md #9) - it only confirms
  the construction hasn't been broken by a later code change, not that upstream figures are
  correct.
- **Every pipeline stage has its own test module** (109 tests total, `python -m pytest`), and
  every test recomputes its expected value independently rather than asserting against the
  code's own output - either by hand-deriving it with `Decimal` arithmetic in the test itself
  (e.g. `test_india_profit_nci_share` recomputes India's post-acquisition profit from the raw
  H2 revenue/COGS figures and the FX rate, then checks the 20% NCI share against that), or by
  calling already-independently-tested lower-level functions (e.g. `test_aggregate.py` calls
  `acquisition_accounting()` and `translate.rate()` directly rather than hardcoding expected
  numbers).
- **Traceability**: every balance in `consolidated_tb.csv` and `eliminations.csv` carries a
  `source_rows` column listing every original row (file + row/reference) that contributed to
  it, all the way through translation, elimination and aggregation - lineage is concatenated,
  never reconstructed after the fact (see DECISIONS.md #8 for how this was fixed to actually
  hold).

## Figures recomputed independently (not just re-run through the same code)

- **Goodwill**: `acquisition_note.md`'s consideration and net assets figures, run through two
  different arithmetic orderings (`acquisition.py` vs `finalize.recheck_goodwill`) - agree to
  within 1e-6.
- **India's profit split**: recomputed by hand in `test_aggregate.py` from
  `in_pl_monthly.csv`'s raw H2 revenue/COGS figures and the GBP/INR H2-average rate, then
  checked against the pipeline's 80/20 NCI split.
- **The group balance sheet's own internal consistency**: `total_assets` is independently
  rebuilt in `test_statements.py` by summing `balance_sheet.json`'s own line items and
  comparing to its own reported total - would catch a line item silently excluded or double
  counted.
- **The consolidated TB against the finished statements**: after the fixes below,
  `consolidated_tb.csv`'s `1700`/`3100`/`3200`/`3300`/`3400` lines are cross-checked against
  `balance_sheet.json`'s equity section line by line (`test_aggregate.py`,
  `test_write_output.py`) - not just checking that the two files' *totals* agree, which can
  happen even when the underlying composition is wrong (see the bug below).

## At least 3 things the AI got wrong, with the commit that fixed each

1. **Posted adjustments never reached the consolidation pipeline at all.** Stage 3
   (`post_adjustments.py`) computed which journal entries to post, and Stage 4
   (`scope.py`) determined each entity's in-scope rows for the year - but `scope.py` only read
   `normalize.normalize_all()`, never Stage 3's output, so every posted adjustment was silently
   dropped before translation. UK/India's adjustment lines also stored raw local account codes
   instead of mapped group codes. Found during Stage 8 build when a profit figure didn't match
   a hand-check. Fixed in commit
   [`10d487b`](https://github.com/Dikshanain/Integraate/commit/10d487ba348a7432bea2c57cf775d3cee4857adb)
   ("fixed posted adjustments not reaching the consolidation pipeline"), which added a
   `_group_code()` mapping helper and merged the posted lines into `scope.scoped_rows()`.
2. **Acquisition accounting and the equity roll-forward were never posted as real,
   traceable entries in the consolidated TB.** `aggregate.py` computed goodwill, NCI, and the
   group's roll-forward equity correctly, but only as values in a Python dict - `1600`/`1610`
   (the investment-in-subsidiary accounts) were filtered out of asset totals rather than
   eliminated, and `1700`/`3300` never appeared in `consolidated_tb.csv` at all, while `3100`/
   `3200` showed the three entities' raw local equity meaninglessly summed together.
   `consolidated_tb.csv` and `balance_sheet.json` disagreed on five line items - a real
   traceability failure, caught by a from-scratch code review (not self-caught). Fixed in
   commit
   [`94311b5`](https://github.com/Dikshanain/Integraate/commit/94311b583af94db1e15374d56986bedbdbb88e2d),
   which posts every one of these as an explicit, lineage-carrying elimination entry instead -
   verified to change no previously-reported figure (see DECISIONS.md #8). The same review
   caught a second issue: the "independent" balance-sheet recheck was a tautology by
   construction, not a real check (see #9 below).
3. **`eliminations.csv` still didn't show the new acquisition entries after fixing #2.**
   The fix above correctly posted goodwill/NCI/equity-roll-forward rows into the TB, but
   `write_output.py`'s `eliminations.csv` writer independently recomputed intercompany
   elimination from scratch rather than reading the same combined row list `aggregate()` now
   produces - so none of the new entries reached that file, even though they were correctly in
   `consolidated_tb.csv`. Also, `3100`/`3200` legitimately show their *opening* balance in the
   TB (this year's movement is already visible in the TB's own P&L rows) while
   `balance_sheet.json` shows the *closing* figure - correct, but unlabeled, so it looked like
   a mismatch. Caught by a second round of review. Fixed in commit
   [`13a5b3d`](https://github.com/Dikshanain/Integraate/commit/13a5b3d13130becbc8d559ffe8587a67dbe0b830),
   which exposes `aggregate()`'s full combined row list for both files to share, and labels the
   opening-balance lines explicitly.

4. **Any missing or empty input file crashed with a bare, unhelpful Python error instead of a
   clear message naming the problem.** `normalize.py`'s `normalize_in()` indexed
   `map_in[r["ledger_code"]]` directly with no existence check - an empty `map_in.csv` crashed
   with just `KeyError: 'IN-REV'`, naming the first unmapped code and nothing else (not even
   which file was wrong). The user found this by deliberately testing with an emptied
   `map_in.csv`; a systematic audit prompted by that report then found the identical
   unguarded-lookup pattern in six more places: `scope.py` (`in_pl_monthly.csv` against
   `map_in.csv`), `translate.py` (UK monetary items against `map_uk.csv`), `acquisition.py`
   (`entities.csv`, and a `None` FX rate used directly in a division), `eliminate.py`
   (`intercompany.csv`'s in-transit invoice, and a `None` FX rate), and `aggregate.py`
   (`prior_year_group.csv`'s opening equity codes). None of these were self-caught. Fixed in
   commit
   [`d067bd3`](https://github.com/Dikshanain/Integraate/commit/d067bd3faaaf4114a10e6cb31193c96fc51917b4),
   which replaced every raw lookup with a check that raises one specific, named error (e.g.
   `"tb_in.csv: ledger_code(s) not found in map_in.csv: IN-COGS, ..."`) instead.
5. **An empty entity trial balance didn't crash at all - it silently produced a wrong,
   unflagged balance sheet.** With `tb_in.csv` emptied, `normalize_in()` correctly returned no
   rows, but nothing else caught the resulting hole: `total_assets` dropped by India's entire
   balance sheet, and `translation_reserve_closing` (defined as whatever makes
   `assets - liabilities - equity` balance to zero) silently absorbed the ~£10M discrepancy as
   if it were real FX movement - the balance sheet still "balanced" and `issues.json` only
   showed two unrelated subledger-control notes, with nothing pointing at the real cause. Found
   by the user deliberately emptying `tb_in.csv` and checking the resulting figures, not by any
   check in the pipeline itself. Fixed in the same commit, which added
   `load.check_entity_data()` (fails before any computation if an entity's TB file has zero
   rows) and a materiality check in `finalize.py` flagging `translation_reserve_movement` when
   it exceeds 5% of total assets - the first prevents this exact case, the second is a backstop
   against a wrong-but-present value doing the same kind of damage.

A sixth, smaller one not listed above since it predates any commit (caught and corrected in
the same working session, before being committed): an initial guess that equity should
translate at a "historical" rate (opening rate for the US, acquisition-date spot rate for
India) was rejected on review in favour of the closing rate, once it was noticed that
`group_policies.md` §4 already names the closing rate for goodwill and `prior_year_group.csv`
already gives the group's real opening equity directly - see DECISIONS.md #4.
