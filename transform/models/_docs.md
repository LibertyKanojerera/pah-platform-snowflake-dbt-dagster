{% docs __overview__ %}
# PAH analytics platform

The dbt project of a port: an analytics platform for pulmonary arterial
hypertension (PAH) therapeutics, first built on Azure Databricks and
rebuilt here on AWS with dbt Core and DuckDB, Dagster and, later,
Snowflake. Every model and column on this site is documented, and the
decisions behind them are recorded as ADRs in the repository's docs/adr.

## The questions

1. **Prescriber dynamics.** How does each specialty's Medicare Part D
   prescribing of the four PAH prostacyclin-pathway molecules
   (treprostinil, selexipag, iloprost, epoprostenol) divide across oral,
   inhaled and parenteral routes, year by year?
   `agg_specialty_route_share`.
2. **Patient persistence.** On a synthetic cohort, how long do patients
   stay on therapy, and which covariates move the hazard of stopping?
   `mart_survival_cohort`, read by the survival model.

## Layers

- **Sources.** Parquet landed on S3 by the ingest CLI and read in place:
  CMS Part D prescribing, NPPES registry lookups, and the patients and
  events of an application database. Only committed batches are visible.
- **Staging.** One view per source, renamed and typed, resolving the
  append-only landing zone to current state (ADR-021).
- **Intermediate.** Check-digit validation of NPIs, route resolution by an
  exact (generic, brand) join (ADR-022), and the provider history (SCD2)
  derived from every NPPES lookup (ADR-023).
- **Marts.** Three dimensions, two incremental facts (ADR-024, ADR-025),
  the aggregate for question one and the cohort for question two.

## Reading the numbers

- Claims are the measure. CMS suppresses 93.6% of beneficiary counts, so
  they stay at row grain and are never summed (ADR-026).
- Shares and prescriber counts are not additive: re-aggregate from claims.
- Part D's route mix follows benefit design: nebulised and infused
  products are covered mostly under Part B.
- Every claim year predates the NPPES history, so claims join a
  backfilled first provider version and say so (ADR-023).
{% enddocs %}

{% docs col__source %}
Source id. Equals the landing prefix and the source table's name.
{% enddocs %}

{% docs col__batch_id %}
The landed batch the row came from; matches the batch= directory in its
landing path.
{% enddocs %}

{% docs col__file_name %}
Full object key of the Parquet part the row was read from.
{% enddocs %}

{% docs col__ingested_at %}
When the row's batch was landed. One value per batch.
{% enddocs %}

{% docs col__extracted_at %}
When the value was read from its source. Equal to _ingested_at for a live
read; earlier only when served from a cache (ADR-019).
{% enddocs %}

{% docs col__source_row_hash %}
SHA-256 of the source fields, provenance excluded, so it changes only when
the source row's content does (ADR-019).
{% enddocs %}

{% docs col__cms_dataset_uuid %}
data.cms.gov dataset id of the release the row came from. Each data year
is its own dataset, resolved at run time from the catalogue.
{% enddocs %}

{% docs col_prescriber_npi %}
Prescriber NPI as CMS reports it. Kept even when the check digit fails:
is_npi_valid flags it.
{% enddocs %}

{% docs col_brand_name %}
CMS Brnd_Name exactly as stored, for example Orenitram Er. Joins
drug_vocabulary.brnd_name.
{% enddocs %}

{% docs col_generic_name %}
CMS Gnrc_Name exactly as stored, for example Treprostinil Diolamine. Joins
drug_vocabulary.gnrc_name.
{% enddocs %}

{% docs col_data_year %}
Calendar year the claims cover, from the release's temporal end date
(_cms_release_year in landing).
{% enddocs %}

{% docs col_prescriber_last_org_name %}
Prescriber surname, or organisation name, as CMS records it.
{% enddocs %}

{% docs col_prescriber_first_name %}
Prescriber first name as CMS records it; null for an organisation.
{% enddocs %}

{% docs col_prescriber_city %}
City of the prescriber's address as CMS records it.
{% enddocs %}

{% docs col_prescriber_state %}
Two-letter state of the prescriber as CMS records it for the data year.
{% enddocs %}

{% docs col_prescriber_state_fips %}
State FIPS code as CMS records it, kept as a zero-padded string.
{% enddocs %}

{% docs col_cms_prescriber_type %}
CMS's specialty label for the year. Not the specialty of record: that is
the NPPES taxonomy, which triples primary care's share relative to this
field (docs/sources.md, Specialty).
{% enddocs %}

{% docs col_cms_prescriber_type_source %}
Where CMS took cms_prescriber_type from, for example Claim-Specialty.
{% enddocs %}

{% docs col_total_claims %}
Claims including refills. CMS excludes prescriber-drug rows built from
fewer than 11 claims, so 11 is a floor and the count is never suppressed.
{% enddocs %}

{% docs col_total_30day_fills %}
Claims standardised to 30-day fills: days supplied divided by 30, with a
fill shorter than 30 days counted as one.
{% enddocs %}

{% docs col_total_day_supply %}
Days of supply across the claims.
{% enddocs %}

{% docs col_total_drug_cost %}
Cost paid across the claims, in US dollars, by the plan, the beneficiary
and any other payer: ingredient cost, dispensing fee and sales tax.
{% enddocs %}

{% docs col_total_beneficiaries %}
Null when CMS suppresses the count (1 to 10 beneficiaries). A reported
count is therefore at least 11, and never more than the row's claims,
since every beneficiary has at least one claim. Never summed across rows:
a patient seen by two prescribers counts in both (ADR-026).
{% enddocs %}

{% docs col_is_beneficiaries_suppressed %}
True when Tot_Benes was blank, meaning CMS withheld a count of 1 to 10.
True for most rows: 93.6% across all years (ADR-026).
{% enddocs %}

{% docs col_ge65_suppression_flag %}
Suppression of the four 65-and-over volume columns: * means fewer than 11
claims, # means suppressed so that a smaller count cannot be derived.
Null when not suppressed, and then the four columns are reported.
{% enddocs %}

{% docs col_ge65_total_claims %}
Claims for beneficiaries aged 65 and over. Null when
ge65_suppression_flag is set.
{% enddocs %}

{% docs col_ge65_total_30day_fills %}
30-day fills for beneficiaries aged 65 and over. Null when
ge65_suppression_flag is set.
{% enddocs %}

{% docs col_ge65_total_day_supply %}
Days of supply for beneficiaries aged 65 and over. Null when
ge65_suppression_flag is set.
{% enddocs %}

{% docs col_ge65_total_drug_cost %}
Drug cost for beneficiaries aged 65 and over, in US dollars. Null when
ge65_suppression_flag is set.
{% enddocs %}

{% docs col_ge65_beneficiaries_suppression_flag %}
Suppression of ge65_total_beneficiaries: * means 1 to 10 beneficiaries
aged 65 and over, # means suppressed so that a smaller count cannot be
derived. Null when the count is reported.
{% enddocs %}

{% docs col_ge65_total_beneficiaries %}
Beneficiaries aged 65 and over. Null when
ge65_beneficiaries_suppression_flag is set.
{% enddocs %}

{% docs col_is_npi_valid %}
True when prescriber_npi passes the CMS check digit
(macros/luhn_check.sql). Rows that fail are flagged and kept, never
dropped.
{% enddocs %}

{% docs col_molecule %}
The PAH molecule drug_vocabulary assigns the pair: treprostinil,
selexipag, iloprost or epoprostenol.
{% enddocs %}

{% docs col_route %}
Route of administration: oral, inhaled or parenteral, the second axis of
research question one. A property of the brand, not the molecule:
treprostinil is all three (ADR-015).
{% enddocs %}

{% docs col_product_type %}
drug, or accessory (Tyvaso Refill Kit, nebuliser supplies), which is left
out wherever claims are counted (ADR-022).
{% enddocs %}

{% docs col_first_data_year %}
First data year in which the pair appears in Part D.
{% enddocs %}

{% docs col_last_data_year %}
Last data year in which the pair appears in Part D.
{% enddocs %}

{% docs col_npi %}
The provider's NPI.
{% enddocs %}

{% docs col_version_number %}
1 for the first version observed, counting up with each change of a
tracked attribute.
{% enddocs %}

{% docs col_nppes_found %}
False for a miss: NPPES returned nothing, typically for a deactivated
NPI. The tracked attributes are then null.
{% enddocs %}

{% docs col_taxonomy_code %}
Primary NUCC taxonomy code, the specialty key into
specialty_category_map. Null when NPPES did not find the NPI.
{% enddocs %}

{% docs col_location_state %}
Two-letter state of the NPPES practice location (the LOCATION address,
not the mailing address).
{% enddocs %}

{% docs col_location_postal_code %}
First five digits of the practice location's ZIP code, the joinable form.
{% enddocs %}

{% docs col_valid_from %}
When this version was first observed by a lookup. Not when NPPES
recorded the change: the history starts at the first lookup, in
November 2026 (ADR-023).
{% enddocs %}

{% docs col_valid_to %}
The next version's valid_from; null for the current version.
{% enddocs %}

{% docs col_provider_key %}
Surrogate key of a dim_provider version, a hash of npi and
version_number.
{% enddocs %}

{% docs col_specialty_category %}
Research question one's specialty grouping, from the version's taxonomy
through specialty_category_map; unknown when NPPES did not find the NPI.
{% enddocs %}

{% docs col_is_pulmonary_disease %}
Research question two's prescriber covariate: primary taxonomy
207RP1001X, Internal Medicine, Pulmonary Disease.
{% enddocs %}

{% docs col_patient_id %}
Patient id in the application database.
{% enddocs %}

{% docs col_index_date %}
Therapy start; survival time is measured from here.
{% enddocs %}

{% docs col_initial_route %}
Route of the first therapy, a covariate in research question two.
{% enddocs %}

{% docs col_copay_tier %}
Copay tier, 1 to 4, a covariate in research question two.
{% enddocs %}

{% docs col_age_band %}
Age band at cohort entry: 18-64, 65-74 or 75+. A covariate in research
question two.
{% enddocs %}

{% docs col_sex %}
F or M. Recorded, but not a covariate in generate.py's hazard model.
{% enddocs %}

{% docs col_event_id %}
Event id in the application database.
{% enddocs %}

{% docs col_event_type %}
fill, or discontinuation (at most one per patient).
{% enddocs %}

{% docs col_event_timestamp %}
When the event happened: midnight UTC on the event date. Derive dates in
UTC.
{% enddocs %}

{% docs col_event_route %}
Route of the therapy filled or stopped.
{% enddocs %}

{% docs col_days_supply %}
Days supplied: 30 for a fill, null for a discontinuation.
{% enddocs %}

{% docs col_event_created_at %}
When the application recorded the event: a day after a fill, two after a
discontinuation. Extraction's watermark, never event_timestamp (ADR-018).
{% enddocs %}
