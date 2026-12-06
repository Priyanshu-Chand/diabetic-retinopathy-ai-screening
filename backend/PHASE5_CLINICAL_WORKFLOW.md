# Phase 5: doctor review and clinical workflow

This phase adds an explicitly assigned doctor workflow around stored prediction records. AI prediction grade, class scores, model version, and original screening records are not edited by the review workflow.

## Database migration

Apply from the repository root after the existing Phase 1–3 migrations and PostgreSQL are configured:

```powershell
alembic upgrade head
```

Revision `d93f7a4c1e2b` creates:

- `doctor_patient_access`: administrator-granted doctor/patient access, grant reason, grant actor/time and revoke actor/time. A partial unique index allows one active grant while retaining revoked history.
- `doctor_reviews`: append-only review events with doctor identity, review status, separately assessed grade, private notes, optional patient-visible summary, and timestamp.
- `doctor_care_plans`: doctor-approved assessment, follow-up recommendation, general care instructions, optional follow-up date, doctor identity, and approval timestamp. There are no medication, dosage, injection, or prescription fields.

The migration backfills a legacy review into `doctor_reviews` when the old prediction review fields identify a reviewing doctor. Existing prediction review columns remain as a latest-review index; model grade and scores are not updated. Downgrading drops the three Phase 5 tables and their history, so back up the database before any downgrade.

## Authorization policy

Doctor accounts must already be provisioned with role `DOCTOR`; patient registration remains patient-only. An `ADMIN` grants access to a doctor/patient pair through `/clinical-access`. Revocation is retained as an audit event and immediately removes that doctor’s access to queue/detail/image/Grad-CAM/review/care-plan routes. Unknown or unassigned screening IDs return 404 to avoid revealing whether another patient’s record exists.

The doctor queue includes only assigned patients and completed/failed predictions. Priority is the existing deterministic workflow mapping from model grade; it is not a calibrated clinical urgency score. Queue queries support status, grade, priority, date range, and pagination.

Private doctor review notes are available only from doctor review detail/history APIs. Patient prediction responses no longer include the legacy `review_notes` field. Patients receive only an explicitly entered `patient_visible_summary`, the reviewed grade/status, and doctor-approved care plans for their own patient profile.

## API routes

### Admin access administration

- `GET /clinical-access/options` — active doctor accounts and patient references.
- `GET /clinical-access/grants?include_revoked=false` — active grants by default; include revoked grants for audit review.
- `POST /clinical-access/grants` — grant a doctor access to a patient with a required reason.
- `DELETE /clinical-access/grants/{grant_id}` — revoke access; keeps the grant row and revocation metadata.

### Doctor workflow

- `GET /doctor/reviews` — assigned queue; optional `review_status`, `grade`, `priority`, `date_from`, `date_to`, `skip`, `limit` filters.
- `GET /doctor/reviews/{prediction_id}` — assigned screening details, deterministic interpretation, model scores/version, linked report summary, immutable review history, and care plans.
- `GET /doctor/reviews/{prediction_id}/image` and `GET /doctor/reviews/{prediction_id}/gradcam` — authenticated file delivery after a fresh assignment check and storage-path validation.
- `POST /doctor/reviews/{prediction_id}/reviews` — append an `IN_REVIEW` or `REVIEWED` event. A `REVIEWED` event requires notes; `doctor_assessed_grade` is optional and separate from `predicted_grade`; `patient_visible_summary` is optional.
- `POST /doctor/reviews/{prediction_id}/care-plans` — create and approve a doctor-authored care plan for the assigned patient/screening.

### Patient workflow

- `GET /patients/me/reviews` — current patient’s doctor review status, separately assessed grade, and only the explicitly patient-visible summary. Private doctor notes are excluded.
- `GET /patients/me/care-plans` — only care plans owned by the authenticated patient profile.

There is no prescription endpoint, medication order schema, or AI prescription workflow. Care plans are not prescriptions. Notifications remain unavailable.

## Swagger walkthrough

1. Start FastAPI after applying the migration, then open `http://127.0.0.1:8000/docs`.
2. Sign in with an existing administrator account using `POST /auth/login`, copy the bearer token into **Authorize**, then call `GET /clinical-access/options`.
3. Grant access with `POST /clinical-access/grants`, using a doctor ID, patient ID, and reason from the options response.
4. Sign in with that doctor account and authorize again. Call `GET /doctor/reviews`; filter/paginate only the assigned screenings.
5. Open one returned prediction using `GET /doctor/reviews/{prediction_id}`. Retrieve the original image/Grad-CAM using the returned links.
6. Submit a review. Example:

```json
{
  "review_status": "REVIEWED",
  "doctor_assessed_grade": 2,
  "review_notes": "Enter the clinician's own assessment.",
  "patient_visible_summary": "Optional summary approved for patient display."
}
```

7. Optionally create `/doctor/reviews/{prediction_id}/care-plans` with assessment, follow-up recommendation, general instructions and an optional date. This API does not accept prescription fields.
8. Sign in as the patient and call `/patients/me/reviews` and `/patients/me/care-plans`. Confirm private review notes do not appear and other patients’ records remain inaccessible.
9. Revoke the access grant as admin and confirm the doctor’s record detail and file endpoints now return 404.

## Checks

```powershell
python -m unittest discover -s backend/tests -v
python -m compileall -q backend/app backend/migrations/versions
cd frontend
npm run build
```

API/database authorization tests require the backend runtime dependencies and a migrated PostgreSQL test database. The added focused tests skip if FastAPI/SQLAlchemy dependencies are absent. Live inference, image access, report retrieval and database migration should be checked against the configured service, not simulated in production.
