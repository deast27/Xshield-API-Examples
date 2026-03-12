# Xshield API Examples

Sample scripts and utilities for automating tasks against the
[ColorTokens Xshield](https://colortokens.com/) Platform API.

## Overview

This repository provides production-ready example tools that demonstrate how to
authenticate with and call the Xshield REST API.  The current tool set includes:

| Tool | Description |
|---|---|
| **tag-assets** | Bulk-apply metadata tags to assets registered in Xshield using a CSV file. |

Each tool lives in its own subdirectory with a dedicated README, sample data,
and configuration template.

## Prerequisites

* **Python 3.9+**
* An active **Xshield** account with API access enabled.
* An **RSA key pair** registered with Xshield (the public key uploaded to the
  console, the private key stored locally).
* Your **Tenant ID**, **User ID**, and **Key Fingerprint** from the Xshield
  console.

## Installation

```bash
# Clone the repository
git clone https://github.com/deast27/Xshield-API-Examples.git
cd Xshield-API-Examples

# Install Python dependencies
pip install -r requirements.txt
```

## Configuration

Each tool requires a `config.json` file in its directory.  A commented template
is provided:

```bash
cp tag-assets/config.json.template tag-assets/config.json
```

Edit `tag-assets/config.json` and fill in the following fields:

| Field | Description |
|---|---|
| `tenantId` | Your Xshield tenant identifier (found under *Settings* in the console). |
| `userId` | The API user ID created in the Xshield console. |
| `keyConfig.fingerprint` | The fingerprint of the RSA public key registered with Xshield. |
| `keyConfig.privateKey` | Filesystem path to your PEM-encoded RSA private key file. |
| `keyConfig.passphrase` | Passphrase to decrypt the private key, or an empty string `""` if unencrypted. |

> **Security note:** Never commit `config.json` or your private key to version
> control.

## Usage

### tag-assets

Tag assets in Xshield by supplying a CSV file that maps asset names to tag
values:

```bash
cd tag-assets

# Pass the CSV file as a CLI argument (recommended)
python tag_assets.py --csv assets.csv

# Or omit the flag to be prompted interactively
python tag_assets.py
```

See [tag-assets/README.md](tag-assets/README.md) for full details, CSV format
documentation, and error-handling behaviour.

## CSV Format

The CSV file must contain a header row with exactly these columns (order
matters):

| Column | Description | Example |
|---|---|---|
| `assetname` | Asset hostname registered in Xshield | `crm-db-1` |
| `businessValue` | Criticality level | `high` |
| `application` | Application tag | `CRM` |
| `environment` | Environment tag | `Production` |
| `role` | Role tag | `DB` |
| `location` | Location tag | `AWS US East` |
| `owner` | Owner tag | `VenkyR` |

Example (`sample.csv`):

```csv
assetname, businessValue, application, environment, role, location, owner
crm-db-1, high, CRM, Production, DB, AWS US East, VenkyR
crm-db-2, high, CRM, Production, DB, AWS US East, VenkyR
web-front-1, medium, Portal, Staging, WebServer, Azure West EU, JaneD
```

## Error Handling

The tools include production-grade error handling:

* **Automatic retries** — HTTP 429 (rate-limit) and 5xx server errors are
  retried up to 3 times with exponential backoff (1 s, 2 s, 4 s).
* **Request timeouts** — All API calls use a 30-second connect / 60-second read
  timeout to prevent indefinite hangs.
* **Structured logging** — All status and error output uses Python's `logging`
  module with timestamps and severity levels.  Errors include the HTTP status
  code, URL, and a response body snippet for easier debugging.
* **Configuration validation** — Missing or empty configuration fields are
  caught at startup with clear error messages before any API calls are made.

### Debugging tips

1. Check the console output for `[ERROR]` lines — they include the HTTP status
   code and the first 500 characters of the response body.
2. Verify that `config.json` contains valid, non-empty values for all required
   fields.
3. Ensure the private key file path in `config.json` is correct and readable.
4. Confirm that the CSV header row exactly matches the expected column names.

## Project Structure

```
Xshield-API-Examples/
├── README.md                        # This file
├── LICENSE                          # Apache 2.0
├── requirements.txt                 # Python dependencies (repo-wide)
└── tag-assets/
    ├── README.md                    # Tool-specific documentation
    ├── tag_assets.py                # Main script: reads CSV, drives API calls
    ├── ngapi.py                     # Authentication module: RSA request signing
    ├── config.json.template         # Credential config template (with comments)
    ├── requirements.txt             # Python dependencies (tool-specific)
    └── sample.csv                   # Example CSV input
```

## License

This project is licensed under the Apache License 2.0 — see the [LICENSE](LICENSE)
file for details.
