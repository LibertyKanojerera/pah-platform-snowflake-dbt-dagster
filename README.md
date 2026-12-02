# PAH Analytics Platform: Snowflake / dbt / Dagster

An end-to-end analytics platform for Pulmonary Arterial Hypertension (PAH) specialty
therapeutics, built on AWS with Snowflake, dbt Core and Dagster.

This is a **port**. The same platform exists on Azure Databricks, Delta Lake and Unity Catalog.
Building it a second time on a competing stack is the point: the deliverable is not the pipeline
but the documented comparison between the two.

> **Status: in progress, gates G1 to G3 passed (S37, 2026-12-01).** The AWS foundation,
> idempotent ingestion of all three sources and the dbt project on DuckDB are built and tested.
> Dagster begins at S38; Snowflake follows in Phase 4. See [`docs/plan.md`](docs/plan.md) for
> the build order and [`docs/session-log.md`](docs/session-log.md) for what has actually
> shipped. Nothing here is claimed as working until it appears in the session log.

## What is built so far

**AWS foundation (gate G1).** Terraform provisions remote state, an encrypted and versioned S3
landing zone and Secrets Manager. GitHub Actions assumes a least-privilege IAM role through OIDC
federation, pinned to immutable repository IDs, so CI holds no long-lived credentials.

**Ingestion (gate G2).** Hand-written Python for three source types:

- the CMS Medicare Part D API, paginated;
- the NPPES registry, rate-limited, behind a token-bucket throttle;
- an application Postgres database, extracted incrementally on a watermark.

Every batch lands provenance-stamped Parquet on S3 and writes its manifest last, as a commit
marker. Retries back off exponentially with jitter, checkpoints advance only after a successful
landing, and repeated-run integration tests prove each load is idempotent.

**Transformation (gate G3).** dbt Core on DuckDB reads the S3 landing zone in place (ADR-020).

- 14 models across staging, intermediate and marts, including a Type 2 prescriber dimension
  derived from every registry snapshot and two incremental fact tables.
- 188 data tests and 11 unit tests. Reconciliation tests check every layer, from landing
  through to the marts. Singular tests encode the CMS beneficiary-suppression bounds, and
  `dbt_expectations` z-tests hold the synthetic cohort's covariate shares to the weights they
  were generated with.
- Mutation checks, recorded in the session log, show the key tests fail when a model is broken
  on purpose.
- Every model and column is documented, and `scripts/check_dbt_docs.py` fails on any gap.
  Exposures declare the Streamlit app, the survival model and the Power BI report.
- The full build runs 213 nodes in about nine seconds.

**Quality gates on every commit.** pre-commit runs ruff, black, mypy and sqlfluff.

## The questions

Two, sitting where commercial analytics meets clinical outcomes:

1. **Prescriber dynamics.** How do provider specialties (pulmonology, cardiology, primary care)
   distribute PAH prescribing across delivery routes (oral, inhaled, subcutaneous/IV), and how
   does that mix shift over time?
2. **Patient persistence.** On a synthetic longitudinal cohort, how long do patients stay on
   therapy, and which factors move the risk of discontinuation? Modeled with Kaplan-Meier curves
   and Cox proportional hazards.

## Architecture

```
Extract (Python)  ->  Land (S3)  ->  Transform (dbt on DuckDB)      built, G1 to G3
                                          |
                                     Load (Snowflake)               Phase 4
                                          |
                                     Orchestrate (Dagster)          Phase 3, from S38
                                          |
                                     Serve (Streamlit + Power BI)   planned
```

Medallion naming is kept in the warehouse (raw, staging/intermediate, marts) so the Databricks
build and this one stay directly comparable.

### Sources

| Source | Type | Why it is here |
|---|---|---|
| CMS Medicare Part D Prescribers by Provider and Drug | Paginated public REST API | Real pagination, real idempotency problem |
| NPPES NPI Registry | Rate-limited enrichment API | Changing provider attributes justify an SCD2 provider history (ADR-023) |
| Synthetic patient events | Local Postgres | Incremental extraction on a high-water mark |

Filtered to the four PAH molecules: treprostinil, selexipag, iloprost, epoprostenol.

## Stack decisions

| Component | Choice | Reasoning |
|---|---|---|
| Cloud | AWS (S3, IAM, Secrets Manager), provisioned with Terraform | Substrate for the warehouse, not a replacement for it. See ADR-011 |
| Warehouse | Snowflake, with a parallel DuckDB target | DuckDB keeps the project free and runnable after the trial, and forces portable SQL |
| Transformation | dbt Core | Repo, profiles and CI stay reviewable |
| Orchestration | Dagster, with an Airflow/Cosmos twin | Dagster's asset model maps onto dbt with no glue. See ADR-008 |
| Extraction | Hand-written Python | Pagination, idempotency and failure recovery are the interesting parts |

The project is built **DuckDB first, Snowflake second**. Everything except the warehouse DDL,
the storage integration and slim CI is warehouse-agnostic, so portability is proven by
construction rather than asserted. See ADR-012.

## Layout

```
infra/terraform/   AWS: landing bucket, IAM, Secrets Manager
infra/snowflake/   Numbered account DDL, run in order
infra/postgres/    Local container for the application source
ingest/            Python ELT: core utilities and one module per source
transform/         dbt project, dual profiles (snowflake, duckdb)
orchestrate/       Dagster assets, resources and schedules
app/               Streamlit dashboard
scripts/           Project checks, such as dbt docs coverage
tests/             pytest unit and integration tests
docs/adr/          Architecture decision records
docs/plan.md       Session-by-session build plan
```

## Running it

Requires Python 3.12, [uv](https://docs.astral.sh/uv/), Docker and Terraform.

```bash
uv sync
uv run pre-commit install
cp .env.example .env     # fill in
```

The DuckDB target is the default and needs no warehouse account. dbt reads the landing zone in
S3, so a full run needs an AWS login and a landing bucket: the bucket named in `.env.example` is
mine, so apply `infra/terraform/` in your own account first. dbt does not read `.env`, so export
`LANDING_BUCKET`, `DBT_PROJECT_DIR` and `DBT_PROFILES_DIR` in the shell, then run from the repo
root:

```bash
uv run pah-ingest all    # land all three sources
uv run dbt build         # models and tests on DuckDB
uv run pytest            # unit tests; the integration tests need Postgres and AWS
```

## Data and provenance

All CMS data is public. The synthetic patient cohort is generated locally and contains no real
patient information. The original Databricks build was coursework on the same public dataset;
this port is independent portfolio work and carries nothing proprietary.

## Decision records

Architecture decisions live in [`docs/adr/`](docs/adr/). The ones carried forward from the
Databricks build include the longest-prefix brand-name matcher (naive equality silently dropped
roughly 450 rows) and the beneficiary-suppression handling for a rare disease where 88% of
provider-drug pairs fall below the CMS reporting threshold.
