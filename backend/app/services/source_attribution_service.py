from typing import Any
import re


def validate_citations(citations: list[dict[str, Any]], contexts: list[dict[str, Any]]) -> list[dict[str, Any]]:
    validated = []
    if not isinstance(citations, list):
        return validated
    context_lookup = {(c['document_id'], c['chunk_id']): c for c in contexts}
    for citation in citations:
        if not isinstance(citation, dict):
            continue
        document_id = citation.get('document_id')
        chunk_id = citation.get('chunk_id')
        page_number = citation.get('page_number')
        supporting_text = citation.get('supporting_text')
        if not isinstance(document_id, str) or not document_id.strip():
            continue
        if type(chunk_id) is not int or chunk_id < 0:
            continue
        if type(page_number) is not int or page_number < 1:
            continue
        if not isinstance(supporting_text, str) or not supporting_text.strip():
            continue
        supporting_text = supporting_text.strip()
        context = context_lookup.get((document_id, chunk_id))
        if context is None:
            continue
        for segment in context.get('page_segments') or []:
            if segment.get('page_number') != page_number:
                continue
            page_text = segment.get('text', '')
            if not isinstance(page_text, str):
                continue
            # Match literal characters, allowing only whitespace variation.
            pattern = r'\s+'.join(re.escape(word) for word in supporting_text.split())
            match = re.search(pattern, page_text)
            if match is None:
                continue
            validated.append({
                'document_id': document_id,
                'chunk_id': chunk_id,
                'page_number': page_number,
                'supporting_text': match.group(0),
            })
            break
    return validated


def validate_claims(claims: list[dict[str, Any]], contexts: list[dict[str, Any]]) -> list[dict[str, Any]]:
    validated_claims = []
    if not isinstance(claims, list):
        return validated_claims
    for claim in claims:
        if not isinstance(claim, dict):
            continue
        claim_text = claim.get('text')
        citations = claim.get('citations')
        if not isinstance(claim_text, str) or not claim_text.strip():
            continue
        if not isinstance(citations, list) or not citations:
            continue
        validated_citations = validate_citations(citations, contexts)
        if not validated_citations:
            continue
        validated_claims.append({'text': claim_text.strip(), 'citations': validated_citations})
    return validated_claims
