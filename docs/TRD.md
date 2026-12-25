# Technical Requirements Document (TRD)

**KAIRO | Enterprise AI Platform**  
**Product baseline:** v1.0.0  
**Document revision:** 1.0 | 26 December 2026  
**Technical owner:** Aryan Pandey  
**Status:** Retrospective MVP baseline

[Business requirements](BRD.md) · [Product requirements](PRD.md) · [Architecture](ARCHITECTURE.md)

## 1. System overview

KAIRO is a local, modular enterprise AI workspace. Its core technical requirement is to select and preserve the appropriate evidence for each part of a natural-language question. The application controls tool dispatch, document selection, retrieval, citation validation and persistence.

### Execution paths

```mermaid
flowchart TD
    UI["React workspace"] --> API["FastAPI /api/chat"]
    API --> O["Validate scope and mode; plan execution"]
    O -->|"Knowledge or mixed"| R["Domain routing and document retrieval"]
    O -->|"Business or mixed"| T["Registry, permissions and typed parameters"]
    R --> E["PDF chunks and Gemini; validate citations"]
    T --> L["NovaTech SQL or SAP sandbox GET"]
    E --> A["Answer and separate source evidence"]
    L --> A
    O -->|"Clarify or reject"| A
    A --> P["Optional session persistence and execution traces"]
```

Standard execution uses the knowledge path. Explicit document scope limits that path to the selected document. Global multi-agent execution plans business operations first, then runs knowledge retrieval for knowledge or mixed requests. The branches show logical data flow and may be executed sequentially.

## 2. Technology baseline

| Layer | v1.0.0 implementation |
|---|---|
| Frontend | React 19, Vite 8, Tailwind CSS 4, React Router and Lucide. |
| Backend | Python 3.12, FastAPI, Uvicorn and Pydantic. |
| Document processing | PyMuPDF; page-aware chunks; Sentence Transformers all-MiniLM-L6-v2, 384-dimensional embeddings. |
| ML and generation | scikit-learn logistic regression for routing/classification, Gemini via google-genai for document generation. |
| Database | PostgreSQL 17 with pgvector in Docker; psycopg 3. SQLite and JSON retained as explicit local profiles. |
| Integration / quality | SAP Business Accelerator Hub sandbox using OData GET; pytest, evaluation artifacts, migration and live diagnostics. |

<!-- pagebreak -->

## 3. Knowledge and orchestration requirements

| ID | Technical requirement | PRD mapping |
|---|---|---|
| TR-01 | Ingest a supported PDF with a 20 MiB limit, content-hash duplicate detection, file registry and page-level text segments. Preserve indexed/unindexed status and manage lifecycle cleanup. | PR-01 |
| TR-02 | Support exact document scope, global retrieval and domain-eligible document sets. Combine lexical and semantic evidence with stable ranking, deduplication and a bounded context budget. | PR-02 |
| TR-03 | Apply keyword routing with a four-label ML classifier and General fallback. Suggest document domains. Expose routing strategy and fallback metadata. | PR-03 |
| TR-04 | Generate document answers from retrieved contexts, validate claim citations by document, chunk, page and literal passage with whitespace tolerance, and suppress unsupported claims. | PR-06, PR-07 |

### Retrieval pipeline

1. Extract text per PDF page and chunk while retaining page numbers and page-specific segments.
2. Encode each chunk with a 384-dimensional MiniLM embedding. Store content, metadata and vectors. Generate the query embedding at retrieval time.
3. Calculate cosine similarity over the eligible candidates and compute IDF-weighted lexical overlap using the corpus.
4. Rank using the implemented hybrid score, candidate threshold and field-specific adjustments. Compound queries may split and include adjacent chunks.
5. Deduplicate evidence across agent results, apply top-k and pass retained context to Gemini. Match citations against supplied evidence.

```text
score = 0.70 * semantic_similarity
      + 0.30 * IDF_weighted_overlap + field_bonus
```

Default retrieval threshold is 0.20 and default top-k is 3 (accepted range 1-10 in chat). The score is a ranking signal, not a probability. HNSW is created and tested as an approximate search index. The active hybrid path still uses exact cosine scoring so it retains lexical candidates. No production ANN speedup is claimed.

### Routing and evidence gates

Four binary logistic-regression classifiers estimate HR, Finance, IT and SAP domain relevance. The shared ML threshold is calibrated on the validation split (0.55 in the recorded evaluation). Domain selection permits up to two specialist document agents, with General available for unclassified queries.

Document-scope selection takes precedence over routing and business planning. A specialist can broaden retrieval when scoped evidence is unavailable, with fallback metadata exposed. Domain labels are relevance controls. Claim citation validation checks source existence and quoted support, but semantic entailment and factual correctness still require evaluation.

<!-- pagebreak -->

## 4. Controlled business and SAP requirements

| ID | Technical requirement | PRD mapping |
|---|---|---|
| TR-05 | Recognize supported operation patterns and identifiers, bound plans to four calls, and dispatch through the registry only after agent authorization and strict Pydantic validation. Use parameterized local reads. | PR-04, PR-07 |
| TR-06 | Read SAP Business Partner (A2X) data from the S/4HANA Cloud Public Edition sandbox using an API key. Normalize relevant fields and preserve sandbox provenance and failure status. | PR-05 |
| TR-07 | Render successful tools deterministically and combine tool evidence with separately grounded document responses for mixed queries. Preserve each evidence source and distinguish partial failures. | PR-06, PR-07 |

### Tool registry contract

| Agent | Allowed tools | Source system |
|---|---|---|
| HR | get_employee_profile; get_leave_balance | NovaTech |
| Finance | get_expense_claim; get_employee_expense_summary | NovaTech |
| IT | get_support_ticket | NovaTech |
| SAP | get_purchase_order | NovaTech |
| SAP | get_sap_business_partner; list_sap_business_partners | SAP sandbox |
| General | get_department_overview | NovaTech |

All nine tools are read-only. Local purchase-order information belongs to NovaTech even though the SAP agent handles it. SAP partner listing accepts 1-20 records. The planner rejects recognized write requests; the executor rejects unknown tools, wrong agent permissions and malformed or unexpected parameters. Missing records and service failures have distinct statuses. Successful local and SAP lookups are not sent to the language model for deterministic formatting.

### Interfaces and error contracts

| Method and route | Contract |
|---|---|
| POST /api/chat | query, top_k, optional document_id/session_id, execution_mode. Returns answer, sources, execution mode and orchestration. |
| POST /api/documents/upload | Multipart file. Register/ingest PDF and return document metadata. |
| GET /api/documents | Return registered documents and indexing state. |
| GET /api/documents/{id}; DELETE same | Inspect or delete the target document. |
| PATCH /api/documents/{id}/domains; POST /api/documents/{id}/classify | Update domain tags or obtain classification suggestions. |
| POST /api/chat/sessions; GET same | Create or list sessions. |
| GET /api/chat/sessions/{id}; DELETE same | Restore or remove the session and associated messages. |
| GET /api/enterprise/overview; GET /api/enterprise/expenses/{id} | Independent read-only business verification. |
| GET /api/analytics/summary | Summaries and recent execution traces. |

Chat outputs carry document citations in sources, attempted tool calls in orchestration.tool_results and successful business snapshots in orchestration.business_sources. Invalid inputs may receive 422, missing resources 404 and unindexed scope 409. Runtime database failures may receive 503. Inspect tool status even with HTTP success. See FastAPI OpenAPI at http://127.0.0.1:8000/docs when running locally.

<!-- pagebreak -->

## 5. Data architecture and runtime isolation

| ID | Technical requirement | PRD mapping |
|---|---|---|
| TR-08 | Preserve chat exchanges, evidence and execution traces in durable persistence. Use separate schemas, atomic chat writes, isolated telemetry and explicit runtime configuration. | PR-08, PR-09, PR-10 |
| TR-09 | Preserve source SQLite/JSON snapshots, migrate data to PostgreSQL and compare identities, payloads, relationships and vector scores before enabling the corresponding runtime stores. | PR-10 |

The PostgreSQL profile uses four application schemas with eleven tables. Binary PDFs and extracted text remain on local disk and must be included in backup and recovery plans.

| Schema | Tables / key relationships |
|---|---|
| enterprise (6) | departments, employees, leave_balances, expense_claims, support_tickets, purchase_orders. Departments relate to employees and orders. Employees relate to leave, claims and tickets. Currency amounts use integer paise. |
| knowledge (2) | documents and chunks; chunks reference documents and use composite (document_id, chunk_id) identity. Store vector(384), text, page numbers, page segments and metadata. |
| chat (2) | chat_sessions and chat_messages; messages reference sessions with cascading deletion. Preserve sources and orchestration as JSONB. |
| telemetry (1) | execution_traces; trace ID, timestamp, scope, outcome, latency, timings/counters JSONB and error type. |

### Database role model

| Runtime role | Granted application responsibility |
|---|---|
| kairo_enterprise_reader | Read enterprise records. Read-only transaction profile. |
| kairo_knowledge_reader | Read knowledge documents/chunks and score vectors. Read-only transaction profile. |
| kairo_knowledge_writer | Maintain document metadata and create chunks; document deletion cascades. |
| kairo_chat_writer | Read/create/update/delete sessions, read/append messages, use chat sequences. |
| kairo_telemetry_writer | Read/append execution traces. |

The migration administrator is separate. Runtime adapters use dedicated credentials, explicitly chosen profiles and parameterized SQL. Chat appends both messages and updates the session inside one transaction after locking the session row. The telemetry writer operates independently on a best-effort basis. Knowledge writes serialize the application lifecycle and commit related changes before file cleanup. Historical saved evidence can remain after a source is deleted.

Schema grants and tool permissions reduce service privileges. They do not provide user-level identity or access isolation.

<!-- pagebreak -->

## 6. Deployment configuration, security and recovery

**Local runtime:** React browser UI on localhost:5173, FastAPI on 127.0.0.1:8000, PostgreSQL Docker container on host 127.0.0.1:5433 mapped to container 5432. Use Python 3.12 and npm; follow [SETUP.md](SETUP.md) for exact steps.

| Component | Configuration |
|---|---|
| Enterprise | ENTERPRISE_DB_BACKEND (sqlite or postgresql) |
| Knowledge | KNOWLEDGE_STORAGE_BACKEND and KNOWLEDGE_RETRIEVAL_BACKEND (json or postgresql) |
| Chat and telemetry | CHAT_DB_BACKEND and TELEMETRY_DB_BACKEND (sqlite or postgresql) |
| Connection settings | POSTGRES_HOST, POSTGRES_PORT, POSTGRES_DB, POSTGRES_USER/PASSWORD for provisioning. Use separate application reader/writer credentials. |
| External APIs | GEMINI_API_KEY for generated document answers; SAP_API_KEY for sandbox reads. |
| Analytics/debug | KAIRO_ANALYTICS_BASELINE_START (optional trace window); KAIRO_DEBUG_CONTENT (default demonstration guidance: false). |

TR-10 requires explicit, restricted runtime access, safe parameter handling, failure isolation, separate credentials and a documented trusted-local-use boundary. It supports PR-07, PR-09 and PR-10.

- Keep credentials in ignored local environment configuration. Avoid committing uploads, backups, databases, debug dumps or secrets. Use synthetic material for demonstrations.
- API keys and external service requests are handled by the backend. Gemini receives query/context as needed for document generation. SAP access is sandbox-only. A production deployment must review data processing and authorization separately.
- Limit known tool input schemas, maximum calls and recognized write operations. Guard file lifecycle and use explicit database error responses. PostgreSQL operation failures do not silently query historical SQLite/JSON snapshots.
- Treat network/provider outages as unavailable paths. Log sanitized failures. Citation checks are not a complete hallucination or prompt-injection defense.

### Migration and operational recovery

1. Stop affected writers. Back up source databases, registry, chunks, PDFs and extracted files.
2. Migrate enterprise records, knowledge metadata/vectors and persistence tables in stages. Verify record counts, values, relationships, vector precision and retrieval parity before selecting the new backend.
3. Grant and verify dedicated PostgreSQL role access, switch explicit runtime flags, and validate business, document, chat and telemetry diagnostics.
4. If a stage fails, inspect target state and preserve the source. Before new writes, an explicit return to the preserved profile may be possible. After new writes, do not switch to a stale snapshot. Reconcile and verify recovery in a separate environment before reopening.

<!-- pagebreak -->

## 7. Evaluation and acceptance evidence

| Technical area | Verification and recorded result |
|---|---|
| Release | Final developer run: 476 passed, 2 deprecation warnings, no test failures; pip check reported no broken requirements; Vite production build passed in 554 ms. |
| ML routing | 400 labeled prompts (280 train, 60 validation, 60 test). Keyword exact match 20/60 vs ML and hybrid 46/60; macro-F1 0.3337 vs 0.8798. |
| Evidence | Earlier 46-request traces include 36 grounded, 7 insufficient evidence and 3 generation failures; 47 of 48 generated claims passed citation validation. |
| Enterprise migration | 39 seeded records and 42 service comparisons; verified restricted reader role and tool provenance. |
| Knowledge migration | 9 documents (6 indexed), 35 chunks; 3 backup JSON files excluded. Verified metadata, identity, page segments and vectors; float32 coordinate difference 0. Retrieval parity: 21 cases, score tolerance up to 1e-5. |
| Persistence migration | 13 chat sessions, 86 chat messages and 124 traces; 223 verified rows, intact foreign keys and next message ID 93. |
| HNSW | Index verified and diagnostic compared approximate with exact neighbors. Functional validation on a small corpus does not establish production performance. |

All migration and trace counts refer to historical development snapshots. The counts are not expected to stay fixed as users add documents or chats. The final 476-test result is the user's local release result, not a new test run performed to author this document.

### Verification commands

Run from the backend directory in the activated virtual environment; then build from the frontend directory.

```powershell
python -m pip check
python -m pytest -q
Set-Location ../frontend
npm run build
```

Use the repository's migration scripts and diagnose_postgres_enterprise.py, diagnose_pgvector_retrieval.py, diagnose_knowledge_lifecycle.py, diagnose_pgvector_index.py and diagnose_postgres_persistence.py according to the [setup guide](SETUP.md). Do not rerun first-time migrations or historical parity comparisons against a database that has since received normal writes.

## 8. Technical debt and follow-on requirements

Before external deployment, add identity and tenant/document/record authorization, enforce retention and deletion, define encryption/backup/restore practices, test hostile inputs and external outages, and instrument representative performance. Add an independently labeled evaluation for retrieval relevance and claim correctness. No availability, concurrency or latency SLA has been established.

**Source baseline:** v1.0.0 (fc8d851). See [Architecture](ARCHITECTURE.md), [Evaluation](EVALUATION.md), [Setup](SETUP.md), [Release checklist](RELEASE.md) and [Product requirements](PRD.md). The exact implemented API schemas, migrations, registry and test files remain authoritative in the repository.
