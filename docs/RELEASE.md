# Release checklist · KAIRO v1.0.0

[Home](../README.md) · [Demo](DEMO_GUIDE.md) · [Evaluation](EVALUATION.md)

**Proposed release** · Local enterprise AI MVP. The implementation baseline is `13adbc5`. The Git tag belongs on the reviewed documentation commit after verification. The FastAPI metadata and frontend package version are maintained separately.

## What changed

| Revision | Capability |
| --- | --- |
| `1a502dd` | Page-level source attribution and citation validation |
| `1e07cdf` | IDF-weighted hybrid retrieval and threshold tuning |
| `5e691d9` | Persistent chat sessions |
| `c094851` | Execution analytics |
| `8522c80` | Domain-aware multi-agent retrieval |
| `ce97d01` | Hybrid ML routing and document classification |
| `b54733e` | Controlled tools and mixed business and document evidence |
| `8e1053d` | Workspace and observability UI |
| `eaf78d8` | SAP S/4HANA sandbox integration |
| `13adbc5` | PostgreSQL persistence and pgvector |

## 1. Review the working tree

Start at the repository root. Confirm the intended branch, review local changes and check that the staging area contains no unrelated files.

```powershell
git status -sb
git diff --cached --name-only
git check-ignore -v backend/.env backend/storage/enterprise.db
git ls-files -- backend/.env backend/storage
git tag --list v1.0.0
git ls-remote --tags origin refs/tags/v1.0.0
```

The tracked private-path check should print nothing. Require the tag checks to complete successfully with no matching tag for a new release. Preserve existing tags. Keep audit exports, local scripts, extracted copies, the ZIP, private screenshots, model caches and backups out of this commit.

## 2. Stage only these files

```powershell
$files = @(
    'README.md'
    'docs/ARCHITECTURE.md'
    'docs/SETUP.md'
    'docs/EVALUATION.md'
    'docs/DEMO_GUIDE.md'
    'docs/RELEASE.md'
    'docs/assets/expense-evidence.webp'
    'docs/assets/novatech-policy-demo.pdf'
)
git add -- $files
git diff --cached --check
git --no-pager diff --cached --stat
git --no-pager diff --cached -- README.md docs/*.md
```

- [ ] The staging area contains exactly the eight intended paths. No credentials, local data, private examples or unrelated code appear in the diff.
- [ ] The screenshot shows only the synthetic claim. The included travel policy is fictional.
- [ ] Review relative links, Mermaid diagrams and the screenshot in a Markdown preview. Check that both assets are tracked.
- [ ] Compare routing results with the committed evaluation artifact and resolve any mismatch before quoting scores.

## 3. Check the candidate

Use [the verification commands](EVALUATION.md#recheck-a-candidate-revision) and [the demo](DEMO_GUIDE.md). Record the actual results in the release description. Stop on a failed check.

- [ ] Dependency check and full backend pytest run passed from `backend`.
- [ ] Frontend production build passed from `frontend`.
- [ ] The running app can reopen a session with the correct stored evidence.
- [ ] Claim, scoped PDF, mixed query and rejected write show the expected behavior.
- [ ] Verify SAP sandbox provenance when credentials are available. Identify any skipped live check explicitly.
- [ ] Confirm the runtime store for each domain. Preserve migrated data and disk assets. Skip first-time migrations and snapshot comparisons on a live, changed database.
- [ ] Review outstanding security alerts. A variable reference alone does not establish that a credential was committed. If a real credential was ever exposed, revoke or rotate it and check affected history before release.

## 4. Commit, tag and publish

Run each command separately on the reviewed `main` branch. Stop on errors. Review the commit and ensure it is the version tested before creating the annotated tag. These commands publish to the configured remote.

```powershell
git commit -m "docs: document KAIRO architecture, setup, evaluation and demo"
git --no-pager log -1 --oneline
git status -sb
git tag -a v1.0.0 -m "KAIRO v1.0.0 - Enterprise AI workspace MVP"
git push origin main
git push origin refs/tags/v1.0.0
git rev-parse HEAD
git ls-remote origin refs/heads/main 'refs/tags/v1.0.0^{}'
```

The remote branch and peeled tag should resolve to the reviewed commit. If publication fails, inspect the remote state before retrying. Avoid force pushes. An annotated Git tag and a GitHub Release are separate. To add a release page, choose the existing tag in GitHub Releases and use the following summary with the recorded checks.

## Suggested release summary

KAIRO combines page-cited PDF answers with read-only business lookups. The workspace supports five domain agents, nine controlled tools, SAP Business Partner sandbox access and saved execution evidence. PostgreSQL stores business records, knowledge, conversations and telemetry. pgvector supports semantic scoring. Local PDF storage remains part of the deployment.

This release targets local demonstrations using synthetic records. It assumes a trusted user. Authentication, tenant isolation and production SAP access remain outside the MVP.
