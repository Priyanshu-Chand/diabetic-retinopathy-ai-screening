# RetinaCare frontend

JavaScript-only React and Vite application for the RetinaCare diabetic retinopathy screening research prototype. Patient data, prediction results, reports, and knowledge documents are loaded from FastAPI; the frontend has no demo account or synthetic patient records.

## Run the backend

From the repository root, configure PostgreSQL, JWT, AI model, Gemini, and knowledge ingestion settings following the root `.env.example` and the backend phase documentation. Then start FastAPI:

```powershell
python -m uvicorn backend.app.main:app --reload --host 127.0.0.1 --port 8000
```

FastAPI docs are available at `http://127.0.0.1:8000/docs` while the service is running. The backend database must be migrated and configured before authentication, records, reports, or knowledge management work. Image prediction additionally requires the configured checkpoint and inference dependencies.

## Run the frontend

```powershell
cd frontend
npm install
if (!(Test-Path .env.local)) { Copy-Item .env.example .env.local }
npm run dev
```

Open the local URL printed by Vite. Create a patient account through the registration page, or sign in with a doctor/admin account provisioned by the backend. Registration always creates a patient account; the frontend does not provide role elevation or sample credentials.

Build and preview:

```powershell
npm run build
npm run preview
```

## API configuration

Set `VITE_API_BASE_URL` in `frontend/.env.local` to the FastAPI origin when needed. Leave it blank for local development: Vite proxies `/auth`, `/patients`, `/images`, `/predictions`, `/reports`, `/knowledge`, `/doctor`, `/clinical-access`, and `/health` to `http://localhost:8000`. For a separate production origin, configure backend CORS and set the public API origin. Never place database, JWT, or Gemini secrets in a `VITE_*` variable.

The JWT is kept in `sessionStorage`, sent as a Bearer token, and cleared on sign out or a 401 response. The backend has no logout endpoint; sign out clears the browser session token. Backend authorization and ownership checks remain authoritative.

## Connected functionality

- Patient registration/login, current user, patient profile read/update.
- Authenticated retinal image upload, image listing, and private source image retrieval.
- EfficientNet prediction request, actual five-class score display, prediction history/detail, review status, and private Grad-CAM retrieval.
- Patient report generation, report history/detail, retrieved references and PDF download.
- Admin system health, medical knowledge document upload/processing, list, approval, reprocessing, and archive.
- Patient record-fact Q&A from that account’s screening API data; this is not a Gemini assistant or medical advice endpoint.

See [src/services/API_ENDPOINTS.md](src/services/API_ENDPOINTS.md) for the endpoint mapping and features the current backend does not expose.

## Current limitations

- Doctor review queue, screening detail, images/Grad-CAM, review history, doctor-assessed grades, and doctor-approved care plans use the Phase 5 endpoints. Doctors only see records explicitly assigned by an admin.
- The standalone doctor patient directory remains unavailable; patient screening access is through assigned review records.
- Admin user management, audit history, and model metrics are unavailable. `/health` only reports service/database reachability.
- Notifications, password recovery/change, and electronic prescriptions are unavailable. Care plans are doctor-authored non-prescription records; the AI cannot issue treatment orders.
- AI reports are created by the backend. Report generation may take time while Gemini and knowledge retrieval run.
- The patient report and knowledge APIs require their Phase 2/3 dependencies, database migrations, and configuration to be installed and applied.
- Doctor workflows require migration `d93f7a4c1e2b`, existing doctor/admin accounts, and admin-created doctor/patient access grants. The backend repository has no self-service doctor provisioning endpoint.
- Results are research-only; scores are not clinically calibrated, Grad-CAM does not confirm lesions, and reports are not diagnoses or prescriptions.

## Verification

Run `npm run build` from this directory. To verify live integration, follow the Swagger walkthrough in [../backend/PHASE5_CLINICAL_WORKFLOW.md](../backend/PHASE5_CLINICAL_WORKFLOW.md), then repeat the patient/doctor/admin flows in the frontend. A successful frontend build does not replace these live backend checks.
