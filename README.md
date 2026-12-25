# KAIRO • Enterprise AI workspace

**The Right Intelligence. At The Right Time.**

Ask “What is the status of EXP-1003 and what is the travel reimbursement deadline?” KAIRO looks up the claim through a read-only Finance tool and searches indexed policy documents for the deadline. The answer keeps the record and the quoted policy passage separate, so you can check both.

[Setup](docs/SETUP.md) · [Architecture](docs/ARCHITECTURE.md) · [Evaluation](docs/EVALUATION.md) · [Five-minute demo](docs/DEMO_GUIDE.md) · [Release checklist](docs/RELEASE.md)

![KAIRO displays the synthetic travel claim EXP-1003, its saved business evidence and the single Finance tool call.](docs/assets/expense-evidence.webp)

*In the sample database, EXP-1003 is pending approval for ₹4,500. The evidence panel preserves what the tool returned when the answer was saved.*

## Try it

1. Follow the [PowerShell setup](docs/SETUP.md). A fresh clone can run on SQLite and JSON. The PostgreSQL profile uses pgvector and separate database roles.
2. Open **Chat** in multi-agent mode with **All Enterprise Knowledge** selected. Ask `What is the status of EXP-1003?` The seeded lookup needs no generation API key.
3. With Gemini configured, upload the [synthetic travel policy](docs/assets/novatech-policy-demo.pdf) in **Documents**, confirm indexing and assign Finance. Return to global chat and ask the opening question. Expand the citation to check the 14-calendar-day rule on page 1.
4. With SAP sandbox access, ask `Show SAP partner 202` and inspect its source.

## How KAIRO chooses evidence

| Question | Execution | What you can inspect |
| --- | --- | --- |
| What is the travel reimbursement deadline? | Document retrieval and generation | File, page and supporting passage |
| What is the status of EXP-1003? | A predefined database lookup and deterministic formatter | Tool, parameters and record snapshot |
| Show SAP partner 202 | SAP Business Partner API call | Sandbox source and returned partner fields |
| What is the status of EXP-1003 and what is the travel reimbursement policy? | Both a record lookup and document search | Business evidence and document citations side by side |
| Approve EXP-1003 | Unsupported write request | Read-only explanation |

Five agents cover HR, Finance, IT, SAP and general knowledge. A planner restricts nine business tools by agent and validates parameters. A separate keyword and ML router selects agents for document retrieval. Selecting a specific PDF limits retrieval to that document and disables business tools.

## The workspace

| Page | Purpose |
| --- | --- |
| Dashboard | Check indexing coverage, recent conversations and enterprise activity. |
| Documents | Upload PDFs up to 20 MiB, review suggested departments and manage files. |
| Knowledge | Browse indexed sources and choose the scope of a conversation. |
| Chat | Ask questions, inspect execution details and reopen saved sessions. |
| Analytics | Review outcomes, stage timings, tool activity and citation checks. |

## Engineering highlights

- **Evidence validation.** A citation must match a retrieved document, chunk, page and literal passage, allowing whitespace differences. A matching quote can still be irrelevant. Review the claim against the quote.
- **Hybrid search.** MiniLM embeddings, IDF-weighted terms and field-specific signals contribute to ranking. PostgreSQL computes cosine scores. The HNSW diagnostic measures approximate search separately.
- **Persistence.** Four PostgreSQL schemas separate enterprise records, knowledge, chat and telemetry. Chat stores sources with the answer. Uploaded PDFs and extracted files still require disk storage.
- **Verification.** The [evaluation notes](docs/EVALUATION.md) explain the routing comparison, migration checks, regressions and limits of the results.

## Code map

| Component | Implementation |
| --- | --- |
| Browser | [React 19, Vite 8 and Tailwind CSS 4](frontend/package.json) · [Pages](frontend/src/pages) |
| API | [FastAPI entry point](backend/app/main.py) · [Routes](backend/app/api) · [Python dependencies](backend/requirements.txt) |
| Decision logic | [Agents](backend/app/agents) · [Services](backend/app/services) · [Tool registry](backend/app/tools/registry.py) |
| Routing evaluation | [Dataset, training code and artifacts](backend/ml) |
| Data and checks | [SQL and adapters](backend/app/database) · [Docker Compose](backend/docker-compose.yml) · [Backend tests](backend/tests) |

## Scope

This is a local engineering MVP by **Aryan Pandey**. NovaTech records are synthetic. SAP integration uses the SAP S/4HANA Cloud Public Edition sandbox. The workspace assumes a trusted local user. Agent permissions do not provide end-user authentication or tenant isolation. Use synthetic documents and keep credentials, uploads, backups and local databases out of Git.

[License](LICENSE) · [Changelog](CHANGELOG.md)
