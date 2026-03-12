#
#  Sample script to read hostname and tags from a CSV file and invoke the Xshield API
#  to tag the assets.
#
#  ColorTokens Inc.
#  Venky Raju
#  Feb 12, 2024

import argparse
import csv
import json
import logging
import sys
from typing import Optional

import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

from ngapi import create_signature, load_config

logger = logging.getLogger(__name__)

tag_url = 'https://ng.colortokens.com/api/assets/annotations'
tag_method = 'PUT'

# Default timeout: (connect seconds, read seconds)
DEFAULT_TIMEOUT: tuple[int, int] = (30, 60)

# Retry configuration
MAX_RETRIES = 3
BACKOFF_FACTOR = 1  # 1s, 2s, 4s
RETRY_STATUS_CODES = frozenset({429, 500, 502, 503, 504})


def _build_session() -> requests.Session:
    """Build a requests Session with automatic retry on transient errors.

    Configures ``urllib3.util.retry.Retry`` to handle HTTP 429
    (rate-limit) and 5xx server errors with exponential backoff.

    Returns:
        A :class:`requests.Session` pre-configured with retry logic
        mounted for ``https://``.
    """
    retry_strategy = Retry(
        total=MAX_RETRIES,
        backoff_factor=BACKOFF_FACTOR,
        status_forcelist=list(RETRY_STATUS_CODES),
        allowed_methods=["GET", "PUT", "POST", "PATCH", "DELETE"],
        raise_on_status=False,
    )
    adapter = HTTPAdapter(max_retries=retry_strategy)
    session = requests.Session()
    session.mount("https://", adapter)
    session.mount("http://", adapter)
    return session


# Shared session used for all API calls within a run
_session: Optional[requests.Session] = None


def _get_session() -> requests.Session:
    """Return the module-level requests session, creating it if needed.

    Returns:
        The shared :class:`requests.Session` instance.
    """
    global _session
    if _session is None:
        _session = _build_session()
    return _session


def _exec_api(url: str, method: str,
              body: Optional[dict] = None) -> requests.Response:
    """Sign and execute an HTTP request against the Xshield API.

    The request is sent through a :class:`requests.Session` that retries
    automatically on HTTP 429 and 5xx responses (up to 3 attempts with
    exponential backoff).  A default timeout of 30 s connect / 60 s read
    is applied.

    Args:
        url: The full API endpoint URL.
        method: HTTP method in uppercase (e.g. ``"PUT"``).
        body: Optional dict payload; will be JSON-serialised before
            sending.

    Returns:
        The :class:`requests.Response` object.

    Raises:
        requests.exceptions.ConnectionError: On network-level failures
            after all retries are exhausted.
        requests.exceptions.Timeout: If the server does not respond
            within the configured timeout.
        requests.exceptions.RequestException: On any other request-level
            error.
    """
    headers: dict[str, str] = {}
    req_body = json.dumps(body) if body is not None else None

    # Add the signature to the headers
    headers_with_signature = create_signature(url, method, headers, req_body)

    session = _get_session()

    try:
        response = session.request(
            method=method,
            url=url,
            headers=headers_with_signature,
            data=req_body,
            timeout=DEFAULT_TIMEOUT,
        )
    except requests.exceptions.ConnectionError:
        logger.error(
            "Connection error for %s %s after %d retries",
            method, url, MAX_RETRIES,
        )
        raise
    except requests.exceptions.Timeout:
        logger.error(
            "Request timed out for %s %s (timeout=%s)",
            method, url, DEFAULT_TIMEOUT,
        )
        raise
    except requests.exceptions.RequestException as exc:
        logger.error(
            "Request failed for %s %s: %s", method, url, exc,
        )
        raise

    if not response.ok:
        body_snippet = (response.text or "")[:500]
        logger.warning(
            "API returned HTTP %d for %s %s: %s",
            response.status_code, method, url, body_snippet,
        )

    return response


def _read_csv(filename: str) -> tuple[list[str], list[list[str]]]:
    """Read and parse a CSV file containing asset tag definitions.

    The first row is treated as the header (variable names).  Rows with
    no data columns are silently skipped.

    Args:
        filename: Path to the CSV file.

    Returns:
        A 2-tuple of ``(variables, data)`` where *variables* is the list
        of column header strings and *data* is a list of row lists.

    Raises:
        FileNotFoundError: If *filename* does not exist.
        PermissionError: If the file cannot be read.
    """
    with open(filename, 'r') as file:
        reader = csv.reader(file, skipinitialspace=True)
        variables = next(reader)
        data = []
        for row in reader:
            if len(row) < 1:  # Skip rows with no tag values
                continue
            data.append(row)
    return variables, data


def _handle_row(variables: list[str], row: list[str]) -> bool:
    """Build the API request body for a single CSV row and send it.

    Extracts the asset name, business value, and core tags from the row,
    constructs the JSON payload, and calls :func:`_exec_api` to apply
    the tags via the Xshield API.

    Args:
        variables: The CSV header names (columns 2+ are used as tag
            names).
        row: A single data row from the CSV, aligned with *variables*.

    Returns:
        ``True`` if the API returned a success status, ``False``
        otherwise.

    Raises:
        requests.exceptions.RequestException: If the underlying API
            call raises a network or timeout error.
    """
    assetname = row[0].strip()
    businessValue = row[1].strip()
    variables = variables[2:]
    row = row[2:]

    req_body: dict = {}
    req_body['criteria'] = f"assetname = '{assetname}'"

    if businessValue:
        req_body['businessValue'] = businessValue

    coreTags: dict[str, str] = {}
    for tag, value in zip(variables, row):
        if value:
            coreTags[tag] = value

    if len(coreTags) > 0:
        req_body['coreTags'] = coreTags

    resp = _exec_api(tag_url, tag_method, req_body)
    if not resp.ok:
        logger.error(
            "Unable to tag asset %r: HTTP %d — %s",
            assetname, resp.status_code, (resp.text or "")[:500],
        )

    return resp.ok


def main() -> None:
    """Entry point: parse CLI arguments, load configuration, and tag assets.

    Accepts an optional ``--csv`` argument specifying the input CSV file.
    If not provided, falls back to an interactive ``input()`` prompt for
    backward compatibility.

    Returns:
        None.

    Raises:
        SystemExit: On argument parsing errors, missing files, or
            configuration problems.
    """
    parser = argparse.ArgumentParser(
        description="Tag assets in Xshield from a CSV file.",
    )
    parser.add_argument(
        "--csv",
        dest="csv_file",
        default=None,
        help="Path to the CSV file containing asset tag definitions.",
    )
    args = parser.parse_args()

    # Configure logging
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    )

    # Load API configuration
    try:
        load_config()
    except (FileNotFoundError, json.JSONDecodeError, KeyError, ValueError) as exc:
        logger.error("Failed to load configuration: %s", exc)
        sys.exit(1)

    # Determine CSV filename
    filename = args.csv_file if args.csv_file else input("Enter the CSV filename: ")

    try:
        variables, data = _read_csv(filename)
        expected_variables = [
            "assetname", "businessValue", "application",
            "environment", "role", "location", "owner",
        ]
        if variables != expected_variables:
            logger.error(
                "Variables in the file do not match the expected variables. "
                "Got %s, expected %s", variables, expected_variables,
            )
            return

        success_count = 0
        fail_count = 0
        for row in data:
            if len(row) != len(expected_variables):
                logger.warning("Skipping malformed row: %s", row)
                continue

            if _handle_row(variables, row):
                success_count += 1
            else:
                fail_count += 1

        logger.info(
            "Tagging complete: %d succeeded, %d failed out of %d rows",
            success_count, fail_count, success_count + fail_count,
        )

    except FileNotFoundError:
        logger.error("File not found: %s", filename)
        sys.exit(1)


if __name__ == "__main__":
    main()
