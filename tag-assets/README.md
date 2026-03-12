# Tagging Assets in Xshield from CSV Data

The `tag_assets.py` script reads a CSV file containing tag definitions for
assets and uses the Xshield APIs to apply those tags within the platform.

## Prerequisites

* Python 3.9+
* Dependencies installed (`pip install -r requirements.txt`)
* A populated `config.json` file (see below)

## Configuration

Copy the template and fill in your credentials:

```bash
cp config.json.template config.json
```

Edit `config.json` with the values from your Xshield console:

| Field | Description |
|---|---|
| `tenantId` | Your Xshield tenant identifier. |
| `userId` | The API user ID. |
| `keyConfig.fingerprint` | Fingerprint of the RSA public key registered with Xshield. |
| `keyConfig.privateKey` | Path to your PEM-encoded RSA private key file. |
| `keyConfig.passphrase` | Passphrase for the private key, or `""` if unencrypted. |

## Usage

```bash
# Pass the CSV file directly (recommended)
python tag_assets.py --csv sample.csv

# Or run without arguments to be prompted for the filename
python tag_assets.py
```

## CSV Format

The CSV file must have a header row with exactly these columns in this order:

```
assetname, businessValue, application, environment, role, location, owner
```

See `sample.csv` for a working example with three asset rows.

| Column | Required | Description |
|---|---|---|
| `assetname` | Yes | The asset hostname as registered in Xshield. |
| `businessValue` | No | Criticality level (e.g. `high`, `medium`, `low`). |
| `application` | No | Application tag value. |
| `environment` | No | Environment tag value. |
| `role` | No | Role tag value. |
| `location` | No | Location tag value. |
| `owner` | No | Owner tag value. |

Empty tag values are skipped — only non-empty values are sent to the API.

## Error Handling

* **Retries:** HTTP 429 (rate-limit) and 5xx errors are retried up to 3 times
  with exponential backoff.
* **Timeouts:** API requests time out after 30 s (connect) / 60 s (read).
* **Logging:** All output uses Python's `logging` module. Errors include the
  HTTP status code and a snippet of the response body.

## Output

The script logs a summary when complete:

```
2024-02-12 10:30:00,123 [INFO] tag_assets: Tagging complete: 2 succeeded, 0 failed out of 2 rows
```

Errors are logged at `ERROR` level with the asset name, status code, and
response body for debugging.
