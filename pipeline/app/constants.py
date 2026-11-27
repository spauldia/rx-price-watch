"""Fixed values for the pipeline."""

CATALOG_URL = "https://data.medicaid.gov/api/1/metastore/schemas/dataset/items"
NADAC_TITLE_PREFIX = "NADAC (National Average Drug Acquisition Cost) "
SHORTAGES_URL = "https://download.open.fda.gov/drug/shortages/drug-shortages-0001-of-0001.json.zip"
HTTP_TIMEOUT_SECONDS = 300.0
USER_AGENT = "rx-price-watch"

NADAC_TABLE = "nadac"
DRUG_PRICES_TABLE = "drug_prices"
SHORTAGES_TABLE = "shortages"
DATA_FILE = "data.parquet"
YEAR_PARTITION = "year"
DAY_PARTITION = "as_of"

CURRENT_SHORTAGE = "Current"
PRICE_DECIMALS = 5

JSON_CONTENT_TYPE = "application/json"
JSON_CACHE_CONTROL = "public, max-age=300"
UPLOAD_WORKERS = 16
