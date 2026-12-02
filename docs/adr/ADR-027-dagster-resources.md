# ADR-027: Dagster resources are the project's own, with a read-only warehouse

Status: Accepted, plan S38
Amends: the plan's S38 line ("resources for DuckDB and S3"), which left
open whether to use the dagster-duckdb and dagster-aws integrations
Related: ADR-009 (version pinning), ADR-020 (dbt reads the landing zone),
ADR-012 (DuckDB first)

## Context

S38 gives Dagster three things to reach: AWS credentials, the S3 landing
zone and the DuckDB warehouse that dbt builds. Dagster ships integrations
for two of them, and the obvious move is to use them.

dagster-duckdb's DuckDBResource (0.29.31, read at S38) opens every
connection with read_only=False and retries a lock conflict up to ten
times. DuckDB allows one read-write process per file, or any number of
read-only ones, never both. An asset check that only reads would take the
write lock, so it would block a dbt run or sit waiting on one. The
resource also has no way to add an S3 secret, and the staging models are
views over S3 (ADR-020): a connection without one cannot read them.

On the AWS side, botocore drops its environment provider whenever a
Session is given an explicit profile_name. dagster-aws's S3Resource takes
a profile name, so with pah-admin set it would ignore keys exported by CI,
the opposite of the dbt profile's chain ("env;sso", environment first).

## Decision

Three small resources in orchestrate/resources/, no Dagster integration
packages beyond dagster-dbt:

- AwsSessionResource builds a boto3 Session per call: from environment
  keys when AWS_ACCESS_KEY_ID is set, from the SSO profile otherwise. A
  session is never cached, so a dagster dev process running for hours
  picks up refreshed SSO role credentials.
- WarehouseResource opens data/warehouse.duckdb read-only by default,
  loads icu, httpfs and aws, sets TimeZone to UTC as the dbt profile
  does, and adds an S3 secret from the AWS resource's credentials at
  connect time. The connection closes when the block exits.
- LandingBucketResource lists a source's committed batches, a batch
  being committed once its _manifest.json exists: the rule the dbt
  landing source applies.

## Evidence

- A connection held read-only through the resource made dbt debug fail
  its connection test with "Could not set lock on file"; once released,
  dbt debug passed. Reading and writing cannot overlap in either
  direction, so the readers must be serialised against dbt (S40).
- Through the resources, against real S3: 12 committed CMS batches, 1
  NPPES batch, and 10,871 rows read from stg_cms__part_d_claims, a view
  over the landing zone.
- Mutations: each behaviour above fails a test when broken (session log,
  S38), including a wrong key on the DuckDB secret (HTTP 403) and the
  landing root pointed at landing_test.

## Consequences

- About 140 lines of resource code to own instead of two dependencies.
  They are covered by seven unit tests and two integration tests.
- Read-only is the default; a writer must ask for read_only=False. The
  only planned writer is the survival write-back (S46).
- Environment first has a sharp edge: stale keys exported in a shell
  win over a valid SSO profile, as they would for dbt. S38 met exactly
  that (session log).
- Serialising dbt against warehouse readers is still open, for S40.

## Rejected alternatives

dagster-duckdb's DuckDBResource. Read-write on every connection, with
lock retries that turn a conflict into a wait; no S3 secret.

dagster-aws's S3Resource. Workable with AWS_PROFILE left unset, but that
moves the credential rule into the shell, and the shell is where it went
wrong at S38.

One connection held for the life of the code location. It would hold the
DuckDB lock between steps and block every dbt run.
