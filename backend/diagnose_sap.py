import os

import httpx
from dotenv import load_dotenv


load_dotenv()

api_key = os.getenv("SAP_API_KEY")
base_url = os.getenv(
    "SAP_BASE_URL",
    "https://sandbox.api.sap.com/s4hanacloud",
)

if not api_key:
    raise SystemExit("SAP_API_KEY is not configured.")

url = (
    base_url.rstrip("/")
    + "/sap/opu/odata/sap/"
    + "API_BUSINESS_PARTNER/A_BusinessPartner"
)

headers = {
    "APIKey": api_key,
    "Accept": "application/json",
}

params = {
    "$top": 5,
    "$format": "json",
}

print("=" * 60)
print("KAIRO - SAP CONNECTIVITY DIAGNOSTIC")
print("=" * 60)

try:
    response = httpx.get(
        url,
        headers=headers,
        params=params,
        timeout=20.0,
    )

    print("HTTP Status:", response.status_code)
    print(
        "Latency:",
        round(response.elapsed.total_seconds() * 1000, 2),
        "ms",
    )

    response.raise_for_status()

    records = response.json()["d"]["results"]

    print("Records retrieved:", len(records))

    for record in records:
        print(
            "Business Partner:",
            record.get("BusinessPartner"),
            "| Name:",
            record.get("BusinessPartnerFullName"),
        )

    print("\nSAP CONNECTIVITY SUCCESSFUL")

except httpx.HTTPStatusError as exc:
    print("SAP API error:", exc.response.status_code)

except httpx.RequestError as exc:
    print("Connection failed:", type(exc).__name__)

except (ValueError, KeyError, TypeError):
    print("Unexpected SAP response structure.")