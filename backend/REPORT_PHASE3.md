# Phase 3: patient screening reports

Phase 3 builds each report from the stored prediction and the deterministic Phase 1 interpretation. Gemini is limited to brief, source-cited general education from approved Phase 2 chunks. The model grade, five stored class scores, severity explanation, review priority, and next step are assembled by the backend and are never generated or changed by Gemini.

Reports are directly linked to both the patient and the prediction. The existing unique prediction constraint and a PostgreSQL advisory lock make generation idempotent: repeating the request returns the saved report version. Previous versions are retained. A report is saved before PDF rendering; if PDF rendering fails, the report remains stored and the API returns `503` for the PDF operation so it can be retried.

## Configuration and install

Set `GOOGLE_API_KEY` only in the backend environment. The default report model is `gemini-3.8-flash`; override it with `GEMINI_REPORT_MODEL` if needed. `GEMINI_REPORT_TIMEOUT_MS`, `REPORT_STORAGE_DIR`, and `REPORT_MAX_RETRIEVED_SOURCES` are also configurable through the root `.env` or server environment. Do not copy these credentials into the frontend.

Install the Phase 2 and Phase 3 supplemental packages in the backend Python environment, alongside the project's existing FastAPI, SQLAlchemy, PostgreSQL, and authentication dependencies:

```powershell
python -m pip install -r backend/requirements-knowledge.txt -r backend/requirements-reports.txt
```

This repository does not contain a complete backend requirements lock file. The supplemental requirements add the official Google GenAI SDK 2.x and ReportLab.

## Migration and server

The new migration `c7910ef14a22` adds `reports.patient_id`. It backfills existing report rows through their prediction and retinal image, then applies a foreign key and index. Existing report versions, citations, and PDF paths remain intact.

Run from the repository root after configuring PostgreSQL and applying the earlier project migrations:

```powershell
alembic upgrade head
python -m uvicorn backend.app.main:app --reload
```

This migration was not applied in the implementation environment because no database connection is configured.

## Try it in Swagger

1. Open `http://127.0.0.1:8000/docs` and authenticate as a patient using **Authorize**.
2. Upload an image and generate its prediction using the existing `/images` and `/predictions` endpoints.
3. For Gemini educational content, an admin must first upload and approve medical references through `/knowledge/upload` and `/knowledge/{document_id}/approve`. If no approved relevant chunks are available, the report uses only the deterministic interpretation and clearly says no references were retrieved.
4. Copy the prediction ID and call `POST /reports/generate/{prediction_id}`. It takes no request body.
5. View report history with `GET /reports/my-reports`, retrieve a report with `GET /reports/{report_id}`, and download its PDF with `GET /reports/{report_id}/pdf`.

All report endpoints require authentication and patient role. Report and PDF retrieval verify patient ownership server-side. Doctors and admins cannot use patient report endpoints.

## Tests

```powershell
python -m unittest discover -s backend/tests -v
python -m compileall -q backend/app backend/migrations/versions
```

Gemini is mocked in tests. API/database/PDF tests skip when the backend dependencies are absent; a live API key and paid Gemini call are not required for the test suite.
