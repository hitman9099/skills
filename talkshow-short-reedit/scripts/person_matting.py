#!/usr/bin/env python3
"""
Foreground person matting via Robust Video Matting (ONNX Runtime) for clean
behind-person typography overlays without occluding speakers' faces/shoulders.

Model download URL:
  https://github.com/PeterL1n/RobustVideoMatting/releases/download/v1.0.0/rvm_mobilenetv3_fp32.onnx

Usage (standalone test on an image):
    python person_matting.py --model D:/APPS/models/rvm_mobilenetv3_fp32.onnx --image frame.jpg --out-alpha alpha.png
"""

import argparse
import os
import pathlib
import sys
import numpy as np
from PIL import Image


def _inject_cuda_dlls() -> None:
    if os.name != "nt":
        return
    nvidia_dir = pathlib.Path(sys.prefix) / "Lib" / "site-packages" / "nvidia"
    if not nvidia_dir.exists():
        return
    for bin_dir in nvidia_dir.glob("*/bin"):
        if bin_dir.is_dir():
            os.add_dll_directory(str(bin_dir))
            os.environ["PATH"] = str(bin_dir) + os.pathsep + os.environ.get("PATH", "")


class RVMMatteSession:
    """Stateful ONNX Runtime wrapper for Robust Video Matting recurrent alpha extraction."""

    def __init__(self, model_path: str | pathlib.Path, prefer_cuda: bool = False, downsample_ratio: float = 0.25):
        if prefer_cuda:
            _inject_cuda_dlls()
        import onnxruntime as ort

        avail = ort.get_available_providers()
        providers = ["CUDAExecutionProvider", "CPUExecutionProvider"] if (prefer_cuda and "CUDAExecutionProvider" in avail) else ["CPUExecutionProvider"]
        opts = ort.SessionOptions()
        opts.log_severity_level = 3
        self.sess = ort.InferenceSession(str(model_path), sess_options=opts, providers=providers)
        self.downsample_ratio = np.array([downsample_ratio], dtype=np.float32)
        self.rec = [np.zeros((1, 1, 1, 1), dtype=np.float32) for _ in range(4)]

    def reset(self) -> None:
        """Reset recurrent temporal memory when switching camera shots."""
        self.rec = [np.zeros((1, 1, 1, 1), dtype=np.float32) for _ in range(4)]

    def matte(self, frame_rgb: np.ndarray) -> np.ndarray:
        """Run one RGB uint8 frame (H, W, 3) and return smooth alpha matte (H, W, 1) float32 in [0, 1]."""
        src = (frame_rgb.astype(np.float32) / 255.0).transpose(2, 0, 1)[None, ...]
        _, pha, r1o, r2o, r3o, r4o = self.sess.run(
            None,
            {
                "src": src,
                "r1i": self.rec[0],
                "r2i": self.rec[1],
                "r3i": self.rec[2],
                "r4i": self.rec[3],
                "downsample_ratio": self.downsample_ratio,
            },
        )
        self.rec = [r1o, r2o, r3o, r4o]
        return np.clip(pha[0, 0, :, :, None], 0.0, 1.0).astype(np.float32)


def composite_behind_person(
    frame_rgb: np.ndarray,
    text_rgba: np.ndarray,
    fg_alpha: np.ndarray,
    alpha_mul: float = 1.0,
) -> np.ndarray:
    """
    Place crisp bold text behind a foreground person matte:
      background -> text_rgba -> foreground person restored via fg_alpha.
    """
    orig_f = frame_rgb.astype(np.float32)
    t_a = (text_rgba[:, :, 3:4].astype(np.float32) / 255.0) * alpha_mul
    t_rgb = text_rgba[:, :, :3].astype(np.float32)
    with_text = orig_f * (1.0 - t_a) + t_rgb * t_a
    # Soft matte power preserves crisp clothing/hair silhouette while hiding minor BG bleed
    fg = np.clip((fg_alpha - 0.08) / 0.80, 0.0, 1.0)
    out = with_text * (1.0 - fg) + orig_f * fg
    return np.clip(out, 0, 255).astype(np.uint8)


def main() -> int:
    parser = argparse.ArgumentParser(description="Test RVM person matting on a single image.")
    parser.add_argument("--model", required=True, help="Path to rvm_mobilenetv3_fp32.onnx")
    parser.add_argument("--image", required=True, help="Input RGB image path")
    parser.add_argument("--out-alpha", required=True, help="Output grayscale matte PNG path")
    parser.add_argument("--cuda", action="store_true", help="Prefer CUDAExecutionProvider")
    args = parser.parse_args()

    im = np.array(Image.open(args.image).convert("RGB"))
    sess = RVMMatteSession(args.model, prefer_cuda=args.cuda)
    pha = sess.matte(im)[:, :, 0]
    Image.fromarray(np.clip(pha * 255.0, 0, 255).astype(np.uint8), mode="L").save(args.out_alpha)
    print(f"Saved alpha matte -> {args.out_alpha} (fg_mean={pha.mean():.3f})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
