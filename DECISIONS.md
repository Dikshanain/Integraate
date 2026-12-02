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
