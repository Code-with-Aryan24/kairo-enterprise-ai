import pytest
from app.services.source_attribution_service import validate_citations, validate_claims

TEXT = 'Developed Python/FastAPI backend\nservices with Gemini-based\tgeneration.'
CONTEXTS = [{'document_id': 'resume', 'chunk_id': 1, 'page_segments': [{'page_number': 1, 'text': TEXT}]}, {'document_id': 'form', 'chunk_id': 1, 'page_segments': [{'page_number': 1, 'text': 'Year of Graduation: 2028'}]}]
CITATION = {'document_id': 'resume', 'chunk_id': 1, 'page_number': 1, 'supporting_text': 'Developed Python/FastAPI backend services with Gemini-based generation.'}

@pytest.mark.parametrize('separator', [' ', '\n', '\t', '   '])
def test_whitespace_variation(separator):
    citation = {**CITATION, 'supporting_text': separator.join(CITATION['supporting_text'].split())}
    assert validate_citations([citation], CONTEXTS) == [{**CITATION, 'supporting_text': TEXT}]

@pytest.mark.parametrize('changes', [{'document_id': 'wrong'}, {'page_number': 2}, {'chunk_id': 2}, {'supporting_text': 'Developed Java backend services'}, {'supporting_text': 'Gemini based generation.'}])
def test_invalid_evidence(changes):
    assert validate_citations([{**CITATION, **changes}], CONTEXTS) == []

def test_two_document_claims():
    claims = [{'text': 'Python/FastAPI and Gemini were used.', 'citations': [CITATION]}, {'text': 'Expected graduation is 2028.', 'citations': [{'document_id': 'form', 'chunk_id': 1, 'page_number': 1, 'supporting_text': 'Year of Graduation: 2028'}]}]
    result = validate_claims(claims, CONTEXTS)
    assert len(result) == 2
    assert result[0]['citations'][0]['supporting_text'] == TEXT
    assert result[1] == claims[1]

def test_changed_year_rejected():
    citation = {'document_id': 'form', 'chunk_id': 1, 'page_number': 1, 'supporting_text': 'Year of Graduation: 2029'}
    assert validate_citations([citation], CONTEXTS) == []
