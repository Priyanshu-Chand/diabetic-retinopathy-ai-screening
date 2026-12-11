"""Inference for Mona's trained ResNet50 + CBAM model.

Architecture and input transforms mirror the Mona training source. The checkpoint
config is authoritative; malformed or incompatible checkpoints fail explicitly.
"""
from __future__ import annotations

from pathlib import Path
from uuid import uuid4

import cv2
import numpy as np
import torch
import torch.nn as nn
import torch.nn.functional as F
from torchvision import models


MODEL_NAME = "Mona ResNet50 + CBAM"
MODEL_VERSION = "best-checkpoint-epoch-10"
DEVICE = torch.device("cpu")
MONA_CLASS_NAMES = ("No DR", "Mild DR", "Moderate DR", "Severe DR", "Proliferative DR")
# Keep the established RetinaCare response/report score keys while preserving
# Mona's grade order and class-name mapping above.
API_CLASS_NAMES = ("No DR", "Mild NPDR", "Moderate NPDR", "Severe NPDR", "Proliferative DR")


class ChannelAttention(nn.Module):
    def __init__(self, channels: int, reduction: int = 16):
        super().__init__()
        hidden = max(channels // reduction, 8)
        self.mlp = nn.Sequential(
            nn.Conv2d(channels, hidden, 1, bias=False),
            nn.ReLU(inplace=True),
            nn.Conv2d(hidden, channels, 1, bias=False),
        )

    def forward(self, x):
        return torch.sigmoid(
            self.mlp(F.adaptive_avg_pool2d(x, 1)) + self.mlp(F.adaptive_max_pool2d(x, 1))
        )


class SpatialAttention(nn.Module):
    def __init__(self, kernel_size: int = 7):
        super().__init__()
        self.conv = nn.Conv2d(2, 1, kernel_size, padding=kernel_size // 2, bias=False)

    def forward(self, x):
        return torch.sigmoid(self.conv(torch.cat((x.mean(dim=1, keepdim=True), x.amax(dim=1, keepdim=True)), dim=1)))


class CBAM(nn.Module):
    def __init__(self, channels: int, reduction: int = 16, kernel_size: int = 7):
        super().__init__()
        self.channel = ChannelAttention(channels, reduction)
        self.spatial = SpatialAttention(kernel_size)

    def forward(self, x):
        x = x * self.channel(x)
        return x * self.spatial(x)


class HybridResNet50CBAM(nn.Module):
    """State-dict-compatible port of Mona's ``HybridResNet50CBAM``."""

    STAGE_CHANNELS = {1: 256, 2: 512, 3: 1024, 4: 2048}

    def __init__(self, num_classes=5, pretrained=False, cbam_stages=(1, 2, 3, 4),
                 cbam_reduction=16, cbam_kernel=7, head_hidden=512, dropout=0.4):
        super().__init__()
        # Never download or substitute ImageNet/random weights. The trained checkpoint
        # is loaded strictly immediately after constructing this empty architecture.
        bb = models.resnet50(weights=None)
        self.stem = nn.Sequential(bb.conv1, bb.bn1, bb.relu, bb.maxpool)
        self.layer1, self.layer2, self.layer3, self.layer4 = bb.layer1, bb.layer2, bb.layer3, bb.layer4

        def attn(stage):
            if stage in cbam_stages:
                return CBAM(self.STAGE_CHANNELS[stage], cbam_reduction, cbam_kernel)
            return nn.Identity()

        self.cbam1, self.cbam2, self.cbam3, self.cbam4 = (attn(s) for s in (1, 2, 3, 4))
        self.pool = nn.AdaptiveAvgPool2d(1)
        self.head = nn.Sequential(
            nn.Flatten(), nn.Dropout(dropout), nn.Linear(2048, head_hidden),
            nn.BatchNorm1d(head_hidden), nn.ReLU(inplace=True),
            nn.Dropout(dropout / 2), nn.Linear(head_hidden, num_classes),
        )

    def forward_features(self, x):
        x = self.stem(x)
        x = self.cbam1(self.layer1(x))
        x = self.cbam2(self.layer2(x))
        x = self.cbam3(self.layer3(x))
        return self.cbam4(self.layer4(x))

    def forward(self, x):
        return self.head(self.pool(self.forward_features(x)))

    @property
    def gradcam_layer(self):
        return self.cbam4


def _validate_and_build(checkpoint: object) -> tuple[HybridResNet50CBAM, dict]:
    if not isinstance(checkpoint, dict):
        raise ValueError("Mona checkpoint must be a dictionary.")
    for key in ("config", "model_state", "class_names"):
        if key not in checkpoint:
            raise KeyError(f"Mona checkpoint is missing required key {key!r}.")
    cfg = checkpoint["config"]
    if not isinstance(cfg, dict):
        raise ValueError("Mona checkpoint 'config' must be a dictionary.")
    names = cfg.get("classes", {}).get("names")
    if tuple(names or ()) != MONA_CLASS_NAMES or tuple(checkpoint["class_names"]) != MONA_CLASS_NAMES:
        raise ValueError("Mona checkpoint class mapping does not match the trained five-class mapping.")
    preprocessing = cfg.get("preprocessing")
    if not isinstance(preprocessing, dict):
        raise ValueError("Mona checkpoint config is missing preprocessing settings.")
    required_preprocessing = {"image_size", "crop_black_borders", "ben_graham", "mean", "std"}
    missing = required_preprocessing - preprocessing.keys()
    if missing:
        raise ValueError(f"Mona checkpoint preprocessing config is missing: {', '.join(sorted(missing))}.")
    m = cfg.get("model")
    expected = {"cbam_stages": [1, 2, 3, 4], "cbam_reduction": 16, "cbam_kernel": 7, "head_hidden": 512}
    if not isinstance(m, dict) or any(m.get(k) != v for k, v in expected.items()):
        raise ValueError("Mona checkpoint architecture config is incompatible with ResNet50 + CBAM implementation.")
    state = checkpoint["model_state"]
    if not isinstance(state, dict) or not state or any(not isinstance(v, torch.Tensor) for v in state.values()):
        raise ValueError("Mona checkpoint 'model_state' must be a non-empty tensor state dictionary.")
    model = HybridResNet50CBAM(
        num_classes=len(names), pretrained=False,
        cbam_stages=tuple(m["cbam_stages"]), cbam_reduction=m["cbam_reduction"],
        cbam_kernel=m["cbam_kernel"], head_hidden=m["head_hidden"], dropout=m["dropout"],
    )
    model.load_state_dict(state, strict=True)
    model.to(DEVICE).eval()
    for parameter in model.parameters():
        parameter.requires_grad_(False)
    return model, cfg


_loaded_path: Path | None = None
_loaded_model: HybridResNet50CBAM | None = None
_loaded_config: dict | None = None
_loaded_version = MODEL_VERSION


def load_model(checkpoint_path: str | Path):
    global _loaded_path, _loaded_model, _loaded_config, _loaded_version
    path = Path(checkpoint_path).expanduser().resolve()
    if _loaded_model is not None and _loaded_path == path:
        return _loaded_model, _loaded_config
    if not path.is_file():
        raise FileNotFoundError(f"Mona trained checkpoint not found: {path}")
    # This checkpoint is a tensor/state/config bundle saved by Mona's training code.
    # weights_only avoids executing arbitrary pickle globals.
    checkpoint = torch.load(path, map_location=DEVICE, weights_only=True)
    model, cfg = _validate_and_build(checkpoint)
    epoch = checkpoint.get("epoch")
    if not isinstance(epoch, int) or epoch < 1:
        raise ValueError("Mona checkpoint 'epoch' must be a positive integer.")
    _loaded_path, _loaded_model, _loaded_config = path, model, cfg
    _loaded_version = f"best-checkpoint-epoch-{epoch}"
    return model, cfg


def preprocess_image(image_path: str | Path, cfg: dict) -> tuple[np.ndarray, torch.Tensor]:
    p = cfg["preprocessing"]
    bgr = cv2.imread(str(image_path), cv2.IMREAD_COLOR)
    if bgr is None:
        raise OSError(f"Could not read image: {image_path}")
    rgb = cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB)
    if p["crop_black_borders"]:
        gray = cv2.cvtColor(rgb, cv2.COLOR_RGB2GRAY)
        mask = gray > 7
        if mask.sum() >= 0.05 * mask.size:
            ys, xs = np.where(mask)
            rgb = rgb[ys.min():ys.max() + 1, xs.min():xs.max() + 1]
    h, w = rgb.shape[:2]
    if h != w:
        side = max(h, w)
        top, left = (side - h) // 2, (side - w) // 2
        rgb = cv2.copyMakeBorder(rgb, top, side - h - top, left, side - w - left, cv2.BORDER_CONSTANT, value=(0, 0, 0))
    size = p["image_size"]
    rgb = cv2.resize(rgb, (size, size), interpolation=cv2.INTER_AREA)
    if p["ben_graham"]:
        sigma = max(1.0, rgb.shape[0] * 0.03)
        blur = cv2.GaussianBlur(rgb, (0, 0), sigma)
        rgb = cv2.addWeighted(rgb, 4, blur, -4, 128)
    tensor = torch.from_numpy(np.ascontiguousarray(rgb)).permute(2, 0, 1).float() / 255.0
    mean = torch.tensor(p["mean"], dtype=tensor.dtype).view(3, 1, 1)
    std = torch.tensor(p["std"], dtype=tensor.dtype).view(3, 1, 1)
    return rgb, ((tensor - mean) / std).unsqueeze(0).to(DEVICE)


def predict(image_path: str | Path, checkpoint_path: str | Path) -> dict:
    model, cfg = load_model(checkpoint_path)
    _, tensor = preprocess_image(image_path, cfg)
    with torch.inference_mode():
        probabilities = torch.softmax(model(tensor), dim=1)[0]
    grade = int(probabilities.argmax().item())
    scores = {API_CLASS_NAMES[i]: round(float(probabilities[i]), 6) for i in range(5)}
    return {
        "predicted_grade": grade,
        "predicted_class": MONA_CLASS_NAMES[grade],
        "confidence": round(float(probabilities[grade]), 6),
        "class_probabilities": scores,
        "model_name": MODEL_NAME,
        "model_version": _loaded_version,
        "device": str(DEVICE),
        "research_only": True,
        "human_review_required": True,
        "clinical_warning": "Research prototype only. This prediction is not a medical diagnosis and requires qualified medical review.",
    }


GRADCAM_STORAGE_DIR = Path(__file__).resolve().parents[2] / "storage" / "gradcam"


def generate_gradcam(image_path: str | Path, checkpoint_path: str | Path, target_grade: int | None = None) -> dict:
    model, cfg = load_model(checkpoint_path)
    if target_grade is not None and target_grade not in range(5):
        raise ValueError("Target grade must be between 0 and 4.")
    rgb, tensor = preprocess_image(image_path, cfg)
    activations, gradients = {}, {}

    def capture(_module, _inputs, output):
        activations["value"] = output
        output.register_hook(lambda grad: gradients.update(value=grad))

    handle = model.gradcam_layer.register_forward_hook(capture)
    try:
        model.zero_grad(set_to_none=True)
        with torch.enable_grad():
            logits = model(tensor.clone().requires_grad_(True))
            probs = torch.softmax(logits.detach(), dim=1)[0]
            predicted = int(logits.argmax(dim=1).item())
            target = predicted if target_grade is None else target_grade
            logits[0, target].backward()
        weights = gradients["value"].mean(dim=(2, 3), keepdim=True)
        cam = F.relu((weights * activations["value"]).sum(dim=1, keepdim=True))
        cam = F.interpolate(cam, size=tensor.shape[-2:], mode="bilinear", align_corners=False)[0, 0].detach().cpu().numpy()
        span = float(cam.max() - cam.min())
        cam = (cam - cam.min()) / span if span > 1e-8 else np.zeros_like(cam)
        heat = cv2.cvtColor(cv2.applyColorMap((cam * 255).astype(np.uint8), cv2.COLORMAP_JET), cv2.COLOR_BGR2RGB)
        overlay = cv2.addWeighted(rgb, 0.55, heat, 0.45, 0)
        GRADCAM_STORAGE_DIR.mkdir(parents=True, exist_ok=True)
        out = GRADCAM_STORAGE_DIR / f"gradcam_{uuid4().hex}.png"
        if not cv2.imwrite(str(out), cv2.cvtColor(overlay, cv2.COLOR_RGB2BGR)):
            raise OSError(f"Could not save Grad-CAM visualization: {out}")
        return {
            "gradcam_path": str(out.resolve()), "predicted_grade": predicted, "target_grade": target,
            "target_class": API_CLASS_NAMES[target],
            "class_probabilities": {API_CLASS_NAMES[i]: round(float(probs[i]), 6) for i in range(5)},
            "visualization_type": "Grad-CAM (model attention visualization; not confirmed lesion detection)",
            "research_only": True,
        }
    finally:
        handle.remove()
        model.zero_grad(set_to_none=True)
