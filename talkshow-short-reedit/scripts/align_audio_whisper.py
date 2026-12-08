#!/usr/bin/env python3
"""
Compliance-checked multi-cam audio extraction and CUDA/CPU Whisper word-level alignment.

Usage:
    python align_audio_whisper.py --manifest <project_manifest.json> [--device cuda|cpu] [--force]
"""

import argparse
import json
import os
import pathlib
import subprocess
import sys


def inject_windows_cuda_dlls() -> None:
    """Register pip-installed NVIDIA CUDA/cuDNN DLL directories before importing ctranslate2."""
    if os.name != "nt":
        return
    nvidia_dir = pathlib.Path(sys.prefix) / "Lib" / "site-packages" / "nvidia"
    if not nvidia_dir.exists():
        return
    for bin_dir in nvidia_dir.glob("*/bin"):
        if bin_dir.is_dir():
            os.add_dll_directory(str(bin_dir))
            os.environ["PATH"] = str(bin_dir) + os.pathsep + os.environ.get("PATH", "")


def check_compliance(windows: list[dict], forbidden_windows: list[dict]) -> None:
    """Abort before extracting if any candidate window overlaps a compliance exclusion range."""
    for win in windows:
        key = win["key"]
        cam_dir = win.get("cam_dir", "")
        fname = win["file"]
        w_start = float(win["start"])
        w_end = w_start + float(win["dur"])
        for rule in forbidden_windows:
            if rule.get("file") != fname:
                continue
            if rule.get("dir") and cam_dir and rule["dir"] != cam_dir:
                continue
            f_start = float(rule["forbidden_start"])
            f_end = float(rule["forbidden_end"])
            if w_start < f_end and w_end > f_start:
                reason = rule.get("reason", "compliance exclusion")
                raise AssertionError(
                    f"Compliance violation on [{key}] ({fname} {w_start:.2f}..{w_end:.2f}s) "
                    f"overlaps forbidden {f_start:.2f}..{f_end:.2f}s ({reason})"
                )


def extract_wav(ffmpeg: str, src: pathlib.Path, out_wav: pathlib.Path, stream_map: str, start: float, dur: float) -> None:
    cmd = [
        ffmpeg, "-y", "-ss", f"{start:.3f}", "-t", f"{dur:.3f}",
        "-i", str(src), "-map", stream_map, "-ac", "1", "-ar", "16000",
        "-af", "highpass=f=80", str(out_wav),
    ]
    subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def main() -> int:
    parser = argparse.ArgumentParser(description="Extract speech windows & run Whisper word alignment.")
    parser.add_argument("--manifest", required=True, help="Path to project_manifest.json")
    parser.add_argument("--device", default="cuda", choices=["cuda", "cpu"], help="Whisper compute device")
    parser.add_argument("--force", action="store_true", help="Re-extract existing WAV files")
    args = parser.parse_args()

    manifest = json.loads(pathlib.Path(args.manifest).read_text(encoding="utf-8"))
    paths = manifest["paths"]
    root = pathlib.Path(paths["project_root"])
    work_dir = pathlib.Path(paths["work_dir"])
    raw_audio_dir = work_dir / "raw_audio"
    raw_audio_dir.mkdir(parents=True, exist_ok=True)

    ffmpeg = paths.get("ffmpeg", "ffmpeg")
    default_cam_dir = paths["raw_cams"]["main"]["dir"]
    default_stream = paths["raw_cams"]["main"].get("audio_stream", "0:a:1")
    forbidden = manifest.get("compliance_redlines", {}).get("forbidden_windows", [])
    windows = manifest.get("alignment_windows", [])

    check_compliance(windows, forbidden)
    print(f"Compliance assertions passed for {len(windows)} windows.")

    for win in windows:
        cam_dir = win.get("cam_dir", default_cam_dir)
        stream_map = win.get("audio_stream", default_stream)
        src = root / cam_dir / win["file"]
        if not src.exists():
            raise FileNotFoundError(f"Missing source video: {src}")
        out_wav = raw_audio_dir / f"{win['key']}.wav"
        if args.force or not out_wav.exists():
            extract_wav(ffmpeg, src, out_wav, stream_map, float(win["start"]), float(win["dur"]))

    inject_windows_cuda_dlls()
    os.environ["HF_HUB_DISABLE_XET"] = "1"
    from faster_whisper import WhisperModel

    model_path = paths.get("whisper_model", "large-v3-turbo")
    compute_type = "float16" if args.device == "cuda" else "int8"
    print(f"Loading Whisper model from {model_path} ({args.device}/{compute_type})...")
    model = WhisperModel(model_path, device=args.device, compute_type=compute_type)

    initial_prompt = paths.get("whisper_initial_prompt", "")
    results = {}
    for win in windows:
        key = win["key"]
        start = float(win["start"])
        dur = float(win["dur"])
        wav = raw_audio_dir / f"{key}.wav"
        segs, _ = model.transcribe(
            str(wav),
            language="zh",
            word_timestamps=True,
            vad_filter=False,
            initial_prompt=initial_prompt or None,
        )
        seg_list = []
        for seg in segs:
            words = []
            if seg.words:
                for w in seg.words:
                    words.append({
                        "word": w.word,
                        "rel_start": round(w.start, 3),
                        "rel_end": round(w.end, 3),
                        "abs_start": round(start + w.start, 3),
                        "abs_end": round(start + w.end, 3),
                    })
            seg_list.append({
                "text": seg.text.strip(),
                "rel_start": round(seg.start, 3),
                "rel_end": round(seg.end, 3),
                "abs_start": round(start + seg.start, 3),
                "abs_end": round(start + seg.end, 3),
                "words": words,
            })
        results[key] = {
            "file": win["file"],
            "win_start": start,
            "win_dur": dur,
            "segments": seg_list,
        }
        summary_txt = " / ".join(s["text"] for s in seg_list)
        print(f"[{key}] ({win['file']} @ {start:.2f}s+{dur:.2f}s): {summary_txt}")

    out_json = work_dir / "word_timestamps.json"
    out_json.write_text(json.dumps(results, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"Saved word timestamps -> {out_json}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
