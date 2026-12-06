# FastAPI integration map

The frontend uses one authenticated Axios client configured by `VITE_API_BASE_URL`. All user and clinical records shown in private workspaces come from FastAPI. No demo identity, fabricated patient record, prediction, report, or notification is used.

## Connected endpoints

| Operation | Method and path | Authorization and behavior |
| --- | --- | --- |
| Register patient | `POST /auth/register` | Public; sends `full_name`, `email`, `password`; server creates PATIENT. |
| Login | `POST /auth/login` | Public; gets Bearer access token. |
| Restore/current user | `GET /auth/me` | Bearer token; backend returns current user and role. |
| Patient profile | `GET /patients/me`, `PATCH /patients/me` | Patient bearer; update supports date of birth and gender. |
| Upload image | `POST /images/upload` | Patient bearer; multipart file and eye side. Backend validates JPEG/PNG and 10 MB limit. |
| List images | `GET /images/my-images?skip&limit` | Patient bearer; scoped to current patient. |
| Original image | `GET /images/{image_id}/file` | Patient bearer; backend checks ownership. |
| Create prediction | `POST /predictions/{image_id}` | Patient bearer and image ownership; runs backend model inference. |
| Prediction history/detail | `GET /predictions/my-predictions?skip&limit`, `GET /predictions/{prediction_id}` | Patient bearer; backend scopes access to owner. |
| Generate/retrieve Grad-CAM | `POST /predictions/{prediction_id}/gradcam`, `GET /predictions/{prediction_id}/gradcam` | Patient bearer; backend checks ownership and serves actual generated PNG. |
| Generate patient report | `POST /reports/generate/{prediction_id}` | Patient bearer; backend creates report using stored prediction and Phase 3 service. |
| Report history/detail | `GET /reports/my-reports?offset&limit`, `GET /reports/{report_id}` | Patient bearer; backend scopes reports to current patient. |
| Download report PDF | `GET /reports/{report_id}/pdf` | Patient bearer; returns generated PDF blob. |
| Doctor review queue/detail | `GET /doctor/reviews`, `GET /doctor/reviews/{prediction_id}` | DOCTOR bearer plus an active admin-managed doctor/patient access grant. Supports review status, grade, priority, date and pagination filters. |
| Doctor image/Grad-CAM | `GET /doctor/reviews/{prediction_id}/image`, `GET /doctor/reviews/{prediction_id}/gradcam` | DOCTOR bearer plus current grant; server checks ownership/grant and storage path for each file request. |
| Submit doctor review | `POST /doctor/reviews/{prediction_id}/reviews` | DOCTOR bearer plus active grant; appends review event with separate assessed grade, private notes and optional patient-visible summary. |
| Doctor-approved care plan | `POST /doctor/reviews/{prediction_id}/care-plans` | DOCTOR bearer plus active grant; appends an approved non-prescription plan. |
| Patient-visible review summaries/care plans | `GET /patients/me/reviews`, `GET /patients/me/care-plans` | PATIENT bearer; scoped to the current patient profile. Private doctor notes are excluded. |
| Admin doctor/patient access | `GET /clinical-access/options`, `GET /clinical-access/grants`, `POST /clinical-access/grants`, `DELETE /clinical-access/grants/{grant_id}` | ADMIN bearer; grant/revoke operations keep an audit trail. |
| Service/database health | `GET /health` | Public health check; only reports API and database status. |
| List knowledge documents | `GET /knowledge?offset&limit` | ADMIN bearer only. |
| Upload/process knowledge document | `POST /knowledge/upload` | ADMIN bearer only; multipart PDF/DOCX/TXT with source metadata. |
| Approve/reprocess/archive knowledge | `POST /knowledge/{id}/approve`, `POST /knowledge/{id}/reprocess`, `DELETE /knowledge/{id}` | ADMIN bearer only; backend validates processing/approval state. |

The upload flow waits for upload confirmation before requesting prediction, and requests Grad-CAM only after a prediction response. If prediction fails after upload, the actual uploaded image remains in history as pending and the UI reports that inference failed. Prediction scores are displayed as model scores, not clinically validated confidence.

## Backend capabilities still unavailable

| Feature | Why unavailable |
| --- | --- |
| Standalone doctor patient directory | No directory endpoint exists. Doctors see assigned patients through their screening review queue only. |
| Admin user management, activity/audit feed, and model metrics | No corresponding admin endpoints exist. The system overview uses `/health` only. |
| Notifications and mark-read | No notification endpoints exist. |
| Patient recommendation/education endpoint | Reports can include backend-generated education; there is no standalone recommendation endpoint. |
| Electronic prescriptions/medication orders | No prescription or medication-order infrastructure exists. Care plans are doctor-authored follow-up documentation only; AI cannot issue prescriptions. |
| Password recovery/change | No reset or change-password endpoints exist. |
| Browser-side AI record Q&A | Current record Q&A only answers limited facts from the authenticated patient’s screening data. There is no patient-scoped Gemini Q&A endpoint. |

Unavailable pages explain the missing server capability and do not substitute local data. Admin knowledge operations are protected again by backend ADMIN checks; frontend role guards are only a navigation convenience.

## Session, errors, and deployment

- Tokens are stored in `sessionStorage` and sent with `Authorization: Bearer ...`. No password is stored. The backend has no logout route; sign out clears the client token.
- A 401 clears the token and current query data. 403 and validation errors are shown as request errors. Timeouts/network errors do not trigger demo fallback.
- Development uses Vite proxy routes. A separate deployment origin needs backend CORS configuration; no API routes or CORS behavior were changed for this frontend integration.
- Gemini credentials remain backend-only and must never be exposed through Vite environment variables.
