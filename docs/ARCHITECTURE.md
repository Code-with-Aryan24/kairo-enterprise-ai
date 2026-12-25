# Architecture and design decisions

[Home](../README.md) · [Setup](SETUP.md) · [Evaluation](EVALUATION.md)

The main design decision is **which source can answer which part of a question**. A policy can establish a deadline. Only a claim record can establish the recorded status. KAIRO keeps the two evidence paths independent until it builds the response.

## Request flow

```mermaid
flowchart TD
    U["React workspace"] --> A["FastAPI /api/chat"]
    A --> V{"Request mode and scope"}
    V -->|"Standard"| R["Document retrieval"]
    V -->|"Selected PDF, multi-agent"| S["General agent scoped to one document"]
    S --> R
    V -->|"Global, multi-agent"| P{"Business tool planner"}
    P -->|"Knowledge or mixed"| H["Keyword and ML routing"]
    H --> D["Domain agents and evidence consolidation"]
    D --> G["Gemini and citation validation"]
    R --> G
    P -->|"Business or mixed"| T["Agent permission and parameter checks"]
    T --> L["NovaTech read queries"]
    T --> B["SAP sandbox GET"]
    L --> F["Deterministic formatter"]
    B --> F
    F --> O["Response and source metadata"]
    G --> O
    P -->|"Clarify or reject"| O
    O --> C["Save exchange if a session was supplied"]
    O --> X["Request trace and analytics"]
```

Domain agents also perform document retrieval before consolidation. In a mixed request the orchestrator executes the business plan first, then runs the knowledge pipeline. The branches in this diagram describe data flow, with no assumption of parallel execution.

## Three decisions that are easy to confuse

1. **Tool planning** recognizes supported operations and identifiers. A request for `EXP-1003` can map directly to a named Finance tool. A policy term can add a knowledge branch. Recognized changes are rejected, and plans needing more than four operations ask the user to narrow the request.
2. **Document routing** combines keyword matches with separate logistic regression classifiers for HR, Finance, IT and SAP. A query can select up to two specialist document agents. General handles unclassified questions. The ML probabilities and keyword scores have different scales. See [training](../backend/ml/train_router.py) and [hybrid routing](../backend/app/services/hybrid_routing_service.py).
3. **Retrieval ranking** scores passages for the selected scope. A specialist can broaden its search when no eligible documents or relevant evidence are available. A user-selected PDF stays scoped. Department labels improve relevance but cannot enforce user permissions.

The [orchestrator](../backend/app/services/orchestrator_service.py) coordinates these steps. An agent is a domain profile and execution plan. The application owns tool selection and execution. The language model does not generate SQL or decide which database role to use.

## Controlled tools

| Agent | Registered tools | Source |
| --- | --- | --- |
| HR | `get_employee_profile`, `get_leave_balance` | NovaTech |
| Finance | `get_expense_claim`, `get_employee_expense_summary` | NovaTech |
| IT | `get_support_ticket` | NovaTech |
| SAP | `get_purchase_order` | NovaTech |
| SAP | `get_sap_business_partner`, `list_sap_business_partners` | SAP sandbox |
| General | `get_department_overview` | NovaTech |

The [registry](../backend/app/tools/registry.py) binds names to handlers, allowed agents and strict Pydantic schemas. The [executor](../backend/app/services/tool_execution_service.py) checks these before dispatch. It distinguishes an unknown tool, forbidden access, invalid parameters, a missing record and a service failure. Only successful results contribute business evidence.

The SAP connector reads Business Partner (A2X) over OData. Listing supports 1–20 partners. A local purchase order and a remote partner can share an agent while carrying different provenance. A sandbox outage must remain visible to the user.

## Document lifecycle

1. **Ingest.** The [documents API](../backend/app/api/documents.py) checks the PDF, upload size and duplicate content. PyMuPDF extracts page text. Chunks retain page numbers and page-specific text segments, including across page boundaries.
2. **Index.** Sentence Transformers produces 384-dimensional embeddings using `all-MiniLM-L6-v2`. Classification suggests departments. Users review assignments. Registered files without indexed chunks stay visible in Documents and cannot be selected for retrieval.
3. **Rank.** The PostgreSQL [reader](../backend/app/database/knowledge_runtime.py) computes cosine similarity for eligible chunks. The [retrieval service](../backend/app/services/retrieval_service.py) computes inverse document frequency (IDF) weights across the corpus and combines semantic and lexical scores with field-specific adjustments.

```text
score = 0.70 × semantic similarity + 0.30 × IDF-weighted overlap + field bonus
```

The default retrieval threshold is 0.20. The score is a ranking signal, not a probability. Compound queries may be split and neighboring chunks can add context. Multi-agent consolidation removes repeated chunks and enforces the final `top_k` budget.

4. **Validate.** The [citation validator](../backend/app/services/source_attribution_service.py) checks the document and chunk, then looks for the quoted text in the claimed page segment. It tolerates whitespace variation. Claims without a valid citation are filtered. Even a verbatim quote can support a different proposition, so reviewers should check relevance.
5. **Delete.** In PostgreSQL mode the [knowledge store](../backend/app/database/knowledge_store.py) serializes application writes. A document deletion cascades to chunks before disk cleanup. Investigate `cleanup_pending` if reported. Historical chat evidence can still contain excerpts.

**Index trade-off.** The main ranking path scores the corpus in stable order so Python can combine lexical, field and semantic signals. HNSW is an approximate nearest-neighbor index for experiments. A semantic shortlist can omit a passage with a rare exact field match. Measure recall against the complete ranking before changing candidate selection.

## PostgreSQL data model

```mermaid
erDiagram
    DEPARTMENTS ||--o{ EMPLOYEES : groups
    DEPARTMENTS ||--o{ PURCHASE_ORDERS : owns
    EMPLOYEES ||--o{ LEAVE_BALANCES : holds
    EMPLOYEES ||--o{ EXPENSE_CLAIMS : submits
    EMPLOYEES ||--o{ SUPPORT_TICKETS : reports
    DOCUMENTS ||--o{ CHUNKS : contains
    CHAT_SESSIONS ||--o{ CHAT_MESSAGES : contains
    EXECUTION_TRACES {
        text trace_id PK
        text outcome
        jsonb timings_json
        jsonb counters_json
    }
```

| Schema | Design and integrity |
| --- | --- |
| [enterprise](../backend/app/database/postgres_schema.sql) | Six related tables for synthetic business data. Integer paise preserve currency values. The application reads through a dedicated role. |
| [knowledge](../backend/app/database/knowledge_schema.sql) | Documents preserve metadata and ordering. Chunks use a composite `(document_id, chunk_id)` key, page segments in JSONB and `vector(384)`. Separate roles read and maintain knowledge. |
| [chat](../backend/app/database/persistence_schema.sql) | Sessions own messages with cascading deletion. The writer locks the session row with `FOR UPDATE`, appends both messages and updates the session in one transaction. Sources and orchestration survive as JSONB. |
| [telemetry](../backend/app/database/persistence_schema.sql) | A separate role reads and inserts request traces. Outcomes, stage timings, counters and error type support aggregation independently of chat history. |

The five runtime roles are distinct from the migration administrator. Schema separation supports least privilege within the application. A production deployment would also need identity, user-level authorization, isolation, retention rules and tested disaster recovery.

## HTTP reference

Use [OpenAPI](http://127.0.0.1:8000/docs) for full request and response schemas. This example runs without saving a session. A trace may still be recorded.

```powershell
$body = @{
    query = 'What is the status of EXP-1003?'
    top_k = 3
    execution_mode = 'multi_agent'
} | ConvertTo-Json
$result = Invoke-RestMethod -Method Post -Uri 'http://127.0.0.1:8000/api/chat' -ContentType 'application/json' -Body $body
$result.answer
$result.orchestration.tool_results | Select-Object agent_id, tool_name, status
```

`query` must contain text. `top_k` defaults to 3 and accepts 1–10. `execution_mode` defaults to `multi_agent`. Use `standard` for document RAG. Pass `session_id` to save an exchange and `document_id` to pin a file. Supply the desired scope on each request.

| Method | Path | Purpose |
| --- | --- | --- |
| POST | `/api/chat` | Ask a question |
| POST, GET | `/api/chat/sessions` | Create with `{}` or list sessions |
| GET, DELETE | `/api/chat/sessions/{session_id}` | Restore or delete a session |
| POST | `/api/documents/upload` | Upload multipart field `file` |
| GET | `/api/documents` | List registered documents |
| GET, DELETE | `/api/documents/{id}` | Inspect or remove one document |
| PATCH | `/api/documents/{id}/domains` | Assign departments |
| POST | `/api/documents/{id}/classify` | Generate suggested departments |
| GET | `/api/enterprise/overview` | Inspect the synthetic dataset |
| GET | `/api/enterprise/expenses/EXP-1003` | Verify a claim independently of chat |
| GET | `/api/analytics/summary` | Review aggregate metrics and recent traces |

**Read the response.** `sources` holds document citations. For tool requests, `orchestration.tool_results` records attempted calls and `orchestration.business_sources` holds successful snapshots. A restored message displays saved evidence. Run a new lookup for the current record.

**Failure behavior.** Invalid request bodies can produce 422, missing sessions 404 and an unindexed document scope 409. Database adapter errors can surface as 503. A tool-level failure can also arrive in a successful HTTP response. Inspect its status and the available evidence. Telemetry is best effort. PostgreSQL errors do not trigger an automatic switch to stale local snapshots.
