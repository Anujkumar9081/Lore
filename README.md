# Lore

**Know the story behind the decision.**

Lore is an organizational memory application for **INNOVEDAM 2026, PS-01: The Missing Context**. It connects decisions to their original evidence, distinguishes approved revisions from suggestions, reconstructs historical context, and gives employees and configured AI agents the same permission-aware answers. A React testing workspace lets you exercise the backend from your browser.

The repository includes the released synthetic participant workbook, with provenance recorded in `backend/datasets/README.md`. A separate, clearly fictional payment-service scenario demonstrates PostgreSQL → CockroachDB → an unapproved rollback suggestion.

## Run

From this repository, with Docker Desktop running:

```bash
docker compose up --build
```

Open **http://localhost:8000**, choose **Staff**, and select **Open workspace**. The React frontend and API share this address. Interactive API documentation remains at `/docs`; health: `/health`; readiness: `/ready`. PostgreSQL and Neo4j use persistent volumes. Migrations, demo accounts, and fictional demo records are initialized automatically. No `.env` file, API key, or model download is needed.

On a fresh clone, both the released participant dataset and the fictional payment demo are imported automatically. A running instance can import another compatible workbook through the upload endpoint. The original challenge PDF and confidential jury material are not part of this repository.

### Run locally without Docker

Use Python 3.13 and Node.js 22.12 or later. Build the frontend once, then start the backend:

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -r backend/requirements.txt
cd frontend
npm ci
npm run build
cd ..
cd backend
../.venv/bin/python -m scripts.bootstrap
../.venv/bin/python -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

This mode uses SQLite and a SQL graph projection. It exercises the same resolver, APIs, and MCP adapter. It does **not** exercise PostgreSQL, pgvector operators, or Neo4j. Compose selects those production storage adapters.

Open **http://127.0.0.1:8000**. For frontend development, keep the backend running and run `npm run dev` from `frontend/`; Vite serves port 5173 and proxies API requests to port 8000. Rebuild after editing the frontend to update the version served on port 8000.

### Test through the browser

- **Ask a question** offers **Slack & GitHub** for the latest saved imports and **Sample data** for the official PS-01 synthetic dataset. Workbook answers use the workbook's records, decision history, and permissions. The additional payment demo remains under **More tools → Workbook questions**.
- **Slack** and **GitHub** each show recent imports for that source. Select a channel or repository and use **Get agent context** to find records for a task.
- **Knowledge graph** offers **Slack & GitHub** for connections between imported records and **Sample data** for the decisions, people, and evidence of a PS-01 project. Select a node to follow its relationships. Open the workbook graph from a workbook answer to keep the same project selected.
- **Manage data** contains connection setup, workbook imports, and ownership controls. **More tools** contains general questions, decisions and history, and the existing decision context workflow.

Use **Inspect API response** to copy or download the actual JSON. Dates in the UI use IST. The account control signs out so you can compare roles; prior results are cleared when you switch accounts. Agent accounts see the context screen only.

### Answers from imported sources

**Ask a question** searches the selected channel or repository and follows verified links
in the knowledge graph. Open a numbered citation to read the evidence behind the answer.

For model-written answers when running Lore directly on the same machine as Ollama,
start Ollama with [cloud features disabled](https://docs.ollama.com/faq#how-do-i-disable-ollamas-cloud-features),
install a local model, and set `LOCAL_ANSWER_MODEL` in `backend/.env` to that model's name.
Restart Lore to apply the setting. Lore uses a cited evidence summary when the model is
unconfigured or unavailable.

### Connect Slack and GitHub

Start in **Admin → Manage data → Connections**. Select an existing destination project.
Use sample data with demo accounts. For organization data, turn off demo access,
provision a dedicated Admin, and run the app behind HTTPS.

**GitHub**

1. Paste a GitHub.com organization or personal repository URL and select **Import GitHub records**. Public repositories work without a token.
2. For a private repository, expand **Authorization for a private repository**. Use a [fine-grained personal access token](https://docs.github.com/en/authentication/keeping-your-account-and-data-secure/managing-your-personal-access-tokens) restricted to that repository with **Issues: Read-only** and **Pull requests: Read-only**. Your organization may require approval. The token is used only for this import request.
3. Lore reads the latest batch of issue and pull request titles and descriptions. It skips pull request entries in the issues feed to avoid importing them twice. If a public repository has no issues or pull requests, Lore tries its README.

**Slack for localhost**

1. Create a Slack app at [Slack App Management](https://api.slack.com/apps). Add the bot scope `channels:history` for public channels, and `groups:history` if you need private channels. Install the app to the workspace.
2. Invite the bot to the intended channel and copy the channel ID from Slack's channel details.
3. Put the bot token in `backend/.env` as `SLACK_BOT_TOKEN`. Restart Uvicorn from `backend/`. With Docker Compose, supply the Slack variables through the root ignored `.env` and restart the backend service.
4. Enter the channel ID in Connections and select **Import Slack messages**.

**Slack with browser authorization**

1. Configure the same Slack app with the two bot scopes above and token rotation disabled. In Slack's OAuth settings, register your HTTPS Lore URL ending in `/api/connections/slack/callback`.
2. Set `SLACK_CLIENT_ID`, `SLACK_CLIENT_SECRET`, and `SLACK_REDIRECT_URI` in the backend environment. Use the exact registered HTTPS callback. Configure the proxy to omit the callback query from access logs. Run a single backend worker for this flow.
3. In Connections, select **Connect Slack**. Sign in and authorize the app on Slack's page. Return to Lore and select **Check Slack connection**. The OAuth session stays in server memory for an hour or until disconnect or restart.
4. Invite the bot to the intended channel and import its recent messages by channel ID. Slack's app installation and channel scopes govern access. See [Slack OAuth](https://docs.slack.dev/authentication/installing-with-oauth/) and [channel history](https://docs.slack.dev/reference/methods/conversations.history/).

After an import, check the added, duplicate, and rejected counts. Open **Knowledge graph**
for the destination project or ask a question and open **Evidence**. Imported records
are Restricted and start with access for the importing account. To grant access to
current records, open **Slack** or **GitHub**, select the source, and use **Share with staff**
to choose an account. Lore does not mirror Slack or GitHub memberships. Records are
imported as evidence without approval authority.
Imports are bounded snapshots of up to 15 results per API feed. They do not backfill
threads, comments, files, or deleted content, and disconnecting leaves existing imports in Lore.
Run another import to add newer snapshots. An unchanged snapshot is a duplicate. The MCP tool `get_source_context` accepts a provider, task, and optional channel or repository label. It uses the agent account’s existing record permissions. In **Agent context**, an importer can grant or revoke a named agent’s access to the current records from one source. The agent must be scoped to the destination project. A grant does not automatically share later imports.

### Move an existing local workspace to PostgreSQL and Neo4j

For an existing SQLite workspace, you can run PostgreSQL and Neo4j in Docker while keeping the Python server and built frontend on your machine:

```bash
docker compose up -d --wait postgres neo4j
```

Stop the running Python server before migrating. Create `backend/.env` with these local demo settings (this file is ignored by Git):

```dotenv
DATABASE_URL=postgresql+psycopg://context:context-demo-password@127.0.0.1:5432/context
NEO4J_URI=bolt://127.0.0.1:7687
NEO4J_USER=neo4j
NEO4J_PASSWORD=context-demo-password
```

From `backend/`, run `../.venv/bin/python -m scripts.migrate_sqlite`, then start the normal Uvicorn command above. The migration creates a timestamped SQLite backup, copies all application tables in one transaction, and refuses to overwrite a populated PostgreSQL database. Ownership, permissions, accounts, and audit history are preserved. The backend rebuilds Neo4j from its queued graph records; `/ready` reports PostgreSQL and a ready graph after synchronization. Do not run bootstrap over migrated data, because seeding can reset demo state.

For later restarts, start the two database containers and Uvicorn; do not repeat the migration. Neo4j Browser is at `http://localhost:7474`, with the demo username `neo4j` and password `context-demo-password`. To return to the saved SQLite state, stop Uvicorn, set `DATABASE_URL=sqlite:///./context.db` and `NEO4J_URI=` in `backend/.env`, then restart. Changes made after migration remain in PostgreSQL and are not copied back automatically.

### Demo accounts

All accounts below are fictional. Their password is **`ContextDemo!2026`**.

| Username | Access | Capabilities |
|---|---|---|
| `demo.staff` | Internal | Employee APIs and context |
| `demo.manager` | Internal and Restricted | Employee APIs and context |
| `demo.external` | No source visibility | Demonstrates refusal |
| `demo.admin` | Internal and Restricted | Ingestion, ACL edits, review, reassignment |
| `demo.agent` | Internal, `DEMO-PAYMENTS` only | Context, history, evidence |
| `demo.external-agent` | No source visibility | Demonstrates agent refusal |

Use `POST /api/auth/login` with JSON `username` and `password`, then choose **Authorize** in Swagger and paste the returned bearer token. Tokens expire after 60 minutes by default. Roles and scopes are looked up in the database on every request; clients cannot grant themselves a role.

```json
{"username":"demo.staff","password":"ContextDemo!2026"}
```

Try `POST /api/knowledge/query`:

```json
{
  "question": "Why did the payment service select CockroachDB?",
  "project_id": "DEMO-PAYMENTS"
}
```

The answer cites `DEMO-D2`, explains the multi-region requirement, and keeps the later PostgreSQL suggestion unapproved. Add `"as_of":"2026-11-15T12:00:00+05:30"` and ask what was approved to retrieve the earlier PostgreSQL decision.

## Architecture

```mermaid
flowchart TD
    Excel[Participant workbook / incremental records] --> Ingest[Validation and normalization]
    Ingest --> Extract[Deterministic extraction and entity resolution]
    Extract --> PG[(PostgreSQL: records, ACLs, claims, audit, outbox)]
    PG --> Sync[Retryable graph reconciliation]
    Sync --> Neo[(Neo4j: evidence and decision relationships)]
    PG --> Permission[Authorization before retrieval]
    Permission --> Retrieval[Entity / keyword / optional vector / bounded graph retrieval]
    Neo --> Retrieval
    Retrieval --> Resolve[Authority + time + conflicts + evidence]
    Resolve --> REST[FastAPI employee and context APIs]
    REST --> MCP[Authenticated MCP stdio adapter]
    REST --> UI[React frontend integration]
    MCP --> Agent[Configured AI agent]
```

PostgreSQL is authoritative. Neo4j supplies bounded evidence neighborhoods and graph navigation; facts returned from graph IDs are rehydrated and authorized against SQL. The graph may lag ingestion, so the resolver can continue from SQL provenance while retries run. `/ready` returns 503 if configured Neo4j is unavailable or has pending records.

The REST and MCP paths share the resolver. MCP calls the authenticated REST endpoints, so it cannot use a separate permission bypass. No Redis, Kafka, Kubernetes, paid models, or external LLM is required.

### Database and graph

SQL tables include users, employees, roles, projects, project memberships, documents, messages, meetings, tasks, source records, access policies, ingestion jobs, extraction results, decisions, graph edges, graph outbox, context requests, audit logs, evaluation results, and entity corrections. Foreign keys, unique IDs, indexes, and frozen Alembic migrations are included.

Graph nodes include Project, Employee, Document, Message, Meeting, Task, Decision, Proposal, DecisionTopic, Reason, and Constraint. Relationships include `RELATED_TO`, `AUTHORED_BY`, `SUPPORTED_BY`, `ASSIGNED_TO`, `OWNED_BY`, `APPROVED_BY`, `SUPERSEDES`, `REVOKES`, `MENTIONED_IN`, `JUSTIFIED_BY`, and `CONSTRAINED_BY`. Every relationship carries its source IDs. Source assertions of supersession still pass the resolver's authority and temporal checks before affecting an answer.

Original source IDs are preserved; decision IDs are `DEC-<source_id>`. Original input is retained, including ambiguous identity references. Multiple sources supporting a statement must all be authorized; independently supporting meetings are added only when their explicit citation, topic, and selected value agree.

## Dataset rules and assumptions

The actual workbook's README and headers were inspected before implementing `backend/datasets/mapping.json`:

| Sheet | Rows | Use |
|---|---:|---|
| People | 30 | Employee IDs, names, teams, organizational roles |
| Projects | 20 | Stable IDs and project names |
| Documents | 100 | Explicit status, supersession, decision content |
| Messages | 500 | Discussions and unapproved suggestions |
| Tasks | 50 | Explicit owner, status, due date, source document |
| Meetings | 20 | Explicit confirmation and rationale excerpts |
| Practice_Queries | 14 | Evaluation only; never imported into answer logic |
| Access_Rules | 3 | External → none; Staff → Internal; Manager → Internal + Restricted |

There are **670 source records and 50 directory records**. `Contributor` in People is an organizational role, not an access-role mapping. User viewer roles are explicitly provisioned. The workbook supplies no project memberships, decision-owner field, or independent approver-authority matrix; Lore does not invent them.

Timestamps without an offset are IST, as the workbook specifies. They are stored in UTC. A date without a time means midnight IST. Historical requests require both the source timestamp and recorded timestamp to be at or before the requested instant. The participant workbook lacks a distinct recorded timestamp, so its source timestamp is used; the actual import time is stored separately. Incremental records can specify `recorded_at` to represent late-arriving knowledge.

Tasks have due dates but no creation timestamps. Lore exposes those as present-state responsibilities and excludes them from historical answers rather than treating a due date as a creation date.

### Authority, conflicts, and uncertainty

1. The official projects use `explicit_status`: a document's supplied `Approved` status establishes approval. Its author is **not** automatically its approver or decision owner.
2. Configured projects can use `explicit_approver`. The fictional payment project requires `DEMO-APPROVER`; high extraction quality alone cannot grant authority.
3. A newer approved decision supersedes an older one only through an explicit same-project, same-topic link with a valid later effective time. Suggestions cannot close an approved decision's validity period.
4. Supersession is evaluated using only accessible evidence known at the requested time. Hidden or future decisions cannot leak through an old decision's returned `valid_to`.
5. Conflicting approved values without a valid ordering remain `UNRESOLVED_CONFLICT`. Cycles are bounded and flagged. Revocation does not silently resurrect an older decision.
6. Unknown ownership, dates, approval, and rationale remain unknown. Responses use `SUPPORTED`, `PARTIALLY_SUPPORTED`, `UNRESOLVED_CONFLICT`, `INSUFFICIENT_EVIDENCE`, `ACCESS_DENIED`, or `NO_RELEVANT_CONTEXT` rather than arbitrary probability scores.

### Ingestion and corrections

```bash
cd backend
../.venv/bin/python -m scripts.import_dataset datasets/PS01_Missing_Context.xlsx
```

Importing the same workbook again produces 670 duplicates and zero new source records. A configurable mapping handles worksheet and column names; invalid fields, formula cells, bad files, unknown projects, and conflicting IDs are reported. Role policy imports replace grants for the listed roles, so tighter rules revoke old grants.

`POST /api/ingestion/records` accepts a batch of typed incremental records. For general prose outside the workbook's deterministic patterns, supply a validated `decision` object rather than expecting unrestricted language understanding. Example:

```json
{
  "records": [{
    "id": "DOC-NEW-01",
    "kind": "document",
    "project_id": "DEMO-PAYMENTS",
    "title": "Approved database decision",
    "body": "CockroachDB remains approved. Maintain multi-region replication.",
    "status": "APPROVED",
    "visibility": "Internal",
    "timestamp": "2026-11-28T10:00:00+05:30",
    "decision": {
      "topic": "database selection",
      "selected_value": "CockroachDB",
      "rationale": "Maintain multi-region replication",
      "owner_id": "DEMO-OWNER",
      "approved_by": "DEMO-APPROVER",
      "supersedes_decision_id": "DEC-DEMO-D2",
      "constraints": ["Maintain multi-region replication"]
    }
  }]
}
```

Changed content under an existing source ID is rejected. Submit a new correction record with an explicit supersession link to preserve the original record and history. ACL changes use `PATCH /api/sources/{source_id}/access` and apply immediately to every query, including historical queries. Ownership changes are separately audited. Entity review resolves an explicitly chosen ambiguous association; it never chooses among ambiguous people automatically.

Graph updates are delivered through a transactional SQL outbox and idempotent Cypher `MERGE`. Failures retain a retry state and safe error category. Generation checks prevent an older sync attempt from marking a concurrent update complete. An administrator can retry immediately with `POST /api/ingestion/retry-graph`. After changing extraction rules, run `python -m scripts.reprocess`.

## APIs and frontend integration

Interactive request and response schemas are in `/docs`, with machine-readable `/openapi.json`.

| Area | Routes |
|---|---|
| Authentication | `POST /api/auth/login`, `GET /api/auth/me` |
| Ingestion | `POST /api/ingestion/upload`, `POST /api/ingestion/records`, `GET /api/ingestion/jobs/{id}`, `POST /api/ingestion/retry-graph` |
| Graph | `GET /api/graph`, `/api/graph/entity/{id}`, `/api/projects/{id}/graph` |
| Knowledge | `GET /api/projects`, `POST /api/knowledge/query`, `GET /api/conflicts` |
| Decisions | `GET /api/decisions`, `/api/decisions/{id}`, `/{id}/history`, `/{id}/evidence` |
| Agent context | `POST /api/context/retrieve`, `GET /api/context/schema` |
| Continuity | `GET /api/ownership/orphaned`, `POST /api/ownership/reassign`, `PATCH /api/employees/{id}` |
| Review and access | `GET /api/extraction/review`, `POST /api/extraction/entity-review`, `PATCH /api/sources/{id}/access` |
| Dashboard / evaluation | `GET /api/dashboard/summary`, `GET /api/evaluation/results` |

List endpoints use `offset` and `limit`. Graph requests bound nodes, edges, depth (maximum three), and Cypher execution time. Errors use an `error` object; inaccessible and nonexistent resource IDs return the same 404 message. Schema errors do not echo submitted content.

The included React workspace authenticates through the same API and sends the account's bearer token on protected requests. The browser keeps the token in session storage; the server enforces all roles, scopes, and source permissions. No mock API or external model is needed. FastAPI serves the built assets from `FRONTEND_DIST` (default `../frontend/dist`). Without a frontend build, the root returns the backend metadata response. Default CORS origins are `localhost:3000` and `localhost:5173`; configure `CORS_ORIGINS` for another origin.

## MCP

The Python MCP SDK exposes:

- `get_organizational_context(task, project_id?, as_of?, context_limit?)`
- `get_decision_history(topic, project_id, date_from?, date_to?)`
- `get_decision_evidence(decision_id)`

The host supplies a service-account token through `CONTEXT_API_TOKEN`; identities and roles are never tool arguments. Use the login API for `demo.agent` in the local demo. Configure your compatible agent with an absolute executable and working directory:

```json
{
  "mcpServers": {
    "lore": {
      "command": "/absolute/path/to/Lore/.venv/bin/python",
      "args": ["-m", "app.mcp_server"],
      "cwd": "/absolute/path/to/Lore/backend",
      "env": {
        "CONTEXT_API_URL": "http://127.0.0.1:8000",
        "CONTEXT_API_TOKEN": "<expiring service-account bearer token>"
      }
    }
  }
}
```

Hosts without a `cwd` setting can set `PYTHONPATH` to the absolute backend directory. With Docker, the same stdio server runs via `docker compose exec -T -e CONTEXT_API_TOKEN backend python -m app.mcp_server` after exporting a token in the host shell; the API URL defaults to localhost inside that container.

Agents must be configured to call these tools before acting. MCP does not automatically inject context into every agent. Packets include evidence, constraints, conflict status, uncertainty, a hard serialized-size bound, and an explicit marker that retrieved text is untrusted data. Oversized packets drop whole decision/evidence units and report truncation; they do not fabricate shortened citations.

Run the real integration client:

```bash
cd backend
../.venv/bin/python -m scripts.test_mcp_client --api http://127.0.0.1:8000
```

It initializes an actual MCP session, lists tools, and calls all three tools over stdio against the authenticated API.

## Tests, evaluation, and demo

```bash
cd backend
../.venv/bin/pytest -q
../.venv/bin/python -m scripts.evaluate --mcp-url http://127.0.0.1:8000
../.venv/bin/python -m scripts.live_demo
```

Use `--continuity` with `live_demo` to mark the fictional owner inactive and reassign the decision. This changes demo state and records an audit event. The default seeded demo is already at its final stage; the script demonstrates idempotent re-ingestion and the historical views of earlier stages.

Public practice labels are manually reviewed expectations in `tests/fixtures/practice_labels.json`, isolated from application logic. No confidential jury files were accessed. Evaluation measures exact selected values, selected-decision evidence IDs, rationale, refusal, historical cases, independent synthetic conflict scenarios, latency, and real MCP tool calls. Raw measured results and environment limitations are recorded in [the evaluation notes](docs/EVALUATION.md).

To run live adapter tests against Compose:

```bash
docker compose exec -T -e CONTEXT_DATABASE_INTEGRATION=1 backend pytest tests/test_databases.py -q
docker compose exec -T -e CONTEXT_LIVE_URL=http://localhost:8000 backend pytest tests/test_mcp.py -q
```

The test suite also covers inaccessible graph paths, future validity leakage, late-recorded events, unauthorized approvers, revocation, cycles, ambiguous identities, ACL changes, idempotency, ownership continuity, graph retry failures, and concurrent sync generations.

Browser tests use the running backend and its seeded accounts and dataset:

```bash
cd frontend
npx playwright install chromium
npm run test:e2e
```

They verify current and historical answers, permission changes between accounts, decision evidence, graph navigation, agent constraints, idempotent workbook upload, session restoration, and mobile layout. Set `LORE_URL` to test another local deployment. CI also builds the frontend and runs these flows against a fresh backend.

An optional real-agent comparison harness is provided:

```bash
cd backend
# Export CONTEXT_API_TOKEN first. The command must start a fresh real agent session.
../.venv/bin/python -m scripts.compare_agent --command '/path/to/agent --fresh-session'
```

It captures actual stdout for the same task with and without context. No fabricated agent replies are supplied. This comparison has not been run in the current environment.

## Security and limitations

Passwords use Argon2. JWTs require issuer, audience, subject, issue time, expiry, and token ID. Inactive users and inactive employee identities cannot authenticate. Agent scopes and project restrictions are combined with role and record permissions. All SQL/Cypher values are parameterized; public APIs expose no arbitrary query execution. Upload sizes and expanded workbook sizes are bounded, formula cells are rejected, and common secret formats are redacted in outputs. Confidential query bodies and tokens are not stored in audit records.

Production settings require `ENVIRONMENT=production`, `DEMO_MODE=false`, PostgreSQL, Neo4j, and a unique JWT secret of at least 32 characters. Previously seeded demo accounts are rejected in production. Import policies first, then provision real accounts using `python -m scripts.create_user <username> --viewer-role <role>`; add `--admin` or `--agent --project <id>` as appropriate. Passwords are read through a non-echoing prompt. Put a TLS reverse proxy in front of the API for an external deployment. The current login limiter is per process, not distributed.

Known boundaries:

- Workbook decision extraction uses deterministic patterns for the supplied dataset and typed incremental records. Slack and GitHub answers can use a separately configured local model.
- Optional Sentence Transformers support uses a pre-cached local 384-dimensional model. Install `requirements-embeddings.txt`, cache the configured model, and enable `EMBEDDINGS_ENABLED`; unavailable models fall back to keyword and metadata matching. Semantic retrieval was not benchmarked in this run.
- Graph synchronization is eventual. PostgreSQL and Neo4j cannot share one transaction. The outbox, retries, readiness signal, and reauthorization make this explicit.
- Current ACLs govern historical access. Identity activity is a current operational state; historical employee activity is not reconstructed. Ownership changes do preserve the prior owner through the audit trail.
- There is no multi-tenant isolation, enterprise identity provider, live Slack/email sync, or automatic assignment of new owners.
- Docker was unavailable locally, but the full Compose build, PostgreSQL/pgvector and Neo4j integration test, and MCP transport test passed in [GitHub Actions](https://github.com/alokkumardalei-wq/Lore/actions/runs/46125499683). See the evaluation notes for the exact validated revision and local measurements.
- The with/without real-agent comparison remains unmeasured. The testing workspace exposes the main workflows; advanced extraction review and ACL editing remain available through `/docs`.

## References and disclosure

Architectural references: [Company Brain](https://github.com/Kaizer-1/Company-Brain) for source-linked graph memory and [Cortex](https://github.com/askmy-stack/cortex) for agent context through MCP. Their READMEs informed the architecture; their implementations were not copied. The original engineering here is the deterministic, permission-aware context resolution pipeline and its integration with the actual participant schema.

Dependencies include FastAPI, SQLAlchemy, Alembic, PostgreSQL/pgvector, Neo4j, Pydantic, Pandas, OpenPyXL, PyJWT, pwdlib/Argon2, the [Python MCP SDK](https://github.com/modelcontextprotocol/python-sdk/tree/v1.x), Pytest, and optional Sentence Transformers. Dependency versions are listed in the requirements files. [SQLAlchemy](https://docs.sqlalchemy.org/en/20/orm/quickstart.html) and [Neo4j driver documentation](https://neo4j.com/docs/python-manual/current/query-simple/) informed adapter usage.

Implementation and documentation were assisted by OpenAI Codex. Human team members should record their actual roles and contributions for submission; no contribution claims have been invented.
