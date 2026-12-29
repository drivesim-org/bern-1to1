#!/usr/bin/env python3
"""Bespoke 1:1 hero architectural builder for Sector BN-007 (Hirschengraben,
Effingerstrasse 1/3, Taubenstrasse 6, Monbijoustrasse 11 & Welle 7).

Produces `qa_data_root/game_assets/landmarks/bn007_hero.glb` (<= 3.45 MiB,
buried skirts -1.8 m, 0 baked trees, 0 Cyrillic, tight disjoint masks strictly
inside BN-007 bbox) and delegates remaining urban fabric, fountains, trams,
Swiss furniture, and native municipal trees to
`build_bern_sector_generic.build_sector`.

Usage:
    blender --background --python sectors/BN-007/build/build_bn_007.py -- --max-trees 150
"""

from __future__ import annotations

import argparse
import math
import sys
from pathlib import Path

BASE = Path("/home/user/.gemini/antigravity/scratch/drivesim-bern-1to1")
SECTORS_DIR = BASE / "sectors"
META = BASE / "metadata"

if str(BASE / "scripts") not in sys.path:
    sys.path.insert(0, str(BASE / "scripts"))

import bern_kit  # noqa: E402
import bern_furniture_ch as furn  # noqa: E402
import build_bern_sector_generic as generic  # noqa: E402
from mapkit import MapScene  # noqa: E402

# Replaced Stadt Bern LoD2.2 building IDs for bespoke 1:1 hero landmarks:
#   2242684 -> Effingerstrasse 1 & 3 monumental Gruenderzeit corner palace (52 m)
#   1234597 -> Taubenstrasse 6 monumental Gruenderzeit corner palace (56 m)
#   1234581 -> Monbijoustrasse 11 sandstone corner block (38.7 m)
HERO_IDS: set[str] = {
    "2242684",
    "1234597",
    "1234581",
}

SECTOR_ID = "BN-007"
SECTOR_BBOX = [-147100.0, 477700.0, -146550.0, 478300.0]
ANCHOR_XZ = (-146825.0, 478000.0)


# ---------------------------------------------------------------------------
# Geometric helpers (strictly outward normals, buried skirts, SOF0-safe)
# ---------------------------------------------------------------------------

def _loc(scene: MapScene, wx: float, wy: float, wz: float):
    return scene.to_local(wx, wy, wz)


def _add_wall_quad(
    scene: MapScene,
    p0: tuple[float, float],
    p1: tuple[float, float],
    y0: float,
    y1: float,
    mat: str,
    uv_scale: float = 2.2,
) -> None:
    """Add vertical wall quad along world segment p0->p1 with outward normal to the left of traversal."""
    x0, z0 = p0
    x1, z1 = p1
    if math.hypot(x1 - x0, z1 - z0) < 0.05 or abs(y1 - y0) < 0.02:
        return
    scene.mesh.add_quad_auto_uv(
        _loc(scene, x0, y0, z0),
        _loc(scene, x1, y0, z1),
        _loc(scene, x1, y1, z1),
        _loc(scene, x0, y1, z0),
        mat,
        uv_scale=uv_scale,
    )


def _add_oriented_box(
    scene: MapScene,
    cx: float,
    cz: float,
    y0: float,
    y1: float,
    length: float,
    width: float,
    yaw: float,
    mat: str,
    uv_scale: float = 2.0,
    cap_top: bool = True,
    cap_bottom: bool = False,
) -> None:
    """Oriented box in world XZ (u=length, v_left=width) with outward normals."""
    ux, uz = math.cos(yaw), math.sin(yaw)
    vx, vz = uz, -ux  # left of u in local XY (world XZ)
    hl, hw = 0.5 * length, 0.5 * width
    c_n = (cx + vx * hw, cz + vz * hw)
    c_s = (cx - vx * hw, cz - vz * hw)
    c_e = (cx + ux * hl, cz + uz * hl)
    c_w = (cx - ux * hl, cz - uz * hl)

    corners = {
        "NW": (c_n[0] - ux * hl, c_n[1] - uz * hl),
        "NE": (c_n[0] + ux * hl, c_n[1] + uz * hl),
        "SE": (c_s[0] + ux * hl, c_s[1] + uz * hl),
        "SW": (c_s[0] - ux * hl, c_s[1] - uz * hl),
    }
    # Traverse each wall left-to-right relative to outward normal
    _add_wall_quad(scene, corners["NW"], corners["NE"], y0, y1, mat, uv_scale)
    _add_wall_quad(scene, corners["NE"], corners["SE"], y0, y1, mat, uv_scale)
    _add_wall_quad(scene, corners["SE"], corners["SW"], y0, y1, mat, uv_scale)
    _add_wall_quad(scene, corners["SW"], corners["NW"], y0, y1, mat, uv_scale)

    if cap_top and y1 > y0:
        p0 = _loc(scene, corners["SW"][0], y1, corners["SW"][1])
        p1 = _loc(scene, corners["SE"][0], y1, corners["SE"][1])
        p2 = _loc(scene, corners["NE"][0], y1, corners["NE"][1])
        p3 = _loc(scene, corners["NW"][0], y1, corners["NW"][1])
        scene.mesh.add_quad_auto_uv(p0, p1, p2, p3, mat, uv_scale=uv_scale)
    if cap_bottom and y1 > y0:
        p0 = _loc(scene, corners["NW"][0], y0, corners["NW"][1])
        p1 = _loc(scene, corners["NE"][0], y0, corners["NE"][1])
        p2 = _loc(scene, corners["SE"][0], y0, corners["SE"][1])
        p3 = _loc(scene, corners["SW"][0], y0, corners["SW"][1])
        scene.mesh.add_quad_auto_uv(p0, p1, p2, p3, mat, uv_scale=uv_scale)


def _add_prism(
    scene: MapScene,
    cx: float,
    cz: float,
    y0: float,
    y1: float,
    radius_bot: float,
    radius_top: float,
    sides: int,
    mat: str,
    yaw: float = 0.0,
    uv_scale: float = 2.0,
    cap_top: bool = False,
    cap_bottom: bool = False,
) -> None:
    """N-sided frustum/prism with strictly outward normals around local CCW perimeter."""
    if y1 <= y0 + 0.01:
        return
    pts_b = []
    pts_t = []
    for i in range(sides):
        ang = yaw + (2.0 * math.pi * i) / sides
        ca, sa = math.cos(ang), math.sin(ang)
        # Local XY CCW corresponds to world (dx=ca, dz=-sa)
        pts_b.append((cx + ca * radius_bot, cz - sa * radius_bot))
        pts_t.append((cx + ca * radius_top, cz - sa * radius_top))
    for i in range(sides):
        j = (i + 1) % sides
        b0, b1 = pts_b[i], pts_b[j]
        t0, t1 = pts_t[i], pts_t[j]
        # Traverse from i -> j counterclockwise in local XY (left of traversal is outward)
        if abs(radius_top - radius_bot) < 0.01:
            _add_wall_quad(scene, b0, b1, y0, y1, mat, uv_scale)
        else:
            scene.mesh.add_quad_auto_uv(
                _loc(scene, b0[0], y0, b0[1]),
                _loc(scene, b1[0], y0, b1[1]),
                _loc(scene, t1[0], y1, t1[1]),
                _loc(scene, t0[0], y1, t0[1]),
                mat,
                uv_scale=uv_scale,
            )
    if cap_top and radius_top > 0.05:
        center = _loc(scene, cx, y1, cz)
        for i in range(sides):
            j = (i + 1) % sides
            scene.mesh.add_poly_world(
                [center, _loc(scene, pts_t[i][0], y1, pts_t[i][1]), _loc(scene, pts_t[j][0], y1, pts_t[j][1])],
                mat,
            )
    if cap_bottom and radius_bot > 0.05:
        center = _loc(scene, cx, y0, cz)
        for i in range(sides):
            j = (i + 1) % sides
            scene.mesh.add_poly_world(
                [center, _loc(scene, pts_b[j][0], y0, pts_b[j][1]), _loc(scene, pts_b[i][0], y0, pts_b[i][1])],
                mat,
            )


def _add_domed_tourelle(
    scene: MapScene,
    cx: float,
    cz: float,
    y_start: float,
    shaft_h: float,
    y_dome_top: float,
    radius: float,
    mat_shaft: str = "bern_sandstone_warm",
    mat_dome: str = "BernCopperPatina",
) -> None:
    """Octagonal corner tourelle shaft, stone collar cornice, copper-patina dome & finial."""
    r_collar = radius + 0.32
    _add_prism(scene, cx, cz, y_start, y_start + shaft_h, radius, radius * 0.96, 8, mat_shaft, yaw=math.pi / 8.0, uv_scale=2.0)
    _add_prism(scene, cx, cz, y_start + shaft_h, y_start + shaft_h + 0.7, r_collar, r_collar, 8, "BernSandstoneTrim", yaw=math.pi / 8.0, uv_scale=1.8, cap_top=True)
    # Bell-cast copper-patina dome in two 8-sided frustum segments + finial
    dome_base = y_start + shaft_h + 0.7
    dome_mid = dome_base + 0.45 * (y_dome_top - dome_base)
    dome_neck = y_dome_top - 1.4
    _add_prism(scene, cx, cz, dome_base, dome_mid, r_collar * 0.96, r_collar * 0.78, 8, mat_dome, yaw=math.pi / 8.0, uv_scale=2.0)
    _add_prism(scene, cx, cz, dome_mid, dome_neck, r_collar * 0.78, r_collar * 0.30, 8, mat_dome, yaw=math.pi / 8.0, uv_scale=2.0)
    _add_prism(scene, cx, cz, dome_neck, y_dome_top, r_collar * 0.30, 0.12, 8, mat_dome, yaw=math.pi / 8.0)
    _add_prism(scene, cx, cz, y_dome_top, y_dome_top + 2.4, 0.14, 0.03, 6, "BernIronBlack")


def _add_facade_bays(
    scene: MapScene,
    cx: float,
    cz: float,
    y_base: float,
    y_top: float,
    length: float,
    width: float,
    yaw: float,
    floors: int,
    mat_trim: str = "BernSandstoneTrim",
    mat_glass: str = "BernGlassModern",
) -> None:
    """Add rhythmic tall recessed bays, stone pilasters, and cornice string courses on a rectangular block."""
    ux, uz = math.cos(yaw), math.sin(yaw)
    vx, vz = uz, -ux
    hl, hw = 0.5 * length, 0.5 * width
    wall_h = y_top - y_base
    if wall_h <= 4.0 or floors < 1:
        return

    # Horizontal string courses & crowning stone cornice
    course_step = wall_h / max(floors, 1)
    for f in range(1, floors + 1):
        cy = y_base + f * course_step
        is_crown = f == floors
        proj = 0.55 if is_crown else 0.22
        thick = 0.72 if is_crown else 0.26
        _add_oriented_box(
            scene,
            cx,
            cz,
            cy - thick * 0.5,
            cy + thick * 0.5,
            length + 2.0 * proj,
            width + 2.0 * proj,
            yaw,
            mat_trim,
            uv_scale=2.0,
            cap_top=True,
            cap_bottom=is_crown,
        )

    # Vertical window bays & pilasters along both long facades (+v and -v)
    bays_u = max(3, int(length / 4.6))
    bay_len = length / bays_u
    win_h = min(3.3, course_step * 0.58)
    for side in (1.0, -1.0):
        face_cx = cx + vx * side * (hw + 0.08)
        face_cz = cz + vz * side * (hw + 0.08)
        for f in range(floors):
            wy0 = y_base + f * course_step + 0.42 * course_step
            wy1 = wy0 + win_h
            for bi in range(bays_u):
                bu = -hl + (bi + 0.5) * bay_len
                bx = face_cx + ux * bu
                bz = face_cz + uz * bu
                _add_oriented_box(
                    scene,
                    bx,
                    bz,
                    wy0,
                    wy1,
                    bay_len * 0.46,
                    0.16,
                    yaw,
                    mat_glass,
                    uv_scale=1.8,
                    cap_top=False,
                )
                # Vertical stone pilaster between bays
                if bi == 0:
                    px = face_cx + ux * (-hl + 0.45)
                    pz = face_cz + uz * (-hl + 0.45)
                    _add_oriented_box(scene, px, pz, y_base, y_top, 0.72, 0.36, yaw, mat_trim, uv_scale=2.0, cap_top=False)

    # End facade bays (+u and -u)
    bays_v = max(2, int(width / 4.6))
    bay_w = width / bays_v
    for end_sign in (1.0, -1.0):
        ec_x = cx + ux * end_sign * (hl + 0.08)
        ec_z = cz + uz * end_sign * (hl + 0.08)
        for f in range(floors):
            wy0 = y_base + f * course_step + 0.42 * course_step
            wy1 = wy0 + win_h
            for bj in range(bays_v):
                bv = -hw + (bj + 0.5) * bay_w
                bx = ec_x + vx * bv
                bz = ec_z + vz * bv
                _add_oriented_box(
                    scene,
                    bx,
                    bz,
                    wy0,
                    wy1,
                    bay_w * 0.44,
                    0.16,
                    yaw + math.pi * 0.5,
                    mat_glass,
                    uv_scale=1.8,
                    cap_top=False,
                )


def _add_palace_block(
    scene: MapScene,
    cx: float,
    cz: float,
    y_eave: float,
    y_ridge: float,
    length: float,
    width: float,
    yaw: float,
    mat_wall: str,
    mat_roof: str,
    tourelle_corners: tuple[tuple[float, float], ...],
    skirt_offsets: tuple[tuple[float, float], ...],
) -> None:
    """Build a monumental Gruenderzeit sandstone/ochre palace with rusticated ground floor,
    tall window bays, cornice, mansard slate roof with dormers, and octagonal corner tourelles."""
    gy_skirt = min(scene.ground_y(cx + ox, cz + oz) for ox, oz in skirt_offsets) - 1.80
    gy_main = scene.ground_y(cx, cz)
    base_h = max(9.5, min(13.5, (y_eave - gy_main) * 0.22))
    y_rustic = gy_main + base_h
    y_wall = y_eave - gy_main

    # 1. Rusticated sandstone ground-floor plinth (slightly proud with heavy ashlar coursing bands)
    _add_oriented_box(scene, cx, cz, gy_skirt, y_rustic, length + 0.7, width + 0.7, yaw, "BernSandstoneDark", uv_scale=2.4, cap_top=False)
    n_courses = max(4, int(base_h / 2.2))
    for ci in range(n_courses + 1):
        cy = gy_main + (ci / max(n_courses, 1)) * base_h
        _add_oriented_box(
            scene,
            cx,
            cz,
            cy - 0.16,
            cy + 0.16,
            length + 1.05,
            width + 1.05,
            yaw,
            "BernSandstoneTrim",
            uv_scale=2.0,
            cap_top=(ci == n_courses),
        )

    # 2. Main palace shaft above rusticated ground floor
    _add_oriented_box(scene, cx, cz, y_rustic, y_eave, length, width, yaw, mat_wall, uv_scale=2.4, cap_top=False)

    # 3. Rhythmic tall bays, string courses & crowning stone cornice
    upper_h = max(8.0, y_eave - (y_rustic + 0.5))
    floors = max(5, int(round(upper_h / 6.2)))
    _add_facade_bays(scene, cx, cz, y_rustic + 0.35, y_eave, length, width, yaw, floors)

    # 4. Mansard slate roof (steep lower mansard + shallow upper hip/deck)
    roof_h = max(3.5, y_ridge - y_eave)
    y_mansard = y_eave + roof_h * 0.68
    inset = min(2.6, width * 0.22)
    _add_prism(
        scene,
        cx,
        cz,
        y_eave + 0.15,
        y_mansard,
        radius_bot=0.5 * math.hypot(length, width) * 0.98,
        radius_top=0.5 * math.hypot(max(length - 2.0 * inset, 2.0), max(width - 2.0 * inset, 2.0)) * 0.98,
        sides=4,
        mat=mat_roof,
        yaw=yaw + math.pi * 0.25,
        uv_scale=2.2,
        cap_top=False,
    )
    _add_oriented_box(
        scene,
        cx,
        cz,
        y_mansard,
        y_mansard + roof_h * 0.16,
        max(length - 2.0 * inset, 2.0),
        max(width - 2.0 * inset, 2.0),
        yaw,
        mat_roof,
        uv_scale=2.2,
        cap_top=True,
    )
    # Roof crest ridge & slate dormers along long roof slopes
    ux, uz = math.cos(yaw), math.sin(yaw)
    vx, vz = uz, -ux
    _add_oriented_box(scene, cx, cz, y_mansard + roof_h * 0.16, y_ridge, max(length - 2.0 * inset - 2.0, 2.0), 1.8, yaw, "BernRoofSlate", uv_scale=2.0, cap_top=True)
    dormer_count = max(3, int(length / 7.5))
    for di in range(dormer_count):
        du = -0.5 * length + ((di + 0.5) / dormer_count) * length
        for side in (1.0, -1.0):
            dx_d = cx + ux * du + vx * side * (0.5 * width - inset * 0.55)
            dz_d = cz + uz * du + vz * side * (0.5 * width - inset * 0.55)
            _add_oriented_box(scene, dx_d, dz_d, y_eave + roof_h * 0.18, y_eave + roof_h * 0.68, 2.4, 1.8, yaw, "BernSandstoneTrim", uv_scale=1.8, cap_top=True)
            _add_oriented_box(scene, dx_d, dz_d, y_eave + roof_h * 0.26, y_eave + roof_h * 0.60, 1.4, 2.0, yaw, "BernGlassModern", uv_scale=1.6, cap_top=False)

    # 5. Corner octagonal copper-patina domed tourelles
    for frac_u, frac_v in tourelle_corners:
        tx = cx + ux * (frac_u * 0.5 * length) + vx * (frac_v * 0.5 * width)
        tz = cz + uz * (frac_u * 0.5 * length) + vz * (frac_v * 0.5 * width)
        shaft_h = max(y_eave - gy_main - 3.5, 6.0)
        r_tour = min(4.2, max(3.2, min(length, width) * 0.24))
        # Keep tourelle top at ridge height (or slightly below) so total height honors LoD2 ridge_h
        _add_domed_tourelle(
            scene,
            tx,
            tz,
            gy_skirt,
            shaft_h + (gy_main - gy_skirt) - 6.0,
            y_ridge,
            r_tour,
            mat_shaft=mat_wall,
            mat_dome="BernCopperPatina",
        )


def _register_clipped_mask(scene: MapScene, x0: float, z0: float, x1: float, z1: float, sector_bbox: list[float]) -> None:
    sx0, sz0, sx1, sz1 = sector_bbox
    cx0 = max(sx0 + 0.1, min(x0, x1))
    cx1 = min(sx1 - 0.1, max(x0, x1))
    cz0 = max(sz0 + 0.1, min(z0, z1))
    cz1 = min(sz1 - 0.1, max(z0, z1))
    if cx1 > cx0 + 0.5 and cz1 > cz0 + 0.5:
        scene.masks.append({"minX": round(cx0, 2), "maxX": round(cx1, 2), "minZ": round(cz0, 2), "maxZ": round(cz1, 2)})


def _register_safe_collision_box(
    scene: MapScene,
    cx: float,
    cz: float,
    x0: float,
    x1: float,
    z0: float,
    z1: float,
    y0: float,
    y1: float,
) -> None:
    xa, xb = min(x0, x1), max(x0, x1)
    za, zb = min(z0, z1), max(z0, z1)
    if scene.is_asphalt(cx, cz):
        return
    if scene.is_asphalt(0.5 * (xa + xb), za) or scene.is_asphalt(0.5 * (xa + xb), zb):
        return
    scene.collision_boxes.append(
        {
            "minX": round(xa, 2),
            "maxX": round(xb, 2),
            "minZ": round(za, 2),
            "maxZ": round(zb, 2),
            "minY": round(y0, 2),
            "maxY": round(y1, 2),
        }
    )


# ---------------------------------------------------------------------------
# 1. Hirschengraben Monumental Gruenderzeit Corner Palaces
# ---------------------------------------------------------------------------

def add_hirschengraben_palaces(scene: MapScene, sector_bbox: list[float]) -> None:
    """Build Effingerstrasse 1/3 (52 m), Taubenstrasse 6 (56 m), and Monbijoustrasse 11 (38.7 m)."""
    # --- Effingerstrasse 1 & 3 (ID 2242684, bbox [-146999.32, 477683.28, -146952.12, 477720.44]) ---
    # LoD2: eave 43.21 m, ridge 51.51 m, cx -146976.93, cz 477703.50
    e1_cx, e1_cz = -146976.93, 477703.50
    e1_yaw = math.radians(29.0)
    e1_eave = 43.21
    e1_ridge = 51.51
    _add_palace_block(
        scene,
        e1_cx,
        e1_cz,
        e1_eave,
        e1_ridge,
        length=40.0,
        width=17.5,
        yaw=e1_yaw,
        mat_wall="bern_sandstone_warm",
        mat_roof="BernRoofSlate",
        tourelle_corners=((-1.0, 1.0), (1.0, -1.0)),
        skirt_offsets=((-18.0, -12.0), (18.0, 12.0), (0.0, 0.0)),
    )
    # Secondary cross-wing linking Effingerstrasse 3 along Hirschengraben
    _add_oriented_box(
        scene,
        -146965.0,
        477709.0,
        min(scene.ground_y(-146965.0, 477709.0), e1_cx + 0.0) - 1.80,
        32.5,
        22.0,
        14.5,
        math.radians(118.0),
        "bern_sandstone_warm",
        uv_scale=2.4,
        cap_top=False,
    )
    _add_oriented_box(
        scene,
        -146965.0,
        477709.0,
        32.5,
        35.2,
        23.2,
        15.7,
        math.radians(118.0),
        "BernSandstoneTrim",
        uv_scale=2.0,
        cap_top=True,
    )
    _register_clipped_mask(scene, -146999.3, 477683.3, -146952.1, 477720.5, sector_bbox)
    _register_safe_collision_box(
        scene, e1_cx, e1_cz, -146999.0, -146953.0, 477684.0, 477720.0, 533.0, e1_ridge
    )

    # --- Taubenstrasse 6 (ID 1234597, bbox [-146797.66, 477724.64, -146746.19, 477773.08]) ---
    # LoD2: eave 55.03 m, ridge 56.00 m, cx -146785.95, cz 477760.30
    t6_cx, t6_cz = -146785.95, 477760.30
    t6_yaw = math.radians(-37.0)
    t6_eave = 55.03
    t6_ridge = 56.00
    _add_palace_block(
        scene,
        t6_cx,
        t6_cz,
        t6_eave,
        t6_ridge,
        length=44.0,
        width=20.0,
        yaw=t6_yaw,
        mat_wall="bern_sandstone_warm",
        mat_roof="BernRoofSlate",
        tourelle_corners=((-1.0, -1.0), (1.0, 1.0)),
        skirt_offsets=((-20.0, -16.0), (20.0, 16.0), (0.0, 0.0)),
    )
    # Stepped setback crown along Hirschengraben / Taubenhalde frontage
    _add_oriented_box(
        scene,
        -146764.0,
        477736.0,
        min(scene.ground_y(-146764.0, 477736.0), 531.0) - 1.80,
        38.0,
        20.0,
        14.0,
        math.radians(52.0),
        "bern_sandstone_warm",
        uv_scale=2.4,
        cap_top=False,
    )
    _add_oriented_box(
        scene,
        -146764.0,
        477736.0,
        38.0,
        40.5,
        21.4,
        15.4,
        math.radians(52.0),
        "BernSandstoneTrim",
        uv_scale=2.0,
        cap_top=True,
    )
    _register_clipped_mask(scene, -146797.6, 477724.7, -146746.2, 477773.1, sector_bbox)
    _register_safe_collision_box(
        scene, t6_cx, t6_cz, -146797.0, -146747.0, 477725.5, 477772.5, 531.0, t6_ridge
    )

    # --- Monbijoustrasse 11 (ID 1234581, bbox [-146973.66, 477767.5, -146943.54, 477797.26]) ---
    # LoD2: eave 34.08 m, ridge 38.67 m, cx -146953.28, cz 477785.09
    m11_cx, m11_cz = -146953.28, 477785.09
    m11_yaw = math.radians(16.0)
    m11_eave = 34.08
    m11_ridge = 38.67
    _add_palace_block(
        scene,
        m11_cx,
        m11_cz,
        m11_eave,
        m11_ridge,
        length=26.0,
        width=21.0,
        yaw=m11_yaw,
        mat_wall="bern_sandstone_warm",
        mat_roof="BernRoofSlate",
        tourelle_corners=((1.0, 1.0), (-1.0, -1.0)),
        skirt_offsets=((-12.0, -12.0), (12.0, 12.0), (0.0, 0.0)),
    )
    _register_clipped_mask(scene, -146973.6, 477767.6, -146943.6, 477797.2, sector_bbox)
    _register_safe_collision_box(
        scene, m11_cx, m11_cz, -146973.0, -146944.0, 477768.0, 477797.0, 532.0, m11_ridge
    )


# ---------------------------------------------------------------------------
# 2. Welle 7 Modern Glass-and-Steel Hub (west station approach)
# ---------------------------------------------------------------------------

def add_welle7_hub(scene: MapScene, sector_bbox: list[float]) -> None:
    """Build Welle 7 sleek glass-and-steel mobility hub near the west station approach."""
    # Place between Effingerstrasse 1/3 and Taubenstrasse 6 along Hirschengraben approach
    cx, cz = -146892.0, 477738.0
    if scene.is_asphalt(cx, cz):
        cx, cz = -146884.0, 477752.0
    yaw = math.radians(22.0)
    ux, uz = math.cos(yaw), math.sin(yaw)
    vx, vz = uz, -ux

    gy = scene.ground_y(cx, cz)
    skirt_y = min(
        gy,
        scene.ground_y(cx - ux * 14.0, cz - uz * 14.0),
        scene.ground_y(cx + ux * 14.0, cz + uz * 14.0),
    ) - 1.80

    # Stepped glass-and-steel main volumes
    _add_oriented_box(scene, cx, cz, skirt_y, gy + 13.5, 26.0, 14.0, yaw, "BernGlassModern", uv_scale=2.4, cap_top=False)
    _add_oriented_box(scene, cx + ux * 1.5, cz + uz * 1.5, gy + 13.5, gy + 20.8, 22.0, 12.2, yaw, "BernGlassModern", uv_scale=2.4, cap_top=True)
    # Rooftop steel crown & mechanical penthouse
    _add_oriented_box(scene, cx + ux * 1.5, cz + uz * 1.5, gy + 20.8, gy + 23.6, 14.0, 8.2, yaw, "BernmobilGrey", uv_scale=2.0, cap_top=True)

    # Rhythmic BernmobilGrey vertical structural fins & horizontal floor spandrels
    for f in range(5):
        fy = gy + 2.6 + f * 2.75
        _add_oriented_box(scene, cx, cz, fy - 0.28, fy + 0.28, 26.5, 14.5, yaw, "BernmobilGrey", uv_scale=2.0, cap_top=(f == 4), cap_bottom=(f == 4))
    for i in range(9):
        du = -12.0 + i * 3.0
        for side in (1.0, -1.0):
            fx = cx + ux * du + vx * side * 7.15
            fz = cz + uz * du + vz * side * 7.15
            _add_oriented_box(scene, fx, fz, gy, gy + 13.5, 0.42, 0.36, yaw, "BernmobilGrey", uv_scale=2.0, cap_top=False)

    # Cantilevered steel entrance canopy facing Hirschengraben
    can_cx = cx - vx * 8.6
    can_cz = cz - vz * 8.6
    _add_oriented_box(scene, can_cx, can_cz, gy + 3.9, gy + 4.35, 20.0, 3.6, yaw, "BernmobilGrey", uv_scale=1.8, cap_top=True, cap_bottom=True)
    for pu in (-8.5, -3.0, 3.0, 8.5):
        px = cx - vx * 9.8 + ux * pu
        pz = cz - vz * 9.8 + uz * pu
        _add_prism(scene, px, pz, gy - 0.3, gy + 3.95, 0.16, 0.16, 6, "BernmobilGrey")

    _register_clipped_mask(scene, cx - 15.0, cz - 10.5, cx + 15.0, cz + 10.5, sector_bbox)
    _register_safe_collision_box(scene, cx, cz, cx - 13.5, cx + 13.5, cz - 7.5, cz + 7.5, gy - 0.5, gy + 20.8)


# ---------------------------------------------------------------------------
# Main builder entry point
# ---------------------------------------------------------------------------

def build_bn007(max_trees: int = 150) -> None:
    tiles = bern_kit.tiles_for_bbox(SECTOR_BBOX, pad=140.0)
    if not tiles:
        raise RuntimeError(f"No ch-bern FSB tiles found for {SECTOR_ID}")

    scene = MapScene(
        name="bn007_hero",
        tiles=tiles,
        anchor_xz=ANCHOR_XZ,
        radius=650.0,
    )
    bern_kit.register_bern_materials(scene)

    # 1. Bespoke 1:1 hero architecture
    add_hirschengraben_palaces(scene, SECTOR_BBOX)
    add_welle7_hub(scene, SECTOR_BBOX)

    # 2. Export hero GLB (<= 3.45 MiB, tight clipped disjoint masks, buried -1.8m skirts)
    hero_entry = bern_kit.export_bern_scene_glb(
        scene,
        block_id="bn007_hero",
        sector_id=SECTOR_ID,
        display_name="BN-007 Hero: Hirschengraben Corner Palaces & Welle 7 Hub",
        sector_bbox=SECTOR_BBOX,
        max_mib=3.45,
        radius=650.0,
    )

    # 3. Delegate remaining BN-007 urban fabric, fountains, trams, Swiss furniture & native trees
    generic.build_sector(
        SECTOR_ID,
        exclude_building_ids=HERO_IDS,
        extra_entries=[hero_entry],
        max_trees=max_trees,
        register=True,
    )


def _parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Build Sector BN-007 hero and generic scene")
    parser.add_argument("--max-trees", type=int, default=150, help="Maximum native municipal trees")
    args, _ = parser.parse_known_args()
    return args


if __name__ == "__main__":
    cli_args = _parse_args()
    build_bn007(max_trees=int(cli_args.max_trees))
