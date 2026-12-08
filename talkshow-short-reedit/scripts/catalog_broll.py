#!/usr/bin/env python3
"""
Catalog all MP4 B-roll / reaction clips in a directory into labeled contact sheets
plus durations.json for rapid shot selection.

Usage:
    python catalog_broll.py --dir <broll_dir> --out <catalog_dir> [--cols 5] [--rows 5]
"""

import argparse
import json
import pathlib
import subprocess
from concurrent.futures import ThreadPoolExecutor
from PIL import Image, ImageDraw


def probe_and_grab(task: tuple[pathlib.Path, pathlib.Path, str, str]) -> tuple[str, float]:
    clip_path, thumb_dir, ffmpeg, ffprobe = task
    dur = float(
        subprocess.check_output([
            ffprobe, "-v", "error", "-show_entries", "format=duration",
            "-of", "default=noprint_wrappers=1:nokey=1", str(clip_path),
        ]).decode().strip()
    )
    thumb_path = thumb_dir / f"{clip_path.stem}.jpg"
    sample_ts = min(1.5, max(0.2, dur * 0.35))
    subprocess.run(
        [
            ffmpeg, "-y", "-ss", f"{sample_ts:.2f}", "-i", str(clip_path),
            "-frames:v", "1", "-vf", "scale=384:216", "-q:v", "4", str(thumb_path),
        ],
        check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
    )
    return clip_path.stem, round(dur, 2)


def main() -> int:
    parser = argparse.ArgumentParser(description="Build labeled contact sheets for B-roll & reaction clips.")
    parser.add_argument("--dir", required=True, help="Directory containing source B-roll MP4 clips")
    parser.add_argument("--out", required=True, help="Output catalog directory")
    parser.add_argument("--cols", type=int, default=5)
    parser.add_argument("--rows", type=int, default=5)
    parser.add_argument("--workers", type=int, default=8)
    parser.add_argument("--ffmpeg", default="ffmpeg")
    parser.add_argument("--ffprobe", default="ffprobe")
    args = parser.parse_args()

    bdir = pathlib.Path(args.dir)
    out_dir = pathlib.Path(args.out)
    thumb_dir = out_dir / "thumbs"
    thumb_dir.mkdir(parents=True, exist_ok=True)

    clips = sorted(p for p in bdir.iterdir() if p.is_file() and p.suffix.lower() in (".mp4", ".mov"))
    assert clips, f"No video clips found in {bdir}"

    tasks = [(c, thumb_dir, args.ffmpeg, args.ffprobe) for c in clips]
    with ThreadPoolExecutor(max_workers=args.workers) as pool:
        durs = dict(pool.map(probe_and_grab, tasks))
    (out_dir / "durations.json").write_text(json.dumps(durs, ensure_ascii=False, indent=2), encoding="utf-8")

    thumbs = sorted(thumb_dir.glob("*.jpg"))
    tw, th = 384, 216
    per = args.cols * args.rows
    sheets = []
    for si in range((len(thumbs) + per - 1) // per):
        canvas = Image.new("RGB", (args.cols * tw, args.rows * th), (0, 0, 0))
        draw = ImageDraw.Draw(canvas)
        for k in range(min(per, len(thumbs) - si * per)):
            tp = thumbs[si * per + k]
            x, y = (k % args.cols) * tw, (k // args.cols) * th
            with Image.open(tp) as im:
                canvas.paste(im.convert("RGB"), (x, y))
            draw.rectangle([x + 2, y + 2, x + 158, y + 22], fill=(0, 0, 0))
            draw.text((x + 6, y + 5), f"{tp.stem} ({durs.get(tp.stem, 0):.1f}s)", fill=(255, 255, 0))
        sheet_path = out_dir / f"broll_{si:02d}.jpg"
        canvas.save(sheet_path, quality=88)
        sheets.append(sheet_path.name)

    print(f"Cataloged {len(clips)} clips into {len(sheets)} sheets -> {out_dir}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
