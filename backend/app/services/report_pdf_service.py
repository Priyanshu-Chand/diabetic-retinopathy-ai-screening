"""Safe ReportLab rendering and storage for patient screening reports."""

import io
import os
import tempfile
from pathlib import Path
from xml.sax.saxutils import escape

from backend.app.core.config import BASE_DIR, settings
from backend.app.models.report import Report, ReportVersion


class PDFReportError(RuntimeError):
    pass


def report_storage_directory() -> Path:
    configured = Path(settings.REPORT_STORAGE_DIR)
    return configured if configured.is_absolute() else BASE_DIR / configured


def expected_pdf_path(report_id, version_number: int) -> Path:
    return report_storage_directory() / f"report_{report_id.hex}_v{version_number}.pdf"


def create_report_pdf(report: Report, version: ReportVersion) -> Path:
    try:
        from reportlab.lib import colors
        from reportlab.lib.enums import TA_CENTER
        from reportlab.lib.pagesizes import A4
        from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
        from reportlab.lib.units import mm
        from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle

        data = version.structured_findings
        if not isinstance(data, dict):
            raise PDFReportError("The saved report content is unavailable for PDF rendering.")

        buffer = io.BytesIO()
        document = SimpleDocTemplate(
            buffer, pagesize=A4, rightMargin=18 * mm, leftMargin=18 * mm,
            topMargin=22 * mm, bottomMargin=20 * mm,
            title="RetinaCare AI Screening Report", author="RetinaCare",
        )
        styles = getSampleStyleSheet()
        styles.add(ParagraphStyle(
            name="RetinaTitle", parent=styles["Title"], alignment=TA_CENTER,
            textColor=colors.HexColor("#17324f"), spaceAfter=8,
        ))
        styles.add(ParagraphStyle(
            name="RetinaSection", parent=styles["Heading2"],
            textColor=colors.HexColor("#087f83"), spaceBefore=9, spaceAfter=5,
        ))
        styles.add(ParagraphStyle(
            name="RetinaBody", parent=styles["BodyText"], leading=15, spaceAfter=5,
        ))
        story = [
            Paragraph("RetinaCare", styles["RetinaTitle"]),
            Paragraph("AI Diabetic Retinopathy Screening Report", styles["Heading2"]),
            Spacer(1, 5 * mm),
        ]
        patient = data.get("patient_details") or {}
        story.append(Paragraph("Patient details", styles["RetinaSection"]))
        patient_rows = [
            ["Full name", patient.get("full_name") or "Not recorded"],
            ["Patient reference", patient.get("patient_reference") or data.get("patient_reference", "Unavailable")],
            ["Date of birth", patient.get("date_of_birth") or "Not recorded"],
            ["Gender", patient.get("gender") or "Not recorded"],
        ]
        patient_table = Table(
            [[Paragraph(f"<b>{escape(str(label))}</b>", styles["RetinaBody"]),
              Paragraph(escape(str(value)), styles["RetinaBody"])] for label, value in patient_rows],
            colWidths=[42 * mm, 130 * mm], hAlign="LEFT",
        )
        patient_table.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (0, -1), colors.HexColor("#edf5f5")),
            ("GRID", (0, 0), (-1, -1), 0.35, colors.HexColor("#d5e0e9")),
            ("VALIGN", (0, 0), (-1, -1), "TOP"),
            ("LEFTPADDING", (0, 0), (-1, -1), 7),
            ("RIGHTPADDING", (0, 0), (-1, -1), 7),
        ]))
        story.append(patient_table)
        screening = [
            ["Report ID", data.get("report_id", str(report.id))],
            ["Created", data.get("report_created_at", "Unavailable")],
            ["Patient reference", data.get("patient_reference", "Unavailable")],
            ["Prediction ID", data.get("prediction_id", str(report.prediction_id))],
            ["Retinal image ID", data.get("retinal_image_id", "Unavailable")],
            ["Eye", data.get("eye_side", "UNKNOWN")],
            ["Model", f"{data.get('model_name', 'Unavailable')} / {data.get('model_version', 'Unavailable')}"],
        ]
        table = Table(
            [[Paragraph(f"<b>{escape(str(label))}</b>", styles["RetinaBody"]),
              Paragraph(escape(str(value)), styles["RetinaBody"])] for label, value in screening],
            colWidths=[42 * mm, 130 * mm], hAlign="LEFT",
        )
        table.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (0, -1), colors.HexColor("#edf5f5")),
            ("GRID", (0, 0), (-1, -1), 0.35, colors.HexColor("#d5e0e9")),
            ("VALIGN", (0, 0), (-1, -1), "TOP"),
            ("LEFTPADDING", (0, 0), (-1, -1), 7),
            ("RIGHTPADDING", (0, 0), (-1, -1), 7),
        ]))
        story += [table, Paragraph("AI screening result", styles["RetinaSection"])]
        result = data.get("ai_screening_result", {})
        story.append(Paragraph(
            f"<b>Grade {escape(str(result.get('predicted_grade', 'Unavailable')))} - "
            f"{escape(str(result.get('severity_label', 'Unavailable')))}</b>", styles["RetinaBody"]
        ))
        score_rows = [["Model category", "Stored model score"]]
        score_rows.extend(
            [str(label), str(value)]
            for label, value in result.get("class_scores", {}).items()
        )
        score_table = Table(score_rows, colWidths=[110 * mm, 62 * mm], hAlign="LEFT")
        score_table.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#17324f")),
            ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
            ("GRID", (0, 0), (-1, -1), 0.35, colors.HexColor("#d5e0e9")),
            ("VALIGN", (0, 0), (-1, -1), "TOP"),
            ("LEFTPADDING", (0, 0), (-1, -1), 7),
        ]))
        story.append(score_table)
        model_score = result.get("predicted_class_model_score")
        if isinstance(model_score, (int, float)) and not isinstance(model_score, bool):
            threshold_met = model_score > 0.75
            story.append(Paragraph(
                f"<b>Predicted-class model score:</b> {model_score * 100:.1f}% "
                f"({'above' if threshold_met else 'at or below'} the 75% display threshold).",
                styles["RetinaBody"],
            ))
            story.append(Paragraph(
                escape(result.get("score_notice") or "This model score is not dataset accuracy or a clinically validated confidence. Qualified clinician review is required."),
                styles["RetinaBody"],
            ))

        interpretation = data.get("patient_friendly_interpretation", {})
        story.append(Paragraph("Patient-friendly interpretation", styles["RetinaSection"]))
        for label, key in (
            ("Explanation", "explanation"),
            ("Screening summary", "screening_summary"),
            ("What the result may mean", "what_result_may_mean"),
            ("Recommended next step", "recommended_next_step"),
            ("Review priority", "review_priority"),
            ("Review required", "doctor_review_required"),
            ("Doctor review status", "doctor_review_status"),
        ):
            story.append(Paragraph(
                f"<b>{escape(label)}:</b> {escape(str(interpretation.get(key, 'Unavailable')))}",
                styles["RetinaBody"],
            ))

        education = data.get("educational_information", [])
        story.append(Paragraph("Educational information", styles["RetinaSection"]))
        if education:
            for item in education:
                story.append(Paragraph(escape(str(item.get("text", ""))), styles["RetinaBody"]))
                ids = ", ".join(str(value) for value in item.get("citations", []))
                if ids:
                    story.append(Paragraph(f"<b>Source chunk:</b> {escape(ids)}", styles["RetinaBody"]))
        else:
            story.append(Paragraph(
                "No supporting educational references were retrieved. The interpretation above "
                "comes from the stored model result and deterministic screening guidance.",
                styles["RetinaBody"],
            ))

        story.append(Paragraph("Medical references", styles["RetinaSection"]))
        sources = version.cited_sources or []
        if sources:
            for source in sources:
                citation = " - ".join(
                    str(value) for value in (
                        source.get("document_title"), source.get("publisher"),
                        source.get("publication_date"), source.get("source_url"),
                        f"Chunk {source.get('chunk_id')}" if source.get("chunk_id") else None,
                    ) if value
                )
                story.append(Paragraph(escape(citation), styles["RetinaBody"]))
        else:
            story.append(Paragraph("No references were cited in this report.", styles["RetinaBody"]))

        story.append(Paragraph("Important limitations", styles["RetinaSection"]))
        for disclaimer in data.get("disclaimers", []):
            story.append(Paragraph(f"- {escape(str(disclaimer))}", styles["RetinaBody"]))

        def add_footer(canvas, _doc):
            canvas.saveState()
            canvas.setStrokeColor(colors.HexColor("#d5e0e9"))
            canvas.line(18 * mm, 15 * mm, A4[0] - 18 * mm, 15 * mm)
            canvas.setFont("Helvetica", 8)
            canvas.setFillColor(colors.HexColor("#52677e"))
            canvas.drawString(18 * mm, 10 * mm, "Research screening output - qualified clinician review required")
            canvas.drawRightString(A4[0] - 18 * mm, 10 * mm, f"Page {_doc.page}")
            canvas.restoreState()

        document.build(story, onFirstPage=add_footer, onLaterPages=add_footer)
        output = buffer.getvalue()
        if not output.startswith(b"%PDF-"):
            raise PDFReportError("ReportLab did not produce a valid PDF.")

        directory = report_storage_directory()
        directory.mkdir(parents=True, exist_ok=True, mode=0o700)
        destination = expected_pdf_path(report.id, version.version_number)
        temp_name = None
        try:
            with tempfile.NamedTemporaryFile(
                mode="wb", prefix=f".{report.id.hex}_", suffix=".tmp",
                dir=directory, delete=False,
            ) as output_file:
                temp_name = output_file.name
                output_file.write(output)
                output_file.flush()
                os.fsync(output_file.fileno())
            os.replace(temp_name, destination)
        finally:
            if temp_name and os.path.exists(temp_name):
                os.unlink(temp_name)
        return destination
    except PDFReportError:
        raise
    except Exception as error:
        raise PDFReportError("The screening report PDF could not be generated.") from error


def resolve_report_pdf(version: ReportVersion, report: Report) -> Path:
    expected = expected_pdf_path(report.id, version.version_number).resolve()
    if not version.pdf_storage_path:
        raise FileNotFoundError("PDF is not available for this report version.")
    actual = Path(version.pdf_storage_path).resolve()
    if actual != expected or actual.parent != report_storage_directory().resolve():
        raise ValueError("Invalid report PDF storage location.")
    if not actual.is_file():
        raise FileNotFoundError("Report PDF file is missing.")
    return actual
