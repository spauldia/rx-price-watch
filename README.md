# Rx Price Watch

A weekly data pipeline that tracks what U.S. retail pharmacies pay for drugs, and how prices moved for drugs on the FDA shortage list. The results are on [adammichaelspaulding.com/rx-price-watch](https://adammichaelspaulding.com/rx-price-watch/).

```
Every Saturday (EventBridge Scheduler)
        │
        ▼
AWS Lambda (Python)
  1. download CMS NADAC (weekly drug acquisition costs) and the FDA drug shortage list
  2. check each new week (row counts, NDCs, prices); a failed check stops the run
  3. replace this year's Parquet files in the S3 lake with DuckDB
  4. build reports with DuckDB: biggest price changes, shortage prices, each drug's history
  5. upload the JSON files that changed to S3; CloudFront serves them to the site
        │
        ▼
CloudWatch alarm emails on any failed run
```

## Data

| Source | What it holds | Refreshed |
|---|---|---|
| [NADAC](https://data.medicaid.gov) (CMS) | What retail pharmacies pay per tablet, mL or gram, for about 30,000 NDCs, back to November 2013 | Weekly |
| [Drug shortages](https://open.fda.gov/apis/drug/drugshortages/) (FDA, openFDA) | Every package on the FDA shortage list | Daily |

NADAC is a pharmacy's acquisition cost, not what a patient pays. This project is for information only and is not medical, pricing or purchasing advice.

## Lake layout

```
s3://rx-price-watch-lake-<account>/
├── nadac/year=2026/data.parquet          one row per NDC per week
├── drug_prices/year=2026/data.parquet    one row per drug per week: median price across its NDCs
└── shortages/as_of=2026-11-28/data.parquet  the FDA shortage list on the day of the run
```

Each run rebuilds the current year's files from CMS's yearly file, so any run can be repeated safely. A week counts as loaded once it is in the `nadac` file, which is written last. Past years' `nadac` files move to S3 Glacier Instant Retrieval after 30 days.

## Layout

| Folder | What it holds |
|---|---|
| `pipeline/app/clients/` | Downloads, DuckDB, S3 and CloudFront |
| `pipeline/app/services/` | Loading, quality checks, reports and publishing |
| `pipeline/app/orchestrators/` | One pipeline run from start to finish |
| `pipeline/tests/` | Unit tests |
| `infra/` | Terraform for every AWS resource |
| `.github/workflows/` | Tests and Terraform checks on every pull request, deploys on `main` |

## Run it on your computer

You'll need [uv](https://docs.astral.sh/uv/). Run from `pipeline/`:

```bash
uv sync
uv run python -m app.cli                    # newest year, writes lake/ and site/
uv run python -m app.cli --year 2024 --no-publish
uv run pytest
uv run ruff check .
uv run ruff format --check .
```

Local runs need no AWS account. They write the lake to `pipeline/lake/` and the page's JSON files to `pipeline/site/`.

## Deploying

- Changes to `infra/` are applied by hand with `terraform plan` and `terraform apply`.
- Pushing to `main` runs the tests, then deploys the Lambda code through GitHub OIDC, so no AWS keys are stored in GitHub.

## Cost

About $0.003 a month (about 4 cents a year), all of it S3 storage and requests. Lambda, EventBridge Scheduler, CloudFront, CloudWatch and the alarm emails fit in AWS's free allowances.
