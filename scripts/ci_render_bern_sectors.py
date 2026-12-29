#!/usr/bin/env python3
"""Render DriveSim C++ EGL QA views for requested Bern sectors inside CI or locally."""

from __future__ import annotations

import argparse
import json
import math
import os
import subprocess
from pathlib import Path

BASE = Path(__file__).resolve().parent.parent


def build_shots_for_sector(sec: dict, out_dir: Path) -> list[dict]:
    sid = sec["id"]
    x0, z0, x1, z1 = sec["bbox"]
    cx, cz = (x0 + x1) * 0.5, (z0 + z1) * 0.5
    sx, sz = max(80.0, x1 - x0), max(80.0, z1 - z0)
    shots = [
        {
            "out": str(out_dir / f"{sid}_overview_nw.jpg"),
            "pos": [cx - sx * 0.42, 65.0, cz - sz * 0.42],
            "eye_above_ground": 65.0,
            "target": [cx, 6.0, cz],
            "target_above_ground": 6.0,
            "fov": 58.0,
            "w": 1280,
            "h": 720,
            "hour": 14.5,
        },
        {
            "out": str(out_dir / f"{sid}_overview_se.jpg"),
            "pos": [cx + sx * 0.42, 65.0, cz + sz * 0.42],
            "eye_above_ground": 65.0,
            "target": [cx, 6.0, cz],
            "target_above_ground": 6.0,
            "fov": 58.0,
            "w": 1280,
            "h": 720,
            "hour": 10.5,
        },
        {
            "out": str(out_dir / f"{sid}_street_e.jpg"),
            "pos": [cx - 35.0, 1.75, cz],
            "eye_above_ground": 1.75,
            "target": [cx + 35.0, 4.0, cz],
            "target_above_ground": 4.0,
            "fov": 65.0,
            "w": 1280,
            "h": 720,
            "hour": 14.5,
        },
        {
            "out": str(out_dir / f"{sid}_street_n.jpg"),
            "pos": [cx, 1.75, cz + 35.0],
            "eye_above_ground": 1.75,
            "target": [cx, 4.0, cz - 35.0],
            "target_above_ground": 4.0,
            "fov": 65.0,
            "w": 1280,
            "h": 720,
            "hour": 14.5,
        },
    ]
    # Also include any sector-specific calibrated camera shots if present
    custom_cam = BASE / "sectors" / sid / "qa" / "cameras.json"
    if custom_cam.exists():
        cdata = json.loads(custom_cam.read_text(encoding="utf-8"))
        for c in cdata.get("shots", []):
            cc = dict(c)
            cc["out"] = str(out_dir / Path(cc["out"]).name)
            shots.append(cc)
    return shots


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--binary", required=True)
    ap.add_argument("--data-dir", required=True)
    ap.add_argument("--sectors", required=True)
    ap.add_argument("--out-dir", required=True)
    ap.add_argument("--quality", default="high")
    ap.add_argument("--view-radius", type=float, default=1200.0)
    args = ap.parse_args()

    out_dir = Path(args.out_dir).resolve()
    out_dir.mkdir(parents=True, exist_ok=True)
    board = json.loads((BASE / "metadata" / "bern_sectors.json").read_text(encoding="utf-8"))
    by_id = {s["id"]: s for s in board["sectors"]}

    req_ids = [s.strip().upper() for s in args.sectors.split(",") if s.strip()]
    all_shots: list[dict] = []
    for sid in req_ids:
        if sid not in by_id:
            print(f"[warn] Unknown sector {sid}")
            continue
        all_shots.extend(build_shots_for_sector(by_id[sid], out_dir))

    shots_file = out_dir / "shots.json"
    summary_file = out_dir / "summary.json"
    shots_file.write_text(json.dumps({"shots": all_shots}, indent=2), encoding="utf-8")

    env = os.environ.copy()
    env["EGL_PLATFORM"] = "surfaceless"
    env["LIBGL_ALWAYS_SOFTWARE"] = "1"
    env["GALLIUM_DRIVER"] = "llvmpipe"
    env["LP_NUM_THREADS"] = str(max(1, os.cpu_count() or 4))

    cmd = [
        str(args.binary),
        f"--shots={shots_file}",
        f"--summary={summary_file}",
        f"--data-dir={args.data_dir}",
        f"--view-radius={args.view_radius}",
        f"--quality={args.quality}",
        "--max-active=250",
        "--max-memory-mb=768",
        "--settle=45",
    ]
    print("[ci_render] running:", " ".join(cmd), flush=True)
    subprocess.run(cmd, env=env, check=True)


if __name__ == "__main__":
    main()
