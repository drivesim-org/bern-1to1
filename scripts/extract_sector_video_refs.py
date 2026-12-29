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
from mapkit.terrain_math import is_asphalt, sample_ground_y  # noqa: E402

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

    gt_path = ref_dir / "sector_ground_truth.json"
    blds_gt = json.loads(gt_path.read_text(encoding="utf-8")).get("buildings", []) if gt_path.exists() else []
    bld_boxes = []
    for b in blds_gt:
        pw = b.get("poly_w") or []
        if pw:
            xs = [float(p[0]) for p in pw]
            zs = [float(p[1]) for p in pw]
            bld_boxes.append((min(xs) - 1.5, min(zs) - 1.5, max(xs) + 1.5, max(zs) + 1.5))

    def _in_building(x: float, z: float) -> bool:
        return any(bx0 <= x <= bx1 and bz0 <= z <= bz1 for bx0, bz0, bx1, bz1 in bld_boxes)

    def _snap_camera_to_street(wx: float, wz: float) -> tuple[float, float]:
        # If raw walked.be GPS drifted into a building or off the road, snap to nearest open street/asphalt point!
        if is_asphalt(sampler, wx, wz) and not _in_building(wx, wz):
            return wx, wz
        for r in (2.5, 5.0, 8.0, 11.0, 15.0):
            for k in range(16):
                ang = 2.0 * math.pi * k / 16.0
                tx_, tz_ = wx + math.cos(ang) * r, wz + math.sin(ang) * r
                if is_asphalt(sampler, tx_, tz_) and not _in_building(tx_, tz_):
                    return tx_, tz_
        if not _in_building(wx, wz):
            return wx, wz
        for r in (4.0, 8.0, 12.0, 18.0):
            for k in range(16):
                ang = 2.0 * math.pi * k / 16.0
                tx_, tz_ = wx + math.cos(ang) * r, wz + math.sin(ang) * r
                if not _in_building(tx_, tz_):
                    return tx_, tz_
        return wx, wz

    shots: list[dict] = []
    # 1. Exact GPS-matched street-level viewpoints from walked.be videos (snapped clear of building interiors!)
    for idx, fr in enumerate(chosen):
        cam_x, cam_z = _snap_camera_to_street(fr["wx"], fr["wz"])
        gy = sample_ground_y(sampler, cam_x, cam_z)
        yaw_rad = math.radians(fr["yaw_deg"])
        fx, fz = math.sin(yaw_rad), -math.cos(yaw_rad)
        tx, tz = cam_x + fx * 36.0, cam_z + fz * 36.0
        ty = sample_ground_y(sampler, tx, tz) + 2.8
        sname = f"{sid}_vref_{idx:02d}_{fr['walk_dir']}"
        shots.append({
            "name": sname,
            "out": f"{sname}.jpg",
            "pos": [round(cam_x, 2), round(gy + 1.85, 2), round(cam_z, 2)],
            "target": [round(tx, 2), round(ty, 2), round(tz, 2)],
            "eye_above_ground": 1.85,
            "target_above_ground": 2.8,
            "fov": 66.0,
            "w": 960,
            "h": 540,
            "hour": 14.5,
            "px": round(cam_x, 2),
            "py": round(gy + 1.85, 2),
            "pz": round(cam_z, 2),
            "yawDeg": fr["yaw_deg"],
            "ref_video_frame": fr["path"],
            "ref_label": f"{fr['walk_dir']} {fr['file']} t={fr['t_sec']:.0f}s",
        })

    # Dedicated hero monument showcase shots for Tier-1 Bern sectors (camera dx/dz offset from monument target)
    HERO_SHOWCASE_SPECS: dict[str, list[tuple[str, float, float, float, float, float, float]]] = {
        # sid: [(tag, tx, tz, tgt_h, cam_dx, cam_dz, cam_h), ...]
        "BN-001": [
            ("hero_muenster", -145832.3, 477535.6, 36.0, -78.0, 26.0, 14.0),
            ("hero_zytglogge", -146115.6, 477453.1, 18.0, 48.0, 8.0, 6.0),
        ],
        "BN-002": [
            ("hero_bundeshaus", -146393.8, 477610.2, 24.0, -18.0, -72.0, 14.0),
            ("hero_kaefigturm", -146410.7, 477424.3, 16.0, 52.0, -6.0, 6.0),
        ],
        "BN-003": [
            ("hero_heiliggeist", -146657.5, 477433.8, 22.0, -56.0, -24.0, 9.0),
            ("hero_baldachin", -146716.5, 477455.5, 6.5, 46.0, 26.0, 14.0),
        ],
        "BN-004": [
            ("hero_nydegg", -145310.0, 477380.0, 14.0, -55.0, -68.0, 26.0),
            ("hero_baerenpark", -145218.8, 477471.4, 8.0, -65.0, -35.0, 22.0),
        ],
        "BN-005": [
            ("hero_bundesterrasse", -146450.0, 477715.0, 12.0, 28.0, 95.0, 34.0),
            ("hero_marzili", -146390.0, 478225.0, 6.0, -68.0, -52.0, 22.0),
        ],
        "BN-006": [
            ("hero_kirchenfeld", -146150.0, 477755.0, 16.0, -85.0, 40.0, 34.0),
            ("hero_hist_museum", -146017.7, 478001.4, 20.0, -68.0, -52.0, 16.0),
        ],
        "BN-007": [
            ("hero_hirschengraben", -146786.0, 477760.3, 18.0, -65.0, -55.0, 16.0),
            ("hero_effinger", -146976.9, 477703.5, 16.0, 58.0, -45.0, 14.0),
        ],
        "BN-008": [
            ("hero_thunplatz", -145420.0, 477985.0, 10.0, -58.0, -42.0, 16.0),
            ("hero_matte_weir", -145740.0, 477695.0, 10.0, -72.0, 48.0, 24.0),
        ],
        "BN-009": [
            ("hero_kornhausbruecke", -146060.0, 477090.0, 18.0, -95.0, -25.0, 36.0),
            ("hero_kursaal", -146070.3, 476847.6, 16.0, 75.0, 55.0, 22.0),
        ],
        "BN-010": [
            ("hero_lorraine", -146455.0, 476845.0, 16.0, 95.0, 35.0, 32.0),
            ("hero_kunstmuseum", -146468.8, 477084.5, 14.0, -55.0, -42.0, 16.0),
        ],
        "BN-011": [
            ("hero_university", -146854.0, 477150.0, 16.0, -58.0, -56.0, 26.0),
            ("hero_schanze", -146760.0, 477205.0, 12.0, 62.0, -52.0, 18.0),
        ],
        "BN-012": [
            ("hero_rosengarten", -145161.7, 476987.9, 10.0, -68.0, 52.0, 24.0),
            ("hero_viktoria", -145350.5, 476903.2, 16.0, -68.0, -58.0, 18.0),
        ],
    }

    for tag, tx, tz, tgt_h, dx, dz, cam_h in HERO_SHOWCASE_SPECS.get(sid, []):
        cam_x, cam_z = tx + dx, tz + dz
        if cam_h <= 10.0:
            cam_x, cam_z = _snap_camera_to_street(cam_x, cam_z)
        gy = sample_ground_y(sampler, cam_x, cam_z)
        ty = sample_ground_y(sampler, tx, tz) + tgt_h
        yaw = math.degrees(math.atan2(tx - cam_x, -(tz - cam_z))) % 360.0
        sname = f"{sid}_{tag}"
        shots.append({
            "name": sname,
            "out": f"{sname}.jpg",
            "pos": [round(cam_x, 2), round(gy + cam_h, 2), round(cam_z, 2)],
            "target": [round(tx, 2), round(ty, 2), round(tz, 2)],
            "fov": 62.0,
            "w": 1024,
            "h": 576,
            "hour": 14.5,
            "px": round(cam_x, 2),
            "py": round(gy + cam_h, 2),
            "pz": round(cam_z, 2),
            "yawDeg": round(yaw, 1),
        })

    # If no video frames extracted yet for this sector, synthesize 3 street-level views near key landmarks/streets
    if not chosen:
        gt_path = ref_dir / "sector_ground_truth.json"
        blds = json.loads(gt_path.read_text(encoding="utf-8")).get("buildings", []) if gt_path.exists() else []
        anchors = [(cx, cz)]
        for b in blds[:: max(1, len(blds) // 3)][:2]:
            anchors.append((float(b["cx"]), float(b["cz"])))
        for idx, (ax, az) in enumerate(anchors[:3]):
            raw_x, raw_z = ax + 24.0 * math.cos(idx * 1.57), az + 24.0 * math.sin(idx * 1.57)
            cam_x, cam_z = _snap_camera_to_street(raw_x, raw_z)
            gy = sample_ground_y(sampler, cam_x, cam_z)
            ty = sample_ground_y(sampler, ax, az) + 5.0
            yaw = math.degrees(math.atan2(ax - cam_x, -(az - cam_z))) % 360.0
            sname = f"{sid}_street_{idx:02d}"
            shots.append({
                "name": sname,
                "out": f"{sname}.jpg",
                "pos": [round(cam_x, 2), round(gy + 2.2, 2), round(cam_z, 2)],
                "target": [round(ax, 2), round(ty, 2), round(az, 2)],
                "eye_above_ground": 2.2,
                "target_above_ground": 5.0,
                "fov": 66.0,
                "w": 960,
                "h": 540,
                "hour": 14.5,
                "px": round(cam_x, 2),
                "py": round(gy + 2.2, 2),
                "pz": round(cam_z, 2),
                "yawDeg": round(yaw, 1),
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
        sname = f"{sid}_{label}"
        shots.append({
            "name": sname,
            "out": f"{sname}.jpg",
            "pos": [round(ox, 2), round(cy + alt, 2), round(oz, 2)],
            "target": [round(cx, 2), round(cy + 8.0, 2), round(cz, 2)],
            "fov": 58.0,
            "w": 1024,
            "h": 576,
            "hour": 14.5,
            "px": round(ox, 2),
            "py": round(cy + alt, 2),
            "pz": round(oz, 2),
            "yawDeg": round(yaw, 1),
        })

    # 3. Night-shader QA shot (22:30) from primary street viewpoint
    s0 = shots[0]
    sname_n = f"{sid}_night_qa"
    shots.append({
        "name": sname_n,
        "out": f"{sname_n}.jpg",
        "pos": list(s0["pos"]),
        "target": list(s0["target"]),
        "eye_above_ground": s0.get("eye_above_ground", 2.0),
        "target_above_ground": s0.get("target_above_ground", 3.5),
        "fov": s0["fov"],
        "w": s0["w"],
        "h": s0["h"],
        "hour": 22.5,
        "px": s0["px"],
        "py": s0["py"],
        "pz": s0["pz"],
        "yawDeg": s0["yawDeg"],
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
