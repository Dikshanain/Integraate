# Key design decisions

1. **UK deferred income mapping override.** `map_uk.csv` sends local account `2310 "Deferred
   income"` to group `4100 (Revenue)`. `group_coa.csv` shows `2300` is the actual "Deferred
   income" liability account. Chose to hardcode the correction (`2310 -> 2300`) as a Stage 0
   override in `src/normalize.py` rather than edit the mapping file, so the raw input bundle
   stays untouched and the correction is traceable to one place.
