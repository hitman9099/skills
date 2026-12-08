#!/usr/bin/env python3
"""
Parallel 2-pass libvidstab B-roll pre-stabilizer with strict CFR normalization.

Uses relative .trf paths + cwd=stab_dir to avoid Windows drive-letter colon parsing errors
in FFmpeg's libvidstab filtergraph parser.

Usage:
    python stabilize_broll.py --manifest <project_manifest.json> [--workers 4] [--codec h264_nvenc]
"""

import argparse
import json
import pathlib
import subprocess
from concurrent.futures import ProcessPoolExecutor, as_completed


def stabilize_one(job: dict) -> tuple[str, str]:
    cid = job["id"]
    src = pathlib.Path(job["src"])
    stab_dir = pathlib.Path(job["stab_dir"])
    out_mp4 = stab_dir / f"{cid}_stab_{job['fps']}cfr.mp4"
    if not job["force"] and out_mp4.exists() and out_mp4.stat().st_size > 100000:
        return cid, "cached"

    trf_name = f"t_{cid}.trf"
    in_args = ["-t", f"{float(job['max_dur']):.3f}", "-i", str(src)] if job.get("max_dur") else ["-i", str(src)]
    extra_vf = f"crop={job['crop']}," if job.get("crop") else ""
    fps = int(job["fps"])
    w, h = int(job["width"]), int(job["height"])

    # Pass 1: motion analysis (relative trf filename inside cwd=stab_dir)
    p1_vf = f"{extra_vf}vidstabdetect=shakiness=8:accuracy=15:result={trf_name}"
    subprocess.run(
        [job["ffmpeg"], "-y"] + in_args + ["-vf", p1_vf, "-f", "null", "NUL"],
        cwd=str(stab_dir), check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
    )

    # Pass 2: smooth transform + resize + strict CFR encode
    p2_vf = (
        f"{extra_vf}vidstabtransform=input={trf_name}:smoothing=24:optzoom=1:zoom=3:interpol=bicubic,"
        f"unsharp=3:3:0.35:3:3:0.15,scale={w}:{h}:flags=lanczos,"
        f"fps={fps},setpts=N/({fps}*TB),format=yuv420p"
    )
    codec_args = (
        ["-c:v", "h264_nvenc", "-preset", "p5", "-cq", "17", "-rc", "vbr"]
        if job["codec"] == "h264_nvenc"
        else ["-c:v", "libx264", "-preset", "medium", "-crf", "17"]
    )
    subprocess.run(
        [
            job["ffmpeg"], "-y"] + in_args + [
            "-vf", p2_vf, "-r", str(fps), "-fps_mode", "cfr",
            *codec_args, "-video_track_timescale", "12800", "-write_tmcd", "0", "-an",
            out_mp4.name,
        ],
        cwd=str(stab_dir), check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
    )

    trf_path = stab_dir / trf_name
    if trf_path.exists():
        trf_path.unlink()

    dur = subprocess.check_output([
        job["ffprobe"], "-v", "error", "-show_entries", "format=duration",
        "-of", "default=noprint_wrappers=1:nokey=1", str(out_mp4),
    ]).decode().strip()
    return cid, f"done ({float(dur):.2f}s)"


def main() -> int:
    parser = argparse.ArgumentParser(description="Pre-stabilize B-roll clips with 2-pass libvidstab.")
    parser.add_argument("--manifest", required=True, help="Path to project_manifest.json")
    parser.add_argument("--workers", type=int, default=4, help="Parallel worker count")
    parser.add_argument("--codec", default="h264_nvenc", choices=["h264_nvenc", "libx264"])
    parser.add_argument("--force", action="store_true", help="Re-stabilize cached clips")
    args = parser.parse_args()

    manifest = json.loads(pathlib.Path(args.manifest).read_text(encoding="utf-8"))
    proj = manifest["project"]
    paths = manifest["paths"]
    root = pathlib.Path(paths["project_root"])
    stab_dir = pathlib.Path(paths["work_dir"]) / "stab"
    stab_dir.mkdir(parents=True, exist_ok=True)

    clips = manifest.get("stabilize_clips", [])
    if not clips:
        print("No stabilize_clips listed in manifest.")
        return 0

    jobs = []
    for clip in clips:
        src = root / clip["src_rel"]
        if not src.exists():
            raise FileNotFoundError(f"Missing B-roll source: {src}")
        jobs.append({
            "id": clip["id"],
            "src": str(src),
            "max_dur": clip.get("max_dur"),
            "crop": clip.get("crop"),
            "stab_dir": str(stab_dir),
            "ffmpeg": paths.get("ffmpeg", "ffmpeg"),
            "ffprobe": paths.get("ffprobe", "ffprobe"),
            "width": proj.get("width", 1920),
            "height": proj.get("height", 1080),
            "fps": proj.get("fps", 25),
            "codec": args.codec,
            "force": args.force,
        })

    print(f"Pre-stabilizing {len(jobs)} B-roll clips (workers={args.workers}, codec={args.codec})...")
    with ProcessPoolExecutor(max_workers=args.workers) as pool:
        futs = [pool.submit(stabilize_one, job) for job in jobs]
        for fut in as_completed(futs):
            cid, status = fut.result()
            print(f"  [{cid}] {status}", flush=True)
    print("All B-roll clips ready in", stab_dir)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
