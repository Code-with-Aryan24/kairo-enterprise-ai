
import json
from types import SimpleNamespace
from unittest.mock import patch

import httpx
import pytest

from app.services import generation_service as gs
from app.services.source_attribution_service import (
    validate_citations,
    validate_claims,
)


CONTEXTS = [
    {
        "document_id": "test-doc-1",
        "chunk_id": 0,
        "text": "Year of Graduation: 2028",
        "page_numbers": [1],
        "page_segments": [
            {
                "page_number": 1,
                "text": "Year of Graduation: 2028",
            }
        ],
        "score": 0.85,
    }
]

VALID_CITATION = {
    "document_id": "test-doc-1",
    "chunk_id": 0,
    "page_number": 1,
    "supporting_text": "Year of Graduation: 2028",
}

VALID_CLAIM = {
    "text": "The expected graduation year is 2028.",
    "citations": [VALID_CITATION],
}


def mock_response(text, finish_reason="STOP"):
    return SimpleNamespace(
        text=text,
        candidates=[
            SimpleNamespace(
                finish_reason=finish_reason
            )
        ],
    )


def valid_response():
    return mock_response(
        json.dumps({"claims": [VALID_CLAIM]})
    )


# ----------------------------------------
# Citation reliability tests
# ----------------------------------------


@pytest.mark.parametrize(
    "citation",
    [
        None,
        "invalid citation",
        123,
        [],
        {},
        {**VALID_CITATION, "document_id": []},
        {**VALID_CITATION, "chunk_id": True},
        {**VALID_CITATION, "chunk_id": -1},
        {**VALID_CITATION, "chunk_id": "0"},
        {**VALID_CITATION, "page_number": True},
        {**VALID_CITATION, "page_number": 0},
        {**VALID_CITATION, "page_number": 1.0},
        {**VALID_CITATION, "supporting_text": None},
    ],
)
def test_malformed_citations_rejected(citation):
    assert validate_citations(
        [citation], CONTEXTS
    ) == []


def test_mixed_valid_and_invalid_citations():
    citations = [
        None,
        "invalid",
        VALID_CITATION,
    ]

    assert validate_citations(
        citations, CONTEXTS
    ) == [VALID_CITATION]


def test_malformed_claims_rejected():
    claims = [
        None,
        "invalid",
        {"text": "Unsupported", "citations": [None]},
    ]

    assert validate_claims(
        claims, CONTEXTS
    ) == []


# ----------------------------------------
# Generation reliability tests
# ----------------------------------------


@pytest.fixture
def mocked_gemini(monkeypatch):
    monkeypatch.setenv(
        "GEMINI_API_KEY", "test-key"
    )

    with patch.object(gs.genai, "Client") as client:
        with patch.object(gs.time, "sleep"):
            yield (
                client.return_value
                .models.generate_content
            )


def test_valid_generation(mocked_gemini):
    mocked_gemini.return_value = valid_response()

    result = gs.generate_answer(
        "What is the graduation year?",
        CONTEXTS,
    )

    assert result["claims"] == [VALID_CLAIM]
    assert mocked_gemini.call_count == 1


def test_invalid_json_retry(mocked_gemini):
    mocked_gemini.side_effect = [
        mock_response("invalid JSON"),
        valid_response(),
    ]

    result = gs.generate_answer(
        "What is the graduation year?",
        CONTEXTS,
    )

    assert result["claims"] == [VALID_CLAIM]
    assert mocked_gemini.call_count == 2

    retry_prompt = (
        mocked_gemini.call_args_list[1]
        .kwargs["contents"]
    )

    assert (
        "Your previous response was incomplete or invalid"
        in retry_prompt
    )


def test_empty_response_retry(mocked_gemini):
    mocked_gemini.side_effect = [
        mock_response(""),
        valid_response(),
    ]

    result = gs.generate_answer(
        "What is the graduation year?",
        CONTEXTS,
    )

    assert result["claims"] == [VALID_CLAIM]
    assert mocked_gemini.call_count == 2


def test_truncated_response_retry(mocked_gemini):
    mocked_gemini.side_effect = [
        mock_response(
            '{"claims": [',
            finish_reason="MAX_TOKENS",
        ),
        valid_response(),
    ]

    result = gs.generate_answer(
        "What is the graduation year?",
        CONTEXTS,
    )

    assert result["claims"] == [VALID_CLAIM]
    assert mocked_gemini.call_count == 2


def test_invalid_response_structure(mocked_gemini):
    mocked_gemini.side_effect = [
        mock_response("[]"),
        valid_response(),
    ]

    result = gs.generate_answer(
        "What is the graduation year?",
        CONTEXTS,
    )

    assert result["claims"] == [VALID_CLAIM]
    assert mocked_gemini.call_count == 2


def test_generation_retry_exhaustion(mocked_gemini):
    mocked_gemini.return_value = mock_response(
        "invalid JSON"
    )

    with pytest.raises(
        RuntimeError,
        match="incomplete answer after retries",
    ):
        gs.generate_answer(
            "Test question",
            CONTEXTS,
        )

    assert (
        mocked_gemini.call_count
        == gs.MAX_ANSWER_ATTEMPTS
    )


def test_network_failure_recovery(mocked_gemini):
    mocked_gemini.side_effect = [
        httpx.ConnectError("Connection failed"),
        valid_response(),
    ]

    result = gs.generate_answer(
        "Test question",
        CONTEXTS,
    )

    assert result["claims"] == [VALID_CLAIM]
    assert mocked_gemini.call_count == 2


def test_network_retry_exhaustion(mocked_gemini):
    mocked_gemini.side_effect = (
        httpx.ConnectError("Connection failed")
    )

    with pytest.raises(gs.GeminiUnavailableError):
        gs.generate_answer(
            "Test question",
            CONTEXTS,
        )

    assert (
        mocked_gemini.call_count
        == gs.MAX_API_ATTEMPTS
    )


def test_timeout_retry_exhaustion(mocked_gemini):
    mocked_gemini.side_effect = (
        httpx.ReadTimeout("Request timed out")
    )

    with pytest.raises(gs.GeminiUnavailableError):
        gs.generate_answer(
            "Test question",
            CONTEXTS,
        )

    assert (
        mocked_gemini.call_count
        == gs.MAX_API_ATTEMPTS
    )


@pytest.mark.parametrize(
    "status_code",
    [408, 429, 500, 502, 503, 504],
)
def test_retryable_api_errors(
    mocked_gemini,
    status_code,
):
    error = gs.errors.APIError(
        status_code,
        {
            "error": {
                "code": status_code,
                "message": "Temporary failure",
                "status": "TEMPORARY_ERROR",
            }
        },
    )

    mocked_gemini.side_effect = [
        error,
        valid_response(),
    ]

    result = gs.generate_answer(
        "Test question",
        CONTEXTS,
    )

    assert result["claims"] == [VALID_CLAIM]
    assert mocked_gemini.call_count == 2


def test_permanent_api_error_not_retried(
    mocked_gemini,
):
    mocked_gemini.side_effect = gs.errors.APIError(
        401,
        {
            "error": {
                "code": 401,
                "message": "Invalid credentials",
                "status": "UNAUTHENTICATED",
            }
        },
    )

    with pytest.raises(gs.errors.APIError):
        gs.generate_answer(
            "Test question",
            CONTEXTS,
        )

    assert mocked_gemini.call_count == 1


def test_empty_claims_are_valid_response(
    mocked_gemini,
):
    mocked_gemini.return_value = mock_response(
        '{"claims": []}'
    )

    result = gs.generate_answer(
        "Unsupported question",
        CONTEXTS,
    )

    assert result["claims"] == []
    assert mocked_gemini.call_count == 1


def test_sensitive_response_not_logged(
    mocked_gemini,
    monkeypatch,
    capsys,
):
    monkeypatch.delenv(
        "KAIRO_DEBUG_CONTENT",
        raising=False,
    )

    mocked_gemini.return_value = valid_response()

    gs.generate_answer(
        "Test question",
        CONTEXTS,
    )

    output = capsys.readouterr().out

    assert "Response length:" in output
    assert VALID_CLAIM["text"] not in output


# ----------------------------------------
# End-to-end fallback tests
# ----------------------------------------


def test_no_context_skips_generation():
    with patch(
        "app.services.retrieval_service.retrieve",
        return_value=[],
    ):
        with patch.object(
            gs, "generate_answer"
        ) as generate:

            result = gs.generate_rag_answer(
                "Unsupported question"
            )

            assert result["sources"] == []
            assert "enough information" in result["answer"]
            generate.assert_not_called()


def test_unavailable_service_fallback():
    with patch(
        "app.services.retrieval_service.retrieve",
        return_value=CONTEXTS,
    ):
        with patch.object(
            gs,
            "generate_answer",
            side_effect=gs.GeminiUnavailableError(
                "Unavailable"
            ),
        ):
            result = gs.generate_rag_answer(
                "Test question"
            )

            assert result["sources"] == []
            assert "temporarily" in result["answer"]


def test_unsupported_claim_fallback():
    with patch(
        "app.services.retrieval_service.retrieve",
        return_value=CONTEXTS,
    ):
        with patch.object(
            gs,
            "generate_answer",
            return_value={
                "claims": [
                    {
                        "text": "Unsupported fact",
                        "citations": [],
                    }
                ]
            },
        ):
            result = gs.generate_rag_answer(
                "Test question"
            )

            assert result["sources"] == []
            assert "verify sufficient" in result["answer"]


def test_valid_answer_with_sources():
    with patch(
        "app.services.retrieval_service.retrieve",
        return_value=CONTEXTS,
    ):
        with patch.object(
            gs,
            "generate_answer",
            return_value={
                "claims": [VALID_CLAIM]
            },
        ):
            result = gs.generate_rag_answer(
                "What is the graduation year?"
            )

            assert result["answer"] == VALID_CLAIM["text"]
            assert len(result["sources"]) == 1

            source = result["sources"][0]

            assert source["document_id"] == "test-doc-1"
            assert source["page_numbers"] == [1]
            assert source["supporting_text"] == [
                "Year of Graduation: 2028"
            ]
