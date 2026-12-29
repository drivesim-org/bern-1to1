#!/usr/bin/env python3
"""Bespoke 1:1 Hero Architect builder for Bern Tier-1 Sector BN-011:
University of Bern Main Building (Hauptgebaeude, Hochschulstrasse 4, ID 2243571, 34.2 m),
Grosse Schanze Sandstone Bastion Retaining Terrace, and Glass Station Elevator Tower.

Strictly follows DriveSim 3.3.6 hard gates (<= 3.45 MiB, buried skirts -1.8 m,
outward normals, planar UVs, 0 baked trees, 0 Cyrillic, tight disjoint masks
strictly inside BN-011 bbox, zero road collision boxes).
"""

from __future__ import annotations

import argparse
import math
import sys
from pathlib import Path

BASE = Path("/home/user/.gemini/antigravity/scratch/drivesim-bern-1to1")
for _p in (
    str(BASE / "scripts"),
    "/home/user/Documents/driving-simulator.blend/models/baunatal_redzone_v300",
    "/home/user/Documents/driving-simulator.blend/models/baunatal_v300",
):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import baunatal_core_fsb_utils as fsb_utils  # noqa: E402
from mapkit.core import MapScene  # noqa: E402
import bern_kit  # noqa: E402
import build_bern_sector_generic as generic  # noqa: E402

fsb_utils.FSB_CACHE = str(BASE / "map_ch_bern" / "tiles_fsb")

SECTOR_ID = "BN-011"
SECTOR_BBOX = [-147100.0, 476700.0, -146550.0, 477250.0]
ANCHOR_XZ = (-146855.0, 477152.0)
HERO_IDS = {"2243571"}


def _loc(scene: MapScene, wx: float, wy: float, wz: float):
    return scene.to_local(wx, wy, wz)


def _add_obox(
    scene: MapScene,
    cx: float,
    cz: float,
    y0: float,
    y1: float,
    len_u: float,
    len_v: float,
    yaw_rad: float,
    mat: str,
    uv_scale: float = 2.4,
    cap_top: bool = True,
) -> None:
    """Oriented box with outward CCW winding and meter-scaled planar top UVs."""
    c, s = math.cos(yaw_rad), math.sin(yaw_rad)
    hu, hv = len_u * 0.5, len_v * 0.5
    # Corners ordered CCW in Blender (lx, ly=-dz) -> negative signed area in world XZ
    corners = [
        (cx - c * hu + s * hv, cz - s * hu - c * hv),  # (-u, -v)
        (cx - c * hu - s * hv, cz - s * hu + c * hv),  # (-u, +v)
        (cx + c * hu - s * hv, cz + s * hu + c * hv),  # (+u, +v)
        (cx + c * hu + s * hv, cz + s * hu - c * hv),  # (+u, -v)
    ]
    m = scene.mesh
    for i in range(4):
        x0, z0 = corners[i]
        x1, z1 = corners[(i + 1) % 4]
        m.add_quad_auto_uv(_loc(scene, x0, y0, z0), _loc(scene, x1, y0, z1), _loc(scene, x1, y1, z1), _loc(scene, x0, y1, z0), mat, uv_scale=uv_scale)
    if cap_top:
        pts = [_loc(scene, x, y1, z) for x, z in corners]
        uvs = [(0.0, 0.0), (0.0, len_v / uv_scale), (len_u / uv_scale, len_v / uv_scale), (len_u / uv_scale, 0.0)]
        m.add_poly_world(pts, mat, uvs=uvs)


def _add_cylinder(
    scene: MapScene,
    cx: float,
    cz: float,
    y0: float,
    y1: float,
    r0: float,
    r1: float,
    sides: int,
    mat: str,
    uv_scale: float = 2.0,
    cap_top: bool = True,
) -> None:
    ring0, ring1 = [], []
    for k in range(sides):
        ang = -2.0 * math.pi * k / sides
        ca, sa = math.cos(ang), math.sin(ang)
        ring0.append((cx + ca * r0, cz + sa * r0))
        ring1.append((cx + ca * r1, cz + sa * r1))
    m = scene.mesh
    for i in range(sides):
        j = (i + 1) % sides
        m.add_quad_auto_uv(
            _loc(scene, ring0[i][0], y0, ring0[i][1]),
            _loc(scene, ring0[j][0], y0, ring0[j][1]),
            _loc(scene, ring1[j][0], y1, ring1[j][1]),
            _loc(scene, ring1[i][0], y1, ring1[i][1]),
            mat,
            uv_scale=uv_scale,
        )
    if cap_top and r1 > 0.03:
        pts = [_loc(scene, x, y1, z) for x, z in ring1]
        uvs = [((x - cx) / uv_scale, (z - cz) / uv_scale) for x, z in ring1]
        m.add_poly_world(pts, mat, uvs=uvs)


def _add_facade_windows(
    scene: MapScene,
    cx: float,
    cz: float,
    half_depth: float,
    span_u: float,
    y0: float,
    y1: float,
    count: int,
    yaw_rad: float,
    side: float = 1.0,
    win_w: float = 1.65,
) -> None:
    """Place glowing THA7WindowAtlasDE windows along an oriented facade face."""
    c, s = math.cos(yaw_rad), math.sin(yaw_rad)
    # Outward normal for side=+1 is (-s, c); for side=-1 is (s, -c)
    nx, nz = -s * side, c * side
    tx, tz = c * side, s * side
    m = scene.mesh
    for i in range(count):
        u = ((i + 0.5) / max(1, count) - 0.5) * span_u
        wx = cx + c * u + nx * (half_depth + 0.06)
        wz = cz + s * u + nz * (half_depth + 0.06)
        hw = win_w * 0.5
        # Frame
        m.add_quad_auto_uv(
            _loc(scene, wx - tx * (hw + 0.14), y0 - 0.12, wz - tz * (hw + 0.14)),
            _loc(scene, wx + tx * (hw + 0.14), y0 - 0.12, wz + tz * (hw + 0.14)),
            _loc(scene, wx + tx * (hw + 0.14), y1 + 0.18, wz + tz * (hw + 0.14)),
            _loc(scene, wx - tx * (hw + 0.14), y1 + 0.18, wz - tz * (hw + 0.14)),
            "BernSandstoneTrim",
            uv_scale=1.6,
        )
        # Glass
        wx2, wz2 = wx + nx * 0.04, wz + nz * 0.04
        m.add_quad_auto_uv(
            _loc(scene, wx2 - tx * hw, y0, wz2 - tz * hw),
            _loc(scene, wx2 + tx * hw, y0, wz2 + tz * hw),
            _loc(scene, wx2 + tx * hw, y1, wz2 + tz * hw),
            _loc(scene, wx2 - tx * hw, y1, wz2 - tz * hw),
            "THA7WindowAtlasDE",
            uv_scale=2.2,
        )


# ---------------------------------------------------------------------------
# 1. University of Bern Hauptgebaeude (Hochschulstrasse 4, ID 2243571, 34.2 m)
# ---------------------------------------------------------------------------

def add_university_hauptgebaeude(scene: MapScene) -> None:
    """Monumental Neo-Baroque sandstone University of Bern Main Building on Grosse Schanze
    with symmetric corner pavilions, Ionic front portico, slate mansard roofs, and
    34.2 m copper-patina cupola dome."""
    cx, cz = -146854.0, 477150.0
    yaw = math.radians(-18.0)  # Aligned with Hochschulstrasse & Grosse Schanze bluff
    c, s = math.cos(yaw), math.sin(yaw)

    gy_c = scene.ground_y(cx, cz)
    gy_min = min(
        gy_c,
        scene.ground_y(cx - 32.0, cz - 14.0),
        scene.ground_y(cx + 32.0, cz + 14.0),
        scene.ground_y(cx, cz + 20.0),
    )
    y_base = gy_c
    y_skirt = gy_min - 2.2

    # Rusticated plinth & main Neo-Baroque sandstone corpus (74 m x 30 m)
    _add_obox(scene, cx, cz, y_skirt, y_base + 4.4, 74.0, 30.0, yaw, "BernSandstoneDark", uv_scale=2.6)
    _add_obox(scene, cx, cz, y_base + 4.4, y_base + 19.6, 72.0, 28.0, yaw, "bern_sandstone_warm", uv_scale=2.6)
    # Stone string course & projecting entablature cornice
    _add_obox(scene, cx, cz, y_base + 11.4, y_base + 12.1, 73.2, 29.2, yaw, "BernSandstoneTrim", uv_scale=2.0)
    _add_obox(scene, cx, cz, y_base + 19.2, y_base + 20.4, 73.8, 29.8, yaw, "BernSandstoneTrim", uv_scale=2.0)
    # Mansard slate roof over main corpus
    _add_obox(scene, cx, cz, y_base + 20.4, y_base + 24.4, 68.0, 24.0, yaw, "BernRoofSlate", uv_scale=2.4)
    _add_obox(scene, cx, cz, y_base + 24.4, y_base + 25.2, 62.0, 18.0, yaw, "BernRoofFlatGravel", uv_scale=2.4)

    # Projecting East & West Neo-Baroque corner pavilions (slightly taller with copper hip crowns)
    for su in (-29.5, 29.5):
        px, pz = cx + c * su, cz + s * su
        _add_obox(scene, px, pz, y_skirt, y_base + 4.4, 17.5, 34.0, yaw, "BernSandstoneDark", uv_scale=2.4)
        _add_obox(scene, px, pz, y_base + 4.4, y_base + 21.2, 16.5, 33.0, yaw, "bern_sandstone_warm", uv_scale=2.4)
        _add_obox(scene, px, pz, y_base + 21.2, y_base + 25.8, 14.2, 29.0, yaw, "BernRoofSlate", uv_scale=2.2)
        _add_obox(scene, px, pz, y_base + 25.8, y_base + 27.6, 8.8, 18.0, yaw, "BernCopperPatina", uv_scale=2.0)

    # Grand central Neo-Baroque projecting risalit & Ionic portico overlooking Bern/Grosse Schanze
    _add_obox(scene, cx, cz, y_base + 4.4, y_base + 22.8, 22.0, 34.5, yaw, "bern_sandstone_warm", uv_scale=2.4)
    _add_obox(scene, cx, cz, y_base + 22.4, y_base + 23.6, 23.2, 35.6, yaw, "BernSandstoneTrim", uv_scale=2.0)
    # 6 monumental Ionic columns on both North (Hochschulstrasse) and South (Grosse Schanze) faces
    for side in (-1.0, 1.0):
        nx, nz = -s * side, c * side
        for k in range(6):
            u = -8.0 + k * 3.2
            col_x = cx + c * u + nx * 17.6
            col_z = cz + s * u + nz * 17.6
            _add_cylinder(scene, col_x, col_z, y_base + 4.4, y_base + 21.8, 0.56, 0.48, 8, "BernSandstoneTrim", cap_top=True)

    # Rhythmic university hall windows (3 stories, glowing warmly at night)
    for fy0, fy1 in [(y_base + 5.8, y_base + 9.4), (y_base + 12.8, y_base + 16.0), (y_base + 16.8, y_base + 18.8)]:
        _add_facade_windows(scene, cx, cz, 14.0, 62.0, fy0, fy1, 13, yaw, side=1.0, win_w=1.65)
        _add_facade_windows(scene, cx, cz, 14.0, 62.0, fy0, fy1, 13, yaw, side=-1.0, win_w=1.65)

    # Central Octagonal Neo-Baroque Observatory Cupola Dome reaching 34.2 m!
    _add_cylinder(scene, cx, cz, y_base + 23.4, y_base + 27.6, 6.4, 6.2, 8, "bern_sandstone_warm", uv_scale=2.0, cap_top=True)
    _add_cylinder(scene, cx, cz, y_base + 27.6, y_base + 31.2, 6.6, 3.6, 8, "BernCopperPatina", uv_scale=2.0, cap_top=False)
    _add_cylinder(scene, cx, cz, y_base + 31.2, y_base + 33.2, 3.6, 0.45, 8, "BernCopperPatina", uv_scale=2.0, cap_top=True)
    _add_cylinder(scene, cx, cz, y_base + 33.2, y_base + 34.4, 0.18, 0.05, 6, "BernGoldAccent", cap_top=True)

    # Tight mask covering Hochschulstrasse 4 footprint inside BN-011 bbox
    scene.masks.append({"minX": -146896.0, "maxX": -146811.0, "minZ": 477114.0, "maxZ": 477185.0})
    scene.collision_boxes.append({"cx": cx, "cz": cz, "hx": 36.0, "hz": 17.0, "minY": y_base - 1.0, "maxY": y_base + 24.0})


# ---------------------------------------------------------------------------
# 2. Grosse Schanze Sandstone Retaining Terrace & Glass Station Lift Tower
# ---------------------------------------------------------------------------

def add_grosse_schanze_terrace(scene: MapScene) -> None:
    """Build the Grosse Schanze sandstone bluff parapet terrace & modern glass
    Bahnhof elevator shaft hugging the live ch-bern elevation strictly inside BN-011."""
    # Terrace retaining edge along z ~ 477200..477225 overlooking Bern Hauptbahnhof
    pts = [
        (-146910.0, 477206.0),
        (-146865.0, 477214.0),
        (-146815.0, 477220.0),
        (-146765.0, 477224.0),
        (-146718.0, 477224.0),
    ]
    for i in range(len(pts) - 1):
        x0, z0 = pts[i]
        x1, z1 = pts[i + 1]
        mx, mz = 0.5 * (x0 + x1), 0.5 * (z0 + z1)
        seg_l = math.hypot(x1 - x0, z1 - z0)
        yaw = math.atan2(z1 - z0, x1 - x0)
        gy_hi = scene.ground_y(mx, mz - 3.5)
        gy_lo = scene.ground_y(mx, mz + 5.0)
        y_top = max(gy_hi, gy_lo) + 0.55
        y_bot = min(gy_hi, gy_lo) - 2.2
        _add_obox(scene, mx, mz, y_bot, y_top, seg_l + 0.4, 1.4, yaw, "bern_sandstone_grey", uv_scale=2.2)
        # Coping & iron railing
        _add_obox(scene, mx, mz, y_top, y_top + 0.22, seg_l + 0.5, 1.65, yaw, "BernSandstoneTrim", uv_scale=1.8)
        _add_obox(scene, mx, mz, y_top + 0.95, y_top + 1.08, seg_l + 0.3, 0.12, yaw, "BernIronBlack", uv_scale=1.2)

    # Modern Steel-and-Glass Grosse Schanze Lift Pavilion connecting terrace down to Bern HB
    lx, lz = -146778.0, 477222.0
    if not scene.is_asphalt(lx, lz):
        lgy = scene.ground_y(lx, lz)
        _add_obox(scene, lx, lz, lgy - 6.0, lgy + 5.2, 6.2, 6.2, 0.0, "BernGlassModern", uv_scale=2.0)
        _add_obox(scene, lx, lz, lgy + 5.2, lgy + 5.9, 8.4, 8.4, 0.0, "BernSteelBridge", uv_scale=1.8)
        for sx in (-2.9, 2.9):
            for sz in (-2.9, 2.9):
                _add_cylinder(scene, lx + sx, lz + sz, lgy - 6.0, lgy + 5.4, 0.22, 0.22, 6, "BernSteelBridge", cap_top=True)


def build_bn011(max_trees: int = 150) -> None:
    tiles = bern_kit.tiles_for_bbox(SECTOR_BBOX, pad=140.0)
    scene = MapScene(name="bn011_hero", tiles=tiles, anchor_xz=ANCHOR_XZ, radius=700.0)
    bern_kit.register_bern_materials(scene)

    add_university_hauptgebaeude(scene)
    add_grosse_schanze_terrace(scene)

    hero_entry = bern_kit.export_bern_scene_glb(
        scene,
        block_id="bn011_hero",
        sector_id=SECTOR_ID,
        display_name="BN-011 Hero: University of Bern Hauptgebaeude & Grosse Schanze",
        sector_bbox=SECTOR_BBOX,
        max_mib=3.45,
        radius=700.0,
    )
    generic.build_sector(
        SECTOR_ID,
        exclude_building_ids=HERO_IDS,
        extra_entries=[hero_entry],
        max_trees=max_trees,
        register=True,
    )


def main() -> None:
    argv = sys.argv[sys.argv.index("--") + 1 :] if "--" in sys.argv else []
    ap = argparse.ArgumentParser(description="Build BN-011 University of Bern & Grosse Schanze hero sector.")
    ap.add_argument("--max-trees", type=int, default=150)
    args = ap.parse_args(argv)
    build_bn011(max_trees=args.max_trees)


if __name__ == "__main__":
    main()
