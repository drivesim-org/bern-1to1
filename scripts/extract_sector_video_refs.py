#!/usr/bin/env python3
"""Match GPS-aligned walked.be Bern video keyframes to sectors, build labeled reference
contact sheets, generate exact video-matched `cameras.json` for `bern_qa_snapshot`,
and stitch 1:1 Side-by-Side (Real Video Frame | DriveSim C++ EGL Render) QA sheets.
"""

from __future__ import annotations

import argparse
import json
import math
import sys
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

BASE = Path("/home/user/.gemini/antigravity/scratch/drivesim-bern-1to1")
META = BASE / "metadata"
KF_DIR = BASE / "keyframes"
SECTORS_DIR = BASE / "sectors"
FSB_DIR = BASE / "map_ch_bern" / "tiles_fsb"

for _p in (
    "/home/user/Documents/driving-simulator.blend/models/baunatal_redzone_v300",
    "/home/user/Documents/driving-simulator.blend/models/baunatal_v300",
):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import baunatal_core_fsb_utils as fsb_utils  # noqa: E402
from mapkit.terrain_math import sample_ground_y  # noqa: E402

fsb_utils.FSB_CACHE = str(FSB_DIR)


def _make_sampler_for_bbox(bbox: list[float]):
    x0, z0, x1, z1 = [float(v) for v in bbox]
    pad = 120.0
    ix0 = int(math.floor((x0 - pad + 200000.0) / 500.0))
    ix1 = int(math.floor((x1 + pad + 200000.0) / 500.0))
    iz0 = int(math.floor((z0 - pad + 200000.0) / 500.0))
    iz1 = int(math.floor((z1 + pad + 200000.0) / 500.0))
    tiles = [(ix, iz) for ix in range(ix0, ix1 + 1) for iz in range(iz0, iz1 + 1) if (FSB_DIR / f"{ix}_{iz}.fsb").exists()]
    cx, cz = 0.5 * (x0 + x1), 0.5 * (z0 + z1)
    return fsb_utils.FSBSurfaceSampler(tiles, cx, cz, roi=(x0 - pad, x1 + pad, z0 - pad, z1 + pad), cell_size=4.0)


def load_all_local_keyframes() -> list[dict]:
    frames: list[dict] = []
    if not KF_DIR.exists():
        return frames
    for walk_dir in sorted(KF_DIR.glob("walk_*")):
        fjson = walk_dir / "frames.json"
        if not fjson.exists():
            continue
        doc = json.loads(fjson.read_text(encoding="utf-8"))
        walk_num = doc.get("walk_number")
        slug = doc.get("video_slug")
        f_list = doc.get("frames") or []
        for idx, fr in enumerate(f_list):
            img_path = walk_dir / fr["file"]
            if not img_path.exists():
                continue
            # Estimate forward heading from neighbor frame along the walk path
            wx, wz = float(fr["wx"]), float(fr["wz"])
            yaw_deg = 0.0
            if idx + 1 < len(f_list):
                dx = float(f_list[idx + 1]["wx"]) - wx
                dz = float(f_list[idx + 1]["wz"]) - wz
                if math.hypot(dx, dz) > 0.5:
                    # DriveSim camera yawDeg: atan2(dx, -dz) where 0=North(-Z), 90=East(+X)
                    yaw_deg = math.degrees(math.atan2(dx, -dz)) % 360.0
            elif idx > 0:
                dx = wx - float(f_list[idx - 1]["wx"])
                dz = wz - float(f_list[idx - 1]["wz"])
                if math.hypot(dx, dz) > 0.5:
                    yaw_deg = math.degrees(math.atan2(dx, -dz)) % 360.0
            frames.append({
                "walk_dir": walk_dir.name,
                "walk_number": walk_num,
                "video_slug": slug,
                "file": fr["file"],
                "path": str(img_path),
                "t_sec": float(fr.get("t_sec", 0.0)),
                "wx": wx,
                "wz": wz,
                "yaw_deg": round(yaw_deg, 1),
            })
    return frames


def select_diverse_frames(frames: list[dict], max_count: int = 8, min_sep_m: float = 35.0) -> list[dict]:
    """Select spatially well-spread video viewpoints inside a sector."""
    if len(frames) <= max_count:
        return frames
    chosen: list[dict] = []
    # Even stride pass first, enforcing spatial separation
    step = max(1, len(frames) // (max_count * 2))
    for fr in frames[::step]:
        if len(chosen) >= max_count:
            break
        if all(math.hypot(fr["wx"] - c["wx"], fr["wz"] - c["wz"]) >= min_sep_m for c in chosen):
            chosen.append(fr)
    # Fill remainder if needed with smaller separation
    if len(chosen) < max_count:
        for fr in frames:
            if len(chosen) >= max_count:
                break
            if fr not in chosen and all(math.hypot(fr["wx"] - c["wx"], fr["wz"] - c["wz"]) >= 14.0 for c in chosen):
                chosen.append(fr)
    return chosen


def stitch_contact_sheet(images_with_labels: list[tuple[str, str]], out_path: Path, cols: int = 2, tile_w: int = 640, tile_h: int = 360) -> None:
    if not images_with_labels:
        return
    rows = math.ceil(len(images_with_labels) / cols)
    bar_h = 26
    canvas = Image.new("RGB", (cols * tile_w, rows * (tile_h + bar_h)), (18, 20, 24))
    dr = ImageDraw.Draw(canvas)
    for idx, (img_path, label) in enumerate(images_with_labels):
        r = idx // cols
        c = idx % cols
        x0 = c * tile_w
        y0 = r * (tile_h + bar_h)
        try:
            im = Image.open(img_path).convert("RGB").resize((tile_w, tile_h), Image.Resampling.LANCZOS)
            canvas.paste(im, (x0, y0 + bar_h))
        except Exception as exc:
            dr.rectangle([x0, y0 + bar_h, x0 + tile_w, y0 + bar_h + tile_h], fill=(45, 22, 22))
            dr.text((x0 + 12, y0 + bar_h + 20), f"ERR: {exc}", fill=(255, 180, 180))
        dr.rectangle([x0, y0, x0 + tile_w, y0 + bar_h], fill=(26, 30, 38))
        dr.text((x0 + 8, y0 + 6), label[:92], fill=(240, 244, 248))
    out_path.parent.mkdir(parents=True, exist_ok=True)
    canvas.save(str(out_path), format="JPEG", quality=88, progressive=False)


def build_sector_refs_and_cameras(sector: dict, all_frames: list[dict]) -> dict:
    sid = sector["id"]
    x0, z0, x1, z1 = sector["bbox"]
    cx = 0.5 * (x0 + x1)
    cz = 0.5 * (z0 + z1)
    sampler = _make_sampler_for_bbox(sector["bbox"])
    cy = sample_ground_y(sampler, cx, cz)

    matched = [fr for fr in all_frames if (x0 - 15.0) <= fr["wx"] <= (x1 + 15.0) and (z0 - 15.0) <= fr["wz"] <= (z1 + 15.0)]
    chosen = select_diverse_frames(matched, max_count=6, min_sep_m=32.0)

    ref_dir = SECTORS_DIR / sid / "refs"
    qa_dir = SECTORS_DIR / sid / "qa"
    ref_dir.mkdir(parents=True, exist_ok=True)
    qa_dir.mkdir(parents=True, exist_ok=True)

    # Save video reference contact sheet when frames exist
    if chosen:
        items = [
            (fr["path"], f"{fr['walk_dir']} {fr['file']} t={fr['t_sec']:.0f}s ({fr['wx']:.0f},{fr['wz']:.0f}) yaw={fr['yaw_deg']:.0f}")
            for fr in chosen
        ]
        stitch_contact_sheet(items, ref_dir / "video_contact_sheet.jpg", cols=2, tile_w=640, tile_h=360)

    shots: list[dict] = []
    # 1. Exact GPS-matched street-level viewpoints from walked.be videos
    for idx, fr in enumerate(chosen):
        gy = sample_ground_y(sampler, fr["wx"], fr["wz"])
        shots.append({
            "name": f"{sid}_vref_{idx:02d}_{fr['walk_dir']}",
            "px": round(fr["wx"], 2),
            "py": round(gy + 1.85, 2),
            "pz": round(fr["wz"], 2),
            "yawDeg": fr["yaw_deg"],
            "pitchDeg": -3.0,
            "fovDeg": 66.0,
            "width": 960,
            "height": 540,
            "hour": 14.5,
            "ref_video_frame": fr["path"],
            "ref_label": f"{fr['walk_dir']} {fr['file']} t={fr['t_sec']:.0f}s",
        })

    # If no video frames extracted yet for this sector, synthesize 4 street-level views near key landmarks/streets
    if not shots:
        gt_path = ref_dir / "sector_ground_truth.json"
        blds = json.loads(gt_path.read_text(encoding="utf-8")).get("buildings", []) if gt_path.exists() else []
        anchors = [(cx, cz)]
        for b in blds[:: max(1, len(blds) // 3)][:3]:
            anchors.append((float(b["cx"]), float(b["cz"])))
        for idx, (ax, az) in enumerate(anchors[:4]):
            # Offset camera 18m onto nearest road/open point
            cam_x, cam_z = ax + 18.0 * math.cos(idx * 1.57), az + 18.0 * math.sin(idx * 1.57)
            gy = sample_ground_y(sampler, cam_x, cam_z)
            yaw = math.degrees(math.atan2(ax - cam_x, -(az - cam_z))) % 360.0
            shots.append({
                "name": f"{sid}_street_{idx:02d}",
                "px": round(cam_x, 2),
                "py": round(gy + 2.2, 2),
                "pz": round(cam_z, 2),
                "yawDeg": round(yaw, 1),
                "pitchDeg": -4.0,
                "fovDeg": 66.0,
                "width": 960,
                "height": 540,
                "hour": 14.5,
            })

    # 2. High oblique aerial overview shots (SE & NW) + Night shader verification shot!
    span = max(x1 - x0, z1 - z0)
    dist = max(130.0, span * 0.58)
    alt = max(95.0, span * 0.36)
    for label, ang_deg in (("aerial_se", 135.0), ("aerial_nw", 315.0)):
        rad = math.radians(ang_deg)
        ox = cx + math.sin(rad) * dist
        oz = cz + math.cos(rad) * dist
        yaw = math.degrees(math.atan2(cx - ox, -(cz - oz))) % 360.0
        shots.append({
            "name": f"{sid}_{label}",
            "px": round(ox, 2),
            "py": round(cy + alt, 2),
            "pz": round(oz, 2),
            "yawDeg": round(yaw, 1),
            "pitchDeg": -34.0,
            "fovDeg": 58.0,
            "width": 1024,
            "height": 576,
            "hour": 14.5,
        })

    # 3. Night-shader QA shot (22:30) from primary street viewpoint
    s0 = shots[0]
    shots.append({
        "name": f"{sid}_night_qa",
        "px": s0["px"],
        "py": s0["py"],
        "pz": s0["pz"],
        "yawDeg": s0["yawDeg"],
        "pitchDeg": s0["pitchDeg"],
        "fovDeg": s0["fovDeg"],
        "width": 960,
        "height": 540,
        "hour": 22.5,
    })

    cam_doc = {
        "sector_id": sid,
        "sector_name": sector["name"],
        "matched_video_frames": len(matched),
        "selected_video_refs": len(chosen),
        "shots": shots,
    }
    (qa_dir / "cameras.json").write_text(json.dumps(cam_doc, indent=2), encoding="utf-8")
    return cam_doc


def make_comparison_sheet(sector_id: str, render_dir: Path, round_num: int) -> None:
    qa_dir = SECTORS_DIR / sector_id / "qa"
    cam_doc = json.loads((qa_dir / "cameras.json").read_text(encoding="utf-8"))
    pairs: list[tuple[str, str]] = []
    overviews: list[tuple[str, str]] = []

    for sh in cam_doc["shots"]:
        nm = sh["name"]
        # Find rendered file (bern_qa_snapshot writes <name>.png or <name>.jpg)
        ren = None
        for ext in (".png", ".jpg", ".jpeg"):
            cand = render_dir / f"{nm}{ext}"
            if cand.exists():
                ren = cand
                break
        if ren is None:
            continue
        if sh.get("ref_video_frame") and Path(sh["ref_video_frame"]).exists():
            pairs.append((sh["ref_video_frame"], f"REAL VIDEO | {sh.get('ref_label', nm)}"))
            pairs.append((str(ren), f"DRIVESIM C++ EGL R{round_num} | {nm}"))
        else:
            overviews.append((str(ren), f"DRIVESIM C++ EGL R{round_num} | {nm} (h={sh.get('hour')})"))

    if pairs:
        out_sbs = qa_dir / f"qa_sbs_round{round_num}.jpg"
        stitch_contact_sheet(pairs, out_sbs, cols=2, tile_w=640, tile_h=360)
        print(f"[video_refs] Wrote 1:1 Side-by-Side QA sheet: {out_sbs} ({len(pairs)//2} pairs)", flush=True)
    if overviews:
        # Also include SWISSIMAGE orthophoto for direct aerial comparison!
        ortho = SECTORS_DIR / sector_id / "refs" / "aerial_swissimage.jpg"
        if ortho.exists():
            overviews.insert(0, (str(ortho), f"REAL 10cm SWISSIMAGE ORTHO | {sector_id}"))
        out_ov = qa_dir / f"qa_overview_round{round_num}.jpg"
        stitch_contact_sheet(overviews, out_ov, cols=2, tile_w=640, tile_h=360)
        print(f"[video_refs] Wrote Overview + Night QA sheet: {out_ov} ({len(overviews)} panels)", flush=True)


def main() -> None:
    ap = argparse.ArgumentParser(description="Match Bern video keyframes to sectors & stitch 1:1 QA sheets.")
    ap.add_argument("--sector", type=str, default="", help="Single sector ID (e.g. BN-001)")
    ap.add_argument("--all", action="store_true", help="Process all 32 Bern sectors")
    ap.add_argument("--make-comparison", type=str, default="", help="Render output directory to stitch side-by-side QA sheets")
    ap.add_argument("--round", type=int, default=1, help="QA round number for comparison filenames")
    args = ap.parse_args()

    if args.make_comparison:
        if not args.sector:
            raise SystemExit("--make-comparison requires --sector BN-XXX")
        make_comparison_sheet(args.sector, Path(args.make_comparison), args.round)
        return

    sectors = json.loads((META / "bern_sectors.json").read_text(encoding="utf-8"))["sectors"]
    all_frames = load_all_local_keyframes()
    print(f"[video_refs] Loaded {len(all_frames)} local GPS keyframes across walked.be walks", flush=True)

    targets = sectors if (args.all or not args.sector) else [s for s in sectors if s["id"] == args.sector]
    for sec in targets:
        doc = build_sector_refs_and_cameras(sec, all_frames)
        if doc["matched_video_frames"] > 0 or args.sector:
            print(
                f"  {sec['id']}: matched={doc['matched_video_frames']:4d} frames | "
                f"selected_vrefs={doc['selected_video_refs']} | total_shots={len(doc['shots'])}",
                flush=True,
            )


if __name__ == "__main__":
    main()
