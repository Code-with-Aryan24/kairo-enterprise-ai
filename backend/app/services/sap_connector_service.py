import os
import re

import httpx
from dotenv import load_dotenv


load_dotenv()

SAP_BASE_URL = "https://sandbox.api.sap.com/s4hanacloud"

BUSINESS_PARTNER_ENDPOINT = (
    "/sap/opu/odata/sap/"
    "API_BUSINESS_PARTNER/A_BusinessPartner"
)

SAP_TIMEOUT = 20.0


class SAPConnectorError(Exception):
    """Base exception for SAP connectivity failures."""


class SAPConfigurationError(SAPConnectorError):
    """SAP credentials are not configured."""


class SAPRequestError(SAPConnectorError):
    """SAP request failed."""


class SAPResponseError(SAPConnectorError):
    """SAP returned an unexpected response."""


def _get_headers():
    api_key = os.getenv("SAP_API_KEY", "").strip()

    if not api_key:
        raise SAPConfigurationError(
            "SAP_API_KEY is not configured."
        )

    return {
        "APIKey": api_key,
        "Accept": "application/json",
    }


def _request_business_partners(params):
    headers = _get_headers()

    try:
        response = httpx.get(
            SAP_BASE_URL + BUSINESS_PARTNER_ENDPOINT,
            headers=headers,
            params=params,
            timeout=SAP_TIMEOUT,
            follow_redirects=False,
        )

        response.raise_for_status()

    except httpx.HTTPStatusError as exc:
        raise SAPRequestError(
            f"SAP returned HTTP {exc.response.status_code}."
        ) from None

    except httpx.RequestError:
        raise SAPRequestError(
            "Unable to connect to the SAP sandbox."
        ) from None

    try:
        records = response.json()["d"]["results"]

        if not isinstance(records, list):
            raise TypeError()

        if not all(
            isinstance(record, dict)
            and isinstance(
                record.get("BusinessPartner"), str
            )
            and record["BusinessPartner"].strip()
            for record in records
        ):
            raise TypeError()

    except (ValueError, KeyError, TypeError):
        raise SAPResponseError(
            "Unexpected SAP response structure."
        ) from None

    return records


def normalize_business_partner(record):
    return {
        "business_partner_id": record.get(
            "BusinessPartner"
        ),
        "full_name": record.get(
            "BusinessPartnerFullName"
        ),
        "category": record.get(
            "BusinessPartnerCategory"
        ),
        "grouping": record.get(
            "BusinessPartnerGrouping"
        ),
        "supplier_id": record.get("Supplier"),
        "customer_id": record.get("Customer"),
    }


def list_business_partners(limit=5):
    if type(limit) is not int or not 1 <= limit <= 20:
        raise ValueError(
            "Limit must be an integer between 1 and 20."
        )

    records = _request_business_partners({
        "$top": limit,
        "$format": "json",
    })

    return [
        normalize_business_partner(record)
        for record in records[:limit]
    ]


def get_business_partner(partner_id):
    if not isinstance(partner_id, str):
        raise ValueError(
            "Business partner ID must be a string."
        )

    partner_id = partner_id.strip()

    if not re.fullmatch(
        r"[A-Za-z0-9]{1,10}",
        partner_id,
    ):
        raise ValueError(
            "Invalid business partner ID."
        )

    records = _request_business_partners({
        "$filter": (
            f"BusinessPartner eq '{partner_id}'"
        ),
        "$top": 20,
        "$format": "json",
    })

    for record in records:
        if record["BusinessPartner"] == partner_id:
            return normalize_business_partner(record)

    return None