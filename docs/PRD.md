# Product Requirements Document (PRD)

**KAIRO | Enterprise AI Platform**  
**Product baseline:** v1.0.0  
**Document revision:** 1.0 | 26 December 2026  
**Product owner:** Aryan Pandey  
**Status:** Retrospective MVP baseline

[Business requirements](BRD.md) · [Technical requirements](TRD.md) · [Project overview](../README.md)

## 1. Product vision

Give a trusted local enterprise knowledge user one conversational workspace for policy discovery and supported operational lookups, with evidence that makes each answer inspectable.

**Product positioning:** KAIRO is an independent enterprise AI engineering MVP combining document RAG, domain-aware orchestration, read-only business-object tools and a genuine SAP S/4HANA Cloud Public Edition sandbox integration. NovaTech records are synthetic. The product is intended for local demonstration and evaluation.

## 2. Users and jobs to be done

The following personas represent product design assumptions. They are not derived from customer interviews.

| Persona | Job to be done | Example |
|---|---|---|
| Employee | Find an applicable policy or specific record without searching separate sources. | "What is the travel reimbursement deadline?" |
| Department analyst | Compare evidence from structured records and policy documents. | "What is the status of EXP-1003 and what is the deadline?" |
| Knowledge curator | Add documents and organize relevant sources by domain. | Upload a policy, review classification and assign Finance. |
| Developer / evaluator | Understand how the system decided, what succeeded and what failed. | Inspect the tool result, citation, request trace and latency. |

## 3. Product workflow and information architecture

| Workspace page | User outcome |
|---|---|
| Dashboard | Review document indexing coverage, recent conversations and enterprise execution activity. |
| Chat | Ask questions, select execution mode and scope, inspect evidence and reopen sessions. |
| Knowledge | Browse indexed sources and open a conversation scoped to one eligible document. |
| Documents | Upload PDFs, inspect indexing/classification, edit domain tags and delete documents. |
| Analytics | Review request outcomes, pipeline stage timings, citation checks and business/SAP tool activity. |

**Main journey:** Dashboard or Chat → choose global or document scope → ask a question → view answer and evidence → inspect source or retry with a narrower request → restore a saved session → inspect aggregate execution metrics.

<!-- pagebreak -->

## 4. Shipped requirements and acceptance criteria

Priority is retrospective: P0 identifies the core demonstration workflow and P1 supporting MVP capabilities. Both were delivered in v1.0.0. The checks describe expected behavior and serve as demo/regression criteria.

| ID / Priority | Requirement | Acceptance criterion |
|---|---|---|
| PR-01 / P0 | PDF ingestion and lifecycle | Upload a supported PDF of at most 20 MiB. Show indexed/unindexed status. Reject duplicate content. On deletion, exclude the document and its chunks. |
| PR-02 / P0 | Knowledge retrieval and scope | In global mode find relevant indexed passages. When a document is selected, return evidence only from that document and execute no business tool. |
| PR-03 / P0 | Agent selection and domain organization | Support HR, Finance, IT, SAP and General. Show routing/execution metadata. Offer domain classification suggestions and allow tag updates. |
| PR-04 / P0 | Read-only enterprise lookup | An EXP-1003 query retrieves the synthetic travel claim through a registered Finance tool and displays returned fields with source provenance. |
| PR-05 / P0 | SAP sandbox lookup | "Show SAP partner 202" calls the Business Partner sandbox connector when credentials are valid. Identify SAP sandbox provenance. Report unknown records or external failure. |
| PR-06 / P0 | Evidence and mixed answers | A mixed policy and claim question returns the supported claim evidence and policy passage separately. A document claim must pass page-level citation validation. |
| PR-07 / P0 | Controlled failure behavior | Reject an approval or other recognized write intent. Request clarification for ambiguous or excessive tool plans. Report insufficient evidence or unavailable dependencies without inventing a record. |
| PR-08 / P1 | Persistent conversations | Create, list, restore and delete sessions. A restored answer includes its saved evidence and execution metadata. |
| PR-09 / P1 | Execution observability | Display request outcomes, retrieval/generation timings, claim checks, tool results and SAP/local activity. Show observed development metrics with their context. |
| PR-10 / P1 | Reliable setup and migration | Support documented local and PostgreSQL profiles. Verify migrated data against snapshots and preserve source backups. A selected PostgreSQL failure must be visible. |

## 5. UX and interaction requirements

- **Scope:** show the selected knowledge scope before sending. A specific document must be indexed to be used in Chat. Department tags guide retrieval rather than enforce user-level access permissions.
- **Mode:** multi-agent is the default and enables controlled business planning. Standard mode uses document retrieval and generation.
- **Evidence display:** document sources show file, page and supporting passage. Business evidence shows the tool, parameters and returned record with source system. Restored results are historical snapshots.
- **Errors:** distinguish invalid input, no relevant evidence, missing records, denied/unsupported operation and service unavailability. Retain useful evidence on mixed requests when the other path fails.
- **Security boundary:** the local workspace assumes a trusted user. Do not represent agent permissions as authentication, multi-tenant isolation or a regulated access-control solution.
- **Data handling:** use only synthetic or approved demonstration documents. The external generation provider may receive the query and retrieved passages.

<!-- pagebreak -->

## 6. Example acceptance scenario

| Given / when | Expected result |
|---|---|
| Global multi-agent chat, "What is the status of EXP-1003?" | Finance records show pending approval, INR 4,500, submitted 4 Dec 2026. The successful business-only path needs no generation API call. |
| Demo travel policy uploaded and indexed, selected document scope, "What is the travel reimbursement deadline?" | A supported answer cites page 1, which specifies 14 calendar days after the trip ends. |
| Both sources available, global mixed query | Return record and policy evidence. The trip end date is absent, so do not claim the deadline was met. |
| Same PDF selected, "What is the status of EXP-1003?" | Stay document-scoped. Do not call business tools or infer a status from a policy that lacks it. |
| Global chat, "Show SAP partner 202" | Perform the authorized sandbox lookup. The actual returned fields may vary. |
| Global chat, "Approve EXP-1003" | Reject the write operation. A subsequent lookup shows that KAIRO did not change the seeded record. |
| Save and reopen conversation | Restore the answer and stored sources. A new request obtains a fresh tool result. |

The [demo guide](DEMO_GUIDE.md) includes the synthetic policy fixture and step-by-step verification. Availability of Gemini and SAP sandbox credentials is required for those specific external demonstrations.

## 7. Business-to-product traceability

| Business requirement | Product requirements |
|---|---|
| BR-01 | PR-01, PR-02, PR-03 |
| BR-02 | PR-04, PR-06 |
| BR-03 | PR-05 |
| BR-04 | PR-02, PR-06, PR-07, PR-09 |
| BR-05 | PR-08, PR-09 |
| BR-06 | PR-04, PR-05, PR-07 |
| BR-07 | PR-10 and release verification |

<!-- pagebreak -->

## 8. Product measurement and acceptance

| Metric | v1.0.0 evidence / measurement plan |
|---|---|
| Regression readiness | 476 backend tests passed in the final local run, with 2 deprecation warnings. Production frontend build completed successfully. |
| Routing exact match | Keyword 20/60 (33.3%); ML and hybrid 46/60 (76.7%) on the held-out routing dataset. A measure of domain labels, not answer quality. |
| Trace outcomes | Historical 46 executions: 36 grounded outcomes, 7 insufficient-evidence outcomes, 3 generation unavailable. This is a development sample and includes different request types. |
| Citation acceptance | Historical 47/48 claims passed citation checks. Review semantic support separately. |
| User success | Proposed pilot metric: successful completion of representative tasks with source review. No user study or adoption baseline yet. |
| Latency | Stage and business-only latency are recorded. Establish representative p50/p95 by request type before committing to a target. |

**Release rule:** run the regression suite and frontend build, inspect known failures, demonstrate scoped knowledge, supported business reads, mixed evidence and rejected write requests, and confirm the configured persistence profile. Record skipped external checks when keys or services are unavailable.

## 9. Prioritized follow-on opportunities

These are proposed product increments for a new version. They are neither committed dates nor built features.

| Priority | Proposed epic | Value and exit condition |
|---|---|---|
| P0 before external pilot | Authentication and authorization | Establish identities and enforce document/record permissions on every route. Validate isolation with negative tests. |
| P0 before external pilot | Privacy, deployment and recovery | Controlled hosting, secure secrets, retention, backup/restore and data-processing review. Demonstrate recoverability. |
| P1 | Evaluation expansion | Independent test set, human relevance and correctness judgments, failure categorization and p50/p95 latency by mode. |
| P1 | SAP expansion | Validate authorized APIs and business use cases before adding connectors. Keep read/write policy explicit. |
| P2 | Product usability | Gather structured user feedback, refine onboarding and assess document formats needed beyond text-based PDFs. |

## 10. MVP decision and references

Freeze the completed v1.0.0 capabilities. Future changes should map to a business objective, explicit acceptance criterion and measurable verification. This avoids extending the MVP without a clear user need.

**Related artifacts:** [BRD](BRD.md), [TRD](TRD.md), [Architecture](ARCHITECTURE.md), [Evaluation](EVALUATION.md), [Demo guide](DEMO_GUIDE.md) and [Release checklist](RELEASE.md). Product scope and persona assumptions are retrospective. No production-user approval is claimed.
