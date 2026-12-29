#!/usr/bin/env python3
"""Stream-download Bern YouTube videos in max quality, upload to Google Drive,
extract GPS-aligned ~10m keyframes, upload keyframe archive to Drive, and delete local video buffer.

Strictly bounds local disk usage to a single video buffer (<= ~4 GB) and enforces a minimum free-disk floor.
"""

from __future__ import annotations

import argparse
import bisect
import glob
import json
import math
import os
import re
import shutil
import subprocess
import sys
import tarfile
import time
from pathlib import Path

BASE = Path("/home/user/.gemini/antigravity/scratch/drivesim-bern-1to1")
META = BASE / "metadata"
BUF_DIR = BASE / "buffer_video"
KF_DIR = BASE / "keyframes"
STATE_PATH = META / "archive_state.json"

DRIVE_FOLDERS = {
    "root": "1O5_7gxLuYX8SHJmDB8lBdTuKT4wkBDtb",
    "videos_walked_be": "1g2WkUjUhGBiQhcLRB-OyymdmPiD_7s8G",
    "videos_4k_supplemental": "1MDIsbPistB2Xn6AY_gjEY8wprrjSVEDP",
    "keyframes_gps": "1GAUwIBXfZxHs-ZR_FOPGXIjv4lvR1APO",
    "qa_renders": "1Cqqo-3KAR4M_4U4hCPRFdo2I3L6aT0er",
    "metadata": "1gpzj31z8a4DoDe6F-4GjThKZmX8Uifwt",
}

NODE_BIN = "/home/user/.local/opt/node/bin/node"
MIN_FREE_GB = 12.0


def free_disk_gb(path: Path = BASE) -> float:
    return shutil.disk_usage(path).free / (1024.0**3)


def load_state() -> dict:
    if STATE_PATH.exists():
        return json.loads(STATE_PATH.read_text(encoding="utf-8"))
    return {"walks": {}, "supplemental": {}, "updated_at": 0}


def save_state(state: dict) -> None:
    state["updated_at"] = time.time()
    tmp = STATE_PATH.with_suffix(".tmp")
    tmp.write_text(json.dumps(state, indent=2), encoding="utf-8")
    tmp.replace(STATE_PATH)


def run_gdrive_upload(local_path: Path, parent_id: str, max_retries: int = 12) -> str:
    """Upload file to Google Drive via gdrive CLI with exponential backoff; return Drive file ID."""
    delay = 8.0
    last_err = ""
    for attempt in range(1, max_retries + 1):
        proc = subprocess.run(
            ["gdrive", "mutate", "upload", str(local_path), "--parent", parent_id],
            capture_output=True,
            text=True,
        )
        out = (proc.stdout or "") + "\n" + (proc.stderr or "")
        if proc.returncode == 0:
            m = re.search(r"ID:\s*([A-Za-z0-9_-]{15,})", out)
            if m:
                return m.group(1)
            m2 = re.search(r"\b([A-Za-z0-9_-]{25,})\b", out)
            return m2.group(1) if m2 else "UPLOADED_OK"
        last_err = out.strip()
        print(f"[gdrive] attempt {attempt}/{max_retries} failed: {last_err[:240]}", flush=True)
        if attempt < max_retries:
            time.sleep(delay)
            delay = min(65.0, delay * 1.6)
    raise RuntimeError(f"gdrive upload failed after {max_retries} retries: {last_err[:400]}")


def list_existing_drive_names(folder_id: str) -> dict[str, str]:
    """Return {filename: file_id} for files already present in a Drive folder."""
    proc = subprocess.run(
        ["gdrive", "readonly", "ls", folder_id, "--json"],
        capture_output=True,
        text=True,
    )
    if proc.returncode != 0:
        print(f"[gdrive] warning listing {folder_id}: {(proc.stderr or proc.stdout)[:200]}", flush=True)
        return {}
    try:
        items = json.loads(proc.stdout)
        if isinstance(items, dict):
            items = items.get("files", [])
        return {str(it.get("name", "")): str(it.get("id", "")) for it in items if isinstance(it, dict)}
    except Exception:
        return {}


def probe_video(video_path: Path) -> dict:
    proc = subprocess.run(
        [
            "ffprobe",
            "-v",
            "error",
            "-select_streams",
            "v:0",
            "-show_entries",
            "stream=width,height,codec_name,r_frame_rate:format=duration,size",
            "-of",
            "json",
            str(video_path),
        ],
        capture_output=True,
        text=True,
    )
    if proc.returncode != 0:
        return {"size_bytes": video_path.stat().st_size}
    data = json.loads(proc.stdout)
    st = (data.get("streams") or [{}])[0]
    fmt = data.get("format") or {}
    return {
        "width": st.get("width"),
        "height": st.get("height"),
        "codec": st.get("codec_name"),
        "fps": st.get("r_frame_rate"),
        "duration_s": float(fmt.get("duration") or 0.0),
        "size_bytes": int(fmt.get("size") or video_path.stat().st_size),
    }


def download_max_quality(url: str, out_stem: Path) -> Path:
    """Download max quality video+audio via yt-dlp into buffer_video, returning final file path."""
    BUF_DIR.mkdir(parents=True, exist_ok=True)
    # Clean any stale partial files for this stem
    for stale in glob.glob(str(out_stem) + ".*"):
        try:
            os.remove(stale)
        except OSError:
            pass

    cmd = [
        "nice",
        "-n",
        "15",
        "ionice",
        "-c3",
        "yt-dlp",
        "--compat-options",
        "no-certifi",
        "--js-runtimes",
        f"node:{NODE_BIN}",
        "--remote-components",
        "ejs:github",
        "-f",
        "bestvideo+bestaudio/best",
        "--merge-output-format",
        "mkv",
        "--retries",
        "5",
        "--fragment-retries",
        "5",
        "--concurrent-fragments",
        "4",
        "--no-playlist",
        "--newline",
        "-o",
        str(out_stem) + ".%(ext)s",
        url,
    ]
    proc = subprocess.run(cmd, capture_output=True, text=True)
    if proc.returncode != 0:
        raise RuntimeError(f"yt-dlp failed for {url}:\n{(proc.stderr or proc.stdout)[-800:]}")

    candidates = [
        Path(p)
        for p in glob.glob(str(out_stem) + ".*")
        if not p.endswith((".part", ".ytdl", ".temp"))
    ]
    if not candidates:
        raise FileNotFoundError(f"No output video found for {out_stem}")
    # Prefer merged mp4/mkv/webm
    candidates.sort(key=lambda p: p.stat().st_size, reverse=True)
    return candidates[0]


def interpolate_track(walk: dict, progress: float) -> tuple[float, float, float, float, float]:
    """Interpolate (lat, lon, wx, wz, heading_deg) along the walk track for progress in [0, 1]."""
    cum = walk["cum_m"]
    pts_ll = walk["track_ll"]
    pts_w = walk["track_world"]
    total_m = cum[-1] if cum else 0.0
    if not pts_w or total_m <= 0.0:
        return (0.0, 0.0, 0.0, 0.0, 0.0)

    target_m = max(0.0, min(total_m, progress * total_m))
    idx = bisect.bisect_right(cum, target_m) - 1
    idx = max(0, min(len(pts_w) - 2, idx))
    d0, d1 = cum[idx], cum[idx + 1]
    frac = 0.0 if d1 <= d0 else (target_m - d0) / (d1 - d0)

    lat = pts_ll[idx][0] + frac * (pts_ll[idx + 1][0] - pts_ll[idx][0])
    lon = pts_ll[idx][1] + frac * (pts_ll[idx + 1][1] - pts_ll[idx][1])
    wx = pts_w[idx][0] + frac * (pts_w[idx + 1][0] - pts_w[idx][0])
    wz = pts_w[idx][1] + frac * (pts_w[idx + 1][1] - pts_w[idx][1])

    # Heading in compass degrees (0=North, 90=East, 180=South, 270=West); +wx=East, +wz=South -> North=-dz
    dx = pts_w[idx + 1][0] - pts_w[idx][0]
    dz = pts_w[idx + 1][1] - pts_w[idx][1]
    heading = (math.degrees(math.atan2(dx, -dz)) + 360.0) % 360.0
    return lat, lon, wx, wz, heading


def extract_gps_keyframes(
    video_path: Path,
    walk: dict,
    duration_s: float,
    spacing_m: float = 10.0,
    keep_local: bool = False,
) -> tuple[int, str]:
    """Extract ~1 frame every `spacing_m` meters, write frames.json, tar+upload to Drive."""
    num = walk["number"]
    wdir = KF_DIR / f"walk_{num:03d}"
    if wdir.exists():
        shutil.rmtree(wdir)
    wdir.mkdir(parents=True, exist_ok=True)

    track_m = max(100.0, float(walk.get("track_length_m", 1000.0)))
    dur = max(10.0, duration_s or float(walk.get("video_length_s", 600.0)))
    target_frames = max(20, min(700, int(round(track_m / spacing_m))))
    step_s = max(2.0, dur / target_frames)

    cmd = [
        "nice",
        "-n",
        "15",
        "ionice",
        "-c3",
        "ffmpeg",
        "-y",
        "-v",
        "error",
        "-threads",
        "2",
        "-skip_frame",
        "nokey",
        "-i",
        str(video_path),
        "-vf",
        f"fps=1/{step_s:.4f},scale=1280:-2",
        "-q:v",
        "4",
        str(wdir / "f_%05d.jpg"),
    ]
    proc = subprocess.run(cmd, capture_output=True, text=True)
    if proc.returncode != 0:
        raise RuntimeError(f"ffmpeg keyframe extraction failed: {proc.stderr[:400]}")

    jpgs = sorted(wdir.glob("f_*.jpg"))
    frames_meta = []
    n = len(jpgs)
    for i, jp in enumerate(jpgs):
        t_sec = min(dur, (i + 0.5) * step_s)
        prog = t_sec / dur if dur > 0 else 0.0
        lat, lon, wx, wz, heading = interpolate_track(walk, prog)
        frames_meta.append({
            "file": jp.name,
            "walk": num,
            "video_slug": walk["video_slug"],
            "t_sec": round(t_sec, 2),
            "progress": round(prog, 5),
            "lat": round(lat, 6),
            "lon": round(lon, 6),
            "wx": round(wx, 2),
            "wz": round(wz, 2),
            "heading_deg": round(heading, 1),
            "tile": [int(math.floor((wx + 200000.0) / 500.0)), int(math.floor((wz + 200000.0) / 500.0))],
        })

    manifest = {
        "walk": num,
        "name": walk["name"],
        "date": walk["date"],
        "video_slug": walk["video_slug"],
        "reversed": walk["reversed"],
        "duration_s": round(dur, 2),
        "track_length_m": walk["track_length_m"],
        "step_s": round(step_s, 3),
        "frame_count": n,
        "frames": frames_meta,
    }
    (wdir / "frames.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")

    # Pack tar and upload to Google Drive keyframes_gps folder
    tar_path = BUF_DIR / f"walk_{num:03d}_{walk['video_slug']}_keyframes.tar"
    with tarfile.open(tar_path, "w") as tf:
        tf.add(wdir, arcname=f"walk_{num:03d}")

    kf_drive_id = run_gdrive_upload(tar_path, DRIVE_FOLDERS["keyframes_gps"])
    try:
        tar_path.unlink()
    except OSError:
        pass

    if not keep_local:
        # Keep only frames.json locally to save disk; JPEGs are safe in Drive tar
        for jp in jpgs:
            try:
                jp.unlink()
            except OSError:
                pass

    return n, kf_drive_id


def process_walk(
    walk: dict,
    state: dict,
    existing_drive: dict[str, str],
    keep_local_kf: bool,
    spacing_m: float,
) -> None:
    num = walk["number"]
    key = f"walk_{num:03d}"
    slug = walk["video_slug"]
    fname = f"bern_walk_{num:03d}_{slug}.mp4"

    prev = state["walks"].get(key, {})
    if prev.get("video_drive_id") and prev.get("keyframes_drive_id"):
        print(f"[skip] {key} ({slug}) already archived + keyframes extracted", flush=True)
        return

    fgb = free_disk_gb()
    if fgb < MIN_FREE_GB:
        raise RuntimeError(f"Low disk space ({fgb:.2f} GiB < {MIN_FREE_GB} GiB floor); aborting safely")

    t0 = time.time()
    print(f"[start] {key} | {walk['name']} | slug={slug} | est={walk['video_length_s']}s | free={fgb:.1f} GiB", flush=True)

    # Clear buffer before download
    for old in BUF_DIR.glob("*"):
        if old.is_file():
            old.unlink()

    out_stem = BUF_DIR / f"bern_walk_{num:03d}_{slug}"
    video_path = download_max_quality(walk["youtube_url"], out_stem)
    info = probe_video(video_path)
    sz_mb = info.get("size_bytes", 0) / (1024.0 * 1024.0)
    print(f"  [downloaded] {video_path.name} | {info.get('width')}x{info.get('height')} {info.get('codec')} | {sz_mb:.1f} MiB in {time.time()-t0:.1f}s", flush=True)

    # Upload max-quality video to Google Drive (skip re-upload if already on Drive with exact name)
    t_up = time.time()
    if video_path.name in existing_drive:
        vid_drive_id = existing_drive[video_path.name]
        print(f"  [drive-exists] {video_path.name} -> {vid_drive_id}", flush=True)
    else:
        vid_drive_id = run_gdrive_upload(video_path, DRIVE_FOLDERS["videos_walked_be"])
        existing_drive[video_path.name] = vid_drive_id
        print(f"  [drive-uploaded] {video_path.name} -> {vid_drive_id} in {time.time()-t_up:.1f}s", flush=True)

    # Extract GPS-aligned keyframes & upload keyframe tar to Drive
    t_kf = time.time()
    n_frames, kf_drive_id = extract_gps_keyframes(
        video_path,
        walk,
        duration_s=info.get("duration_s", 0.0),
        spacing_m=spacing_m,
        keep_local=keep_local_kf,
    )
    print(f"  [keyframes] {n_frames} frames -> Drive {kf_drive_id} (keep_local={keep_local_kf}) in {time.time()-t_kf:.1f}s", flush=True)

    # Immediately delete raw local video buffer!
    try:
        video_path.unlink()
    except OSError:
        pass

    state["walks"][key] = {
        "number": num,
        "name": walk["name"],
        "date": walk["date"],
        "video_slug": slug,
        "filename": video_path.name,
        "video_drive_id": vid_drive_id,
        "keyframes_drive_id": kf_drive_id,
        "keyframes_count": n_frames,
        "keep_local_keyframes": keep_local_kf,
        "probe": info,
        "archived_at": time.time(),
    }
    save_state(state)
    print(f"[done] {key} total={time.time()-t0:.1f}s | free={free_disk_gb():.1f} GiB", flush=True)


def process_supplemental(item: dict, state: dict, existing_drive: dict[str, str], keep_local_kf: bool) -> None:
    sid = item["id"]
    slug = item["video_slug"]
    prev = state["supplemental"].get(sid, {})
    if prev.get("video_drive_id"):
        print(f"[skip-supp] {sid} ({slug}) already archived", flush=True)
        return

    fgb = free_disk_gb()
    if fgb < MIN_FREE_GB:
        raise RuntimeError(f"Low disk space ({fgb:.2f} GiB < {MIN_FREE_GB} GiB)")

    for old in BUF_DIR.glob("*"):
        if old.is_file():
            old.unlink()

    t0 = time.time()
    url = item.get("url") or f"https://www.youtube.com/watch?v={slug}"
    print(f"[start-supp] {sid} | {item.get('title', slug)} | free={fgb:.1f} GiB", flush=True)
    out_stem = BUF_DIR / f"bern_supp_{sid}_{slug}"
    video_path = download_max_quality(url, out_stem)
    info = probe_video(video_path)
    sz_mb = info.get("size_bytes", 0) / (1024.0 * 1024.0)
    print(f"  [downloaded] {video_path.name} | {info.get('width')}x{info.get('height')} | {sz_mb:.1f} MiB in {time.time()-t0:.1f}s", flush=True)

    if video_path.name in existing_drive:
        vid_drive_id = existing_drive[video_path.name]
    else:
        vid_drive_id = run_gdrive_upload(video_path, DRIVE_FOLDERS["videos_4k_supplemental"])
        existing_drive[video_path.name] = vid_drive_id

    # Extract sample frames every 15s for 4K architectural detail reference
    kf_drive_id = ""
    n_frames = 0
    if item.get("extract_frames", True):
        sdir = KF_DIR / f"supp_{sid}"
        if sdir.exists():
            shutil.rmtree(sdir)
        sdir.mkdir(parents=True, exist_ok=True)
        dur = max(10.0, info.get("duration_s", 300.0))
        step_s = max(8.0, dur / 180.0)
        subprocess.run(
            [
                "ffmpeg", "-y", "-v", "error", "-i", str(video_path),
                "-vf", f"fps=1/{step_s:.4f},scale=1600:-2",
                "-q:v", "3",
                str(sdir / "f_%05d.jpg"),
            ],
            check=True,
        )
        jpgs = sorted(sdir.glob("f_*.jpg"))
        n_frames = len(jpgs)
        (sdir / "meta.json").write_text(json.dumps({"id": sid, "item": item, "probe": info, "step_s": step_s, "frames": n_frames}, indent=2))
        tar_path = BUF_DIR / f"supp_{sid}_{slug}_keyframes.tar"
        with tarfile.open(tar_path, "w") as tf:
            tf.add(sdir, arcname=f"supp_{sid}")
        kf_drive_id = run_gdrive_upload(tar_path, DRIVE_FOLDERS["keyframes_gps"])
        tar_path.unlink(missing_ok=True)
        if not keep_local_kf:
            for jp in jpgs:
                jp.unlink(missing_ok=True)

    video_path.unlink(missing_ok=True)
    state["supplemental"][sid] = {
        "id": sid,
        "title": item.get("title", ""),
        "video_slug": slug,
        "filename": video_path.name,
        "video_drive_id": vid_drive_id,
        "keyframes_drive_id": kf_drive_id,
        "keyframes_count": n_frames,
        "probe": info,
        "archived_at": time.time(),
    }
    save_state(state)
    print(f"[done-supp] {sid} -> Drive {vid_drive_id} ({n_frames} frames) in {time.time()-t0:.1f}s", flush=True)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--walks", help="Comma-separated walk numbers (e.g. 11,16,95)")
    ap.add_argument("--priority-top", type=int, default=0, help="Process top N priority Altstadt walks")
    ap.add_argument("--all-walks", action="store_true", help="Process all 107 walks in priority order")
    ap.add_argument("--keep-local-top", type=int, default=16, help="Keep local JPEGs for top N priority walks")
    ap.add_argument("--spacing-m", type=float, default=10.0, help="Target keyframe spacing in meters")
    ap.add_argument("--supplemental", help="Path to supplemental videos JSON")
    ap.add_argument("--keep-local-supp", action="store_true", help="Keep supplemental keyframes locally")
    args = ap.parse_args()

    idx = json.loads((META / "bern_walks_index.json").read_text(encoding="utf-8"))
    by_num = {w["number"]: w for w in idx["walks"]}
    prio = idx["priority_order_from_altstadt"]
    keep_set = set(prio[: args.keep_local_top])

    state = load_state()

    if args.supplemental:
        supp_list = json.loads(Path(args.supplemental).read_text(encoding="utf-8"))
        existing_supp = list_existing_drive_names(DRIVE_FOLDERS["videos_4k_supplemental"])
        for item in supp_list:
            try:
                process_supplemental(item, state, existing_supp, keep_local_kf=args.keep_local_supp)
            except Exception as e:
                print(f"[ERROR-supp] {item.get('id')}: {e}", flush=True)

    target_nums: list[int] = []
    if args.walks:
        target_nums = [int(x.strip()) for x in args.walks.split(",") if x.strip()]
    elif args.priority_top > 0:
        target_nums = prio[: args.priority_top]
    elif args.all_walks:
        target_nums = prio

    if target_nums:
        existing_walks = list_existing_drive_names(DRIVE_FOLDERS["videos_walked_be"])
        for num in target_nums:
            w = by_num[num]
            try:
                process_walk(
                    w,
                    state,
                    existing_walks,
                    keep_local_kf=(num in keep_set),
                    spacing_m=args.spacing_m,
                )
            except Exception as e:
                print(f"[ERROR-walk] Walk {num} ({w['video_slug']}): {e}", flush=True)
                # Clean buffer on failure so disk never accumulates
                for old in BUF_DIR.glob("*"):
                    if old.is_file():
                        old.unlink(missing_ok=True)

    # Also upload latest archive_state.json to metadata folder
    try:
        if STATE_PATH.exists():
            run_gdrive_upload(STATE_PATH, DRIVE_FOLDERS["metadata"])
    except Exception as e:
        print(f"[warn] state upload: {e}", flush=True)


if __name__ == "__main__":
    main()
