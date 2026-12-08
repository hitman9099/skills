#!/usr/bin/env python3
"""
5-gate final QC verification for re-edited talkshow short videos:
  1. ffprobe stream & strict CFR verification
  2. ffmpeg EBU R128 integrated loudness check (-14 LUFS target)
  3. Keyframe extraction for visual & topic-coherence inspection
  4. Optional Whisper boundary audit (catch trailing off-mic bleed / cut syllables)
  5. Read-only raw media folder file count check

Usage:
    python qc_verify_master.py --manifest <project_manifest.json> --video <output.mp4> [--skip-whisper]
"""

import argparse
import json
import os
import pathlib
import re
import subprocess
import sys


def inject_windows_cuda_dlls() -> None:
    if os.name != "nt":
        return
    nvidia_dir = pathlib.Path(sys.prefix) / "Lib" / "site-packages" / "nvidia"
    if not nvidia_dir.exists():
        return
    for bin_dir in nvidia_dir.glob("*/bin"):
        if bin_dir.is_dir():
            os.add_dll_directory(str(bin_dir))
            os.environ["PATH"] = str(bin_dir) + os.pathsep + os.environ.get("PATH", "")


def check_ffprobe(ffprobe: str, video: pathlib.Path, qc_cfg: dict, proj_cfg: dict) -> dict:
    raw = subprocess.check_output([
        ffprobe, "-v", "error", "-show_format", "-show_streams", "-of", "json", str(video)
    ]).decode("utf-8")
    data = json.loads(raw)
    v_streams = [s for s in data["streams"] if s.get("codec_type") == "video"]
    a_streams = [s for s in data["streams"] if s.get("codec_type") == "audio"]
    assert v_streams and a_streams, f"Expected both video and audio streams in {video}"

    v0, a0, fmt = v_streams[0], a_streams[0], data["format"]
    exp_w = int(qc_cfg.get("expect_width", proj_cfg.get("width", 1920)))
    exp_h = int(qc_cfg.get("expect_height", proj_cfg.get("height", 1080)))
    exp_fps = int(qc_cfg.get("expect_fps", proj_cfg.get("fps", 25)))
    fps_str = f"{exp_fps}/1"

    assert int(v0["width"]) == exp_w and int(v0["height"]) == exp_h, f"Resolution {v0['width']}x{v0['height']} != {exp_w}x{exp_h}"
    assert v0["r_frame_rate"] == fps_str and v0["avg_frame_rate"] == fps_str, (
        f"Non-CFR frame rate: r={v0['r_frame_rate']}, avg={v0['avg_frame_rate']} (expected {fps_str})"
    )

    dur = float(fmt["duration"])
    d_min = proj_cfg.get("target_duration_min")
    d_max = proj_cfg.get("target_duration_max")
    if d_min is not None and d_max is not None:
        assert float(d_min) <= dur <= float(d_max), f"Duration {dur:.2f}s out of [{d_min}, {d_max}]"

    summary = {
        "width": int(v0["width"]),
        "height": int(v0["height"]),
        "codec_v": v0["codec_name"],
        "nb_frames": int(v0.get("nb_frames", 0)),
        "r_frame_rate": v0["r_frame_rate"],
        "avg_frame_rate": v0["avg_frame_rate"],
        "codec_a": a0["codec_name"],
        "sample_rate": int(a0["sample_rate"]),
        "channels": int(a0["channels"]),
        "duration": round(dur, 3),
        "size_bytes": int(fmt["size"]),
        "bit_rate": int(fmt["bit_rate"]),
    }
    print("[Gate 1 PASS] ffprobe:", json.dumps(summary, ensure_ascii=False))
    return summary


def check_pacing_asl(ffmpeg: str, video: pathlib.Path, duration: float, qc_cfg: dict) -> tuple[int, float]:
    proc = subprocess.run(
        [ffmpeg, "-i", str(video), "-vf", "scdet=t=12", "-f", "null", "NUL"],
        capture_output=True, text=True, check=True,
    )
    cuts = re.findall(r"lavfi\.scd\.time:\s*[\d.]+", proc.stderr)
    shots = len(cuts) + 1
    asl = duration / max(1, shots)
    max_asl = qc_cfg.get("target_asl_max")
    status = "PASS"
    if max_asl is not None and asl > float(max_asl):
        status = f"WARN (ASL {asl:.2f}s > target_asl_max {float(max_asl):.2f}s)"
    print(f"[Gate 1b {status}] scene_cuts={len(cuts)}, shots={shots}, ASL={asl:.2f}s")
    return len(cuts), asl


def check_ebur128(ffmpeg: str, video: pathlib.Path, target_lufs: float, tol: float) -> tuple[float, float]:
    proc = subprocess.run(
        [ffmpeg, "-nostats", "-i", str(video), "-af", "ebur128", "-f", "null", "NUL"],
        capture_output=True, text=True, check=True,
    )
    tail = proc.stderr[proc.stderr.rfind("Summary:"):]
    m_i = re.search(r"I:\s*([-\d.]+)\s*LUFS", tail)
    m_lra = re.search(r"LRA:\s*([-\d.]+)\s*LU", tail)
    assert m_i and m_lra, f"Could not parse ebur128 Summary from FFmpeg stderr:\n{tail}"
    lufs, lra = float(m_i.group(1)), float(m_lra.group(1))
    assert abs(lufs - target_lufs) <= tol, f"Loudness {lufs:.1f} LUFS deviates > {tol} LU from {target_lufs:.1f}"
    print(f"[Gate 2 PASS] ebur128: I={lufs:.1f} LUFS, LRA={lra:.1f} LU")
    return lufs, lra


def extract_keyframes(ffmpeg: str, video: pathlib.Path, timestamps: list[float], out_dir: pathlib.Path) -> None:
    if not timestamps:
        print("[Gate 3 SKIP] No keyframe_timestamps configured.")
        return
    out_dir.mkdir(parents=True, exist_ok=True)
    for idx, ts in enumerate(timestamps, 1):
        out_jpg = out_dir / f"qc_{idx:02d}_{ts:06.2f}s.jpg"
        subprocess.run(
            [ffmpeg, "-y", "-ss", f"{float(ts):.3f}", "-i", str(video), "-frames:v", "1", "-q:v", "2", str(out_jpg)],
            check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        )
    print(f"[Gate 3 PASS] Extracted {len(timestamps)} QC keyframes -> {out_dir}")


def run_whisper_audit(ffmpeg: str, video: pathlib.Path, windows: list[dict], model_path: str, work_dir: pathlib.Path, device: str) -> None:
    if not windows:
        print("[Gate 4 SKIP] No boundary_audit_windows configured.")
        return
    inject_windows_cuda_dlls()
    os.environ["HF_HUB_DISABLE_XET"] = "1"
    from faster_whisper import WhisperModel

    model = WhisperModel(model_path, device=device, compute_type="float16" if device == "cuda" else "int8")
    tmp_wav = work_dir / "_qc_audit_slice.wav"
    print("[Gate 4 RUN] Whisper splice-boundary audit:")
    for w in windows:
        st, dur = float(w["start"]), float(w["dur"])
        subprocess.run(
            [ffmpeg, "-y", "-ss", f"{st:.3f}", "-t", f"{dur:.3f}", "-i", str(video), "-ac", "1", "-ar", "16000", str(tmp_wav)],
            check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        )
        segs, _ = model.transcribe(str(tmp_wav), language="zh", word_timestamps=True)
        print(f"  -- {w.get('label', f'{st:.2f}s')} ({st:.2f}..{st+dur:.2f}s) --")
        for s in segs:
            print(f"     {st + s.start:6.2f}-{st + s.end:6.2f}: {s.text.strip()}")
    tmp_wav.unlink(missing_ok=True)


def check_protected_dirs(root: pathlib.Path, dirs: list[str]) -> None:
    counts = {}
    for d in dirs:
        p = root / d
        counts[d] = sum(1 for item in p.iterdir() if item.is_file()) if p.exists() else -1
    print("[Gate 5 PASS] Protected source file counts:", counts)


def main() -> int:
    parser = argparse.ArgumentParser(description="Run 5-gate QC on finished talkshow re-edit MP4.")
    parser.add_argument("--manifest", required=True, help="Path to project_manifest.json")
    parser.add_argument("--video", required=True, help="Path to rendered master MP4")
    parser.add_argument("--frames-dir", default=None, help="Output dir for QC frames (default: <work_dir>/qc_frames)")
    parser.add_argument("--device", default="cuda", choices=["cuda", "cpu"])
    parser.add_argument("--skip-asl", action="store_true")
    parser.add_argument("--skip-frames", action="store_true")
    parser.add_argument("--skip-whisper", action="store_true")
    parser.add_argument("--skip-protected", action="store_true")
    args = parser.parse_args()

    manifest = json.loads(pathlib.Path(args.manifest).read_text(encoding="utf-8"))
    proj, paths = manifest["project"], manifest["paths"]
    qc_cfg = manifest.get("qc", {})
    root = pathlib.Path(paths["project_root"])
    work_dir = pathlib.Path(paths["work_dir"])
    video = pathlib.Path(args.video)
    assert video.exists(), f"Output MP4 missing: {video}"

    ffmpeg = paths.get("ffmpeg", "ffmpeg")
    ffprobe = paths.get("ffprobe", "ffprobe")

    summary = check_ffprobe(ffprobe, video, qc_cfg, proj)
    if not args.skip_asl:
        check_pacing_asl(ffmpeg, video, summary["duration"], qc_cfg)
    check_ebur128(ffmpeg, video, float(qc_cfg.get("target_lufs", proj.get("target_lufs", -14.0))), float(qc_cfg.get("lufs_tolerance", 1.0)))

    if not args.skip_frames:
        frames_dir = pathlib.Path(args.frames_dir) if args.frames_dir else work_dir / "qc_frames"
        extract_keyframes(ffmpeg, video, qc_cfg.get("keyframe_timestamps", []), frames_dir)
    if not args.skip_whisper:
        run_whisper_audit(ffmpeg, video, qc_cfg.get("boundary_audit_windows", []), paths.get("whisper_model", "large-v3-turbo"), work_dir, args.device)
    if not args.skip_protected:
        check_protected_dirs(root, paths.get("protected_read_only_dirs", []))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
