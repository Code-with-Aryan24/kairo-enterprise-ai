from unittest.mock import Mock

import httpx
import pytest

from app.services import sap_connector_service as sap


@pytest.fixture(autouse=True)
def configure_api_key(monkeypatch):
    monkeypatch.setenv(
        "SAP_API_KEY",
        "test-api-key",
    )


@pytest.fixture
def sample_record():
    return {
        "BusinessPartner": "11",
        "BusinessPartnerFullName": "Test Company",
        "BusinessPartnerCategory": "2",
        "BusinessPartnerGrouping": "BP01",
        "Supplier": "11",
        "Customer": "",
    }


def mock_response(monkeypatch, records):
    response = Mock()

    response.json.return_value = {
        "d": {
            "results": records,
        },
    }

    request = Mock(return_value=response)

    monkeypatch.setattr(
        sap.httpx,
        "get",
        request,
    )

    return request


def test_list_business_partners(
    monkeypatch,
    sample_record,
):
    request = mock_response(
        monkeypatch,
        [sample_record],
    )

    result = sap.list_business_partners(5)

    assert len(result) == 1
    assert result[0]["business_partner_id"] == "11"
    assert result[0]["full_name"] == "Test Company"

    assert request.call_args.kwargs["params"]["$top"] == 5

    assert request.call_args.kwargs["headers"][
        "APIKey"
    ] == "test-api-key"


def test_get_business_partner(
    monkeypatch,
    sample_record,
):
    mock_response(
        monkeypatch,
        [sample_record],
    )

    result = sap.get_business_partner("11")

    assert result["business_partner_id"] == "11"


def test_unknown_business_partner(
    monkeypatch,
    sample_record,
):
    mock_response(
        monkeypatch,
        [sample_record],
    )

    assert sap.get_business_partner("999") is None


@pytest.mark.parametrize(
    "limit",
    [0, -1, 21, True, "5"],
)
def test_invalid_limit(limit):
    with pytest.raises(ValueError):
        sap.list_business_partners(limit)


@pytest.mark.parametrize(
    "partner_id",
    ["", " ", None, "11' or '1' eq '1", "A" * 20],
)
def test_invalid_partner_id(partner_id):
    with pytest.raises(ValueError):
        sap.get_business_partner(partner_id)


def test_missing_api_key(monkeypatch):
    monkeypatch.delenv(
        "SAP_API_KEY",
        raising=False,
    )

    with pytest.raises(sap.SAPConfigurationError):
        sap.list_business_partners()


def test_network_failure(monkeypatch):
    monkeypatch.setattr(
        sap.httpx,
        "get",
        Mock(
            side_effect=httpx.ConnectError(
                "Connection failed"
            ),
        ),
    )

    with pytest.raises(sap.SAPRequestError):
        sap.list_business_partners()


def test_unexpected_response(monkeypatch):
    response = Mock()

    response.json.return_value = {
        "unexpected": True,
    }

    monkeypatch.setattr(
        sap.httpx,
        "get",
        Mock(return_value=response),
    )

    with pytest.raises(sap.SAPResponseError):
        sap.list_business_partners()


def test_http_error(monkeypatch):
    response = httpx.Response(
        403,
        request=httpx.Request(
            "GET",
            sap.SAP_BASE_URL,
        ),
    )

    monkeypatch.setattr(
        sap.httpx,
        "get",
        Mock(return_value=response),
    )

    with pytest.raises(
        sap.SAPRequestError,
        match="403",
    ):
        sap.list_business_partners()


def test_empty_response(monkeypatch):
    mock_response(monkeypatch, [])

    assert sap.list_business_partners() == []


def test_malformed_record(monkeypatch):
    mock_response(
        monkeypatch,
        [{"unexpected": True}],
    )

    with pytest.raises(sap.SAPResponseError):
        sap.list_business_partners()