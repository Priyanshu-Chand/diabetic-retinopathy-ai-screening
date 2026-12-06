# RetinaCare PostgreSQL setup (Windows)

This initializes the existing PostgreSQL schema through Alembic. It does not use `create_all`, insert demo records, reset tables, or change the root `.env`. The initializer creates the configured app role/database only when absent, enables the required extension, and applies migrations forward to the current head. Review and back up any existing database before using it.

## What the project schema contains

The current SQLAlchemy metadata contains eleven tables:

| Table | Purpose and key relationships |
| --- | --- |
| `users` | Patient, doctor, and admin identities; unique email and role check constraint. |
| `patients` | Patient profile; one-to-one with `users`. |
| `retinal_images` | Uploaded image metadata; belongs to a patient and optionally references its uploader. |
| `predictions` | Five-class inference output and review state; belongs to an image and optionally references requester/reviewer users. |
| `reports` | One report per prediction, linked to its patient and optional creator. |
| `report_versions` | Versioned AI/doctor-edited report content; child of a report, optional creator. |
| `knowledge_documents` | Ingested medical source metadata and ingestion status. |
| `document_embeddings` | Text chunks and `vector(384)` embeddings; child of a knowledge document, unique per document/version/chunk. |
| `doctor_patient_access` | Admin-granted doctor access to patients; partial unique index permits one active grant per pair. |
| `doctor_reviews` | Append-only doctor review history; references a prediction and doctor user. |
| `doctor_care_plans` | Doctor-approved care plan; references patient, prediction, and doctor. |

The model currently uses `varchar` columns plus check constraints for role/status values; it does not define PostgreSQL enum types. The only required extension is **pgvector**, named `vector`. The embedding type and configured dimension are 384. Image files and generated PDF/document files remain in configured storage directories; the database stores their paths/metadata.

The migration graph is a single linear chain from `195240a4834f` to current head `d93f7a4c1e2b`. Migration `a842d09e6b31` adds `document_embeddings.ingestion_version` (existing rows become version 1) and the version-aware unique key that matches the ORM. Do not edit an already-applied migration; apply future corrections as forward migrations.

## 1. Prepare Python

From the repository root in PowerShell:

```powershell
if (-not (Test-Path ".venv\Scripts\python.exe")) { py -3.11 -m venv .venv }
\.venv\Scripts\Activate.ps1
python -m pip check
```

The command preserves an existing `.venv`. If dependencies need installation, use `python -m pip install -r backend\requirements.txt` from the root. The initialization scripts require the project dependencies already installed.

## 2. Configure the local `.env`

The root `.env.example` now lists the settings. Do **not** overwrite an existing `.env`; edit it locally and replace the database placeholders:

- `POSTGRES_HOST`, `POSTGRES_PORT`, `POSTGRES_USER`, `POSTGRES_PASSWORD`, `POSTGRES_DB`: app connection and target database. Choose a dedicated app role and a strong local password.
- `POSTGRES_ADMIN_HOST`, `POSTGRES_ADMIN_PORT`, `POSTGRES_ADMIN_USER`, `POSTGRES_ADMIN_PASSWORD`: administrator connection used only by the setup utility to create the app role/database and enable pgvector. Or set `POSTGRES_ADMIN_URL` and leave discrete admin values unused.
- `DATABASE_URL`: runtime URL used by FastAPI. Use driver `postgresql+psycopg`. URL-encode reserved characters in this URL's password (for example `@` as `%40`, `/` as `%2F`). The setup script can build its connection URL from the discrete `POSTGRES_*` settings without URL encoding the password.
- `JWT_SECRET_KEY`: generate locally using `python -c "import secrets; print(secrets.token_urlsafe(48))"`; keep it private and at least 32 characters.
- `GOOGLE_API_KEY`: optional for ordinary startup; required for Gemini embedding/report operations.
- `GEMINI_EMBEDDING_DIMENSION`: keep at `384` unless a reviewed migration changes the vector type.

Do not paste credentials into chat or commit `.env`. The scripts do not print URLs, passwords, JWT secrets, or API keys. If using a password containing `#` or whitespace in `.env`, quote it using dotenv syntax; if using it in `DATABASE_URL`, URL-encode it.

## 3. Install the PostgreSQL 18 pgvector server extension

The Python `pgvector` dependency is only the client adapter. PostgreSQL must also have matching server-side pgvector extension files. The machine audit found the PostgreSQL service reachable, but `vector.control`/`vector.dll` were absent and admin authentication was unavailable; therefore extension readiness and database creation have not been claimed.

For a local PostgreSQL 18 Windows installation, the [official pgvector Windows instructions](https://github.com/pgvector/pgvector#installation) use Visual Studio C++ tools and `nmake`. Run **x64 Native Tools Command Prompt for VS as Administrator** (not ordinary PowerShell), then:

```bat
set "PGROOT=C:\Program Files\PostgreSQL\18"
cd %TEMP%
git clone --branch v0.8.7 https://github.com/pgvector/pgvector.git
cd pgvector
nmake /F Makefile.win
nmake /F Makefile.win install
```

Use the directory where your PostgreSQL 18 server is installed if it differs. This builds/installs extension files for that PostgreSQL installation. If compilation reports a missing `postgres.h`, check `PGROOT`; if architecture errors occur, use x64 tools. Restart the PostgreSQL Windows service if required by your installation. Then initialize using the script below; it checks `pg_available_extensions` and stops if `vector` cannot be enabled.

## 4. Initialize the database

From repository root, after `.env` is configured and pgvector is installed:

```powershell
\.venv\Scripts\python.exe -m backend.scripts.setup_database
```

Expected safe behavior:

1. Check admin connectivity, PostgreSQL version, and pgvector availability.
2. Create the app role and database only if absent (existing role settings are not changed; an existing database must already be owned by the configured app role).
3. Enable `vector` in the target database if missing.
4. Stop if it finds pre-existing public tables without an Alembic version ledger, rather than guessing whether they should be adopted.
5. Run `alembic upgrade head`, then verify the schema against all imported ORM models.

Migrations are forward-only in this workflow. Do not use `alembic downgrade`, `DROP DATABASE`, `DROP TABLE`, or `create_all` as setup steps.

## 5. Verify database readiness

```powershell
\.venv\Scripts\python.exe -m backend.scripts.verify_database
```

The verifier is read-only. It checks connection/database name, source and applied Alembic head, all model tables and columns, nullability, foreign keys, check/unique constraints, indexes, pgvector installation, and `document_embeddings.embedding` type/dimension. A non-zero exit means at least one check failed; resolve the reported schema/configuration issue before starting the complete application.

For a separate migration status view:

```powershell
\.venv\Scripts\python.exe -m alembic current
\.venv\Scripts\python.exe -m alembic heads
```

## 6. Start FastAPI

After verification reports ready:

```powershell
\.venv\Scripts\python.exe -m uvicorn backend.app.main:app --reload --host 127.0.0.1 --port 8000
```

In another PowerShell window:

```powershell
Invoke-RestMethod http://127.0.0.1:8000/health
```

The health response reports application and database states separately. Gemini operations still require a valid Google API key, and model prediction still requires the actual trained checkpoint at `checkpoints/efficientnet_b0_v2_best.pth` (or `MODEL_CHECKPOINT_PATH`). This database setup does not create fake patients or screening records.

## Common errors

- **Connection refused / timeout:** check the PostgreSQL Windows service, host, and port (`Get-Service *postgres*`; `pg_isready -h 127.0.0.1 -p 5432`).
- **Password authentication failed:** correct the locally configured admin/app password in `.env`; do not send it in chat. Existing roles are never silently given a new password.
- **`vector` not available:** install pgvector built for the same PostgreSQL major version and installation directory, then rerun setup. Do not remove the embedding migration or bypass the extension check.
- **Database exists with another owner:** verify the configured target DB/role. Setup intentionally does not change an existing database's owner.
- **Tables exist without `alembic_version`:** setup stops to protect potentially valuable tables. Take a backup and inspect the schema/migration history; do not drop or stamp it blindly.
- **Migration command reports missing relation/constraint:** stop and preserve the database. The script does not reset schema; investigate the exact existing Alembic version and data before a corrective migration.
- **Schema verifier reports mismatch:** it compares against current ORM metadata and current Alembic head. Apply reviewed forward migrations; do not use `create_all` to patch around Alembic.

## Tests

Database utility unit tests do not require credentials or PostgreSQL:

```powershell
\.venv\Scripts\python.exe -m unittest backend.tests.test_database_setup_scripts -v
```

Run the backend suite and repository checks from the root:

```powershell
\.venv\Scripts\python.exe -m unittest discover -s backend\tests -v
\.venv\Scripts\python.exe -m pip check
git diff --check
```
