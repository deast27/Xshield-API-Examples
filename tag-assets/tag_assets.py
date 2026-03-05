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
from typing import Any, Optional

import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

from ngapi import create_signature, load_config

logger = logging.getLogger(__name__)

tag_url = "https://ng.colortokens.com/api/assets/annotations"
tag_method = "PUT"

# Reusable session with retry logic
_session: Optional[requests.Session] = None

_REQUEST_TIMEOUT = (30, 60)  # (connect, read) in seconds
_MAX_RETRIES = 3
_BACKOFF_FACTOR = 1  # 1s, 2s, 4s
_RETRY_STATUS_CODES = [429, 500, 502, 503, 504]


def _get_session() -> requests.Session:
    """Return a shared ``requests.Session`` with retry/backoff configured.

    The session is created once and reused for all subsequent calls.
    Retries are performed automatically on 429 (rate-limit) and 5xx
    server errors, up to ``_MAX_RETRIES`` attempts with exponential
    backoff.

    Returns:
        A configured :class:`requests.Session` instance.
    """
    global _session
    if _session is None:
        _session = requests.Session()
        retry_strategy = Retry(
            total=_MAX_RETRIES,
            backoff_factor=_BACKOFF_FACTOR,
            status_forcelist=_RETRY_STATUS_CODES,
            allowed_methods=["GET", "PUT", "POST", "PATCH", "DELETE"],
            raise_on_status=False,
        )
        adapter = HTTPAdapter(max_retries=retry_strategy)
        _session.mount("https://", adapter)
        _session.mount("http://", adapter)
    return _session


def _exec_api(
    url: str,
    method: str,
    body: Optional[dict[str, Any]] = None,
) -> requests.Response:
    """Sign and send an HTTP request to the Xshield API.

    Serialises *body* to JSON, computes the RSA-PSS request signature via
    :func:`ngapi.create_signature`, and dispatches the request using a
    session with automatic retry/backoff for transient errors.

    Args:
        url: The full API endpoint URL.
        method: The HTTP method (e.g., ``"PUT"``).
        body: Optional request body that will be JSON-serialised.

    Returns:
        The :class:`requests.Response` object.

    Raises:
        requests.exceptions.ConnectionError: On network-level failures
            after all retries are exhausted.
        requests.exceptions.Timeout: If connect or read timeout is
            exceeded.
        requests.exceptions.RequestException: On any other request-level
            error.
    """
    headers: dict[str, str] = {}
    req_body = json.dumps(body) if body is not None else None

    # Add the signature to the headers
    headers_with_signature = create_signature(url, method, headers, req_body)

    # Send the request with the signed headers and body
    session = _get_session()
    try:
        response = session.request(
            method,
            url,
            headers=headers_with_signature,
            data=req_body,
            timeout=_REQUEST_TIMEOUT,
        )
    except requests.exceptions.ConnectionError:
        logger.error(
            "Connection error: %s %s — retries exhausted", method, url
        )
        raise
    except requests.exceptions.Timeout:
        logger.error(
            "Request timed out: %s %s (timeout=%s)", method, url, _REQUEST_TIMEOUT
        )
        raise
    except requests.exceptions.RequestException as exc:
        logger.error(
            "Request failed: %s %s — %s: %s",
            method, url, type(exc).__name__, exc,
        )
        raise

    # Log non-success responses at warning level for visibility
    if not response.ok:
        body_snippet = response.text[:500] if response.text else "(empty)"
        logger.warning(
            "API error: %s %s — status=%d body=%s",
            method, url, response.status_code, body_snippet,
        )

    return response


def _read_csv(filename: str) -> tuple[list[str], list[list[str]]]:
    """Parse a CSV file into a header row and data rows.

    Blank rows (fewer than one field) are silently skipped.

    Args:
        filename: Path to the CSV file to read.

    Returns:
        A two-element tuple of ``(variables, data)`` where *variables*
        is the list of column headers and *data* is a list of rows, each
        row being a list of string values.

    Raises:
        FileNotFoundError: If *filename* does not exist.
    """
    with open(filename, "r") as file:
        reader = csv.reader(file, skipinitialspace=True)
        variables = next(reader)
        data = []
        for row in reader:
            if len(row) < 1:  # Skip rows with no tag values
                continue
            data.append(row)
    return variables, data


def _handle_row(variables: list[str], row: list[str]) -> bool:
    """Build an annotation payload for one CSV row and send it to the API.

    Extracts the asset name and business value from the first two
    columns, then pairs remaining columns with their header names to
    build the ``coreTags`` dict.

    Args:
        variables: Column headers from the CSV (indices 2+ are tag names).
        row: A single data row whose values correspond to *variables*.

    Returns:
        ``True`` if the API responded with a success status code,
        ``False`` otherwise.

    Raises:
        requests.exceptions.RequestException: Propagated from
            :func:`_exec_api` on unrecoverable network errors.
    """
    assetname = row[0].strip()
    businessValue = row[1].strip()
    variables = variables[2:]
    row = row[2:]

    req_body: dict[str, Any] = {}
    req_body["criteria"] = f"assetname = '{assetname}'"

    if businessValue:
        req_body["businessValue"] = businessValue

    coreTags: dict[str, str] = {}
    for tag, value in zip(variables, row):
        if value:
            coreTags[tag] = value

    if len(coreTags) > 0:
        req_body["coreTags"] = coreTags

    resp = _exec_api(tag_url, tag_method, req_body)
    if not resp.ok:
        logger.error(
            "Unable to tag asset '%s': status=%d body=%s",
            assetname,
            resp.status_code,
            resp.text[:500] if resp.text else "(empty)",
        )

    return resp.ok


def main() -> None:
    """Entry point: parse CLI arguments, load config, read CSV, and tag assets.

    Accepts an optional ``--csv`` flag to specify the input file.  If the
    flag is omitted the user is prompted interactively (preserving
    backward compatibility).

    Returns:
        None

    Raises:
        SystemExit: On argument parsing errors or fatal configuration
            problems.
    """
    parser = argparse.ArgumentParser(
        description="Tag assets in Xshield from a CSV file.",
    )
    parser.add_argument(
        "--csv",
        dest="csv_file",
        default=None,
        help="Path to the CSV file containing asset tags.",
    )
    args = parser.parse_args()

    # Configure logging
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    )

    # Initialise configuration (must happen before any API call)
    try:
        load_config()
    except (FileNotFoundError, ValueError) as exc:
        logger.critical("Configuration error: %s", exc)
        sys.exit(1)

    # Determine CSV filename — CLI flag or interactive prompt
    filename: str = args.csv_file if args.csv_file else input("Enter the CSV filename: ")

    try:
        variables, data = _read_csv(filename)
        expected_variables = [
            "assetname",
            "businessValue",
            "application",
            "environment",
            "role",
            "location",
            "owner",
        ]
        if variables != expected_variables:
            logger.error(
                "Variables in the file do not match the expected variables. "
                "Expected: %s, got: %s",
                expected_variables,
                variables,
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
            success_count,
            fail_count,
            success_count + fail_count,
        )

    except FileNotFoundError:
        logger.error("File not found: %s", filename)


if __name__ == "__main__":
    main()
