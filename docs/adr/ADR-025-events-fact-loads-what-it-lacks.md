# ADR-025: The events fact loads the events it lacks, with no lookback window

Status: Accepted, plan S33
Amends: plan S33 ("incremental on event timestamp"); the spec's lookback
window; ADR-024's expectation that a merge and a lookback window fit the
events fact; ADR-018's consequence that the watermark choice is invisible
outside the extractor
Related: ADR-010 (prove a test can fail), ADR-018 (watermark on arrival,
not event time), ADR-019 (provenance contract v2), ADR-023 (provider
history), ADR-024 (the claims fact replaces release years)

## Context

The plan builds fct_patient_events "incremental on event timestamp". The
spec asks for incremental models with a merge, a unique_key and a lookback
window for late-arriving rows, and ADR-024 expected the merge and the
lookback window to fit here.

ADR-018 settled the same question for extraction. Business time is not
monotonic with arrival: an event can land today dated last week. A
watermark on event_timestamp, with or without a lookback, loses any event
that lands later than the window, and nothing errors. ADR-018 said
downstream models were unaffected and the watermark choice invisible
outside the extractor. An incremental dbt model needs its own rule for
what to load, though, so the question comes back one layer down.

Patient events are append-only (ADR-018), and staging holds one row per
event_id (ADR-021). The events the fact must load are therefore exactly
the events it does not hold.

## Decision

- Each run loads the staged events whose event_id is not in the fact:
  `event_id not in (select event_id from this)`. There is no timestamp
  and no lookback window. The comparison is exact and needs no clock, and
  an event loads however late it lands and whatever its event_timestamp.
- incremental_strategy='merge' on event_id, with
  on_schema_change='append_new_columns'. Every event the filter selects is
  new, so append would do today; the merge keeps a reprocess idempotent if
  anything widens the filter.
- An event landed again in a later batch is not reloaded. Its content
  cannot change, and assert_fct_patient_events_matches_staging compares
  the source row hash, which covers content only (ADR-019), so an event
  that did change would fail the build rather than go unnoticed.
- Each event joins the dim_provider version of the patient's prescriber in
  effect at event_timestamp, on half-open ranges. event_date is the UTC
  date, through the session's UTC setting (S27); a macro with adapter
  dispatch waits for Phase 4, when its Snowflake branch can be tested.

## Evidence

On the real data at S33 (77,192 events from 5,000 patients, 2019-01-01 to
2023-12-30, one landed batch):

- A rerun with nothing new loaded nothing.
- The 345 events of 1 to 7 March 2021, removed from the fact as if they
  had landed after its last load, failed the staging check with 345. The
  next run loaded exactly those 345, dated 1 to 7 March 2021, and nothing
  else.
- The plan's wording, a watermark on event_timestamp with a three-day
  lookback, against the same week: the run was green, reloaded 10 events
  dated 28 to 30 December 2023, and left the 345 out. The staging check
  failed with 345. With the rule restored, the next run loaded them
  without a full refresh, because the missing events were still missing.
- Unit tests pin two rules that no data test can see broken. Dropping the
  filter let three loaded events through, which the merge absorbs on real
  data. Closing the ranges at the end joined an event on a version
  boundary to both versions.

## Consequences

- Neither fact uses a lookback window. Both handle late arrivals exactly:
  CMS by comparing batches (ADR-024), events by comparing event ids. The
  lookback window appears only as the S33 counterfactual. This corrects
  ADR-024's expectation.
- ADR-018's "invisible outside the extractor" no longer holds. Each
  incremental layer chooses its own rule for what is new, and the same
  answer applies at each: arrival or identity, never business time.
- Comparing event ids also repairs a fact that lost events for any reason,
  as the drill showed. ADR-024's batch comparison cannot: a year with rows
  missing still has its batch loaded, and only the staging check notices.
- Each run reads every event id in the fact. That is trivial at 77,192.
  At hundreds of millions, a watermark on arrival (_ingested_at) with a
  lookback for landing runs that commit out of order would be the cheaper
  approximation, with the staging check kept as the backstop.
- A later change to a patient's prescriber, or to a dimension, reaches
  events already loaded only on --full-refresh, as for claims (ADR-024).
- The synthetic events arrive in one batch, so the drill simulated a late
  arrival by removing events from the fact. The comparison cannot tell the
  two apart.

## Rejected alternatives

- **A watermark on event_timestamp, with or without a lookback (the
  plan).** It loses events that land later than the window, silently;
  S33 showed it on the real data.
- **A watermark on _ingested_at with a lookback.** The spec's lookback on
  the right column: correct for events that land inside the window,
  approximate otherwise, dependent on landing clocks, and at this size no
  cheaper than the exact comparison.
- **Comparing batches, as for claims (ADR-024).** It works, but events
  carry their own identity, and comparing it also repairs lost events,
  which a batch comparison does not.
