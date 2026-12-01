# ADR-026: Beneficiary counts stay at row grain, with no suppression adjustment

Status: Accepted, plan S36
Amends: the spec's macro list (suppression_adjusted_benes()); the
Databricks build's blend of exact counts with a midpoint estimate
Related: ADR-010 (prove a test can fail), ADR-015 (filtering CMS to the
PAH molecules), ADR-024 (the claims fact replaces release years)

## Context

CMS withholds a prescriber-drug row's beneficiary count when it is 1 to
10: Tot_Benes arrives blank. In this rare disease that is most rows:
10,177 of 10,871 (93.6%), between 90.2% and 97.5% in every year from 2014,
and all 25 rows of 2013. Claims are never withheld, since a row exists
only with 11 or more.

The Databricks build carried a suppression flag to Gold and blended exact
counts with a midpoint estimate for the suppressed rows, surfacing the
suppression rate beside the result. The port's spec lists a
suppression_adjusted_benes() macro to do the same. S34 built the
aggregate on claims, marked its prescriber count and shares
non-additive, and left the macro to S36.

## Decision

- No suppression_adjusted_benes macro, and no adjusted beneficiary
  measure in any mart.
- fct_claims keeps total_beneficiaries (null when suppressed) and
  is_beneficiaries_suppressed at row grain. A consumer that needs a
  figure computes bounds, and states them as bounds: reported plus 1 per
  suppressed row at the lowest, reported plus 10 at the highest.
- Prescribing volume and route mix are measured in claims, which is what
  research question one asks about. Persistence, research question two,
  uses the synthetic cohort, which counts patients exactly.
- The suppression rules are tested instead of adjusted:
  assert_cms_suppression_rate_within_band holds every year to the band,
  and a reported count must be at least 11 and no more than the row's
  claims.

## Evidence

On the drug rows of fct_claims at S36:

- 10,792 rows, 10,098 suppressed, 11,427 beneficiaries reported.
- The true total lies between 21,525 and 112,407, a factor of 5.2.
- A midpoint of 5.5 per suppressed row would make 82.9% of any total
  imputed.

## Consequences

- An adjusted total would be mostly assumption, and it would still be
  wrong. Beneficiaries do not add across prescriber-drug rows: a patient
  seen by two prescribers, or switched between drugs in a year, is
  counted in each row. A sum over-counts whatever the suppression
  treatment, the same non-additivity S34 recorded for prescribers. The
  macro would make an already invalid sum look precise.
- The port reports no beneficiary figure where the Databricks dashboard
  showed a blended one. The migration write-up records the reversal with
  these numbers.
- The modeling bullet's "singular tests encoding CMS beneficiary
  suppression bounds" is carried by the band test and the reported-count
  tests, not by a macro. Adapter dispatch is still demonstrated by the
  Phase 4 UTC date macro.
- If Streamlit or Power BI needs beneficiaries, a serving view can expose
  the bounds per cell, labelled as bounds and not summed across cells.
  Nothing consumes one today, so none is built.
- A national beneficiary count needs a source that counts at that grain,
  such as CMS's Part D Spending by Drug, not a sum over prescriber rows.

## Rejected alternatives

- **The Databricks blend, exact counts plus a midpoint.** 82.9% imputed,
  and summed across rows that share patients.
- **Bounds as mart columns.** Honest for one row, but a column invites a
  sum, and summed bounds carry the same over-count. Deferred to a serving
  view if a consumer asks.
- **Estimating beneficiaries from claims**, at so many fills per patient
  per year. A model of fill behaviour presented as a count, and no more
  additive.
- **Building the macro without a consumer.** Code that nothing calls is
  tested against nothing (ADR-010).
