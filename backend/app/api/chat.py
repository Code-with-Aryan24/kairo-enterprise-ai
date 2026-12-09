
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field, field_validator

from app.api.documents import get_document
from app.services.generation_service import generate_rag_answer
from app.services import chat_service


router = APIRouter(
    prefix="/api/chat",
    tags=["Chat"],
)


class SessionRequest(BaseModel):
    document_id: str | None = None

    @field_validator("document_id")
    @classmethod
    def validate_document_id(cls, value):
        if value is not None:
            value = value.strip()

            if not value:
                raise ValueError(
                    "document_id cannot be empty when provided."
                )

        return value


class ChatRequest(SessionRequest):
    query: str = Field(..., min_length=1)
    top_k: int = Field(default=3, ge=1, le=10)
    session_id: str | None = None

    @field_validator("query")
    @classmethod
    def validate_query(cls, value: str) -> str:
        value = value.strip()

        if not value:
            raise ValueError(
                "Query cannot be empty or whitespace."
            )

        return value

    @field_validator("session_id")
    @classmethod
    def validate_session_id(cls, value):
        if value is not None:
            value = value.strip()

            if not value:
                raise ValueError(
                    "session_id cannot be empty when provided."
                )

        return value


def validate_document_scope(document_id):
    if document_id is None:
        return None

    document = get_document(document_id)

    if not document.get("indexed", False):
        raise HTTPException(
            status_code=409,
            detail=(
                "The selected document is not indexed "
                "and cannot be used for retrieval."
            ),
        )

    return document


@router.post("/sessions", status_code=201)
def create_chat_session(request: SessionRequest):
    validate_document_scope(request.document_id)

    return chat_service.create_session(
        document_id=request.document_id,
    )


@router.get("/sessions")
def list_chat_sessions():
    sessions = chat_service.list_sessions()

    return {
        "sessions": sessions,
        "total": len(sessions),
    }


@router.get("/sessions/{session_id}")
def get_chat_session(session_id: str):
    session = chat_service.get_session(session_id)

    if session is None:
        raise HTTPException(
            status_code=404,
            detail="Chat session not found.",
        )

    return session


@router.delete("/sessions/{session_id}")
def delete_chat_session(session_id: str):
    deleted = chat_service.delete_session(session_id)

    if not deleted:
        raise HTTPException(
            status_code=404,
            detail="Chat session not found.",
        )

    return {
        "session_id": session_id,
        "deleted": True,
    }


@router.post("")
def chat(request: ChatRequest):

    # Validate session before invoking the RAG pipeline.
    if request.session_id is not None:
        session = chat_service.get_session(
            request.session_id
        )

        if session is None:
            raise HTTPException(
                status_code=404,
                detail="Chat session not found.",
            )

    # Preserve existing document scope validation.
    document = validate_document_scope(
        request.document_id
    )

    scope_label = (
        document.get("filename", request.document_id)
        if document is not None
        else "All Enterprise Knowledge"
    )

    # Existing retrieval and generation pipeline.
    result = generate_rag_answer(
        request.query,
        top_k=request.top_k,
        document_id=request.document_id,
    )

    response = {
        "query": request.query,
        "answer": result["answer"],
        "sources": result["sources"],
    }

    # Persist only when a session is provided.
    if request.session_id is not None:

        try:
            chat_service.save_exchange(
                session_id=request.session_id,
                query=request.query,
                answer=result["answer"],
                sources=result["sources"],
                document_id=request.document_id,
                scope_label=scope_label,
            )

        except KeyError:
            raise HTTPException(
                status_code=404,
                detail=(
                    "Chat session no longer exists."
                ),
            )

        response["session_id"] = request.session_id

    return response
