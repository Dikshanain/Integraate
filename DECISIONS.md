# Key design decisions

1. **UK deferred income mapping override.** `map_uk.csv` sends local account `2310 "Deferred
   income"` to group `4100 (Revenue)`. `group_coa.csv` shows `2300` is the actual "Deferred
   income" liability account. Chose to hardcode the correction (`2310 -> 2300`) as a Stage 0
   override in `src/normalize.py` rather than edit the mapping file, so the raw input bundle
   stays untouched and the correction is traceable to one place.

2. **JE-016 (unmapped India GST-ITC account): held, not rejected.** `group_policies.md` §6 only
   governs FY2024 date validity; it's silent on an account that doesn't exist in the mapping.
   The transaction itself looks legitimate - only the mapping is missing - so rejecting it would
   assert it's invalid with no basis, and posting it would mean inventing a group account. Held
   for manual review instead; excluded from the consolidated TB until the mapping is added.

3. **JE-014 / JE-019 (duplicate $48,000 US audit-fee accrual): post the first, hold the second.**
   Both individually satisfy every stated rule (balanced, dated in FY2024, valid accounts), so a
   rule-only pipeline would post both and double the expense. Policy doesn't address duplicates.
   Chose to post the earlier-entered one (JE-014) and hold the later (JE-019) as a flagged
   duplicate, rather than posting both or guessing which is the error - a disclosed tie-break,
   not a silent drop.

4. **Equity translated at closing rate, not a guessed "historical" rate.** `group_policies.md`
   §2 says equity uses historical rates but doesn't say which given rate counts as historical.
   First instinct was to pick a stand-in (opening rate for the US, acquisition-date spot rate
   for India) - rejected on review: `prior_year_group.csv` already gives the group's real
   opening equity in GBP, so re-deriving it via a guessed rate was unnecessary, and §4 already
   names the closing rate for India's acquisition accounting (goodwill), so inventing a
   different "spot" rate for India's equity contradicted the one rate the policy does specify.
   Applying the closing rate uniformly to all non-P&L accounts avoids guessing a category the
   policy left undefined, and the real equity roll-forward (opening balance + this year's
   translated profit) happens from given data at the aggregation stage, not from this rate.

5. **Intercompany difference split: book the in-transit invoice first, then let only the P&L
   side carry an FX residual.** After booking UK's missing December invoice at closing rate
   (policy §5), the balance-sheet receivable/payable cancel exactly - both are now
   consistently at closing rate, so the volume gap is fully resolved by that one booking. The
   income/expense elimination still leaves a residual, because US's income was translated at
   the group's average rate while UK's expense keeps each invoice's own historical booking
   rate - a genuine, policy-directed difference (§5: "remaining exchange difference... goes
   to 7300"), not something to force to zero. `intercompany_difference` is reported as two
   figures (the in-transit amount, and the P&L FX residual) rather than one netted number,
   since they have different causes and only one of them is an error being corrected.

6. **Group equity built from the roll-forward, not by re-eliminating each entity's local
   equity.** Group equity comes from `prior_year_group.csv`'s opening balances plus this
   year's profit and NCI movement - not from summing each entity's own share capital/retained
   earnings rows, which only make sense standalone. "Investments in subsidiaries" (1600, 1610)
   are excluded from group assets for the same reason - not a real external asset once
   consolidated. The translation reserve is the single plug that makes the balance sheet
   balance, rather than hand-decomposing it into separate FX causes (rate mismatches between
   BS/P&L translation, the acquisition's USD-vs-INR measurement path) - that decomposition is
   error-prone to get right by hand, and the plug captures all of it correctly by
   construction. Goodwill and NCI are still computed properly per policy §4, not absorbed
   into the plug.

7. **Default narration model: `nvidia/nemotron-3.5-lightning:free` on OpenRouter.** This went
   through three rounds, each prompted by a specific objection, not settled on the first try.

   **Round 1 - initial pick.** Benchmarked 3 candidates against this run's real `issues.json`,
   checking what Agent 2's job actually needs (does the summary substantively cover every issue
   without inventing or dropping any), then checked each candidate's own OpenRouter model page:
   - `nvidia/nemotron-3.5-lightning:free` - covered all 9 issues accurately (named JE-006,
     JE-016, JE-017, JE-019, both subledger mismatches, the SGD rate gap). A lean
     3B-active-parameter MoE model whose own page states a measured 0.00% structured-output
     error rate - directly relevant since our call requires strict JSON back.
   - `liquid/lfm-3-1.7b:free` - claimed `"all_issues_covered": true` but only discussed 1 of 9
     issues - a false completeness claim, worse than an honest failure. Its page confirms why:
     an explicitly compact 1.7B model aimed at lightweight tool-calling, too small to hold 9
     distinct issues at once.
   - `google/gemma-4-31b-it:free` - unusable: consistent `429 Too Many Requests`. Its page shows
     why: a 30.7B **dense** multimodal model, far more compute-hungry per request than nemotron's
     3B-active MoE - congested, not unlucky.

   **Round 2 - not convinced, re-reviewed every free model on OpenRouter's own
   `?variant=free` filter page.** That filtered page and the direct `/api/v1/models` endpoint
   disagreed on which models exist (the website's default sort only renders a partial page; the
   API is the complete, authoritative "is this actually callable right now" list - confirmed by
   successfully calling every API-listed candidate below). Benchmarked all 9 genuine
   text-generation candidates from the reconciled full list (excluding `scaledown/toolcall`,
   `fish-audio/*`, `heygen/*`, `perplexity/decider-*`, `nemotron-3.5-embed-*` - structurally
   incapable of prose output: tool-call-only, speech, classification, or embedding models):

   | Model | Result | Time | Issue coverage | Hallucinated figures |
   |---|---|---|---|---|
   | `nvidia/nemotron-3-nano-omni-30b-a3b-reasoning:free` | OK | 7.0s | 4/4 | none |
   | `baidu/ernie-5.5-flash-preview:free` | OK | 7.0s | 4/4 | **8 invented** |
   | `nvidia/nemotron-3-ultra-550b-a55b:free` | OK | 17.3s | 4/4 | none |
   | `nvidia/nemotron-3.5-lightning:free` | OK | 20.2s | 4/4 | none |
   | `liquid/lfm-3-1.7b:free` | OK | 23.4s | 4/4 | none |
   | `recursive/flint-v1.1:free` | OK | 59.5s | 4/4 | **2 invented** |
   | `google/gemma-4-26b-a4b-it:free` | FAILED | - | - | - |
   | `google/gemma-4-31b-it:free` | FAILED | - | - | - |
   | `particle-ai/particle-1:free` | FAILED | - | - | - |

   `ernie` and `flint-v1.1` both fabricated dollar figures absent from the input - disqualified
   outright regardless of speed, since inventing numbers in a financial-disclosure summary is
   worse than any formatting flaw. The gemma variants and `particle-1` (a coding-agent model,
   wrong tool for prose) failed to respond at all.

   **Round 3 - `nemotron-3-nano-omni` looked like the new winner (3x faster, same coverage),
   so it was stress-tested for consistency before switching.** Called it twice more on the
   identical `issues.json`: one call reproduced the detailed, accurate summary from the
   benchmark; the other collapsed to "All issues identified in the files have been reviewed and
   addressed; no items are missing" - vague, uninformative, and still falsely claiming
   `all_issues_covered: true`. `lightning` was then called twice more the same way and stayed
   consistently detailed both times, each citing the same specific JE-ids, amounts, and the UK
   goodwill gap in different words. A model that sometimes collapses to a content-free summary
   is unfit for a stage whose entire purpose is confirming nothing got silently dropped - so
   `nano-omni`'s 3x speed advantage doesn't matter when its output can't be trusted to show up.
   Its own page also describes it as a 30B-A3B **multimodal perception** model (video/audio,
   Conv3D layers) - built for a different job than this one, which fits the inconsistency: text
   narration isn't what it was trained to do, it just does it well *most* of the time.

   **Conclusion: kept `nemotron-3.5-lightning:free`.** It's the only candidate that is (a)
   accurate, (b) available without rate-limiting, and (c) consistent across repeated calls on
   the same input - and it's the one candidate whose own spec page directly claims the exact
   capability this stage needs (0% structured-output error rate), rather than a capability that
   happens to transfer. No credits purchased for any candidate - every one tested is
   `:free`-suffixed.

   **Round 4 - cross-provider sanity check (switching `.env` to OpenAI's `gpt-4o-mini`, no code
   change, confirming DECISIONS.md #7's own claim that providers are config-swappable).** Ran
   the identical pipeline against the same input bundle under both providers. Every figure and
   every structural fact in `issues.json` was byte-identical across both runs, confirming the
   AI narration layer has no way to affect a real number. `gpt-4o-mini` took ~30s for both
   narration calls combined; `nemotron-3.5-lightning:free` took ~4.5 min for the same two calls
   (measured from `/logs`, both runs against the identical input) - roughly 9x slower on the
   free, shared-capacity tier vs. OpenAI's paid, dedicated one. But `gpt-4o-mini` hallucinated:
   7 of its row explanations (`tb:1250`, `tb:1600`, `tb:1610`, `tb:2150`, `tb:4200`, `tb:6300`,
   `elim:15`) claimed "this entry has no source rows of its own" despite being given real,
   non-empty `lineage` in that exact call - a direct contradiction of the facts it was handed,
   not a plausible restatement of them. `nemotron-3.5-lightning:free` made no such claim across
   either of its own two independent runs; it correctly reserved that phrasing for the 4 rows
   that genuinely have empty lineage. The advisory-only architecture contained this as designed
   - no real figure was ever at risk, since the model never computes anything - but it's a
   concrete demonstration that a faster, better-known paid model isn't automatically more
   trustworthy at this specific grounding task than the free one actually benchmarked for it.

8. **Acquisition accounting and equity roll-forward are posted into the TB as real,
   lineage-carrying entries, not left as an invisible side-calculation in aggregate.py.**
   Found on review: `consolidated_tb.csv` was summing each entity's own raw local equity
   together (meaningless at group level, and it dragged in India's pre-acquisition reserves),
   while goodwill, NCI and the translation reserve never appeared in it at all - so it
   disagreed with `balance_sheet.json` on five line items, defeating the point of a TB with
   source rows. Fixed by reversing each entity's local `3100`/`3200` and both investment
   accounts (`1600`, `1610`) to zero, then posting goodwill and NCI-at-acquisition (from
   `acquisition_note.md` - India only), the group's real opening equity
   (`prior_year_group.csv`), NCI's profit share, and the translation reserve movement, each as
   its own entry with real lineage. None of this changes any previously-reported figure
   (verified algebraically and by rerunning the full suite): it's a presentation fix, not a
   recalculation.
   One trap avoided deliberately: UK's investment account could have been eliminated directly
   against UK's *current* local equity, but that equity includes 8 years of real
   post-acquisition profit (UK was acquired in 2016, no acquisition note exists for it - only
   India's). Netting the two would have silently swept that real profit into the translation
   reserve plug, overstating it while understating retained earnings - the balance sheet would
   still have balanced while misrepresenting its own composition. Instead, the investment and
   local equity are reversed to zero as *separate* entries (never netted against each other),
   and retained earnings is rebuilt purely from `prior_year_group.csv`'s opening balance plus
   this year's profit (which was never touched, since it lives in its own revenue/expense
   rows). Reconciliation proves it: TB opening RE (£12,604,747.93) + profit_owners
   (£2,771,922.89) = £15,376,670.82, exactly `balance_sheet.json`'s retained earnings, and
   `translation_reserve_movement` is bit-for-bit unchanged from before this fix (£43,996.01).
   UK's own historical goodwill remains genuinely undeterminable from the inputs given (no
   2016 acquisition documentation) - rather than invent a figure or silently fold it into the
   plug unremarked, this is now disclosed as its own `issues.json` entry.
   Note on presentation: `3100` (share capital) and `3200` (retained earnings) show their
   *opening* balance in the TB, not closing - this year's movement is already independently
   visible via the TB's own P&L rows, so showing it twice would be redundant. `3300` and
   `3400` show their full *closing* balance instead, because their movements (the translation
   reserve plug, NCI's acquisition + profit share) aren't independently visible anywhere else
   in the TB - there'd be no way for a reader to reconstruct them otherwise.

9. **The balance-sheet "independent recheck" is relabeled as a tautology check, not an
   independent one.** Found on review: `recheck_balance_sheet_balances` (now
   `recheck_balance_sheet_construction`) tested `total_assets - total_liabilities -
   total_equity ≈ 0`, but `translation_reserve_closing` is defined as exactly that difference -
   so the check is guaranteed to pass by algebra regardless of whether goodwill or NCI were
   computed correctly upstream. A genuinely independent recompute of the translation reserve
   isn't possible from the given inputs (it would need each entity's own prior-year standalone
   balance sheet; only the group's combined opening position is given). Rather than present a
   tautology as verification, it's now documented and named as a construction sanity check
   only - `recheck_goodwill` (a different order of operations) remains the one genuine
   independent check.
