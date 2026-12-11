"""Select the configured trained inference implementation for RetinaCare."""
from pathlib import Path

from backend.app.core.config import BASE_DIR, settings
from ai_engine.inference.predictor import predict_retinal_image as predict_efficientnet
from ai_engine.explainability.gradcam import generate_gradcam as gradcam_efficientnet
from ai_engine.inference.mona_resnet50_cbam import predict as predict_mona
from ai_engine.inference.mona_resnet50_cbam import generate_gradcam as gradcam_mona


def _mona_checkpoint_path() -> Path:
    path = Path(settings.MONA_CHECKPOINT_PATH).expanduser()
    return path if path.is_absolute() else (BASE_DIR / path).resolve()


def predict_retinal_image(image_path: str | Path) -> dict:
    if settings.DR_MODEL_PROVIDER == "mona_resnet50_cbam":
        return predict_mona(image_path, _mona_checkpoint_path())
    if settings.DR_MODEL_PROVIDER == "efficientnet_b0":
        return predict_efficientnet(image_path)
    # Settings validation should make this unreachable; fail closed if altered at runtime.
    raise ValueError(f"Unsupported DR model provider: {settings.DR_MODEL_PROVIDER}")


def generate_gradcam_for_prediction(image_path: str | Path, model_name: str) -> dict:
    if model_name == "Mona ResNet50 + CBAM":
        return gradcam_mona(image_path, _mona_checkpoint_path())
    if model_name == "EfficientNet-B0":
        return gradcam_efficientnet(image_path)
    raise ValueError(f"No Grad-CAM implementation is registered for model {model_name!r}.")
