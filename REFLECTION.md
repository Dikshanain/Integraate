# Reflection

## What I'd build differently with 3 months instead of 12 hours

The mapping files (`map_uk.csv`, `map_in.csv`) and the `2310→2300` correction are Python
dicts and a hardcoded override - fine for ~44 rows, but a real product needs mapping as
versioned, queryable data a finance team can propose and approve changes to, not a literal in
code. Similarly, Stage 6's acquisition figures (`NET_ASSETS_AT_COMPLETION_INR`,
`CONSIDERATION_INR`) are constants transcribed by hand from a markdown note - that only works
for one acquisition. With more time I'd model acquisitions, disposals and rate changes as
first-class structured events, not prose a human has to re-transcribe into code each time.
I'd also decompose the translation reserve into its real constituent causes (BS/P&L rate
mismatch, each unresolved acquisition gap) instead of one combined plug - defensible for 2
subsidiaries, but it hides information an auditor would need once there are more than one or
two undecomposed causes bundled together. And I'd add a real review UI: a finance team
working from a JSON file of held/rejected items is worse than one that can see and act on
them directly - that's the deeper version of what I described wanting to build when you
raised the idea of a UI mid-way through this session.

## Where this would break at scale

Stage 7's intercompany elimination finds "the one invoice in transit" via a set difference
between exactly two named entities (`US`, `UK`) - that's a two-entity hack, not a
reconciliation engine, and it would not generalize to dozens of entities trading with each
other in a many-to-many web. Stage 6's acquisition logic is similarly entity-specific code,
not data - N acquisitions would mean N near-duplicate modules, which is exactly the kind of
duplication the brief's own "minimum lines of code" spirit argues against. Everything also
runs single-process, in-memory, re-reading the same CSVs from several modules on every call -
fine for a few thousand rows, but thousands of accounts across dozens of entities and several
years of history would need real storage, caching, and probably parallelizing by entity.

## One thing I think this problem underestimates

The arithmetic really is the easy part, exactly as the brief says - but the brief slightly
undersells how much of the actual engineering effort is in *disclosure*, not computation.
Most of the real work in this exercise wasn't "compute goodwill correctly" - it was deciding,
case by case, whether an uncertain figure should be a coded assumption, a held item, a
disclosed null, or a plug, and then making sure that decision stayed visible all the way to
the output file instead of quietly looking like a confident number. Two real bugs surfaced
during this build were not arithmetic errors at all - the final totals were correct even
while the underlying `consolidated_tb.csv` was presenting three entities' unrelated local
equity figures summed together as if they meant something, and a "independent" recheck turned
out to be true by algebra regardless of whether the real figures were right. Both would have
sailed through any check that only looked at whether the bottom-line numbers matched. I'd
expect most AI-assisted attempts at this brief to get the final numbers right while making
exactly this kind of mistake somewhere in the middle - the parts that look complete and
confident are precisely where an unearned "we figured it out" is likeliest to be hiding,
compared to the nulls and flagged items, which at least announce their own uncertainty.
