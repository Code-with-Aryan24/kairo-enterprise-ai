
import os
import pymupdf

from pathlib import Path
from app.services.chunking_service import chunk_text
from app.services.embedding_service import embed_chunks


def extract_pages_from_pdf(file_path):
    pages = []

    pdf_bytes = Path(file_path).read_bytes()

    with pymupdf.open(
        stream=pdf_bytes,
        filetype="pdf",
    ) as document:

        if not document.is_pdf or document.needs_pass:
            raise ValueError("Expected an unlocked PDF.")

        for page_number, page in enumerate(document, start=1):
            pages.append({
                "page_number": page_number,
                "text": page.get_text("text", sort=True),
            })

    return pages


def extract_text_from_pdf(file_path):
    return "\n".join(
        page["text"]
        for page in extract_pages_from_pdf(file_path)
    )


def debug_pdf_extraction(file_path):

    if os.getenv(
        "KAIRO_DEBUG_CONTENT", "false"
    ).lower() != "true":
        return

    with pymupdf.open(file_path) as document:
        for page_number, page in enumerate(document, start=1):

            print(
                f"\n--- PDF PAGE {page_number}: DEFAULT TEXT ---"
            )
            print(repr(page.get_text("text")))

            print(
                f"\n--- PDF PAGE {page_number}: SORTED TEXT ---"
            )
            print(repr(page.get_text("text", sort=True)))


def process_document(file_path):
    pages = extract_pages_from_pdf(file_path)

    extracted_text = "\n".join(
        page["text"] for page in pages
    )

    if not extracted_text.strip():
        raise ValueError("PDF has no extractable text.")

    chunks = chunk_text(pages)

    if not chunks:
        raise ValueError("PDF produced no chunks.")

    embeddings = embed_chunks([
        chunk["text"] for chunk in chunks
    ])

    return {
        "text": extracted_text,
        "pages": pages,
        "chunks": chunks,
        "embeddings": embeddings,
    }
