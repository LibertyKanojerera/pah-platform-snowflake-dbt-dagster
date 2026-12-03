"""AWS credentials and the S3 landing bucket.

Credentials resolve the way the dbt profile's credential chain does
("env;sso"): static keys in the environment win (CI, a container), and the
SSO profile is used otherwise (local). boto3 does not do this by itself. Given
an explicit profile_name, botocore drops its environment provider, so a
Session built with the profile would ignore keys that CI exported.

A session is built per call, never cached on the resource. `dagster dev`
runs for hours, and boto3 refreshes the SSO role credentials from the cached
SSO token when a new session asks for them; a session held from startup
would carry credentials that expire within the hour.
"""

from __future__ import annotations

import os
import re
from typing import TYPE_CHECKING

import boto3
from dagster import ConfigurableResource

from ingest.core.landing import LandingWriter

if TYPE_CHECKING:
    from mypy_boto3_s3 import S3Client

_MANIFEST_KEY = re.compile(r"/batch=([^/]+)/_manifest\.json$")


class AwsSessionResource(ConfigurableResource):
    """Resolves AWS credentials: environment first, then the SSO profile."""

    region: str = "us-east-1"
    profile: str = "pah-admin"

    def session(self) -> boto3.Session:
        if os.environ.get("AWS_ACCESS_KEY_ID"):
            return boto3.Session(region_name=self.region)
        return boto3.Session(profile_name=self.profile, region_name=self.region)


class LandingBucketResource(ConfigurableResource):
    """The S3 landing zone that dbt reads in place (ADR-020)."""

    bucket: str
    root: str = "landing"
    aws: AwsSessionResource

    def client(self) -> S3Client:
        return self.aws.session().client("s3")

    def writer(self) -> LandingWriter:
        """The ingest package's writer, on this resource's bucket and
        credentials. The NPI read in ingest/core/duck.py still resolves its
        own, profile first."""
        return LandingWriter(bucket=self.bucket, s3_client=self.client())

    def uri(self, source: str) -> str:
        """The s3:// prefix holding every landed batch of one source."""
        return f"s3://{self.bucket}/{self.root}/{source}/"

    def committed_batches(self, source: str) -> list[str]:
        """Batch ids of a source's committed batches, in key order.

        A batch is committed once its _manifest.json exists, the same rule
        the dbt landing source applies (ADR-020); a prefix without one is
        incomplete and not listed.
        """
        paginator = self.client().get_paginator("list_objects_v2")
        pages = paginator.paginate(Bucket=self.bucket, Prefix=f"{self.root}/{source}/")
        keys = (item["Key"] for page in pages for item in page.get("Contents", []))
        return [m.group(1) for key in keys if (m := _MANIFEST_KEY.search(key))]
