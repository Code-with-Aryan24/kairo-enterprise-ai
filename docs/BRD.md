# Business Requirements Document (BRD)

**KAIRO | Enterprise AI Platform**  
**Product baseline:** v1.0.0  
**Document revision:** 1.0 | 26 December 2026  
**Prepared for:** Aryan Pandey, project developer  
**Status:** Retrospective MVP baseline

[Project overview](../README.md) · [Product requirements](PRD.md) · [Technical requirements](TRD.md)

## 1. Executive summary

KAIRO explores a common enterprise problem: employees must navigate policy documents, departmental systems and ERP business records to answer routine operational questions. Information may be fragmented across sources, and an answer without its supporting evidence is difficult to audit or trust.

The product provides a unified, natural-language workspace for discovering indexed policies, retrieving demonstration business records through predefined read operations and querying the SAP S/4HANA Cloud Public Edition Business Partner sandbox. It combines these paths with source attribution and execution visibility.

**Business value proposition:** reduce the effort involved in locating enterprise information while making the information source, operation and limitations visible.

KAIRO is an independent student engineering project. NovaTech is a fictional enterprise with synthetic data. This document records the business rationale of the completed MVP. It does not represent a real customer's approved requirements, an SAP-endorsed product or a production deployment.

## 2. Problem and opportunity

| Business pain point | Intended outcome |
|---|---|
| Policies are spread across PDFs and shared knowledge sources. | Discover relevant information in one workspace and navigate to the supporting page. |
| Employees need record-specific details, such as claim status or leave balances. | Retrieve structured records via predefined read operations. |
| Policy answers and operational records have different sources and lifecycles. | Present both types of evidence distinctly when a question needs them. |
| ERP concepts can be difficult to explore outside a licensed business system. | Demonstrate one genuine sandbox integration with explicit source attribution. |
| AI responses can be hard to explain or troubleshoot. | Expose retrieval evidence, tool calls, outcomes and timings for inspection. |

## 3. Intended stakeholders

These are representative roles for the NovaTech use case, not confirmed customers or research participants.

| Stakeholder | Needs |
|---|---|
| Employee / knowledge user | Answers about policies, leave, expenses and support tickets, with understandable evidence. |
| Department reviewer | Inspect relevant document scope and business-record provenance across HR, Finance, IT and SAP domains. |
| Knowledge curator | Upload, classify, inspect and remove documents in the local workspace. |
| Platform operator / evaluator | Reproduce the demo, inspect analytics, verify persistence and understand failure boundaries. |
| Project developer | Demonstrate enterprise AI architecture, SAP integration and database engineering through a repeatable release. |

<!-- pagebreak -->

## 4. Business objectives and requirements

The IDs below connect business goals to product acceptance in the PRD and technical controls in the TRD. All are in the v1.0.0 MVP scope.

| ID | Business requirement | Business acceptance |
|---|---|---|
| BR-01 | Provide a central entry point for enterprise knowledge discovery. | A trusted local user can upload an eligible PDF, select its scope and ask a policy question. |
| BR-02 | Reduce manual lookup of routine operational records. | A supported identifier resolves through a predefined read-only business operation, with its data source visible. |
| BR-03 | Explore enterprise ERP integration through a permitted SAP sandbox. | A Business Partner lookup returns sandbox data or an explicit availability/error result. |
| BR-04 | Make answers inspectable and acknowledge unavailable evidence. | Document citations expose page passages, business evidence identifies the operation and source, and unsupported claims or operations are withheld or rejected. |
| BR-05 | Support continuity and operational visibility. | A saved conversation can be restored and request analytics expose outcomes, timing and tool activity. |
| BR-06 | Limit business operations to controlled reads. | A supported lookup succeeds and an attempted approval or unsupported modification is rejected. |
| BR-07 | Demonstrate a reproducible, maintainable MVP. | Setup instructions, documented architecture, evaluation evidence and release verification accompany the versioned repository. |

## 5. Illustrative business process

**Scenario:** an employee wants to know the status of expense claim EXP-1003 and the travel reimbursement deadline.

1. The employee enters the combined question in the global workspace.
2. KAIRO recognizes the structured claim identifier and retrieves the claim through the Finance tool.
3. It also searches the indexed travel policy for the deadline.
4. The answer shows business-record evidence and the applicable document citation separately.
5. The employee checks the record status and opens the policy passage. If an essential fact is missing, such as the trip end date, they should avoid inferring compliance.

**Expected result:** one workspace supports the two information needs while retaining distinct source provenance. The system does not approve the claim or modify SAP records.

## 6. Scope and boundaries

| In scope for v1.0.0 | Outside the MVP |
|---|---|
| Local workspace, searchable PDFs, five agent profiles and nine controlled business tools. | Production authentication, SSO, tenant isolation, organizational document ACLs and public hosting. |
| Synthetic NovaTech records and read-only SAP Business Partner sandbox requests. | Live corporate ERP access, payment processing, record updates or automated approvals. |
| Source evidence, saved chats, execution analytics, PostgreSQL and pgvector. | Legal/compliance certification, guaranteed answer correctness, production SLAs or proven business ROI. |
| Engineering evaluation, setup instructions and demonstration assets. | Enterprise customer rollout, user adoption targets or validated market research. |

<!-- pagebreak -->

## 7. Success measures and release evidence

Separate engineering evidence from business-value hypotheses. The values below describe the actual development/release evidence, not organizational adoption.

| Measure | Observed evidence | Interpretation |
|---|---|---|
| Release regression checks | 476 backend tests passed, 0 failed, 2 deprecation warnings. Frontend build passed. | Technical release verification reported by the developer. |
| Department routing | 46/60 complete label sets matched with ML and hybrid routing, versus 20/60 with keywords. | Held-out development dataset, not end-to-end answer accuracy. |
| Citation acceptance | 47/48 generated claims, or 97.92%, passed citation checks in an earlier 46-execution sample. | Measures citation validation only. |
| Data continuity | Enterprise, knowledge, chat and telemetry migration checks passed against source snapshots. | Validates development data parity, not disaster-recovery readiness. |

**Proposed business measures for a future pilot:** median time to locate a policy or record, completion rate for defined lookup tasks, user-rated usefulness, source-open rate and reviewer-verified answer correctness. Establish a manual-search baseline and collect representative authorized data before setting numerical targets. No time-savings, ROI, adoption or productivity uplift has been measured.

## 8. Assumptions, dependencies and risks

| Risk or dependency | Mitigation / boundary |
|---|---|
| Required PDF text is absent, outdated or irrelevant. | Use indexed text, show citations, withhold unsupported details and let the reviewer inspect the source. |
| API key, SAP sandbox or Gemini service is unavailable. | Treat those paths as conditional capabilities. Local supported business reads work independently of the generation API. |
| Business data and saved answers become stale. | Label saved evidence as a snapshot and ask again for current records. |
| Confidential material is submitted to the demo. | Limit use to synthetic or approved non-sensitive data. External model processing and production access control require separate review. |
| Migration or configuration failure affects continuity. | Preserve source files, compare records before cutover and use an explicit recovery process. |
| Scope expansion delays completion. | Preserve the validated read-only local MVP and prioritize production readiness separately. |

## 9. Completion and next decision

**Release baseline:** v1.0.0, documentation commit fc8d851. The completed MVP demonstrates the proposed workflows in a local development environment. Production deployment requires a separate authorization decision, user validation, access controls, retention and backup procedures, and operational testing.

**Project owner:** Aryan Pandey. No customer sign-off, pilot or commercial approval is claimed.

**Evidence references:** [Repository overview](../README.md), [Architecture](ARCHITECTURE.md), [Evaluation](EVALUATION.md), [Demo guide](DEMO_GUIDE.md), [Release checklist](RELEASE.md), and the developer's final 476-test/build output. All requirements in this document were consolidated after development.
