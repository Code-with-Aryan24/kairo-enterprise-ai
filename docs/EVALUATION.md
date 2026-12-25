# Evaluation and engineering lessons

[Home](../README.md) · [Architecture](ARCHITECTURE.md) · [Demo](DEMO_GUIDE.md) · [Release checks](RELEASE.md)

KAIRO has four different evaluation questions. Did routing pick the right departments? Did search find the right passages? Can the reader verify the answer? Did the database migration preserve behavior? A score for one question cannot answer the others.

## 1. Routing

The [routing dataset](../backend/ml/routing_dataset.json) contains 400 labeled prompts. The split uses 280 for training, 60 for validation and 60 for testing. The test partition includes 10 general prompts and 10 multi-domain prompts. Four balanced logistic regression classifiers learn from embeddings. The training script uses validation macro-F1 to select a shared threshold.

The development comparison below uses the held-out split. Check the [saved comparison](../backend/ml/artifacts/comparative_evaluation.json) when reporting results for a particular revision.

| Router | Entire department set correct | Micro-F1 | Macro-F1 |
| --- | ---: | ---: | ---: |
| Keyword | 20/60 (33.3%) | 0.4000 | 0.3337 |
| ML | 46/60 (76.7%) | 0.8833 | 0.8798 |
| Hybrid | 46/60 (76.7%) | 0.8833 | 0.8798 |

**Interpretation.** Exact match requires every expected label and no extra labels. Micro-F1 pools label decisions. Macro-F1 weights each specialist equally. ML and hybrid tied on this split. The hybrid design retains keyword decisions and a fallback path when ML is unavailable. This experiment measures department selection only. A larger independent set of paraphrases and ambiguous queries would give a stronger estimate of generalization.

To reproduce the comparison, run `python -m ml.evaluate_router` from `backend` in a disposable checkout with the saved model. Review the resulting artifact before committing any changes. Training with `python -m ml.train_router` can replace the model and evaluation outputs.

## 2. Retrieval and source attribution

| Check | Pass criterion | What can still go wrong |
| --- | --- | --- |
| Relevant passages | Compare retrieved IDs with a human-labeled set. Compute Recall@k and reciprocal rank. | A high-ranking passage can omit part of a compound question. |
| Citation lookup | Match document ID, chunk ID, page number and literal evidence text with whitespace tolerance. | A correct quote can be irrelevant or misinterpreted. |
| Source scope | A selected PDF returns evidence only from that file and skips business tools. | The selected file may lack the answer. |
| Record evidence | Verify the tool name, normalized parameters, source and fields against an independent lookup. | Restored evidence is a historical snapshot. |
| Insufficient evidence | Withhold unsupported details. Inspect rejected claims, tool failures and missing sources. | A generation outage and a missing source need different remedies. |

Recall@k is the fraction of labeled relevant passages in the first k results. Reciprocal rank is 1 divided by the rank of the first relevant passage, or zero if absent. Average this value across queries for MRR.

An earlier 46-request development snapshot recorded 36 grounded outcomes, seven insufficient-evidence outcomes and three generation failures. The validator accepted **47 of 48 generated claims**. That 97.92% is the share passing the citation check. It does not measure factual accuracy. This mixed development sample predates the PostgreSQL cutover and provides no production latency baseline.

## 3. Migration evidence

The following numbers describe one development snapshot. A new clone should match its own source counts. Backups, unindexed documents and deleted IDs explain why raw file counts or sequence values can differ from row counts.

| Data | Snapshot | Verification |
| --- | ---: | --- |
| Enterprise | 39 seeded records in six tables | 42 service comparisons across the original and migrated stores, plus role and tool checks |
| Document registry | 9 documents | Metadata and order matched. Six indexed and three unindexed documents retained. |
| Knowledge chunks | 35 active chunks | IDs, text, pages, segments and float32 vectors matched. Three backup JSON files excluded. |
| Chat sessions | 13 | Exact row comparison |
| Chat messages | 86 | Exact comparison and session references verified |
| Execution traces | 124 | Exact row comparison |

Chat and telemetry contributed **223 verified rows**. The next message ID was 93. Message IDs are identifiers, so gaps are valid. The knowledge audit reported a maximum float32 coordinate difference of zero and passed the cosine self-check.

**Search parity.** The retrieval diagnostic compares ten general queries, one scoped query per indexed document and five edge cases. With six indexed documents this gives 21 cases. It checks identity, order, source payloads and score differences up to `1e-5`. Passing means the two implementations agree for those inputs. A human relevance assessment is a separate experiment.

**HNSW.** The index and its diagnostic were verified on the development corpus. Compare approximate top-five neighbors with an exact search for the same vectors. Stored-vector self-matches and a small corpus make this a functional check. The application still computes exact semantic scores for hybrid ranking. A speedup claim would require representative volumes, query distributions, recall and latency measurements.

## 4. Regression history

| Symptom | Root cause and remedy | Regression check |
| --- | --- | --- |
| A claim cited the wrong page or lost its quote after PDF line wrapping | Retain per-page segments, validate the page inside the chunk and allow whitespace changes only. | [Attribution](../backend/tests/test_source_attribution.py) and [whitespace](../backend/tests/test_citation_whitespace.py) |
| A shortened SAP partner query retrieved an unrelated PDF | The planner had required the word “business”. Recognize the shorter SAP alias and check the selected tool. | [SAP integration](../backend/tests/test_sap_integration.py) |
| The registry test expected seven tools after SAP integration | Two sandbox tools expanded the SAP allowance from one to three. Verify both the totals and permissions. | [Enterprise](../backend/tests/test_enterprise.py) |
| Verification failed when reading a pgvector value | The adapter exposed `to_list()`. Normalize the representation before comparing coordinates. Recheck the full snapshot. | [Knowledge migration](../backend/tests/test_knowledge_migration.py) |
| SQLite tests read unchanged PostgreSQL records | The test fixture modified SQLite while the service used the selected PostgreSQL profile. Isolate test settings and validate PostgreSQL separately. | [Fixtures](../backend/tests/conftest.py) and [runtime](../backend/tests/test_enterprise_runtime.py) |
| Existing tools passed while a real login failed | A configured password did not match the PostgreSQL role. Test the intended login against port 5433. | [Enterprise diagnostic](../backend/diagnose_postgres_enterprise.py) |

## Recheck a candidate revision

Run these commands separately from the repository root in the activated virtual environment.

```powershell
git rev-parse --short HEAD
Push-Location backend
python -m pip check
python -m pytest -q
Pop-Location
Push-Location frontend
npm run build
Pop-Location
```

Run pytest from `backend` because the repository root contains a second `test_retrieval.py`. Keep extracted sprint archives outside the tree. Review warnings separately from failures.

The last recorded full backend run before the final chat and telemetry adapter work passed **460 tests**. The [16 persistence tests](../backend/tests/test_persistence_runtime.py) also passed in isolation using temporary SQLite storage and mocked PostgreSQL connections. These are separate runs. Record the actual full-suite count, revision, frontend build result and live demo results for the release. Use [setup](SETUP.md) for the snapshot-only diagnostics.
