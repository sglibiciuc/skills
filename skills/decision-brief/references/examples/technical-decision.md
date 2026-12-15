# Can we make the daily report cheaper?

Fictional benchmark. All figures below are illustrative.

## At a glance

The same report runs for every visit.  
Readers need a quick answer they can trust.  
Reusing results saves work but can hide corrections.  
Three choices are open.  
Decide when reuse is safe and what readers see during a refresh.

## Frame

1. Lower total compute or shorten the first wait? I'd target compute. Twenty visits repeat one expensive query. Reuse alone won't speed up the first run.
2. Check when the data changes. In our sample, a correction arrived at noon, hours before the nightly refresh.
3. Compare query logs with import times. [PostgreSQL materialized views](https://www.postgresql.org/docs/current/rules-materializedviews.html) store results and support refresh. We still need a signal to refresh them. Borrow the edition number from publishing. Assume each successful import already has a unique ID and includes all corrections.
4. Ask a reader to compare the displayed total with the corrected ledger. A stale value labeled current rules out the design.

## Scenarios

At 9 a.m. Pat opens the report. Pat waits 30 seconds. Separately, the database records 30 compute seconds per run in this example. The next visitor sees the saved result and its import time.

At noon the import ID changes. Two readers arrive together. One refresh runs. Both see “Updating.” Before showing a result as current, check that its import ID still matches the latest one. If another correction arrived, keep the warning up and refresh the latest edition. If it fails, they see the last successful total marked “Before correction” with a retry option.

## Contradiction

Reuse the result while the import ID stays the same. Change the ID and the old result loses its claim to be current. This saves repeat work while preserving corrections. If edits bypass imports, this trigger is insufficient.

## Branches

### 1. Should we optimize compute first?

**Recommendation.** Yes. Twenty runs at 30 compute seconds each cost 600 seconds. With two editions and one run each, the estimate is 60 seconds before overhead. Precomputing at opening time would help the first reader but could waste a run on quiet days.

### 2. Should a new import invalidate the saved total immediately?

**Recommendation.** Yes. A nightly refresh costs one fewer run here but shows the wrong total all afternoon. This example assumes the ID guarantee above.

### 3. If refresh fails, should we show the previous total with a warning?

**Recommendation.** Yes for this read-only report. Hiding it prevents accidental reuse but leaves Pat unable to compare yesterday's figures. Assume this view has no export option.

## Out of scope

The first wait stays unchanged under branch 1. Changing the import process would need a separate decision if edits bypass it.

## Done when

Replay the same twenty visits across two imports, including simultaneous arrivals. Measure actual compute including overhead against 600 seconds. Require less compute and all twenty visits served. Pat must wait no longer than the original 30 seconds on a normal first visit. Compare the total after each refresh with the ledger for the same edition. In a separate run, submit a third correction during refresh. The second edition must never appear as current after the third arrives. A failed refresh must never present the old total as current. After retry, compare the corrected total with the ledger.

Reply by number or say “I accept all recommendations.”
