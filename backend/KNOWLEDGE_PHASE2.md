# Backend Phase 2: medical knowledge ingestion

This phase adds admin-managed PDF, DOCX, and UTF-8 TXT ingestion, versioned Gemini embeddings, and PostgreSQL pgvector retrieval. Every new or reprocessed source starts as `UNVERIFIED`. Only an administrator can approve it, and retrieval uses only approved, active, processed documents. Archived documents and old ingestion versions are retained.

## Configuration

Keep credentials in the backend's root `.env` file or server environment. Merge the Phase 2 keys from the repository `.env.example` into an existing `.env`; do not put `GOOGLE_API_KEY` in the frontend. The selected model is `gemini-embedding-2` with 384 output dimensions to match the existing `Vector(384)` column. Gemini Embedding 2 supports reduced output dimensions, though Google recommends larger dimensions for higher quality. Changing the dimension requires a coordinated PostgreSQL schema migration and a complete re-embedding strategy.

Install the supplemental packages in the environment used for the backend, in addition to the backend runtime packages already required by this repository:

```powershell
python -m pip install -r backend/requirements-knowledge.txt
```

Install the existing backend runtime dependencies separately if they are not already installed. This repository currently has no complete backend requirements or lock file.

## Database and server

The migrations add pgvector extension setup, document approval metadata, and versioned chunk uniqueness without deleting existing rows. Apply them from the repository root after configuring PostgreSQL and confirming the database role can create the extension:

```powershell
alembic upgrade head
python -m uvicorn backend.app.main:app --reload
```

The migration has not been applied by this implementation session because no database connection is configured. Open `/docs` on the running API to inspect the routes.

## Admin routes

- `POST /knowledge/upload` — multipart upload plus source metadata; extraction and embedding run synchronously.
- `GET /knowledge` and `GET /knowledge/{document_id}` — list and inspect documents (private paths are omitted).
- `POST /knowledge/{document_id}/approve` — approve a successfully processed source.
- `POST /knowledge/{document_id}/reprocess` — create a new ingestion version, which requires approval again.
- `DELETE /knowledge/{document_id}` — archive without removing source files or embedding history.
- `POST /knowledge/search` — search approved sources and return matching text with citation metadata.

All routes require a signed-in `ADMIN` user. Search returns `NO_RESULTS` with an empty result list when no passage meets the configured similarity threshold. The returned text is source material, not a clinical diagnosis or prescription.

## Checks

```powershell
python -m unittest discover -s backend/tests -v
python -m compileall -q backend/app backend/migrations/versions
```

PostgreSQL retrieval and authenticated API integration checks need the runtime packages and a test database with the migrations applied. Gemini calls in tests should be mocked; no test requires a live Google API call.
