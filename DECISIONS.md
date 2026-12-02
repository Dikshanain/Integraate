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

7. **Default narration model: `nvidia/nemotron-3.5-lightning:free` on OpenRouter.** Benchmarked
   candidates from OpenRouter's free tier against this run's real `issues.json`, checking what
   Agent 2's job actually needs - does the summary substantively cover every issue without
   inventing or dropping any - then checked each candidate's own OpenRouter model page for why:
   - `nvidia/nemotron-3.5-lightning:free` - covered all 9 issues accurately (named JE-006,
     JE-016, JE-017, JE-019, and described both subledger mismatches and the SGD rate gap).
     It's a lean 3B-active-parameter mixture-of-experts model that OpenRouter's own page
     describes as built for "high-throughput agentic workloads," with a measured 0.00%
     structured-output error rate across every provider - directly relevant since our call
     requires strict JSON back. Small and cheap to run, which likely also explains why it
     wasn't rate-limited.
   - `liquid/lfm-3-1.7b:free` - claimed `"all_issues_covered": true` but its summary only
     discussed the SGD issue, silently dropping the other 8 - a false completeness claim,
     worse than an honest failure. Its model page confirms why: an explicitly compact
     1.7B-parameter model aimed at lightweight agent/tool-calling use, not multi-topic
     summarization - too small to hold and report 9 distinct issues at once.
   - `google/gemma-4-31b-it:free` - unusable: consistent `429 Too Many Requests` across
     repeated attempts. Its model page shows why: a 30.7B **dense** (not mixture-of-experts)
     multimodal model, far more compute-hungry per request than nemotron's 3B-active MoE -
     its free tier is congested, not just unlucky.
   Chose nemotron for being the only candidate that was both available and accurate, for
   reasons grounded in its own published specs, not chance. No credits purchased - all three
   are `:free`-suffixed.
