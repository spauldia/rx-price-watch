"""CloudFront cache."""

import time

import boto3

ALL_PATHS = "/*"


class CdnClient:
    """Clears CloudFront's cached copies of the site files."""

    def __init__(self, distribution_id: str) -> None:
        self._cloudfront = boto3.client("cloudfront")
        self._distribution_id = distribution_id

    def invalidate_all(self) -> None:
        """Make CloudFront fetch every file from S3 again."""
        self._cloudfront.create_invalidation(
            DistributionId=self._distribution_id,
            InvalidationBatch={
                "Paths": {"Quantity": 1, "Items": [ALL_PATHS]},
                "CallerReference": str(time.time_ns()),
            },
        )
