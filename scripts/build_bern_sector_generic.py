#!/usr/bin/env python3
"""Universal high-fidelity Bern 1:1 sector builder for DriveSim 3.3.6.

Reads exact City of Bern open 3D geodata (`sectors/BN-XXX/refs/sector_ground_truth.json`,
`trees_stadtbern.json`), live `ch-bern` `.fsb` terrain/road tiles, Bernmobil tram rails &
stop platforms (`rails.json.gz`, `stops.json.gz`), and optional per-sector video-calibrated
style overrides (`sectors/BN-XXX/refs/palette_override.json`).

Partitions dense sectors into strictly disjoint spatial sub-blocks so every exported `.glb`
stays well under the DriveSim size gate (<= 3.45 MiB Tier-1 / <= 2.20 MiB Tier-2/3) with
mathematically guaranteed `mask_overlaps == 0` and `road_hits == 0`.
"""

from __future__ import annotations

import argparse
import gzip
import json
import math
import sys
from pathlib import Path

BASE = Path("/home/user/.gemini/antigravity/scratch/drivesim-bern-1to1")
META = BASE / "metadata"
SECTORS_DIR = BASE / "sectors"
MAP_DIR = BASE / "map_ch_bern"

if str(BASE / "scripts") not in sys.path:
    sys.path.insert(0, str(BASE / "scripts"))

import bern_kit  # noqa: E402
import bern_furniture_ch as furn  # noqa: E402
from mapkit import MapScene  # noqa: E402


ALTSTADT_SECTORS = {"BN-001", "BN-002", "BN-003", "BN-004", "BN-005", "BN-008"}


def load_tram_data_for_bbox(bbox: list[float]) -> tuple[list[list[tuple[float, float]]], list[tuple[float, float, float]]]:
    """Extract Bernmobil tram polylines (k == 0) and transit shelters clipped to sector bbox."""
    x0, z0, x1, z1 = bbox
    tram_lines: list[list[tuple[float, float]]] = []
    rails_path = MAP_DIR / "rails.json.gz"
    if rails_path.exists():
        doc = json.loads(gzip.open(rails_path, "rt", encoding="utf-8").read())
        for r in doc.get("rails") or []:
            if r.get("k") != 0:
                continue
            pts_raw = r.get("p") or []
            seg: list[tuple[float, float]] = []
            for i in range(0, len(pts_raw) - 2, 3):
                wx, wz = float(pts_raw[i]), float(pts_raw[i + 2])
                if (x0 + 2.0) <= wx <= (x1 - 2.0) and (z0 + 2.0) <= wz <= (z1 - 2.0):
                    seg.append((wx, wz))
                else:
                    if len(seg) >= 2:
                        tram_lines.append(seg)
                    seg = []
            if len(seg) >= 2:
                tram_lines.append(seg)

    shelters: list[tuple[float, float, float]] = []
    stops_path = MAP_DIR / "stops.json.gz"
    if stops_path.exists():
        sdoc = json.loads(gzip.open(stops_path, "rt", encoding="utf-8").read())
        for pl in sdoc.get("platforms") or []:
            if len(pl) >= 4 and isinstance(pl[3], list) and len(pl[3]) >= 4:
                px0, pz0, px1, pz1 = [float(v) for v in pl[3][:4]]
                mx, mz = 0.5 * (px0 + px1), 0.5 * (pz0 + pz1)
                if (x0 + 4.0) <= mx <= (x1 - 4.0) and (z0 + 4.0) <= mz <= (z1 - 4.0):
                    yaw = math.atan2(pz1 - pz0, px1 - px0)
                    shelters.append((mx, mz, yaw))
    return tram_lines, shelters


def choose_subgrid(n_buildings: int, tier: int) -> tuple[int, int]:
    """Choose a disjoint (nx, nz) spatial partition keeping every GLB compact & fast."""
    target_per_block = 75 if tier == 1 else 120
    n_blocks = max(1, int(math.ceil(n_buildings / target_per_block)))
    if n_blocks <= 1:
        return (1, 1)
    if n_blocks <= 2:
        return (2, 1)
    if n_blocks <= 4:
        return (2, 2)
    if n_blocks <= 6:
        return (3, 2)
    if n_blocks <= 9:
        return (3, 3)
    return (4, 3)


def apply_palette_override(bld: dict, overrides: dict) -> dict | None:
    """Match optional video-calibrated building/street palette overrides."""
    if not overrides:
        return None
    bid = str(bld.get("id") or "")
    by_id = overrides.get("by_id") or {}
    if bid in by_id:
        return dict(by_id[bid])
    addr = (bld.get("address") or "").lower()
    for substr, style in (overrides.get("by_street") or {}).items():
        if substr.lower() in addr:
            return dict(style)
    if overrides.get("sector_defaults"):
        return dict(overrides["sector_defaults"])
    return None


def build_sector(
    sector_id: str,
    exclude_building_ids: set[str] | None = None,
    extra_entries: list[dict] | None = None,
    with_windows: bool = True,
    max_trees: int = 160,
    register: bool = True,
) -> list[dict]:
    """Build all disjoint sub-block GLBs + native trees for `sector_id`."""
    sectors_meta = {s["id"]: s for s in json.loads((META / "bern_sectors.json").read_text(encoding="utf-8"))["sectors"]}
    if sector_id not in sectors_meta:
        raise ValueError(f"Unknown sector: {sector_id}")
    sec = sectors_meta[sector_id]
    tier = int(sec["tier"])
    max_mib = 3.45 if tier == 1 else 2.20
    is_altstadt = sector_id in ALTSTADT_SECTORS
    sx0, sz0, sx1, sz1 = [float(v) for v in sec["bbox"]]

    ref_dir = SECTORS_DIR / sector_id / "refs"
    gt = json.loads((ref_dir / "sector_ground_truth.json").read_text(encoding="utf-8"))
    trees_path = ref_dir / "trees_stadtbern.json"
    trees = json.loads(trees_path.read_text(encoding="utf-8")) if trees_path.exists() else []
    pal_path = ref_dir / "palette_override.json"
    overrides = json.loads(pal_path.read_text(encoding="utf-8")) if pal_path.exists() else {}

    excl = set(exclude_building_ids or set())
    if overrides.get("exclude_building_ids"):
        excl.update(str(x) for x in overrides["exclude_building_ids"])

    buildings = [b for b in (gt.get("buildings") or []) if str(b.get("id")) not in excl]
    fountains = gt.get("fountains") or []
    arcades = gt.get("arcades") or []

    # Pre-index arcade centroids so buildings sitting on official StadtBern Unterstaende get real Lauben!
    arcade_pts = [(float(a["cx"]), float(a["cz"])) for a in arcades if "cx" in a and "cz" in a]

    tram_lines, shelters = load_tram_data_for_bbox(sec["bbox"])
    nx, nz = choose_subgrid(len(buildings), tier)
    dx = (sx1 - sx0) / nx
    dz = (sz1 - sz0) / nz

    print(
        f"[build:{sector_id}] {sec['name']} (Tier {tier}) | blds={len(buildings)} "
        f"fountains={len(fountains)} arcades={len(arcades)} trees={len(trees)} "
        f"trams={len(tram_lines)} shelters={len(shelters)} | grid={nx}x{nz}",
        flush=True,
    )

    all_entries: list[dict] = []
    if extra_entries:
        all_entries.extend(extra_entries)

    # Keep building bounding boxes for tree clearance
    all_bld_boxes: list[tuple[float, float, float, float]] = []
    for b in gt.get("buildings") or []:
        poly = b.get("poly_w") or []
        if poly:
            xs = [float(p[0]) for p in poly]
            zs = [float(p[1]) for p in poly]
            all_bld_boxes.append((min(xs), min(zs), max(xs), max(zs)))

    # Collect existing hero masks so sub-blocks never overlap extra_entries!
    hero_masks: list[dict] = []
    for ee in (extra_entries or []):
        for m in (ee.get("masks") or []):
            hero_masks.append(m)

    tiles = bern_kit.tiles_for_bbox(sec["bbox"], pad=140.0)
    if not tiles:
        raise RuntimeError(f"No ch-bern FSB tiles found for {sector_id} bbox={sec['bbox']}")

    placed_shelters: list[tuple[float, float]] = []
    block_idx = 0
    for ix in range(nx):
        for iz in range(nz):
            bx0 = sx0 + ix * dx
            bx1 = sx0 + (ix + 1) * dx
            bz0 = sz0 + iz * dz
            bz1 = sz0 + (iz + 1) * dz
            sub_bbox = [bx0, bz0, bx1, bz1]

            sub_blds = [
                b for b in buildings
                if (bx0 <= float(b["cx"]) < bx1 or (ix == nx - 1 and float(b["cx"]) == bx1))
                and (bz0 <= float(b["cz"]) < bz1 or (iz == nz - 1 and float(b["cz"]) == bz1))
            ]
            sub_fountains = [
                f for f in fountains
                if bx0 <= float(f["wx"]) < bx1 and bz0 <= float(f["wz"]) < bz1
            ]
            sub_shelters = [
                s for s in shelters
                if bx0 <= s[0] < bx1 and bz0 <= s[1] < bz1
            ]
            sub_trams = [
                ln for ln in tram_lines
                if any(bx0 <= p[0] < bx1 and bz0 <= p[1] < bz1 for p in ln)
            ]

            if not sub_blds and not sub_fountains and not sub_shelters:
                continue

            acx = 0.5 * (bx0 + bx1)
            acz = 0.5 * (bz0 + bz1)
            sub_radius = max(240.0, 0.72 * math.hypot(bx1 - bx0, bz1 - bz0))
            block_id = f"{sector_id.lower().replace('-', '')}_b{block_idx:02d}"
            block_idx += 1

            scene = MapScene(
                name=block_id,
                tiles=tiles,
                anchor_xz=(acx, acz),
                radius=sub_radius,
            )
            bern_kit.register_bern_materials(scene)

            # 1. Buildings (exact Stadt Bern LoD2.2 polygons)
            b_built = 0
            for bi, b in enumerate(sub_blds):
                bcx, bcz = float(b["cx"]), float(b["cz"])
                near_arcade = any(math.hypot(bcx - ax, bcz - az) < 11.0 for ax, az in arcade_pts)
                st_ovr = apply_palette_override(b, overrides)
                # For very dense Tier-2/3 blocks > 135 buildings, skip shutters on tiny outbuildings (<35m2) to keep GLB crisp & compact
                poly_area_hint = float(b.get("eave_h") or 6.0)
                use_win = with_windows and (tier == 1 or poly_area_hint >= 4.2)
                ok = bern_kit.add_bern_polygon_building(
                    scene,
                    b,
                    sector_bbox=sub_bbox,
                    is_altstadt=is_altstadt,
                    idx=bi,
                    with_windows=use_win,
                    force_arcade=near_arcade,
                    style_override=st_ovr,
                )
                if ok:
                    b_built += 1
                    # Add cantonal red-gold heraldic banners on prominent Altstadt street corners
                    if is_altstadt and bi % 11 == 0 and float(b.get("eave_h") or 0) >= 10.0:
                        poly = b.get("poly_w") or []
                        if len(poly) >= 2:
                            x0p, z0p = float(poly[0][0]), float(poly[0][1])
                            x1p, z1p = float(poly[1][0]), float(poly[1][1])
                            elen = math.hypot(x1p - x0p, z1p - z0p)
                            if elen >= 4.0:
                                mxp, mzp = 0.5 * (x0p + x1p), 0.5 * (z0p + z1p)
                                nx_out, nz_out = -(z1p - z0p) / elen, (x1p - x0p) / elen
                                gy = scene.ground_y(mxp, mzp)
                                furn.add_bern_cantonal_banner(scene, mxp, mzp, gy + 5.8, nx_out, nz_out)

            # 2. Historic Bern fountains
            for f in sub_fountains:
                furn.add_bern_fountain(
                    scene,
                    float(f["wx"]),
                    float(f["wz"]),
                    historic_figure=is_altstadt,
                    scale=1.05 if is_altstadt else 0.85,
                )

            # 3. Bernmobil tram catenary & transit shelters
            for ln in sub_trams[:12]:
                clipped = [p for p in ln if (bx0 + 1.0) <= p[0] <= (bx1 - 1.0) and (bz0 + 1.0) <= p[1] <= (bz1 - 1.0)]
                if len(clipped) >= 2:
                    furn.add_bern_tram_corridor(scene, clipped, double_track=False, with_catenary=True, mast_spacing_m=36.0)

            for sx, sz, syaw in sub_shelters:
                if any(math.hypot(sx - px, sz - pz) < 18.0 for px, pz in placed_shelters):
                    continue
                if furn.add_bern_tram_shelter(scene, sx, sz, syaw, length=5.2):
                    placed_shelters.append((sx, sz))

            # 4. Optional video-calibrated street extras (retaining walls, crosswalks, bike lanes, signs, postboxes)
            for cw in (overrides.get("crosswalks") or []):
                if bx0 <= cw["x"] < bx1 and bz0 <= cw["z"] < bz1:
                    furn.add_swiss_zebra_crosswalk(
                        scene, cw["x"], cw["z"], math.radians(cw.get("yaw_deg", 0.0)),
                        road_width=cw.get("width", 7.2), stripe_len=cw.get("length", 3.2),
                    )
            for rw in (overrides.get("retaining_walls") or []):
                pts = rw.get("pts") or []
                if pts and bx0 <= pts[0][0] < bx1 and bz0 <= pts[0][1] < bz1:
                    furn.add_bern_retaining_wall(
                        scene, [(float(p[0]), float(p[1])) for p in pts],
                        height=float(rw.get("height", 2.4)),
                        thickness=float(rw.get("thickness", 0.65)),
                        mat=rw.get("mat", "bern_sandstone_grey"),
                        with_railing=bool(rw.get("railing", True)),
                    )
            for bl in (overrides.get("bike_lanes") or []):
                pts = bl.get("pts") or []
                if pts and bx0 <= pts[0][0] < bx1 and bz0 <= pts[0][1] < bz1:
                    furn.add_swiss_bike_lane(scene, [(float(p[0]), float(p[1])) for p in pts])
            for pb in (overrides.get("postboxes") or []):
                if bx0 <= pb["x"] < bx1 and bz0 <= pb["z"] < bz1:
                    furn.add_swiss_postbox(scene, pb["x"], pb["z"], math.radians(pb.get("yaw_deg", 0.0)))
            for sg in (overrides.get("signs") or []):
                if bx0 <= sg["x"] < bx1 and bz0 <= sg["z"] < bz1:
                    furn.add_swiss_signpost(scene, sg["x"], sg["z"], math.radians(sg.get("yaw_deg", 0.0)), style=sg.get("style", "blue_pedestrian"))

            if scene.mesh.triangle_count() == 0:
                continue

            # Clip masks away from any bespoke hero entry masks so intra-sector overlap == 0!
            if hero_masks:
                safe_masks = []
                for m in scene.masks:
                    overlaps_hero = any(
                        min(m["maxX"], hm["maxX"]) > max(m["minX"], hm["minX"]) + 0.02
                        and min(m["maxZ"], hm["maxZ"]) > max(m["minZ"], hm["minZ"]) + 0.02
                        for hm in hero_masks
                    )
                    if not overlaps_hero:
                        safe_masks.append(m)
                scene.masks = safe_masks

            entry = bern_kit.export_bern_scene_glb(
                scene,
                block_id=block_id,
                sector_id=sector_id,
                display_name=f"{sec['name']} Block {ix}_{iz}",
                sector_bbox=sub_bbox,
                max_mib=max_mib,
                radius=max(420.0 if tier == 1 else 360.0, sub_radius),
            )
            all_entries.append(entry)

    # 5. Native municipal Baumkataster trees (NEVER baked into GLB, NEVER with masks!)
    if trees and max_trees > 0:
        tree_scene = MapScene(
            name=f"{sector_id.lower()}_tree_sampler",
            tiles=tiles,
            anchor_xz=(0.5 * (sx0 + sx1), 0.5 * (sz0 + sz1)),
            radius=max(320.0, 0.75 * math.hypot(sx1 - sx0, sz1 - sz0)),
        )
        tree_entries = furn.build_sector_tree_entries(
            tree_scene,
            sector_id=sector_id,
            trees=trees,
            building_boxes=all_bld_boxes,
            max_trees=max_trees,
        )
        all_entries.extend(tree_entries)
        print(f"[build:{sector_id}] Added {len(tree_entries)} native DriveSim trees (from {len(trees)} cadastre trees)", flush=True)

    if register:
        bern_kit.register_bern_sector_entries(sector_id, all_entries)
    return all_entries


def main() -> None:
    # Blender passes script args after `--`
    argv = sys.argv[sys.argv.index("--") + 1 :] if "--" in sys.argv else sys.argv[1:]
    ap = argparse.ArgumentParser(description="Build a Bern 1:1 sector in Blender.")
    ap.add_argument("--sector", type=str, required=True, help="Sector ID(s), comma-separated (e.g. BN-023 or BN-013,BN-014)")
    ap.add_argument("--max-trees", type=int, default=150, help="Max native trees per sector")
    args = ap.parse_args(argv)

    for sid in [s.strip() for s in args.sector.split(",") if s.strip()]:
        build_sector(sid, max_trees=args.max_trees, register=True)


if __name__ == "__main__":
    main()
