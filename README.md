# Xshield-API-Examples

Sample scripts and examples for bulk-managing assets in the [ColorTokens Xshield Platform](https://colortokens.com/) via its REST API.

---

## Overview

This repository contains ready-to-use Python scripts that interact with the Xshield Platform API. The first (and currently only) tool is **tag-assets** — a CLI utility that reads a CSV file of asset names and tag values, then applies those tags to the corresponding assets in Xshield via the `PUT /api/assets/annotations` endpoint.

Key features:

- RSA-PSS request signing for API authentication
- Automatic retry with exponential backoff on rate-limit (429) and server (5xx) errors
- Structured logging for easy debugging
- CLI and interactive modes

## Prerequisites

| Requirement | Details |
|---|---|
| **Python** | 3.9 or later |
| **Xshield account** | An active ColorTokens Xshield tenant |
| **API key** | An RSA key pair registered in the Xshield Platform. You will need the tenant ID, user ID, key fingerprint, the private key PEM file, and (optionally) the key passphrase. |

## Installation

```bash
# Clone the repository
git clone https://github.com/deast27/Xshield-API-Examples.git
cd Xshield-API-Examples

# Install Python dependencies
pip install -r requirements.txt
```

> **Tip:** The `tag-assets/` subdirectory also contains its own `requirements.txt` with the same packages — either file will work.

## Configuration

1. Copy the template to create your local config file:

   ```bash
   cp tag-assets/config.json.template tag-assets/config.json
   ```

2. Open `tag-assets/config.json` and fill in your credentials:

   ```json
   {
     "tenantId": "YOUR_TENANT_ID",
     "userId": "YOUR_USER_ID",
     "keyConfig": {
       "fingerprint": "YOUR_KEY_FINGERPRINT",
       "privateKey": "path/to/private_key.pem",
       "passphrase": "YOUR_PASSPHRASE_OR_EMPTY_STRING"
     }
   }
   ```

   | Field | Description |
   |---|---|
   | `tenantId` | Your Xshield tenant identifier (found in the platform admin console). |
   | `userId` | The user or service-account ID that owns the API key. |
   | `keyConfig.fingerprint` | The SHA-256 fingerprint of the public key registered in Xshield. |
   | `keyConfig.privateKey` | File-system path to the PEM-encoded RSA private key. |
   | `keyConfig.passphrase` | Passphrase for the private key. Use an empty string (`""`) if the key is not encrypted. |

3. **Do not commit** `config.json` — it contains secrets. The file is not tracked by default.

## Usage

```bash
cd tag-assets/

# Option 1 — pass the CSV file via CLI flag
python tag_assets.py --csv sample.csv

# Option 2 — interactive prompt (backward-compatible)
python tag_assets.py
# > Enter the CSV filename: sample.csv
```

The script logs progress and results to the console. A successful run looks like:

```
2024-02-12 10:00:00,123 [INFO] ngapi: Configuration loaded successfully
2024-02-12 10:00:01,456 [INFO] tag_assets: Tagging complete: 3 succeeded, 0 failed out of 3 rows
```

## CSV Format

The CSV **must** contain a header row with exactly these columns (in this order):

| Column | Description | Example |
|---|---|---|
| `assetname` | Hostname or asset identifier registered in Xshield | `crm-db-1` |
| `businessValue` | Criticality level (e.g., `high`, `medium`, `low`) | `high` |
| `application` | Application tag | `CRM` |
| `environment` | Environment tag | `Production` |
| `role` | Role tag | `DB` |
| `location` | Location tag | `AWS US East` |
| `owner` | Owner tag | `VenkyR` |

**Example (`sample.csv`):**

```csv
assetname, businessValue, application, environment, role, location, owner
crm-db-1, high, CRM, Production, DB, AWS US East, VenkyR
crm-db-2, high, CRM, Production, DB, AWS US East, VenkyR
web-frontend-1, medium, Portal, Staging, Web, Azure West EU, JaneD
```

Empty tag values are allowed — only non-empty values are sent to the API.

## Error Handling

The script includes several layers of robustness:

- **Automatic retries** — Requests that receive a `429 Too Many Requests` or any `5xx` server error are retried up to 3 times with exponential backoff (1 s, 2 s, 4 s delays).
- **Request timeouts** — Each API call enforces a 30-second connect timeout and a 60-second read timeout to avoid hanging indefinitely.
- **Structured logging** — All errors include the HTTP method, URL, status code, and a snippet of the response body so you can diagnose issues quickly.
- **Configuration validation** — Missing or empty credential fields are caught at startup with a clear error message, before any API calls are attempted.
- **Malformed rows** — CSV rows that do not match the expected column count are logged and skipped without aborting the run.

If the script exits with an error, check:

1. That `config.json` exists in the `tag-assets/` directory and all fields are populated.
2. That the private key PEM file exists at the path specified in `config.json`.
3. That your network can reach `ng.colortokens.com`.
4. The log output for the specific HTTP status code and response body.

## Project Structure

```
Xshield-API-Examples/
├── README.md                    # This file
├── LICENSE                      # Apache 2.0
├── requirements.txt             # Python dependencies (repo root)
└── tag-assets/
    ├── README.md                # Quick-start guide for the tag-assets tool
    ├── tag_assets.py            # Main script: reads CSV, drives API calls
    ├── ngapi.py                 # Authentication module: RSA request signing
    ├── config.json.template     # Template for the required credentials file
    ├── requirements.txt         # Python dependencies (tool-level)
    └── sample.csv               # Example CSV input with sample asset rows
```

## License

This project is licensed under the Apache License 2.0 — see the [LICENSE](LICENSE) file for details.
