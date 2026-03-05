#
#  Helper functions to compute the signature and header for the Xshield APIs
#  ColorTokens Inc.
#

import json
import base64
import logging

from datetime import datetime, timezone
from typing import Optional
from urllib.parse import urlparse

# pip install pycryptodome
from Crypto.PublicKey import RSA
from Crypto.Signature import pss
from Crypto.Hash import SHA256

logger = logging.getLogger(__name__)

# Module-level state populated by load_config()
api_key_id: str = ""
private_key_location: str = ""
passphrase: str = ""

methodsThatRequireExtraHeaders = ["POST", "PUT", "PATCH"]

_config_loaded: bool = False


def load_config(config_path: str = "config.json") -> None:
    """Load and validate Xshield API configuration from a JSON file.

    Reads the configuration file containing tenant credentials and key
    information required for API request signing.  Sets module-level
    variables used by ``create_signature()``.

    Args:
        config_path: Path to the JSON configuration file.
            Defaults to ``"config.json"`` in the current working directory.

    Returns:
        None

    Raises:
        FileNotFoundError: If *config_path* does not exist.
        json.JSONDecodeError: If *config_path* is not valid JSON.
        ValueError: If any required configuration field is empty or missing.
    """
    global api_key_id, private_key_location, passphrase, _config_loaded

    logger.info("Loading configuration from %s", config_path)

    with open(config_path) as config_file:
        config = json.load(config_file)

    keyConfig = config["keyConfig"]
    # Read values from configuration
    tenant_id = config["tenantId"]
    user_id = config["userId"]
    fingerprint = keyConfig["fingerprint"]
    private_key_location = keyConfig["privateKey"]
    passphrase = keyConfig["passphrase"]

    if not tenant_id:
        raise ValueError("Tenancy ID (tenantId) config field not set")
    if not user_id:
        raise ValueError("User ID (userId) config field not set")
    if not fingerprint:
        raise ValueError(
            "Key Fingerprint (keyConfig.fingerprint) config field not set"
        )
    if not private_key_location:
        raise ValueError(
            "Private Key (keyConfig.privateKey) config field not set"
        )

    api_key_id = f"{tenant_id}::{user_id}::{fingerprint}"
    _config_loaded = True
    logger.info("Configuration loaded successfully")


def base64encode(data: bytes, withPadding: bool = False) -> str:
    """Base64-encode bytes, optionally stripping padding.

    Args:
        data: The raw bytes to encode.
        withPadding: If ``True``, keep trailing ``=`` padding characters.
            Defaults to ``False``.

    Returns:
        The base64-encoded string.
    """
    encoded = base64.b64encode(data)
    result = encoded if withPadding else encoded.rstrip(b"=")
    return result.decode()


def create_signature(
    url: str,
    method: str,
    headers: dict[str, str],
    body: Optional[str] = None,
) -> dict[str, str]:
    """Compute an RSA-PSS signature and attach it to the request headers.

    Builds a signing string from the request target, date, host, and
    (for mutating methods) a SHA-256 hash of the body.  Signs the string
    with the private key specified in the loaded configuration and adds
    the ``Authorization``, ``host``, and ``date`` headers.

    ``load_config()`` **must** be called before this function.

    Args:
        url: The full URL of the API request.
        method: The HTTP method (e.g., ``"PUT"``, ``"GET"``).
        headers: A mutable dict of existing request headers.  New headers
            are added in-place and the dict is returned.
        body: The serialised request body, or ``None`` for methods without
            a body.

    Returns:
        The *headers* dict augmented with ``Authorization``, ``host``,
        and ``date`` (and ``x-content-sha256`` for mutating methods).

    Raises:
        RuntimeError: If ``load_config()`` has not been called.
        FileNotFoundError: If the private key file does not exist.
    """
    if not _config_loaded:
        raise RuntimeError(
            "Configuration not loaded. Call load_config() before create_signature()."
        )

    # Current date — timezone-aware UTC
    current_date = datetime.now(timezone.utc).strftime(
        "%a, %d %b %Y %H:%M:%S GMT"
    )

    # Extract host from URL
    parsed_url = urlparse(url)
    host = parsed_url.hostname

    path_with_query = (
        parsed_url.path + "?" + parsed_url.query
        if parsed_url.query
        else parsed_url.path
    )

    # Signing String
    signing_string_array = [
        f"(request-target): {method.lower()} {path_with_query}",
        f"date: {current_date}",
        f"host: {host}",
    ]

    headers_to_sign = [
        "(request-target)",
        "date",
        "host",
    ]

    if method in methodsThatRequireExtraHeaders:
        body = body if body else "nil"
        body_b64 = base64encode(bytes(body, "utf-8"), True)

        body_hash = SHA256.new(bytes(body_b64, "utf-8"))
        base64_encoded_body_hash = base64encode(body_hash.digest(), True)
        signing_string_array.append(
            f"x-content-sha256: {base64_encoded_body_hash}"
        )
        headers_to_sign.append("x-content-sha256")
        headers["x-content-sha256"] = base64_encoded_body_hash

    # Signature Calculation
    signing_string = "\n".join(signing_string_array)

    # Load private key
    try:
        with open(private_key_location, "r") as file:
            # Read the contents of the file
            private_key_string = file.read()

    except FileNotFoundError:
        raise FileNotFoundError(
            f"Key not found at location {private_key_location}"
        )

    private_key = RSA.import_key(
        private_key_string, passphrase=passphrase if passphrase else None
    )

    # Sign
    h = SHA256.new(signing_string.encode("utf-8"))
    signature = pss.new(private_key).sign(h)

    # Encode
    encoded_signature = base64encode(signature)
    auth_header_value = (
        f'Signature version="1",keyId="{api_key_id}",'
        f'algorithm="rsa-sha256",'
        f'headers="{" ".join(headers_to_sign)}",'
        f'signature="{encoded_signature}"'
    )

    # Add the Authorization header with the calculated signature
    headers["Authorization"] = auth_header_value
    headers["host"] = host
    headers["date"] = current_date

    return headers
