# Run KAIRO on Windows

[Home](../README.md) · [Demo](DEMO_GUIDE.md) · [Verification](EVALUATION.md)

Choose the starting point that matches your machine.

| Situation | Start here |
| --- | --- |
| Already running on the migrated database | [Daily startup](#daily-startup) |
| New clone, quick local demonstration | [Fresh clone](#fresh-clone) |
| First move from a working SQLite and JSON workspace to a new PostgreSQL target | [One-time migration](#one-time-migration) |

## Daily startup

Open two PowerShell terminals at the repository root. The commands assume the project virtual environment is in `venv`. The backend uses paths relative to `backend`.

**Terminal 1 · PostgreSQL profile only.** Start Docker Desktop with its Linux engine. Check the existing container.

```powershell
docker info --format '{{.ServerVersion}}'
docker ps -a --filter 'name=^/kairo-postgres$'
```

If stopped, run `docker start kairo-postgres`. If missing from an existing installation, identify the correct Docker context, project and volume before creating anything. Check readiness with `docker exec kairo-postgres pg_isready -U kairo_admin -d kairo`. This checks server availability. Application logins require their own checks.

**Terminal 1 · both profiles**

```powershell
.\venv\Scripts\Activate.ps1
Set-Location backend
python -m uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

Wait for application startup. Initial model loading can take time and may require internet access. Open [FastAPI documentation](http://127.0.0.1:8000/docs).

**Terminal 2**

```powershell
Set-Location frontend
npm run dev -- --port 5173 --strictPort
```

Use [http://localhost:5173](http://localhost:5173). The API allows this exact browser origin. The frontend calls `http://127.0.0.1:8000`. Stop each process with Ctrl+C. Existing workspaces can proceed to the [demo](DEMO_GUIDE.md).

## Fresh clone

The development machine used Python 3.12.4, Node.js 24.11.1 and npm 11.19.0. Use Git, Python 3.12 with the Windows launcher, Node.js and npm. Docker Desktop with WSL 2 is needed for the PostgreSQL path below.

```powershell
git clone https://github.com/Code-with-Aryan24/kairo-enterprise-ai.git
Set-Location kairo-enterprise-ai
py -3.12 -m venv venv
.\venv\Scripts\Activate.ps1
python -m pip install -r backend/requirements.txt -r backend/requirements-dev.txt
python -m pip check
npm ci --prefix frontend
Set-Location backend
if (-not (Test-Path .env)) { Copy-Item .env.example .env }
git check-ignore -v .env storage/enterprise.db
```

Both paths should be ignored. Edit `backend/.env` locally. Keep a single entry per variable. PowerShell process variables take precedence over the file. Use the following for a new local workspace.

```dotenv
ENTERPRISE_DB_BACKEND=sqlite
KNOWLEDGE_STORAGE_BACKEND=json
KNOWLEDGE_RETRIEVAL_BACKEND=json
CHAT_DB_BACKEND=sqlite
TELEMETRY_DB_BACKEND=sqlite
KAIRO_DEBUG_CONTENT=false
```

- Set `GEMINI_API_KEY` for generated document answers. Use synthetic material because queries and retrieved passages can leave the machine.
- Set `SAP_API_KEY` for the Business Partner (A2X) sandbox in SAP Business Accelerator Hub. Local database tools work independently of SAP.
- Leave `KAIRO_ANALYTICS_BASELINE_START` unset to avoid filtering earlier traces. If needed, use a complete ISO 8601 timestamp with UTC offset.
- Keep API keys and database passwords in the ignored file. Avoid printing resolved Compose configuration or pasting logs containing credentials.

**Initialize a new local workspace once.** Run inside `backend` with the local flags above. The registry creation below preserves an existing file.

```powershell
python -m app.database.enterprise_db
python -c "from app.services import chat_service, telemetry_service; chat_service.initialize_database(); telemetry_service.initialize_database()"
python -c "from pathlib import Path; p=Path('storage/registry.json'); p.parent.mkdir(exist_ok=True); (p.parent/'chunks').mkdir(exist_ok=True); p.exists() or p.write_text('[]',encoding='utf-8')"
```

Return to the root with `Set-Location ..` and follow [daily startup](#daily-startup), skipping Docker. Upload the [demo PDF](assets/novatech-policy-demo.pdf) once and check that it is indexed. Send a seeded claim query in a session. This creates useful data for testing the optional migration.

## One-time migration

**Only for a new target.** A working PostgreSQL installation can skip the rest of this section. Stop the app and all writers. Preserve a separate copy of the entire `backend/storage` directory, including PDFs and processed text. Keep the original local profile selected until the pre-switch checks finish. Run commands one at a time in `backend`. Stop at the first failure. A completed stage may already have committed, even if a later one fails.

### 1. Start an isolated database

Add these settings in `backend/.env`. Also define `POSTGRES_PASSWORD` with a new private administrator password. The Compose file uses the variable during initial database creation. Editing the file alone cannot reset the password of an existing role.

```dotenv
POSTGRES_HOST=127.0.0.1
POSTGRES_PORT=5433
POSTGRES_DB=kairo
POSTGRES_USER=kairo_admin
```

```powershell
docker compose up -d
docker compose ps
docker exec kairo-postgres pg_isready -U kairo_admin -d kairo
```

Wait for readiness. The pgvector image runs PostgreSQL 17 on container port 5432. KAIRO uses host port **5433**. Check for existing schemas before loading anything.

```powershell
docker exec kairo-postgres psql -U kairo_admin -d kairo -c "SELECT nspname FROM pg_namespace WHERE nspname IN ('enterprise','knowledge','chat','telemetry');"
```

Expect zero rows for the new target. If any exist, inspect the previous migration and its backups first. Never drop schemas or remove volumes to get past a setup error.

### 2. Load and compare the snapshots

```powershell
docker exec kairo-postgres psql -U kairo_admin -d kairo -v ON_ERROR_STOP=1 -c "CREATE EXTENSION IF NOT EXISTS vector WITH SCHEMA public;"
python migrate_enterprise_postgres.py
python migrate_enterprise_postgres.py --verify-only
python migrate_knowledge_postgres.py --audit-only
python migrate_knowledge_postgres.py
python migrate_knowledge_postgres.py --verify-only
Get-Content app/database/persistence_schema.sql -Raw |
    docker exec -i kairo-postgres psql -U kairo_admin -d kairo -v ON_ERROR_STOP=1 -1
python migrate_persistence_postgres.py
```

The first two migrations create their own schemas. The SQL pipeline creates the chat and telemetry tables. Enter the administrator password at the persistence prompt. Confirm all three table comparisons, foreign keys and next message ID. Keep `storage/migration_backups` private. Expected counts depend on the source workspace.

### 3. Provision the runtime roles

Open the SQL shell from PowerShell.

```powershell
docker exec -it kairo-postgres psql -U kairo_admin -d kairo
```

Wait for `kairo=#`. Run the next blocks **inside psql** on the new installation. Check existing roles with `\du`. If any of these roles already exist, review their grants before proceeding. These statements assume new roles and the four migrated schemas.

```sql
\set ON_ERROR_STOP on
BEGIN;
CREATE ROLE kairo_enterprise_reader LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOINHERIT NOREPLICATION NOBYPASSRLS;
CREATE ROLE kairo_knowledge_reader LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOINHERIT NOREPLICATION NOBYPASSRLS;
CREATE ROLE kairo_knowledge_writer LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOINHERIT NOREPLICATION NOBYPASSRLS;
CREATE ROLE kairo_chat_writer LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOINHERIT NOREPLICATION NOBYPASSRLS;
CREATE ROLE kairo_telemetry_writer LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOINHERIT NOREPLICATION NOBYPASSRLS;

GRANT CONNECT ON DATABASE kairo TO kairo_enterprise_reader, kairo_knowledge_reader,
  kairo_knowledge_writer, kairo_chat_writer, kairo_telemetry_writer;

GRANT USAGE ON SCHEMA enterprise TO kairo_enterprise_reader;
GRANT SELECT ON ALL TABLES IN SCHEMA enterprise TO kairo_enterprise_reader;
ALTER ROLE kairo_enterprise_reader IN DATABASE kairo SET default_transaction_read_only = on;

GRANT USAGE ON SCHEMA knowledge TO kairo_knowledge_reader, kairo_knowledge_writer;
GRANT SELECT ON knowledge.documents, knowledge.chunks TO kairo_knowledge_reader;
ALTER ROLE kairo_knowledge_reader IN DATABASE kairo SET default_transaction_read_only = on;
GRANT SELECT, INSERT, UPDATE, DELETE ON knowledge.documents TO kairo_knowledge_writer;
GRANT SELECT, INSERT ON knowledge.chunks TO kairo_knowledge_writer;

GRANT USAGE ON SCHEMA chat TO kairo_chat_writer;
GRANT SELECT, INSERT, UPDATE, DELETE ON chat.chat_sessions TO kairo_chat_writer;
GRANT SELECT, INSERT ON chat.chat_messages TO kairo_chat_writer;
GRANT USAGE ON ALL SEQUENCES IN SCHEMA chat TO kairo_chat_writer;

GRANT USAGE ON SCHEMA telemetry TO kairo_telemetry_writer;
GRANT SELECT, INSERT ON telemetry.execution_traces TO kairo_telemetry_writer;
COMMIT;
```

If the transaction fails, run `ROLLBACK;` before diagnosing it. After successful commit, run each prompt separately. Use a different password for each role and save it privately.

```text
\password kairo_enterprise_reader
\password kairo_knowledge_reader
\password kairo_knowledge_writer
\password kairo_chat_writer
\password kairo_telemetry_writer
```

Create the cosine HNSW index for the approximate search experiment. Inspect index names in the final query.

```sql
CREATE INDEX IF NOT EXISTS idx_chunks_embedding_hnsw
ON knowledge.chunks USING hnsw (embedding public.vector_cosine_ops)
WITH (m = 16, ef_construction = 64);
ANALYZE knowledge.chunks;
SELECT indexrelname, pg_size_pretty(pg_relation_size(indexrelid))
FROM pg_stat_user_indexes
WHERE schemaname = 'knowledge' AND relname = 'chunks';
```

Exit with `\q`. Add both columns of variables to `backend/.env` with the corresponding role name and password.

| Username variable | Value | Password variable |
| --- | --- | --- |
| `POSTGRES_APP_USER` | `kairo_enterprise_reader` | `POSTGRES_APP_PASSWORD` |
| `POSTGRES_KNOWLEDGE_USER` | `kairo_knowledge_reader` | `POSTGRES_KNOWLEDGE_PASSWORD` |
| `POSTGRES_KNOWLEDGE_WRITER_USER` | `kairo_knowledge_writer` | `POSTGRES_KNOWLEDGE_WRITER_PASSWORD` |
| `POSTGRES_CHAT_USER` | `kairo_chat_writer` | `POSTGRES_CHAT_PASSWORD` |
| `POSTGRES_TELEMETRY_USER` | `kairo_telemetry_writer` | `POSTGRES_TELEMETRY_PASSWORD` |

### 4. Verify and switch

Keep FastAPI stopped. With JSON storage still selected, run the first two checks. Retrieval comparison requires indexed data and matching snapshots.

```powershell
python diagnose_postgres_enterprise.py
python diagnose_pgvector_retrieval.py
```

Once both pass, change these five existing entries together in `backend/.env`.

```dotenv
ENTERPRISE_DB_BACKEND=postgresql
KNOWLEDGE_STORAGE_BACKEND=postgresql
KNOWLEDGE_RETRIEVAL_BACKEND=postgresql
CHAT_DB_BACKEND=postgresql
TELEMETRY_DB_BACKEND=postgresql
```

Before normal writes, run the following diagnostics. The index experiment is intended for a populated corpus. For a tiny new corpus, record the sample size and defer benchmarking until there are enough distinct chunks.

```powershell
python diagnose_knowledge_lifecycle.py
python diagnose_postgres_persistence.py
python diagnose_pgvector_index.py
```

The lifecycle check inserts and deletes a synthetic PDF. The persistence check compares historical sessions and traces, exercises a temporary session and rolls back a test trace. Message IDs may advance. Check cleanup if interrupted. Start the app only after the applicable checks pass. Run the [demo](DEMO_GUIDE.md) and reopen a new conversation.

### Recovery and common failures

| Symptom | Action |
| --- | --- |
| Docker named pipe missing | Start Docker Desktop and wait for `docker info` to show the server. Enter SQL only after psql connects. |
| `No module named app` | Activate the root virtual environment in the project and run backend commands from `backend`. |
| Authentication failed | Check host, port 5433, role and its matching password variable. Use `\password` as the administrator to reset the intended local role if needed. |
| Invalid backend | Check spelling and stale PowerShell overrides. For example, `Remove-Item Env:KNOWLEDGE_RETRIEVAL_BACKEND -ErrorAction SilentlyContinue` clears just that process override. Restart the API. |
| A migration reports an existing schema | Keep the source intact. Check which stages committed. Compare with the original snapshot while writes are paused. |
| Duplicate pytest module | Run the suite in `backend`. Keep extracted patch folders outside the repository. |

**Before live PostgreSQL writes**, an operator can restore the original profile and verified local snapshot, provided diagnostics left no outstanding changes. **After live writes**, stop writers, preserve PostgreSQL and the document files together, and reconcile any differences before recovery. The previous SQLite and JSON files are historical snapshots. Switching flags alone can hide new records. Restore to an isolated environment first and verify the data before reopening the workspace.
