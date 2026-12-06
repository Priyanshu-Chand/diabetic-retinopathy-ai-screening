"""Deterministic, research-only interpretation for five-class DR outputs.

This module does not infer grades, inspect images, estimate uncertainty, or
provide diagnoses or treatment. It maps a grade already returned by the ML
model to approved educational text and a documented human-review priority.
"""

from collections.abc import Mapping
from typing import Any
from uuid import UUID


GRADE_INTERPRETATIONS: dict[int, dict[str, str]] = {
    0: {
        "severity_label": "No DR detected by the model",
        "patient_friendly_explanation": (
            "The AI model did not detect features sufficient to classify this "
            "retinal image as diabetic retinopathy."
        ),
        "clinical_summary": (
            "The model returned Grade 0 (No DR). This does not prove that the "
            "eye is completely healthy or rule out other eye disease. This is "
            "a research screening output, not a confirmed diagnosis."
        ),
        "recommended_next_step": (
            "Continue routine diabetic eye examinations and diabetes "
            "management. Consult an eye specialist if symptoms or concerns "
            "are present."
        ),
    },
    1: {
        "severity_label": "Mild NPDR model category",
        "patient_friendly_explanation": (
            "The AI model classified this image as mild non-proliferative "
            "diabetic retinopathy. Early retinal changes may be present."
        ),
        "clinical_summary": (
            "The model returned Grade 1 (Mild NPDR). This is a research "
            "screening output and requires qualified clinician review."
        ),
        "recommended_next_step": (
            "Arrange an ophthalmological examination and follow the "
            "specialist's monitoring advice."
        ),
    },
    2: {
        "severity_label": "Moderate NPDR model category",
        "patient_friendly_explanation": (
            "The AI model classified this image as moderate "
            "non-proliferative diabetic retinopathy."
        ),
        "clinical_summary": (
            "The model returned Grade 2 (Moderate NPDR). This is a research "
            "screening output and requires qualified clinician review."
        ),
        "recommended_next_step": (
            "Arrange professional ophthalmological assessment and follow "
            "the specialist's recommended follow-up plan."
        ),
    },
    3: {
        "severity_label": "Severe NPDR model category",
        "patient_friendly_explanation": (
            "The AI model classified this image as severe "
            "non-proliferative diabetic retinopathy."
        ),
        "clinical_summary": (
            "The model returned Grade 3 (Severe NPDR). This is a research "
            "screening output and requires qualified clinician review."
        ),
        "recommended_next_step": (
            "Seek prompt assessment by a qualified ophthalmologist. Do not "
            "delay professional evaluation."
        ),
    },
    4: {
        "severity_label": "Proliferative DR model category",
        "patient_friendly_explanation": (
            "The AI model classified this image as proliferative diabetic "
            "retinopathy, a serious stage of diabetic retinal disease."
        ),
        "clinical_summary": (
            "The model returned Grade 4 (Proliferative DR). This is a "
            "research screening output and requires qualified clinician review."
        ),
        "recommended_next_step": "Seek urgent ophthalmological assessment.",
    },
}

# Explicit queue policy: grade 0 still requires review; priority rises with
# model grade. These are workflow labels, not clinical urgency estimates.
REVIEW_PRIORITY_BY_GRADE = {
    0: "ROUTINE",
    1: "LOW",
    2: "MODERATE",
    3: "HIGH",
    4: "URGENT",
}


def interpret_prediction(
    *,
    prediction_id: UUID | str | None,
    retinal_image_id: UUID | str | None,
    requested_by_user_id: UUID | str | None,
    predicted_grade: int | None,
    class_scores: Mapping[str, Any] | None,
    model_name: str | None,
    model_version: str | None,
    uncertainty_score: float | None,
    prediction_status: str | None,
) -> dict[str, Any]:
    """Build interpretation and review metadata without changing model data.

    Existing image-quality and uncertainty values are not produced by a
    validated component in this project. They are therefore reported as
    not assessed (or present-but-not-validated); no thresholds are applied.
    """

    valid_grade = (
        predicted_grade
        if isinstance(predicted_grade, int)
        and not isinstance(predicted_grade, bool)
        and predicted_grade in GRADE_INTERPRETATIONS
        else None
    )
    grade_text = GRADE_INTERPRETATIONS.get(valid_grade) if valid_grade is not None else None
    priority = REVIEW_PRIORITY_BY_GRADE.get(valid_grade, "HIGH")
    uncertainty_status = (
        "AVAILABLE_NOT_VALIDATED"
        if uncertainty_score is not None
        else "NOT_ASSESSED"
    )

    if grade_text is None:
        severity_label = "Unclassified model output"
        explanation = (
            "The model output could not be mapped to a supported diabetic "
            "retinopathy grade. A qualified clinician must review this result."
        )
        clinical_summary = (
            "No clinical category is assigned because the predicted grade is "
            "missing or outside the supported range of 0 through 4."
        )
        next_step = (
            "Arrange qualified ophthalmological review before using this "
            "unclassified result."
        )
    else:
        severity_label = grade_text["severity_label"]
        explanation = grade_text["patient_friendly_explanation"]
        clinical_summary = grade_text["clinical_summary"]
        next_step = grade_text["recommended_next_step"]

    reasons = [
        "Every AI screening result requires qualified human review because "
        "this is a research-only system.",
        f"The grade-based review queue policy assigns {priority} priority.",
        "Image quality is not assessed by a validated quality-checking "
        "component in the current pipeline.",
        "Prediction uncertainty is not assessed by a validated uncertainty "
        "method in the current pipeline.",
    ]
    if grade_text is None:
        reasons.append("The predicted grade is missing or invalid.")
    if (prediction_status or "").upper() in {"FAILED", "ERROR"}:
        reasons.append(
            f"The stored inference status is {prediction_status.upper()}; "
            "technical review is required."
        )

    return {
        "prediction_id": prediction_id,
        "retinal_image_id": retinal_image_id,
        "requested_by_user_id": requested_by_user_id,
        "predicted_grade": predicted_grade,
        "severity_label": severity_label,
        "patient_friendly_explanation": explanation,
        "clinical_summary": clinical_summary,
        "recommended_next_step": next_step,
        "doctor_review_required": True,
        "review_priority": priority,
        "review_reason": " ".join(reasons),
        "class_scores": dict(class_scores) if class_scores is not None else None,
        "model_name": model_name,
        "model_version": model_version,
        "image_quality_status": "NOT_ASSESSED",
        "uncertainty_status": uncertainty_status,
        "research_only": True,
        "human_review_required": True,
    }
