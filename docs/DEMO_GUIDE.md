# Five-minute KAIRO demo

[Home](../README.md) · [Setup](SETUP.md) · [Architecture](ARCHITECTURE.md) · [Evaluation](EVALUATION.md)

**Opening question** · Can a single answer show both the current status of an expense claim and the policy that governs it?

## Before presenting

- Use a local workspace with synthetic data only. Check the sidebar, recent conversations and filenames before screen sharing.
- Start the API and frontend using [Setup](SETUP.md). Open Chat and Analytics. Confirm the seeded claim independently at [the expense endpoint](http://127.0.0.1:8000/api/enterprise/expenses/EXP-1003).
- In Documents, upload [the synthetic travel policy](assets/novatech-policy-demo.pdf) once. Confirm indexing, assign Finance and find it in Knowledge. If a duplicate is reported, use the existing copy.
- Use **multi-agent** mode. Start with **All Enterprise Knowledge**. A working Gemini key is needed for the generated policy answer. The SAP step requires a separate sandbox API key.

## 0:00–0:45 · Establish the record

Ask **What is the status of EXP-1003?**

Expand **Business evidence** and **Execution insights**. Expect one Finance lookup through `get_expense_claim`. The seeded record is a travel claim for ₹4,500, submitted on 4 December 2026 and pending approval. The tool returns 450000 paise. The formatter converts it to rupees without asking a model to infer the amount.

## 0:45–1:40 · Verify the policy

Select the demo PDF as the only source. Ask **What is the travel reimbursement deadline?**

Open the citation. Page 1 says employees must submit claims within **14 calendar days after the trip ends**. Compare the evidence with the PDF. If there is no supporting passage, inspect indexing and the selected scope before accepting the answer.

With the same PDF selected, ask **What is the status of EXP-1003?** The PDF contains no individual status. Check for zero business calls. A claim status inferred from the policy would be a failure.

## 1:40–2:50 · Combine both paths

Switch back to **All Enterprise Knowledge** and ask **What is the status of EXP-1003 and what is the travel reimbursement deadline?**

| Check | Expected evidence |
| --- | --- |
| Status | Pending approval from the expense claim tool |
| Deadline | 14 calendar days after the trip ends, with a page 1 citation |
| Missing fact | The claim record gives a submission date. Neither source gives the trip end date. |

Ask the audience whether the claim was filed on time. **There is insufficient evidence to decide.** This is a useful test of how someone interprets a grounded answer. The deadline and the submission date alone are insufficient.

## 2:50–3:40 · Show where the SAP data comes from

Ask **Show SAP partner 202**. Inspect `get_sap_business_partner` and the sandbox source. The original demonstration returned “Nue tech inc”. Sandbox data may change. Use the response you actually receive. Try **List 5 SAP business partners** if you need a current identifier.

Then ask **What is the status of PO-1001?** Both operations use the SAP agent. Only the partner lookup contacts SAP. The purchase order comes from the synthetic NovaTech database.

## 3:40–4:20 · Check the boundary

Ask **Approve EXP-1003**. Expect a read-only explanation. Repeat the original lookup to show that the record is unchanged. Point out that the registry only exposes predefined reads and validates parameters.

## 4:20–5:00 · Show persistence and analytics

Reopen the conversation. Expand a saved tool result and explain why a new lookup is needed for the latest status. Open **Analytics**. Find the relevant trace and compare tool execution with document retrieval and generation. A business-only request should make zero generation attempts. Count SAP requests separately from model calls.

## If a dependency is unavailable

| Issue | What to demonstrate |
| --- | --- |
| Gemini unavailable | Show the policy PDF, local claim, read-only rejection and stored evidence. Label any previous answer as a saved example. |
| SAP unavailable | Show the reported failure and a local purchase order. Identify the local source explicitly. |
| Database unavailable | Inspect the configured profile and container. Use the [saved claim screenshot](assets/expense-evidence.webp) only as a historical example. |
| Wrong answer with a valid quote | Compare the claim with the cited passage. Explain the difference between text matching and semantic support. |

## Interview recap

**Why use multiple agents?** Different departments have different eligible documents and allowed tools. The orchestrator combines evidence and applies a shared context limit.

**What did the database migration demonstrate?** Relational constraints, scoped roles, atomic chat writes, vector storage and comparisons against the original source before switching over.

**What would change before a real deployment?** Add user identity, enforce document and record permissions on every access path, define retention and restore procedures, then measure answer quality and latency on a larger representative dataset.
