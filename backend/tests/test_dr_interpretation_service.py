import unittest

from backend.app.services.dr_interpretation_service import (
    REVIEW_PRIORITY_BY_GRADE,
    interpret_prediction,
)


def interpret(grade, **overrides):
    arguments = {
        "prediction_id": "prediction-id",
        "retinal_image_id": "image-id",
        "requested_by_user_id": "user-id",
        "predicted_grade": grade,
        "class_scores": {"No DR": 0.75, "Mild NPDR": 0.25},
        "model_name": "EfficientNet-B0",
        "model_version": "V2",
        "uncertainty_score": None,
        "prediction_status": "COMPLETED",
    }
    arguments.update(overrides)
    return interpret_prediction(**arguments)


class DrInterpretationServiceTests(unittest.TestCase):
    def test_all_five_grades_have_deterministic_interpretations(self):
        for grade in range(5):
            with self.subTest(grade=grade):
                result = interpret(grade)
                self.assertEqual(result["predicted_grade"], grade)
                self.assertTrue(result["severity_label"])
                self.assertTrue(result["patient_friendly_explanation"])
                self.assertTrue(result["clinical_summary"])
                self.assertTrue(result["recommended_next_step"])
                self.assertTrue(result["research_only"])

    def test_every_grade_requires_doctor_and_human_review(self):
        for grade in range(5):
            with self.subTest(grade=grade):
                result = interpret(grade)
                self.assertTrue(result["doctor_review_required"])
                self.assertTrue(result["human_review_required"])

    def test_review_priority_rises_with_predicted_grade(self):
        priorities = [REVIEW_PRIORITY_BY_GRADE[grade] for grade in range(5)]
        self.assertEqual(
            priorities,
            ["ROUTINE", "LOW", "MODERATE", "HIGH", "URGENT"],
        )

    def test_grade_zero_does_not_claim_a_healthy_eye(self):
        result = interpret(0)
        combined_text = " ".join(
            result[key]
            for key in (
                "severity_label",
                "patient_friendly_explanation",
                "clinical_summary",
            )
        ).lower()
        self.assertIn("does not prove", combined_text)
        self.assertNotIn("completely healthy eye", combined_text)
        self.assertTrue(result["human_review_required"])

    def test_invalid_or_missing_grade_is_unclassified_and_requires_review(self):
        for grade in (-1, 5, None, True):
            with self.subTest(grade=grade):
                result = interpret(grade)
                self.assertEqual(result["severity_label"], "Unclassified model output")
                self.assertEqual(result["review_priority"], "HIGH")
                self.assertTrue(result["doctor_review_required"])
                self.assertIn("invalid", result["review_reason"])

    def test_uncertainty_is_not_assessed_without_a_validated_estimator(self):
        result = interpret(2, uncertainty_score=None)
        self.assertEqual(result["uncertainty_status"], "NOT_ASSESSED")

    def test_existing_uncertainty_value_is_not_thresholded_or_claimed_validated(self):
        result = interpret(2, uncertainty_score=0.99)
        self.assertEqual(result["uncertainty_status"], "AVAILABLE_NOT_VALIDATED")
        self.assertTrue(result["doctor_review_required"])

    def test_image_quality_is_not_claimed_without_a_quality_checker(self):
        result = interpret(1)
        self.assertEqual(result["image_quality_status"], "NOT_ASSESSED")
        self.assertIn("Image quality is not assessed", result["review_reason"])

    def test_technical_inference_error_requires_review(self):
        result = interpret(None, prediction_status="FAILED")
        self.assertTrue(result["human_review_required"])
        self.assertIn("technical review is required", result["review_reason"])

    def test_model_scores_and_identifiers_are_passed_through_without_mutation(self):
        scores = {"No DR": 0.7, "Mild NPDR": 0.3}
        original = dict(scores)
        result = interpret(0, class_scores=scores)
        self.assertEqual(scores, original)
        self.assertEqual(result["class_scores"], original)
        self.assertEqual(result["prediction_id"], "prediction-id")
        self.assertEqual(result["retinal_image_id"], "image-id")
        self.assertEqual(result["requested_by_user_id"], "user-id")
        self.assertEqual(result["model_name"], "EfficientNet-B0")
        self.assertEqual(result["model_version"], "V2")


if __name__ == "__main__":
    unittest.main()
