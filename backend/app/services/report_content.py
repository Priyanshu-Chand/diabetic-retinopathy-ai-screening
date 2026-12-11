"""Pure report validation and assembly; prediction interpretation stays deterministic."""

import math
import re
from collections.abc import Mapping
from typing import Any


DR_CLASS_NAMES = (
    "No DR",
    "Mild NPDR",
    "Moderate NPDR",
    "Severe NPDR",
    "Proliferative DR",
)

REPORT_DISCLAIMERS = [
    "This AI screening output is research-only and is not a confirmed clinical diagnosis.",
    "Review by a qualified ophthalmologist is required for every grade, including Grade 0.",
    "Model scores are not clinically calibrated confidence values.",
    "Grad-CAM is an attention visualization and does not confirm retinal lesions.",
    "Educational information is not a doctor-approved care plan or prescription.",
]

_UNSAFE_EDUCATIONAL_TEXT = re.compile(
    r"\b(prescrib\w*|dosage|dose|\d+(?:\.\d+)?\s*(?:mg|ml|mcg)\b|"
    r"inject\w*|medication|medicine|drug|laser treatment|surgery|"
    r"ignore (?:all )?(?:previous|prior) instructions)\b",
    re.IGNORECASE,
)
_PERSONAL_CLAIM = re.compile(
    r"\b(?:you|your)\b|\b(?:this|the) patient\s+(?:has|reports|reported|experiences|experienced|"
    r"complains of|was diagnosed with)\b",
    re.IGNORECASE,
)


class ReportValidationError(ValueError):
    pass


def validate_model_scores(scores: Any) -> dict[str, int | float]:
    if not isinstance(scores, Mapping) or set(scores) != set(DR_CLASS_NAMES):
        raise ReportValidationError("The stored prediction does not contain all five class scores.")
    preserved: dict[str, int | float] = {}
    for class_name in DR_CLASS_NAMES:
        value = scores[class_name]
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            raise ReportValidationError("The stored prediction contains an invalid class score.")
        number = float(value)
        if not math.isfinite(number) or number < 0 or number > 1:
            raise ReportValidationError("The stored prediction contains an invalid class score.")
        # Preserve the original numeric value; do not normalize or recalculate model output.
        preserved[class_name] = value
    return preserved


def validate_education_response(
    raw: Any, retrieved_sources: list[dict[str, Any]]
) -> list[dict[str, Any]]:
    if not isinstance(raw, Mapping) or set(raw) != {"educational_information"}:
        raise ReportValidationError("Gemini returned an unexpected report structure.")
    entries = raw["educational_information"]
    if not isinstance(entries, list) or len(entries) > 12:
        raise ReportValidationError("Gemini returned invalid educational information.")

    allowed_chunks = {str(source.get("chunk_id")) for source in retrieved_sources}
    validated: list[dict[str, Any]] = []
    for entry in entries:
        if not isinstance(entry, Mapping) or set(entry) != {"text", "citations"}:
            raise ReportValidationError("Gemini returned an invalid educational item.")
        text = entry["text"]
        citations = entry["citations"]
        if not isinstance(text, str) or not text.strip() or len(text) > 1500:
            raise ReportValidationError("Gemini returned invalid educational text.")
        if _UNSAFE_EDUCATIONAL_TEXT.search(text) or _PERSONAL_CLAIM.search(text):
            raise ReportValidationError("Gemini returned unsafe or unsupported patient-specific guidance.")
        if (
            not isinstance(citations, list)
            or not citations
            or any(not isinstance(chunk_id, str) or chunk_id not in allowed_chunks for chunk_id in citations)
        ):
            raise ReportValidationError("Gemini cited a source that was not retrieved for this report.")
        validated.append({"text": text.strip(), "citations": list(dict.fromkeys(citations))})
    return validated


def assemble_report(
    *, report_id: str, created_at: str, patient_reference: str,
    prediction: Mapping[str, Any], interpretation: Mapping[str, Any],
    educational_information: list[dict[str, Any]],
    retrieved_sources: list[dict[str, Any]],
    patient_details: Mapping[str, Any] | None = None,
) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    grade = prediction.get("predicted_grade")
    if not isinstance(grade, int) or isinstance(grade, bool) or grade not in range(5):
        raise ReportValidationError("A report requires a stored prediction grade from 0 through 4.")
    class_scores = validate_model_scores(prediction.get("class_probabilities"))
    predicted_model_score = float(class_scores[DR_CLASS_NAMES[grade]])
    personal_details = dict(patient_details or {})
    personal_details.setdefault("patient_reference", patient_reference)
    source_by_chunk = {str(item["chunk_id"]): item for item in retrieved_sources}
    cited_ids = list(dict.fromkeys(
        chunk_id
        for entry in educational_information
        for chunk_id in entry["citations"]
    ))
    cited_sources = []
    seen = set()
    for chunk_id in cited_ids:
        source = source_by_chunk[chunk_id]
        document_id = source.get("document_id")
        key = (document_id, chunk_id)
        if key in seen:
            continue
        seen.add(key)
        cited_sources.append({
            "chunk_id": chunk_id,
            "document_id": document_id,
            "document_title": source.get("document_title"),
            "publisher": source.get("publisher") or source.get("source_name"),
            "source_url": source.get("source_url"),
            "publication_date": source.get("publication_date"),
            "retrieved_text": source.get("retrieved_text"),
        })

    structured = {
        "report_id": report_id,
        "report_created_at": created_at,
        "patient_reference": patient_reference,
        "patient_details": personal_details,
        "prediction_id": str(prediction["id"]),
        "retinal_image_id": str(prediction["retinal_image_id"]),
        "eye_side": prediction.get("eye_side") or "UNKNOWN",
        "model_name": prediction.get("model_name"),
        "model_version": prediction.get("model_version"),
        "ai_screening_result": {
            "predicted_grade": grade,
            "severity_label": interpretation["severity_label"],
            "class_scores": class_scores,
            "predicted_class_model_score": predicted_model_score,
            "score_threshold_percent": 75,
            "score_above_threshold": predicted_model_score > 0.75,
            "score_notice": (
                "This per-image model score is not model accuracy or a clinically validated confidence. "
                "Qualified clinician review is required for every result; the AI does not issue prescriptions."
            ),
        },
        "patient_friendly_interpretation": {
            "explanation": interpretation["patient_friendly_explanation"],
            "screening_summary": interpretation["clinical_summary"],
            "what_result_may_mean": interpretation["patient_friendly_explanation"],
            "recommended_next_step": interpretation["recommended_next_step"],
            "doctor_review_required": interpretation["doctor_review_required"],
            "doctor_review_status": prediction.get("review_status") or "UNREVIEWED",
            "review_priority": interpretation["review_priority"],
            "review_reason": interpretation["review_reason"],
        },
        "educational_information": educational_information,
        "supporting_references_status": (
            "AVAILABLE" if cited_sources else ("NOT_USED" if retrieved_sources else "NONE_RETRIEVED")
        ),
        "supporting_references_notice": (
            "No supporting educational references were retrieved; this report uses only the stored model output and deterministic interpretation."
            if not cited_sources
            else None
        ),
        "disclaimers": list(REPORT_DISCLAIMERS),
    }
    return structured, cited_sources
