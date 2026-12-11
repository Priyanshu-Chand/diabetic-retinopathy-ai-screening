import unittest
from pathlib import Path
from unittest.mock import patch

from pydantic import ValidationError

from backend.app.core.config import Settings
from backend.app.services import model_inference


class ModelInferenceRoutingTests(unittest.TestCase):
    def test_settings_accept_only_registered_model_providers(self):
        base = {
            "_env_file": None,
            "DATABASE_URL": "postgresql+psycopg://test:test@localhost/test",
            "JWT_SECRET_KEY": "a-test-secret-that-is-long-enough-for-validation",
        }
        self.assertEqual(Settings(**base, DR_MODEL_PROVIDER="MONA_RESNET50_CBAM").DR_MODEL_PROVIDER,
                         "mona_resnet50_cbam")
        with self.assertRaises(ValidationError):
            Settings(**base, DR_MODEL_PROVIDER="untrained_random_model")

    def test_mona_provider_dispatches_to_configured_checkpoint(self):
        expected = {"model_name": "Mona ResNet50 + CBAM"}
        with patch.object(model_inference.settings, "DR_MODEL_PROVIDER", "mona_resnet50_cbam"), \
             patch.object(model_inference, "_mona_checkpoint_path", return_value=Path("best_model.pt")), \
             patch.object(model_inference, "predict_mona", return_value=expected) as predictor:
            result = model_inference.predict_retinal_image("fundus.png")
        self.assertIs(result, expected)
        predictor.assert_called_once_with("fundus.png", Path("best_model.pt"))

    def test_gradcam_uses_the_architecture_stored_on_the_prediction(self):
        expected = {"visualization_type": "Grad-CAM"}
        with patch.object(model_inference, "_mona_checkpoint_path", return_value=Path("best_model.pt")), \
             patch.object(model_inference, "gradcam_mona", return_value=expected) as gradcam:
            result = model_inference.generate_gradcam_for_prediction("fundus.png", "Mona ResNet50 + CBAM")
        self.assertIs(result, expected)
        gradcam.assert_called_once_with("fundus.png", Path("best_model.pt"))


if __name__ == "__main__":
    unittest.main()
