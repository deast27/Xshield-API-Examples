#
#  Helper functions to compute the signature and header for the Xshield APIs
#  ColorTokens Inc.
#

import json
import base64
import logging

from datetime import datetime, timezone
from urllib.parse import urlparse
from typing import Optional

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


def load_config(config_path: str = "config.json") -> None:
    """Load and validate the Xshield API configuration from a JSON file.

    Reads the configuration file containing tenant credentials and key
    information required for API request signing.  Must be called before
    any calls to :func:`create_signature`.

    Args:
        config_path: Path to the JSON configuration file.
            Defaults to ``"config.json"`` in the current working directory.

    Returns:
        None.  Module-level variables ``api_key_id``,
        ``private_key_location``, and ``passphrase`` are set as a side
        effect.

    Raises:
        FileNotFoundError: If the configuration file does not exist at
            *config_path*.
        json.JSONDecodeError: If the file is not valid JSON.
        KeyError: If a required key (``tenantId``, ``userId``,
            ``keyConfig``, ``fingerprint``, ``privateKey``) is missing.
        ValueError: If any required field is empty.
    """
    global api_key_id, private_key_location, passphrase

    logger.info("Loading configuration from %s", config_path)

    with open(config_path) as config_file:
        config = json.load(config_file)

    key_config = config["keyConfig"]
    tenant_id = config["tenantId"]
    user_id = config["userId"]
    fingerprint = key_config["fingerprint"]
    private_key_location = key_config["privateKey"]
    passphrase = key_config.get("passphrase", "")

    if not tenant_id:
        raise ValueError("Tenancy ID (tenantId) config field not set")
    if not user_id:
        raise ValueError("User ID (userId) config field not set")
    if not fingerprint:
        raise ValueError(
            "Key Fingerprint (keyConfig.fingerprint) config field not set")
    if not private_key_location:
        raise ValueError(
            "Private Key (keyConfig.privateKey) config field not set")

    api_key_id = f"{tenant_id}::{user_id}::{fingerprint}"
    logger.info("Configuration loaded successfully for tenant %s", tenant_id)


def base64encode(data: bytes, withPadding: bool = False) -> str:
    """Base64-encode raw bytes and return the result as a string.

    Args:
        data: The raw bytes to encode.
        withPadding: If ``True``, keep trailing ``=`` padding characters.
            If ``False`` (default), strip them.

    Returns:
        The base64-encoded string.
    """
    encoded = base64.b64encode(data)
    result = encoded if withPadding else encoded.rstrip(b"=")
    return result.decode()


def create_signature(url: str, method: str, headers: dict[str, str],
                     body: Optional[str] = None) -> dict[str, str]:
    """Compute an RSA-PSS signature and attach it to the request headers.

    Constructs a signing string from the request target, date, host, and
    (for mutating methods) a SHA-256 body hash, then signs it with the
    RSA private key specified in the loaded configuration.

    Args:
        url: The full request URL (e.g.
            ``"https://ng.colortokens.com/api/assets/annotations"``).
        method: HTTP method in uppercase (e.g. ``"PUT"``).
        headers: Mutable dict of existing request headers.  The function
            adds ``Authorization``, ``host``, and ``date`` keys in place.
        body: Serialised request body string, or ``None`` for body-less
            requests.

    Returns:
        The *headers* dict, augmented with ``Authorization``, ``host``,
        ``date``, and (for POST/PUT/PATCH) ``x-content-sha256``.

    Raises:
        FileNotFoundError: If the private key file cannot be found.
        ValueError: If :func:`load_config` has not been called
            (``api_key_id`` is empty).
    """
    if not api_key_id:
        raise ValueError(
            "Configuration not loaded. Call load_config() before "
            "create_signature()."
        )

    # Current date
    current_date = datetime.now(timezone.utc).strftime(
        "%a, %d %b %Y %H:%M:%S GMT"
    )

    # Extract host from URL
    parsed_url = urlparse(url)
    host = parsed_url.hostname

    path_with_query = parsed_url.path + "?" + \
        parsed_url.query if parsed_url.query else parsed_url.path

    # Signing String
    signing_string_array = [
        f"(request-target): {method.lower()} {path_with_query}",
        f"date: {current_date}",
        f"host: {host}"
    ]

    headers_to_sign = [
        "(request-target)",
        "date",
        "host"
    ]

    if method in methodsThatRequireExtraHeaders:
        body = body if body else 'nil'
        body_b64 = base64encode(bytes(body, 'utf-8'), True)

        body_hash = SHA256.new(bytes(body_b64, 'utf-8'))
        base64_encoded_body_hash = base64encode(body_hash.digest(), True)
        signing_string_array.append(
            f"x-content-sha256: {base64_encoded_body_hash}")
        headers_to_sign.append("x-content-sha256")
        headers["x-content-sha256"] = base64_encoded_body_hash

    # Signature Calculation
    signing_string = "\n".join(signing_string_array)

    # Load private key
    try:
        with open(private_key_location, 'r') as file:
            # Read the contents of the file
            private_key_string = file.read()

    except FileNotFoundError:
        raise FileNotFoundError(
            f"Key not found at location {private_key_location}")

    private_key = RSA.import_key(
        private_key_string, passphrase=passphrase if passphrase else None)

    # Sign
    h = SHA256.new(signing_string.encode('utf-8'))
    signature = pss.new(private_key).sign(h)

    # Encode
    encoded_signature = base64encode(signature)
    auth_header_value = f'Signature version="1",keyId="{api_key_id}",algorithm="rsa-sha256",headers="{" ".join(headers_to_sign)}",signature="{encoded_signature}"'

    # Add the Authorization header with the calculated signature
    headers[
        "Authorization"] = auth_header_value
    headers["host"] = host
    headers["date"] = current_date

    return headers
