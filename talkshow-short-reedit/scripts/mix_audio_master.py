#!/usr/bin/env python3
"""
Broadcast-grade audio mixer for re-edited talkshow short videos.

Combines normalized multi-cam original speech, TTS narrations, synthesized SFX,
multi-mood BGM cues, smooth sidechain speech ducking, soft tanh limiting,
and FFmpeg EBU R128 loudness normalization (-14 LUFS).

Usage:
    python mix_audio_master.py --manifest <project_manifest.json> [--timeline <timeline.json>]
"""

import argparse
import json
import pathlib
import subprocess
import numpy as np
from scipy.io import wavfile
from scipy.signal import butter, filtfilt

SR = 48000


def load_pcm_stereo(ffmpeg: str, cmd_in_args: list[str]) -> np.ndarray:
    raw = subprocess.check_output(
        [ffmpeg, "-v", "error"] + cmd_in_args + ["-ac", "2", "-ar", str(SR), "-f", "s16le", "-"]
    )
    return np.frombuffer(raw, dtype=np.int16).astype(np.float32).reshape(-1, 2) / 32768.0


def fade_edges(buf: np.ndarray, ms: float = 14.0) -> np.ndarray:
    n = int(SR * ms / 1000.0)
    if n <= 0 or len(buf) < 2 * n:
        return buf
    out = buf.copy()
    ramp = np.linspace(0.0, 1.0, n, dtype=np.float32)[:, None]
    out[:n] *= ramp
    out[-n:] *= ramp[::-1]
    return out


def butter_lowpass(data: np.ndarray, cutoff: float) -> np.ndarray:
    b, a = butter(4, cutoff / (0.5 * SR), btype="low")
    return filtfilt(b, a, data, axis=0).astype(np.float32)


def butter_bandpass(data: np.ndarray, lo: float, hi: float) -> np.ndarray:
    b, a = butter(3, [lo / (0.5 * SR), hi / (0.5 * SR)], btype="band")
    return filtfilt(b, a, data, axis=0).astype(np.float32)


def make_tick(dur: float = 0.045) -> np.ndarray:
    t = np.arange(int(SR * dur), dtype=np.float32) / SR
    click = np.sin(2 * np.pi * 1650 * t) * np.exp(-t * 140.0) + 0.5 * np.sin(2 * np.pi * 2400 * t) * np.exp(-t * 200.0)
    return np.repeat((click * 0.45)[:, None], 2, axis=1).astype(np.float32)


def make_boom(dur: float = 0.70) -> np.ndarray:
    n = int(SR * dur)
    t = np.arange(n, dtype=np.float32) / SR
    phase = 2 * np.pi * np.cumsum(64.0 * np.exp(-t * 3.8) + 28.0) / SR
    sub = np.sin(phase) * np.exp(-t * 4.5)
    rng = np.random.default_rng(42)
    burst = butter_lowpass((rng.standard_normal(n).astype(np.float32) * np.exp(-t * 35.0))[:, None], 420.0)[:, 0]
    mix = (0.78 * sub + 0.35 * burst) * np.minimum(1.0, t / 0.008)
    return np.repeat((mix * 0.85)[:, None], 2, axis=1).astype(np.float32)


def make_drum_slam(dur: float = 0.52) -> np.ndarray:
    n = int(SR * dur)
    t = np.arange(n, dtype=np.float32) / SR
    phase = 2 * np.pi * np.cumsum(92.0 * np.exp(-t * 9.0) + 34.0) / SR
    punch = np.sin(phase) * np.exp(-t * 6.5)
    rng = np.random.default_rng(101)
    crack = butter_bandpass(rng.standard_normal((n, 2)).astype(np.float32) * np.exp(-t[:, None] * 28.0), 220.0, 1400.0)
    env = np.minimum(1.0, t / 0.004)[:, None]
    return ((0.72 * np.repeat(punch[:, None], 2, axis=1) + 0.45 * crack) * env * 0.90).astype(np.float32)


def make_drum_tight(dur: float = 0.24) -> np.ndarray:
    n = int(SR * dur)
    t = np.arange(n, dtype=np.float32) / SR
    phase = 2 * np.pi * np.cumsum(120.0 * np.exp(-t * 14.0) + 46.0) / SR
    punch = np.sin(phase) * np.exp(-t * 11.0)
    rng = np.random.default_rng(77)
    snap = butter_bandpass(rng.standard_normal((n, 2)).astype(np.float32) * np.exp(-t[:, None] * 42.0), 350.0, 1800.0)
    return ((0.65 * np.repeat(punch[:, None], 2, axis=1) + 0.40 * snap) * 0.80).astype(np.float32)


def make_whoosh_riser(dur: float = 1.0) -> np.ndarray:
    n = int(SR * dur)
    t = np.linspace(0.0, 1.0, n, dtype=np.float32)
    rng = np.random.default_rng(19)
    noise = rng.standard_normal((n, 2)).astype(np.float32)
    low = butter_bandpass(noise, 120.0, 650.0)
    high = butter_bandpass(noise, 400.0, 2400.0)
    w = (t ** 1.8)[:, None]
    env = (np.sin(np.pi * np.minimum(1.0, t * 0.95)) ** 1.4)[:, None] * (0.25 + 0.75 * w)
    return (((1.0 - w) * low + w * high) * env * 0.48).astype(np.float32)


def make_resolve_hit(dur: float = 1.8) -> np.ndarray:
    t = np.arange(int(SR * dur), dtype=np.float32) / SR
    tone = 0.55 * np.sin(2 * np.pi * 110.0 * t) + 0.35 * np.sin(2 * np.pi * 164.8 * t) + 0.20 * np.sin(2 * np.pi * 220.0 * t)
    env = np.minimum(1.0, t / 0.04) * np.exp(-t * 1.9)
    return np.repeat((tone * env * 0.38)[:, None], 2, axis=1).astype(np.float32)


def place(canvas: np.ndarray, clip: np.ndarray, t_sec: float, gain: float = 1.0) -> None:
    i0 = int(round(t_sec * SR))
    if i0 < 0 or i0 >= len(canvas) or len(clip) == 0:
        return
    i1 = min(len(canvas), i0 + len(clip))
    canvas[i0:i1] += clip[: i1 - i0] * gain


def place_sfx(sfx_track: np.ndarray, fx: dict, seg_t0: float) -> None:
    kind = fx["kind"]
    at = seg_t0 + float(fx["at"])
    gain = float(fx.get("gain", 0.9))
    if kind == "ticks":
        tk = make_tick()
        tick_t, dt = at, 0.12
        end_t = seg_t0 + float(fx["end"]) - 0.02
        while tick_t < end_t:
            place(sfx_track, tk, tick_t, 0.75)
            tick_t += dt
            dt *= 1.09
    elif kind == "boom":
        place(sfx_track, make_boom(), at, gain)
    elif kind == "drum_slam":
        place(sfx_track, make_drum_slam(), at, gain)
    elif kind == "drum_hit_tight":
        place(sfx_track, make_drum_tight(), at, gain)
    elif kind == "whoosh_riser":
        place(sfx_track, make_whoosh_riser(float(fx.get("dur", 1.0))), at, gain)
    elif kind == "resolve_hit":
        place(sfx_track, make_resolve_hit(), at, gain)


def main() -> int:
    parser = argparse.ArgumentParser(description="Mix speech, TTS, SFX, BGM, and normalize to -14 LUFS.")
    parser.add_argument("--manifest", required=True, help="Path to project_manifest.json")
    parser.add_argument("--timeline", default=None, help="Path to timeline.json (default: <work_dir>/timeline.json)")
    parser.add_argument("--out", default=None, help="Output WAV path (default: <work_dir>/master_audio.wav)")
    args = parser.parse_args()

    manifest = json.loads(pathlib.Path(args.manifest).read_text(encoding="utf-8"))
    paths = manifest["paths"]
    root = pathlib.Path(paths["project_root"])
    work_dir = pathlib.Path(paths["work_dir"])
    ffmpeg = paths.get("ffmpeg", "ffmpeg")
    music_dir = work_dir / "music"
    tts_dir = work_dir / "tts"

    tl_path = pathlib.Path(args.timeline) if args.timeline else work_dir / "timeline.json"
    tl = json.loads(tl_path.read_text(encoding="utf-8"))
    total_dur = float(tl["total_dur"])
    total_samples = int(round(total_dur * SR))

    main_cam_dir = paths["raw_cams"]["main"]["dir"]
    default_stream = paths["raw_cams"]["main"].get("audio_stream", "0:a:1")

    speech_track = np.zeros((total_samples, 2), dtype=np.float32)
    speech_mask = np.zeros(total_samples, dtype=np.float32)
    sfx_track = np.zeros((total_samples, 2), dtype=np.float32)

    print("1. Extracting & normalizing speech + placing SFX...")
    for seg in tl["segments"]:
        au = seg["audio"]
        t0 = float(seg["t_start"])
        if au["type"] == "orig":
            cur = t0
            for part in au["parts"]:
                cam_dir = part.get("cam_dir", main_cam_dir)
                s_map = part.get("audio_stream", default_stream)
                arr = load_pcm_stereo(ffmpeg, [
                    "-ss", f"{float(part['in']):.3f}", "-t", f"{float(part['dur']):.3f}",
                    "-i", str(root / cam_dir / part["file"]),
                    "-map", s_map, "-af", "highpass=f=85",
                ])
                arr = fade_edges(arr, 14.0)
                rms = float(np.sqrt(np.mean(arr ** 2) + 1e-9))
                arr *= min(4.5, 0.125 / max(rms, 0.015))
                place(speech_track, arr, cur, 1.0)
                i0 = int(round(cur * SR))
                speech_mask[i0:min(total_samples, i0 + len(arr))] = 1.0
                cur += float(part["dur"])
        elif au["type"] == "tts":
            tts_file = pathlib.Path(au["path"]) if "path" in au else tts_dir / f"{au['key']}.mp3"
            arr = load_pcm_stereo(ffmpeg, ["-i", str(tts_file), "-af", "highpass=f=80"])
            arr = fade_edges(arr, 10.0)
            rms = float(np.sqrt(np.mean(arr ** 2) + 1e-9))
            arr *= min(3.0, 0.145 / max(rms, 0.015))
            pad_pre = float(au.get("pad_pre", 0.12))
            place(speech_track, arr, t0 + pad_pre, 1.0)
            i0 = int(round((t0 + pad_pre) * SR))
            speech_mask[i0:min(total_samples, i0 + len(arr))] = 1.0

        for fx in seg.get("sfx", []):
            place_sfx(sfx_track, fx, t0)

    print("2. Building multi-mood BGM bed + smooth sidechain ducking...")
    bgm_track = np.zeros((total_samples, 2), dtype=np.float32)
    for cue in manifest.get("bgm_cues", []):
        mp3_path = music_dir / cue["file"]
        if not mp3_path.exists():
            raise FileNotFoundError(f"Missing BGM track: {mp3_path}")
        t_s = float(cue["t_start"])
        t_e = min(total_dur, float(cue.get("t_end", total_dur)))
        dur = max(0.2, t_e - t_s)
        arr = load_pcm_stereo(ffmpeg, ["-ss", f"{float(cue.get('offset_sec', 0.0)):.2f}", "-t", f"{dur:.2f}", "-i", str(mp3_path)])
        rms = float(np.sqrt(np.mean(arr ** 2) + 1e-9))
        arr *= (0.095 / max(rms, 0.008)) * float(cue.get("base_gain", 0.36))
        n = len(arr)
        n_fi = min(n // 2, int(float(cue.get("fade_in", 0.4)) * SR))
        n_fo = min(n // 2, int(float(cue.get("fade_out", 0.6)) * SR))
        if n_fi > 0:
            arr[:n_fi] *= np.linspace(0.0, 1.0, n_fi, dtype=np.float32)[:, None]
        if n_fo > 0:
            arr[-n_fo:] *= np.linspace(1.0, 0.0, n_fo, dtype=np.float32)[:, None]
        place(bgm_track, arr, max(0.0, t_s), 1.0)

    duck_cfg = manifest.get("ducking", {})
    win = max(1, int(float(duck_cfg.get("window_sec", 0.40)) * SR))
    smooth_speech = np.convolve(speech_mask, np.ones(win, dtype=np.float32) / win, mode="same")
    duck = 1.0 - float(duck_cfg.get("speech_attenuation", 0.60)) * np.clip(smooth_speech, 0.0, 1.0)
    intro_until = int(float(duck_cfg.get("intro_boost_until_sec", 3.40)) * SR)
    if intro_until > 0:
        duck[:min(total_samples, intro_until)] = np.maximum(
            duck[:min(total_samples, intro_until)], float(duck_cfg.get("intro_min_gain", 1.15))
        )
    bgm_track *= duck[:, None]

    mix = 0.86 * np.tanh((speech_track + bgm_track + sfx_track * 0.72) / 0.86)
    raw_wav = work_dir / "master_raw.wav"
    master_wav = pathlib.Path(args.out) if args.out else work_dir / "master_audio.wav"
    wavfile.write(str(raw_wav), SR, np.clip(mix * 32767.0, -32767, 32767).astype(np.int16))

    target_lufs = float(manifest.get("project", {}).get("target_lufs", -14.0))
    print(f"3. Loudnorm -> {target_lufs:.1f} LUFS...")
    subprocess.run([
        ffmpeg, "-y", "-i", str(raw_wav),
        "-af", f"loudnorm=I={target_lufs:.1f}:TP=-1.2:LRA=8",
        "-t", f"{total_dur:.4f}", "-ar", str(SR), "-ac", "2", "-c:a", "pcm_s16le",
        str(master_wav),
    ], check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    raw_wav.unlink(missing_ok=True)
    print(f"Master audio saved: {master_wav} ({total_dur:.2f}s)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
