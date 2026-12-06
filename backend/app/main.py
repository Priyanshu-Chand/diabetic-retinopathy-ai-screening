
from fastapi import FastAPI
from fastapi.responses import JSONResponse
from sqlalchemy import text

from backend.app.database.connection import engine

from backend.app.routes.auth import router as auth_router
from backend.app.routes.patients import router as patients_router
from backend.app.routes.images import router as images_router
from backend.app.routes.predictions import router as predictions_router
from backend.app.routes.knowledge import router as knowledge_router
from backend.app.routes.reports import router as reports_router
from backend.app.routes.doctor_reviews import router as doctor_reviews_router
from backend.app.routes.clinical_access import router as clinical_access_router


app = FastAPI(
    title="Diabetic Retinopathy AI Screening API",
    description=(
        "Research prototype for diabetic retinopathy "
        "screening and report generation."
    ),
    version="1.0.0"
)


# Register API routers
app.include_router(auth_router)
app.include_router(patients_router)
app.include_router(images_router)
app.include_router(predictions_router)
app.include_router(knowledge_router)
app.include_router(reports_router)
app.include_router(doctor_reviews_router)
app.include_router(clinical_access_router)


@app.get("/")
def root():
    return {
        "message": "Diabetic Retinopathy AI Screening API",
        "status": "running"
    }


@app.get("/health")
def health_check():
    try:
        with engine.connect() as connection:
            connection.execute(text("SELECT 1"))

        return {
            "status": "healthy",
            "application": "available",
            "database": "connected"
        }

    except Exception:
        return JSONResponse(
            status_code=503,
            content={
                "status": "degraded",
                "application": "available",
                "database": "unavailable",
            },
        )
