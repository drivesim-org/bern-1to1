#!/usr/bin/env python3
"""Bespoke 1:1 hero architectural builder for Sector BN-012.

Builds the Rosengarten Panoramic Overlook & Restaurant Pavilion (Laubeggstrasse 1),
the Aargauerstalden Monumental Hairpin Stone Retaining Wall & Balustrades, and the
Viktoria Hospital Neo-Baroque Sandstone Wing (Viktoriastrasse 21/40, 34 m).

Produces `qa_data_root/game_assets/landmarks/bn012_hero.glb` (<= 3.45 MiB, buried skirts
-1.8 m, 0 baked trees, 0 Cyrillic, tight disjoint masks strictly inside BN-012 bbox) and
delegates the remaining urban fabric, fountains, Swiss furniture, and native municipal
trees to `build_bern_sector_generic.build_sector`.
"""

from __future__ import annotations

import argparse
import math
import sys
from pathlib import Path

BASE = Path("/home/user/.gemini/antigravity/scratch/drivesim-bern-1to1")
if str(BASE / "scripts") not in sys.path:
    sys.path.insert(0, str(BASE / "scripts"))

import bern_kit  # noqa: E402
import build_bern_sector_generic as generic  # noqa: E402
from mapkit import MapScene  # noqa: E402

# Replaced Stadt Bern LoD2.2 building IDs for bespoke 1:1 hero landmarks:
#   2244069 -> Laubeggstrasse 1 / Rosengarten Panoramic Overlook & Restaurant Pavilion
#   1239388 -> Viktoriastrasse 21, 21a, 21b / Viktoria Spital main neo-Baroque wing (34.5 m)
#   1239393 -> Viktoriastrasse 40 / Viktoria Spital west pavilion and mansard wing (31.7 m)
HERO_IDS: set[str] = {
    "2244069",
    "1239388",
    "1239393",
}

SECTOR_ID = "BN-012"
SECTOR_BBOX = [-145600.0, 476700.0, -144900.0, 477250.0]
ANCHOR_XZ = (-145250.0, 476975.0)
BURIED_SKIRT = -1.8


# ---------------------------------------------------------------------------
# Low-level geometric helpers (outward normals, buried skirts, SOF0-safe)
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
    """Add vertical wall quad along world segment p0->p1 whose outward normal is to the left."""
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


def _add_box_axis(
    scene: MapScene,
    x0: float,
    z0: float,
    x1: float,
    z1: float,
    y0: float,
    y1: float,
    mat: str,
    uv_scale: float = 2.0,
    cap_top: bool = True,
    cap_bottom: bool = False,
) -> None:
    """Axis-aligned box in world XZ with outward vertical normals and optional caps."""
    xa, xb = (x0, x1) if x0 <= x1 else (x1, x0)
    za, zb = (z0, z1) if z0 <= z1 else (z1, z0)
    # North (-Z), East (+X), South (+Z), West (-X)
    _add_wall_quad(scene, (xa, za), (xb, za), y0, y1, mat, uv_scale)
    _add_wall_quad(scene, (xb, zb), (xb, za), y0, y1, mat, uv_scale)
    _add_wall_quad(scene, (xb, zb), (xa, zb), y0, y1, mat, uv_scale)
    _add_wall_quad(scene, (xa, za), (xa, zb), y0, y1, mat, uv_scale)
    if cap_top:
        scene.mesh.add_quad_auto_uv(
            _loc(scene, xa, y1, za),
            _loc(scene, xb, y1, za),
            _loc(scene, xb, y1, zb),
            _loc(scene, xa, y1, zb),
            mat,
            uv_scale=uv_scale,
        )
    if cap_bottom:
        scene.mesh.add_quad_auto_uv(
            _loc(scene, xa, y0, zb),
            _loc(scene, xb, y0, zb),
            _loc(scene, xb, y0, za),
            _loc(scene, xa, y0, za),
            mat,
            uv_scale=uv_scale,
        )


def _add_oriented_box(
    scene: MapScene,
    cx: float,
    cz: float,
    y0: float,
    y1: float,
    width: float,
    depth: float,
    yaw: float,
    mat: str,
    uv_scale: float = 2.0,
    cap_top: bool = True,
    cap_bottom: bool = False,
) -> None:
    """Box centered at (cx, cz) rotated by yaw radians around Y, with outward normals."""
    hw, hd = width * 0.5, depth * 0.5
    c, s = math.cos(yaw), math.sin(yaw)

    def pt(lx: float, lz: float) -> tuple[float, float]:
        return (cx + lx * c - lz * s, cz + lx * s + lz * c)

    # Local corners: (-hw,-hd) NW, (+hw,-hd) NE, (+hw,+hd) SE, (-hw,+hd) SW.
    # In world (X East, Z South), traversal NW->NE->SE->SW is clockwise in (wx, -wz)=CCW in Y-up,
    # so outward left of traversal:
    #   North: NW->NE, East: NE->SE, South: SE->SW, West: SW->NW.
    p_nw = pt(-hw, -hd)
    p_ne = pt(hw, -hd)
    p_se = pt(hw, hd)
    p_sw = pt(-hw, hd)
    _add_wall_quad(scene, p_nw, p_ne, y0, y1, mat, uv_scale)
    _add_wall_quad(scene, p_ne, p_se, y0, y1, mat, uv_scale)
    _add_wall_quad(scene, p_se, p_sw, y0, y1, mat, uv_scale)
    _add_wall_quad(scene, p_sw, p_nw, y0, y1, mat, uv_scale)
    if cap_top:
        scene.mesh.add_quad_auto_uv(
            _loc(scene, p_nw[0], y1, p_nw[1]),
            _loc(scene, p_ne[0], y1, p_ne[1]),
            _loc(scene, p_se[0], y1, p_se[1]),
            _loc(scene, p_sw[0], y1, p_sw[1]),
            mat,
            uv_scale=uv_scale,
        )
    if cap_bottom:
        scene.mesh.add_quad_auto_uv(
            _loc(scene, p_sw[0], y0, p_sw[1]),
            _loc(scene, p_se[0], y0, p_se[1]),
            _loc(scene, p_ne[0], y0, p_ne[1]),
            _loc(scene, p_nw[0], y0, p_nw[1]),
            mat,
            uv_scale=uv_scale,
        )


def _add_pyramid_roof(
    scene: MapScene,
    cx: float,
    cz: float,
    y_base: float,
    y_apex: float,
    width: float,
    depth: float,
    yaw: float,
    mat: str,
    uv_scale: float = 2.4,
) -> None:
    """Hipped/pyramidal roof converging to an apex ridge."""
    hw, hd = width * 0.5, depth * 0.5
    c, s = math.cos(yaw), math.sin(yaw)

    def pt(lx: float, lz: float) -> tuple[float, float]:
        return (cx + lx * c - lz * s, cz + lx * s + lz * c)

    corners = [pt(-hw, -hd), pt(hw, -hd), pt(hw, hd), pt(-hw, hd)]
    apex = (cx, cz)
    for i in range(4):
        a = corners[i]
        b = corners[(i + 1) % 4]
        scene.mesh.add_quad_auto_uv(
            _loc(scene, a[0], y_base, a[1]),
            _loc(scene, b[0], y_base, b[1]),
            _loc(scene, apex[0], y_apex, apex[1]),
            _loc(scene, apex[0], y_apex, apex[1]),
            mat,
            uv_scale=uv_scale,
        )


def _add_gable_roof(
    scene: MapScene,
    cx: float,
    cz: float,
    y_eave: float,
    y_ridge: float,
    width: float,
    depth: float,
    yaw: float,
    roof_mat: str,
    gable_mat: str,
    uv_scale: float = 2.2,
) -> None:
    """Gable roof with ridge along local X axis and solid gable end triangles."""
    hw, hd = width * 0.5, depth * 0.5
    c, s = math.cos(yaw), math.sin(yaw)

    def pt(lx: float, lz: float) -> tuple[float, float]:
        return (cx + lx * c - lz * s, cz + lx * s + lz * c)

    nw, ne, se, sw = pt(-hw, -hd), pt(hw, -hd), pt(hw, hd), pt(-hw, hd)
    r_w, r_e = pt(-hw, 0.0), pt(hw, 0.0)
    # North and south roof slopes (double bottom vertex -> triangle)
    scene.mesh.add_quad_auto_uv(
        _loc(scene, nw[0], y_eave, nw[1]),
        _loc(scene, ne[0], y_eave, ne[1]),
        _loc(scene, r_e[0], y_ridge, r_e[1]),
        _loc(scene, r_w[0], y_ridge, r_w[1]),
        roof_mat,
        uv_scale=uv_scale,
    )
    scene.mesh.add_quad_auto_uv(
        _loc(scene, se[0], y_eave, se[1]),
        _loc(scene, sw[0], y_eave, sw[1]),
        _loc(scene, r_w[0], y_ridge, r_w[1]),
        _loc(scene, r_e[0], y_ridge, r_e[1]),
        roof_mat,
        uv_scale=uv_scale,
    )
    # West and East gable ends
    scene.mesh.add_quad_auto_uv(
        _loc(scene, sw[0], y_eave, sw[1]),
        _loc(scene, nw[0], y_eave, nw[1]),
        _loc(scene, r_w[0], y_ridge, r_w[1]),
        _loc(scene, r_w[0], y_ridge, r_w[1]),
        gable_mat,
        uv_scale=uv_scale,
    )
    scene.mesh.add_quad_auto_uv(
        _loc(scene, ne[0], y_eave, ne[1]),
        _loc(scene, se[0], y_eave, se[1]),
        _loc(scene, r_e[0], y_ridge, r_e[1]),
        _loc(scene, r_e[0], y_ridge, r_e[1]),
        gable_mat,
        uv_scale=uv_scale,
    )


def _add_cylinder_approx(
    scene: MapScene,
    cx: float,
    cz: float,
    y0: float,
    y1: float,
    radius: float,
    sides: int,
    mat: str,
    uv_scale: float = 2.0,
    cap_top: bool = False,
) -> None:
    """Faceted cylinder/drum with outward normals (for cupolas, towers, fountains)."""
    pts = [
        (cx + radius * math.cos(2.0 * math.pi * i / sides), cz + radius * math.sin(2.0 * math.pi * i / sides))
        for i in range(sides)
    ]
    for i in range(sides):
        a = pts[i]
        b = pts[(i + 1) % sides]
        # Going CCW in (cos, sin) means progressing East->South (+Z): outward normal is right,
        # so traverse b->a for outward normal to the left in world XZ.
        _add_wall_quad(scene, b, a, y0, y1, mat, uv_scale)
    if cap_top:
        for i in range(sides):
            a = pts[i]
            b = pts[(i + 1) % sides]
            scene.mesh.add_quad_auto_uv(
                _loc(scene, cx, y1, cz),
                _loc(scene, a[0], y1, a[1]),
                _loc(scene, b[0], y1, b[1]),
                _loc(scene, b[0], y1, b[1]),
                mat,
                uv_scale=uv_scale,
            )


def _add_cone_roof(
    scene: MapScene,
    cx: float,
    cz: float,
    y_base: float,
    y_apex: float,
    radius: float,
    sides: int,
    mat: str,
    uv_scale: float = 2.2,
) -> None:
    """Conical/spire cap with outward normals."""
    pts = [
        (cx + radius * math.cos(2.0 * math.pi * i / sides), cz + radius * math.sin(2.0 * math.pi * i / sides))
        for i in range(sides)
    ]
    for i in range(sides):
        a = pts[i]
        b = pts[(i + 1) % sides]
        scene.mesh.add_quad_auto_uv(
            _loc(scene, b[0], y_base, b[1]),
            _loc(scene, a[0], y_base, a[1]),
            _loc(scene, cx, y_apex, cz),
            _loc(scene, cx, y_apex, cz),
            mat,
            uv_scale=uv_scale,
        )


def _add_ribbon_wall(
    scene: MapScene,
    pts: list[tuple[float, float]],
    thickness: float,
    y_top_offset: float,
    mat: str,
    cap_mat: str | None = None,
    uv_scale: float = 2.2,
    buttress_step: int = 1,
    y_bottom: float = 540.0,
) -> list[tuple[float, float, float]]:
    """Build a continuous extruded stone retaining wall along XZ polyline with buried skirt,
    top coping, and periodic stepped buttress piers. Returns crest (x, z, y_top) samples."""
    crest: list[tuple[float, float, float]] = []
    cap_mat = cap_mat or mat
    n = len(pts)
    # Compute averaged offset normals at vertices
    left_pts: list[tuple[float, float]] = []
    right_pts: list[tuple[float, float]] = []
    for i in range(n):
        if i == 0:
            dx, dz = pts[1][0] - pts[0][0], pts[1][1] - pts[0][1]
        elif i == n - 1:
            dx, dz = pts[-1][0] - pts[-2][0], pts[-1][1] - pts[-2][1]
        else:
            dx1, dz1 = pts[i][0] - pts[i - 1][0], pts[i][1] - pts[i - 1][1]
            dx2, dz2 = pts[i + 1][0] - pts[i][0], pts[i + 1][1] - pts[i][1]
            l1 = max(math.hypot(dx1, dz1), 1e-6)
            l2 = max(math.hypot(dx2, dz2), 1e-6)
            dx, dz = dx1 / l1 + dx2 / l2, dz1 / l1 + dz2 / l2
        ln = max(math.hypot(dx, dz), 1e-6)
        nx, nz = -dz / ln, dx / ln
        hw = thickness * 0.5
        left_pts.append((pts[i][0] + nx * hw, pts[i][1] + nz * hw))
        right_pts.append((pts[i][0] - nx * hw, pts[i][1] - nz * hw))

    for i in range(n - 1):
        ax, az = pts[i]
        bx, bz = pts[i + 1]
        mx, mz = 0.5 * (ax + bx), 0.5 * (az + bz)
        gy = scene.ground_y(mx, mz)
        y_bot = min(y_bottom, gy + BURIED_SKIRT)
        y_top = gy + y_top_offset
        # Both faces of the stone wall
        _add_wall_quad(scene, left_pts[i], left_pts[i + 1], y_bot, y_top, mat, uv_scale)
        _add_wall_quad(scene, right_pts[i + 1], right_pts[i], y_bot, y_top, mat, uv_scale)
        # Coping strip along top
        scene.mesh.add_quad_auto_uv(
            _loc(scene, left_pts[i][0], y_top + 0.18, left_pts[i][1]),
            _loc(scene, right_pts[i][0], y_top + 0.18, right_pts[i][1]),
            _loc(scene, right_pts[i + 1][0], y_top + 0.18, right_pts[i + 1][1]),
            _loc(scene, left_pts[i + 1][0], y_top + 0.18, left_pts[i + 1][1]),
            cap_mat,
            uv_scale=uv_scale,
        )
        # End caps
        if i == 0:
            _add_wall_quad(scene, right_pts[0], left_pts[0], y_bot, y_top + 0.18, cap_mat, uv_scale)
        if i == n - 2:
            _add_wall_quad(scene, left_pts[-1], right_pts[-1], y_bot, y_top + 0.18, cap_mat, uv_scale)
        # Buttress piers along the retaining wall
        if buttress_step > 0 and (i % buttress_step == 0):
            seg_dx = bx - ax
            seg_dz = bz - az
            seg_len = max(math.hypot(seg_dx, seg_dz), 1e-6)
            yaw = math.atan2(seg_dz, seg_dx)
            _add_oriented_box(
                scene,
                ax,
                az,
                y_bot,
                y_top + 0.55,
                thickness + 0.55,
                thickness * 1.35,
                yaw,
                cap_mat,
                uv_scale=uv_scale,
                cap_top=True,
            )
        crest.append((bx, bz, y_top + 0.18))
    return crest


def _add_iron_balustrade(
    scene: MapScene,
    pts: list[tuple[float, float, float]],
    rail_h: float = 1.08,
    post_step_m: float = 2.4,
    mat: str = "BernIronBlack",
) -> None:
    """Wrought-iron viewing balustrade following crest points (x, z, y_base)."""
    for i in range(len(pts) - 1):
        ax, az, ay = pts[i]
        bx, bz, by = pts[i + 1]
        dx, dz = bx - ax, bz - az
        seg_len = math.hypot(dx, dz)
        if seg_len < 0.25:
            continue
        yaw = math.atan2(dz, dx)
        n_posts = max(1, int(seg_len / post_step_m))
        for j in range(n_posts + 1):
            t = j / n_posts
            px = ax + dx * t
            pz = az + dz * t
            py = ay + (by - ay) * t
            _add_oriented_box(
                scene, px, pz, py, py + rail_h, 0.10, 0.10, yaw, mat, uv_scale=1.5, cap_top=True
            )
        mx, mz = 0.5 * (ax + bx), 0.5 * (az + bz)
        my = 0.5 * (ay + by)
        # Top rail + mid rail + bottom kick rail
        for rh, thick in ((rail_h, 0.09), (rail_h * 0.52, 0.06), (0.14, 0.06)):
            _add_oriented_box(
                scene, mx, mz, my + rh - thick * 0.5, my + rh + thick * 0.5,
                seg_len + 0.12, 0.09, yaw, mat, uv_scale=1.5, cap_top=True, cap_bottom=True
            )


def _register_clipped_mask(
    scene: MapScene,
    x0: float,
    z0: float,
    x1: float,
    z1: float,
    sector_bbox: list[float],
    margin: float = 0.8,
) -> None:
    """Register a rectangular mask clipped strictly inside sector_bbox."""
    bx0, bz0, bx1, bz1 = sector_bbox
    xa = max(bx0 + margin, min(x0, x1))
    xb = min(bx1 - margin, max(x0, x1))
    za = max(bz0 + margin, min(z0, z1))
    zb = min(bz1 - margin, max(z0, z1))
    if xb - xa < 0.5 or zb - za < 0.5:
        return
    add_mask = getattr(scene, "add_mask", None)
    if callable(add_mask):
        add_mask(xa, za, xb, zb)
    else:
        scene.masks.append({"x0": xa, "z0": za, "x1": xb, "z1": zb})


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
    """Register collision box only when not overlapping active asphalt roadway."""
    if scene.is_asphalt(cx, cz):
        return
    scene.collision_boxes.append({
        "x0": round(x0, 2),
        "x1": round(x1, 2),
        "z0": round(z0, 2),
        "z1": round(z1, 2),
        "y0": round(y0, 2),
        "y1": round(y1, 2),
    })


# ---------------------------------------------------------------------------
# 1. Rosengarten Panoramic Overlook & Restaurant Pavilion (Laubeggstrasse 1)
# ---------------------------------------------------------------------------

def add_rosengarten_pavilion(scene: MapScene, sector_bbox: list[float]) -> None:
    """Hilltop Bernese timber-and-sandstone restaurant pavilion, wide panoramic dining
    terrace over the Aare, turquoise lily reflecting pond, stone pergola arbors,
    terraced rose beds, and wrought-iron viewing balustrade."""
    # Hilltop terrain around POI (wx=-145161.73, wz=476987.9; LoD2.2 Laubeggstrasse 1 eave 564.52)
    pav_x, pav_z = -145176.0, 476994.0
    gy_pav = scene.ground_y(pav_x, pav_z)
    gy_deck = scene.ground_y(-145190.0, 476988.0)
    gy_pond = scene.ground_y(-145158.0, 476982.0)
    gy_terr = scene.ground_y(-145145.0, 477006.0)
    y_base = min(gy_pav, gy_deck, gy_pond, gy_terr, 568.0) - BURIED_SKIRT

    # A. Sandstone cliff-edge podium & wide panoramic dining deck projecting West/SW
    deck_x0, deck_z0, deck_x1, deck_z1 = -145203.0, 476978.0, -145163.0, 476996.0
    y_deck = max(gy_deck, gy_pav) + 0.65
    _add_box_axis(
        scene, deck_x0, deck_z0, deck_x1, deck_z1, y_base, y_deck,
        "bern_sandstone_grey", uv_scale=2.6, cap_top=True, cap_bottom=False
    )
    # Warm sandstone coping course + timber deck edge trim
    _add_box_axis(
        scene, deck_x0 - 0.3, deck_z0 - 0.3, deck_x1 + 0.2, deck_z1 + 0.3,
        y_deck - 0.15, y_deck + 0.18, "BernSandstoneTrim", uv_scale=2.0, cap_top=True
    )

    # B. Main Bernese Pavilion (Laubeggstrasse 1 restaurant), two-story sandstone & timber
    pav_ax0, pav_az0, pav_ax1, pav_az1 = -145185.0, 476986.0, -145163.0, 476997.0
    y_pav = y_deck + 0.18
    eave_y = y_pav + 7.4
    ridge_y = y_pav + 10.8
    _add_box_axis(
        scene, pav_ax0, pav_az0, pav_ax1, pav_az1, y_base, y_pav + 0.55,
        "BernSandstoneDark", uv_scale=2.4, cap_top=False
    )
    _add_box_axis(
        scene, pav_ax0, pav_az0, pav_ax1, pav_az1, y_pav + 0.55, eave_y,
        "bern_sandstone_warm", uv_scale=2.2, cap_top=False
    )
    # Horizontal sandstone cornice stringcourses
    for sc_y in (y_pav + 0.6, y_pav + 3.9, eave_y - 0.25):
        _add_box_axis(
            scene, pav_ax0 - 0.22, pav_az0 - 0.22, pav_ax1 + 0.22, pav_az1 + 0.22,
            sc_y, sc_y + 0.32, "BernSandstoneTrim", uv_scale=1.8, cap_top=True
        )
    # Bernese hipped clay roof with overhanging timber soffit
    _add_box_axis(
        scene, pav_ax0 - 0.7, pav_az0 - 0.7, pav_ax1 + 0.7, pav_az1 + 0.7,
        eave_y, eave_y + 0.32, "BernWoodDark", uv_scale=2.0, cap_top=False
    )
    # Main elongated hipped roof (ridge along X axis)
    _add_gable_roof(
        scene,
        0.5 * (pav_ax0 + pav_ax1),
        0.5 * (pav_az0 + pav_az1),
        eave_y + 0.32,
        ridge_y,
        (pav_ax1 - pav_ax0) + 1.4,
        (pav_az1 - pav_az0) + 1.4,
        0.0,
        "bern_roof_clay",
        "bern_sandstone_warm",
        uv_scale=2.4,
    )
    # Hipped end caps at West & East roof ends (ridge shortener)
    _add_pyramid_roof(
        scene, pav_ax0 - 0.7, 0.5 * (pav_az0 + pav_az1), eave_y + 0.32, ridge_y,
        2.2, (pav_az1 - pav_az0) + 1.4, 0.0, "bern_roof_clay", uv_scale=2.4
    )
    _add_pyramid_roof(
        scene, pav_ax1 + 0.7, 0.5 * (pav_az0 + pav_az1), eave_y + 0.32, ridge_y,
        2.2, (pav_az1 - pav_az0) + 1.4, 0.0, "bern_roof_clay", uv_scale=2.4
    )
    # Copper patina cupola belvedere & finial atop pavilion ridge
    cup_x, cup_z = 0.5 * (pav_ax0 + pav_ax1), 0.5 * (pav_az0 + pav_az1)
    _add_cylinder_approx(scene, cup_x, cup_z, ridge_y - 0.5, ridge_y + 1.35, 1.15, 8, "BernCopperPatina", 1.8, cap_top=False)
    _add_cone_roof(scene, cup_x, cup_z, ridge_y + 1.35, ridge_y + 2.85, 1.45, 8, "BernCopperPatina", 2.0)
    _add_oriented_box(scene, cup_x, cup_z, ridge_y + 2.85, ridge_y + 3.65, 0.18, 0.18, 0.0, "BernGoldAccent", 1.2)

    # Sandstone pilasters & panoramic glazing bays along South and West facades
    n_bays = 6
    for i in range(n_bays + 1):
        px = pav_ax0 + (pav_ax1 - pav_ax0) * (i / n_bays)
        _add_box_axis(
            scene, px - 0.28, pav_az1 - 0.05, px + 0.28, pav_az1 + 0.26,
            y_pav, eave_y, "BernSandstoneTrim", uv_scale=1.8, cap_top=True
        )
    for i in range(n_bays):
        bx = pav_ax0 + (pav_ax1 - pav_ax0) * ((i + 0.5) / n_bays)
        # Large glass panoramic dining windows on South & West fronts
        _add_box_axis(
            scene, bx - 1.35, pav_az1 - 0.02, bx + 1.35, pav_az1 + 0.10,
            y_pav + 1.15, y_pav + 3.65, "BernGlassModern", uv_scale=1.5, cap_top=True
        )
        _add_box_axis(
            scene, bx - 1.35, pav_az1 - 0.02, bx + 1.35, pav_az1 + 0.10,
            y_pav + 4.55, y_pav + 6.65, "BernGlassModern", uv_scale=1.5, cap_top=True
        )
    # West panoramic glazing facing the Aare valley
    for wz_b in (476989.5, 476993.5):
        _add_box_axis(
            scene, pav_ax0 - 0.10, wz_b - 1.2, pav_ax0 + 0.02, wz_b + 1.2,
            y_pav + 1.15, y_pav + 6.55, "BernGlassModern", uv_scale=1.5, cap_top=True
        )

    # C. Wrought-iron viewing balustrade around the panoramic dining deck rim
    deck_rim = [
        (deck_x0, deck_z0 + 0.2, y_deck + 0.18),
        (deck_x0, deck_z1 - 0.2, y_deck + 0.18),
        (deck_x1 - 8.0, deck_z1 - 0.2, y_deck + 0.18),
        (pav_ax0, deck_z1 - 0.2, y_deck + 0.18),
    ]
    _add_iron_balustrade(scene, deck_rim, rail_h=1.12, post_step_m=2.3, mat="BernIronBlack")
    # Balcony viewing balustrade along the pavilion upper deck edge
    upper_balc = [
        (pav_ax0 - 1.2, pav_az1 + 1.3, y_pav + 3.92),
        (pav_ax0 + 2.4, pav_az1 + 1.3, y_pav + 3.92),
    ]
    _add_iron_balustrade(scene, upper_balc, rail_h=1.0, post_step_m=1.6, mat="BernIronBlack")
    # Viewing telescope pedestals & stone benches along the West overlook
    for tz in (476981.8, 476989.2, 476994.4):
        _add_oriented_box(scene, deck_x0 + 0.65, tz, y_deck + 0.18, y_deck + 1.25, 0.22, 0.22, 0.0, "BernIronBlack", 1.5)
        _add_oriented_box(scene, deck_x0 + 0.78, tz, y_deck + 1.25, y_deck + 1.55, 0.28, 0.55, 0.0, "BernGoldAccent", 1.5)
    for bz in (476984.2, 476991.4):
        _add_oriented_box(scene, deck_x1 - 3.4, bz, y_deck + 0.18, y_deck + 0.68, 2.2, 0.58, 0.0, "bern_sandstone_warm", 2.0)

    # D. Turquoise lily reflecting pond (BernWaterAare) in carved sandstone basin
    pond_x0, pond_z0, pond_x1, pond_z1 = -145172.0, 476974.0, -145154.0, 476982.0
    y_pond = max(gy_pond + 0.45, y_deck - 0.35)
    # Sandstone basin rim (4 sides around water)
    rim_t = 0.55
    _add_box_axis(scene, pond_x0 - rim_t, pond_z0 - rim_t, pond_x1 + rim_t, pond_z0, y_base, y_pond + 0.35, "bern_sandstone_warm", 2.2)
    _add_box_axis(scene, pond_x0 - rim_t, pond_z1, pond_x1 + rim_t, pond_z1 + rim_t, y_base, y_pond + 0.35, "bern_sandstone_warm", 2.2)
    _add_box_axis(scene, pond_x0 - rim_t, pond_z0, pond_x0, pond_z1, y_base, y_pond + 0.35, "bern_sandstone_warm", 2.2)
    _add_box_axis(scene, pond_x1, pond_z0, pond_x1 + rim_t, pond_z1, y_base, y_pond + 0.35, "bern_sandstone_warm", 2.2)
    # Slightly stepped basin floor + turquoise Aare water plane + low sandstone fountain sculpture
    _add_box_axis(scene, pond_x0, pond_z0, pond_x1, pond_z1, y_pond - 0.25, y_pond + 0.10, "BernWaterAare", 2.6, cap_top=True)
    _add_cylinder_approx(scene, pond_x0 + 5.5, 0.5 * (pond_z0 + pond_z1), y_pond + 0.08, y_pond + 0.72, 1.15, 8, "bern_sandstone_warm", 1.8, cap_top=True)
    _add_cylinder_approx(scene, pond_x0 + 5.5, 0.5 * (pond_z0 + pond_z1), y_pond + 0.72, y_pond + 1.08, 0.65, 8, "BernSandstoneTrim", 1.8, cap_top=True)
    _add_cone_roof(scene, pond_x0 + 5.5, 0.5 * (pond_z0 + pond_z1), y_pond + 1.08, y_pond + 1.32, 0.48, 8, "BernWaterAare", 1.8)
    # Small flat stepping walkway bridging the lily pond
    _add_box_axis(scene, pond_x0 + 3.0, 476977.4, pond_x0 + 8.2, 476978.6, y_pond + 0.10, y_pond + 0.36, "BernPlasterCream", 2.0)

    # E. Stone pergola arbors along the promenade terrace (5 paired bays)
    perg_x0, perg_z0 = -145152.0, 476986.0
    bay_len = 3.6
    for i in range(5):
        bx = perg_x0 + i * bay_len
        for dz_p in (0.0, 3.4):
            _add_box_axis(
                scene, bx - 0.26, perg_z0 + dz_p - 0.26, bx + 0.26, perg_z0 + dz_p + 0.26,
                y_base, y_pond + 3.15, "bern_sandstone_warm", uv_scale=2.0, cap_top=True
            )
            _add_box_axis(
                scene, bx - 0.38, perg_z0 + dz_p - 0.38, bx + 0.38, perg_z0 + dz_p + 0.38,
                y_pond + 2.75, y_pond + 3.05, "BernSandstoneTrim", uv_scale=1.8, cap_top=True
            )
        # Timber cross-beams spanning the pergola bays
        for j in range(4):
            pz = perg_z0 - 0.45 + j * 1.42
            _add_oriented_box(
                scene, bx + 1.75, pz, y_pond + 3.15, y_pond + 3.42,
                bay_len + 0.45, 0.18, 0.0, "BernWoodDark", uv_scale=2.0
            )
        # Longitudinal timber eaves ledger beams
        for dz_l in (-0.26, 3.4):
            _add_oriented_box(
                scene, bx + 1.8, perg_z0 + dz_l, y_pond + 3.02, y_pond + 3.26,
                bay_len + 0.25, 0.20, 0.0, "BernWoodDark", uv_scale=2.0
            )

    # F. Terraced rose beds (Bernese sandstone retaining tiers + BernBannerRed floral accents)
    for tier_i in range(3):
        tx0 = -145152.0 + tier_i * 2.8
        tz0 = 476996.0 + tier_i * 3.2
        tx1 = tx0 + 11.5
        tz1 = tz0 + 2.3
        y_t = y_pond + 0.10 + tier_i * 0.42
        # Low sandstone garden terrace wall (buried deep)
        _add_box_axis(scene, tx0, tz0, tx1, tz1, y_base, y_t, "bern_sandstone_grey", 2.2, cap_top=True)
        # Rose bed soil + vivid BernBannerRed rose blossom bands + clipped boxwood hedge
        _add_box_axis(scene, tx0 + 0.4, tz0 + 0.35, tx1 - 0.4, tz1 - 0.35, y_t, y_t + 0.32, "BernBannerRed", 2.4, cap_top=True)
        _add_box_axis(scene, tx0 + 1.4, tz0 + 0.65, tx1 - 1.4, tz1 - 0.65, y_t + 0.32, y_t + 0.48, "BernPlasterRose", 2.4, cap_top=True)
        # Stone garden curb beside the rose bed
        _add_box_axis(scene, tx0, tz1 - 0.25, tx1, tz1 + 0.15, y_t - 0.1, y_t + 0.45, "BernSandstoneTrim", 2.0, cap_top=True)
    # Rose bed flanking the pavilion north lawn (West-East curved terraces)
    for row_i in range(2):
        rz0 = 476966.0 + row_i * 2.6
        _add_box_axis(scene, -145170.0, rz0, -145150.0, rz0 + 1.8, y_base, gy_terr + 0.25, "bern_sandstone_grey", 2.2, cap_top=True)
        _add_box_axis(scene, -145169.4, rz0 + 0.25, -145150.6, rz0 + 1.55, gy_terr + 0.25, gy_terr + 0.58, "BernBannerRed", 2.4, cap_top=True)

    # Register tight clipped masks & off-asphalt collision boxes
    _register_clipped_mask(scene, deck_x0 - 1.0, deck_z0 - 1.0, deck_x1 + 1.0, deck_z1 + 1.0, sector_bbox)
    _register_clipped_mask(scene, pond_x0 - 1.0, pond_z0 - 1.0, pond_x1 + 1.0, pond_z1 + 1.0, sector_bbox)
    _register_clipped_mask(scene, perg_x0 - 1.0, perg_z0 - 1.0, perg_x0 + 18.5, perg_z0 + 4.4, sector_bbox)
    _register_clipped_mask(scene, -145153.0, 476995.0, -145130.0, 477007.0, sector_bbox)
    _register_safe_collision_box(
        scene, pav_x, pav_z, pav_ax0, pav_ax1, pav_az0, pav_az1, y_deck, eave_y + 1.0
    )
    _register_safe_collision_box(
        scene, -145190.0, 476988.0, deck_x0, deck_x1, deck_z0, deck_z1, y_base, y_deck + 1.2
    )


# ---------------------------------------------------------------------------
# 2. Aargauerstalden Monumental Hairpin Stone Retaining Wall & Balustrades
# ---------------------------------------------------------------------------

def add_aargauerstalden_retaining_walls(scene: MapScene, sector_bbox: list[float]) -> None:
    """Sweeping curved sandstone retaining walls, stepped buttresses, and wrought-iron
    balustrades tracing the Aargauerstalden hairpin curve below Rosengarten."""
    # Keep all coordinates strictly inside BN-012 bbox [-145600, 476700, -144900, 477250].
    # Two major tiers: lower hairpin curve climbing up toward Rosengarten, and upper crest wall.
    wall_paths = [
        # Lower hairpin retaining wall curving along Aargauerstalden ascent
        (
            [
                (-145052.0, 476928.0),
                (-145072.0, 476952.0),
                (-145090.0, 476978.0),
                (-145102.0, 477008.0),
                (-145106.0, 477036.0),
                (-145096.0, 477062.0),
                (-145078.0, 477084.0),
            ],
            3.4,
            0.78,
            "bern_sandstone_grey",
            "BernSandstoneTrim",
            1,
        ),
        # Upper hairpin retaining wall wrapping north of Rosengarten overlook
        (
            [
                (-145136.0, 477044.0),
                (-145122.0, 477064.0),
                (-145114.0, 477092.0),
                (-145104.0, 477124.0),
                (-145088.0, 477158.0),
                (-145078.0, 477194.0),
            ],
            3.0,
            0.74,
            "bern_sandstone_grey",
            "BernSandstoneTrim",
            2,
        ),
        # Rosengarten terrace stone garden retaining arc south of the restaurant
        (
            [
                (-145214.0, 477014.0),
                (-145198.0, 477022.0),
                (-145180.0, 477016.0),
                (-145168.0, 476998.0),
            ],
            2.3,
            0.68,
            "bern_sandstone_warm",
            "BernSandstoneTrim",
            1,
        ),
    ]

    for pts, h_off, thick, mat, cap_mat, bstep in wall_paths:
        # Clamp points strictly inside BN-012 bbox before building
        bx0, bz0, bx1, bz1 = sector_bbox
        safe_pts = [
            (max(bx0 + 2.0, min(bx1 - 2.0, x)), max(bz0 + 2.0, min(bz1 - 2.0, z)))
            for (x, z) in pts
        ]
        # Subdivide long segments for smooth terrain following
        dense: list[tuple[float, float]] = []
        for i in range(len(safe_pts) - 1):
            ax, az = safe_pts[i]
            bx, bz = safe_pts[i + 1]
            dist = math.hypot(bx - ax, bz - az)
            steps = max(1, int(dist / 12.0))
            for s in range(steps):
                t = s / steps
                dense.append((ax + (bx - ax) * t, az + (bz - az) * t))
        dense.append(safe_pts[-1])

        crest = _add_ribbon_wall(
            scene,
            dense,
            thickness=thick,
            y_top_offset=h_off,
            mat=mat,
            cap_mat=cap_mat,
            uv_scale=2.4,
            buttress_step=bstep,
            y_bottom=544.0,
        )
        # Wrought-iron balustrade along the crest of each retaining wall
        _add_iron_balustrade(scene, crest, rail_h=1.06, post_step_m=2.5, mat="BernIronBlack")
        # Register a tight mask strip clipped to sector_bbox for each wall curve
        xs = [p[0] for p in dense]
        zs = [p[1] for p in dense]
        _register_clipped_mask(scene, min(xs) - 1.5, min(zs) - 1.5, max(xs) + 1.5, max(zs) + 1.5, sector_bbox)


# ---------------------------------------------------------------------------
# 3. Viktoria Hospital Neo-Baroque Sandstone Wing (Viktoriastrasse 21 / 40)
# ---------------------------------------------------------------------------

def add_viktoria_hospital_wing(scene: MapScene, sector_bbox: list[float]) -> None:
    """Monumental neo-Baroque sandstone Viktoria Spital complex:
    - Main wing cluster at Viktoriastrasse 21/21a/21b (ID 1239388, 34m height, dachmax 594.6m)
    - West pavilion & mansard wing at Viktoriastrasse 40 (ID 1239393, eave 26.9m, ridge 31.7m)
    """
    # A. Viktoriastrasse 21/21a/21b main neo-Baroque complex
    # Span in GT bbox: [-145411, 476857, -145270, 476945], cx=-145350.5, cz=476903.2
    # Build main longitudinal wing aligned along the hillside slope (approx yaw -0.18 rad)
    # plus perpendicular projecting pavilion wings matching the U-shaped/stepped hospital plan.
    wings_21 = [
        # (cx, cz, width, depth, eave_h, ridge_h, yaw, wall_mat, roof_mat)
        (-145344.0, 476902.0, 56.0, 17.5, 22.5, 28.0, -0.14, "bern_sandstone_warm", "BernRoofSlate"),  # Main central wing
        (-145316.0, 476912.0, 17.0, 38.0, 21.0, 26.5, -0.14, "bern_sandstone_warm", "BernRoofSlate"),  # East projecting wing
        (-145382.0, 476886.0, 16.0, 34.0, 19.5, 24.5, -0.14, "BernPlasterCream", "bern_roof_clay"),   # West projecting wing
        (-145292.0, 476894.0, 22.0, 18.0, 19.0, 24.0, -0.14, "BernPlasterCream", "bern_roof_clay"),   # South-east annex wing
    ]

    global_min_gy = 566.0
    for wcx, wcz, ww, wd, eh, rh, yaw, wmat, rmat in wings_21:
        gy = scene.ground_y(wcx, wcz)
        global_min_gy = min(global_min_gy, gy)
    y_found = global_min_gy - BURIED_SKIRT

    for idx, (wcx, wcz, ww, wd, eh, rh, yaw, wmat, rmat) in enumerate(wings_21):
        gy = scene.ground_y(wcx, wcz)
        # Keep roof heights anchored cleanly to local terrain while matching 34m spire at central pavilion
        y0 = min(y_found, gy - BURIED_SKIRT)
        y_plinth = max(gy + 1.6, 570.5) if idx == 0 else gy + 1.2
        y_eave = y_plinth + eh
        y_ridge = y_eave + (rh - eh)
        # Rusticated sandstone plinth
        _add_oriented_box(
            scene, wcx, wcz, y0, y_plinth, ww + 0.6, wd + 0.6, yaw,
            "BernSandstoneDark", uv_scale=2.4, cap_top=False, cap_bottom=False
        )
        # Main sandstone/plaster body
        _add_oriented_box(
            scene, wcx, wcz, y_plinth, y_eave, ww, wd, yaw,
            wmat, uv_scale=2.2, cap_top=False, cap_bottom=False
        )
        # Neo-Baroque cornice bands & stringcourses
        for sc_off, sc_th in ((1.2, 0.42), (eh * 0.52, 0.36), (eh - 0.55, 0.58)):
            _add_oriented_box(
                scene, wcx, wcz, y_plinth + sc_off, y_plinth + sc_off + sc_th,
                ww + 0.55, wd + 0.55, yaw, "BernSandstoneTrim", uv_scale=1.8, cap_top=True, cap_bottom=True
            )
        # Hip/gable slate or clay roof
        _add_pyramid_roof(scene, wcx, wcz, y_eave, y_ridge, ww + 1.0, wd + 1.0, yaw, rmat, uv_scale=2.6)

        # Rhythmic neo-Baroque tall window bays on the south & north facades
        c, s = math.cos(yaw), math.sin(yaw)
        n_win = max(3, int(ww / 5.2))
        for k in range(n_win):
            lx = -ww * 0.42 + (ww * 0.84) * (k / max(1, n_win - 1))
            for sign_z in (-1.0, 1.0):
                lz = sign_z * (wd * 0.5 + 0.08)
                wx_w = wcx + lx * c - lz * s
                wz_w = wcz + lx * s + lz * c
                # Two stories of tall arched/rectangular glazing + sandstone surround
                for fl_y in (y_plinth + 2.6, y_plinth + 8.2, y_plinth + 13.8):
                    if fl_y + 2.6 < y_eave - 0.8:
                        _add_oriented_box(
                            scene, wx_w, wz_w, fl_y, fl_y + 2.55, 1.55, 0.22, yaw,
                            "BernGlassModern", uv_scale=1.5, cap_top=True
                        )
                        _add_oriented_box(
                            scene, wx_w, wz_w, fl_y + 2.55, fl_y + 2.88, 1.85, 0.30, yaw,
                            "BernSandstoneTrim", uv_scale=1.5, cap_top=True
                        )

        # Pilasters on main wing + Neo-Baroque central pediment & 34m copper clock/spire tower
        if idx == 0:
            # Projecting central risalit pavilion
            _add_oriented_box(
                scene, wcx, wcz, y0, y_eave + 1.8, 14.5, wd + 1.4, yaw,
                "bern_sandstone_warm", uv_scale=2.2, cap_top=True
            )
            # Triangular pediment / attic parapet
            _add_oriented_box(
                scene, wcx, wcz, y_eave + 1.8, y_eave + 3.4, 12.8, wd + 0.7, yaw,
                "BernSandstoneTrim", uv_scale=2.0, cap_top=True
            )
            # Neo-Baroque central square tower & copper bell cupola reaching ~34m above terrain (~594.6m dachmax)
            tower_x = wcx + 1.5 * c
            tower_z = wcz + 1.5 * s
            y_tbase = y_plinth + 21.0
            y_teave = y_plinth + 29.8
            _add_oriented_box(
                scene, tower_x, tower_z, y_tbase, y_teave, 9.2, 9.2, yaw,
                "bern_sandstone_warm", uv_scale=2.2, cap_top=True
            )
            _add_oriented_box(
                scene, tower_x, tower_z, y_teave - 0.6, y_teave + 0.6, 10.2, 10.2, yaw,
                "BernSandstoneTrim", uv_scale=1.8, cap_top=True
            )
            # Arched belfry openings + clock faces (4 sides)
            for rot_k in range(4):
                ang = yaw + rot_k * (math.pi * 0.5)
                off_x = math.cos(ang) * 4.68
                off_z = math.sin(ang) * 4.68
                _add_oriented_box(
                    scene, tower_x + off_x, tower_z + off_z, y_teave - 4.6, y_teave - 0.9,
                    2.1, 0.25, ang + math.pi * 0.5, "BernGlassModern", uv_scale=1.4, cap_top=True
                )
                _add_oriented_box(
                    scene, tower_x + off_x * 1.01, tower_z + off_z * 1.01, y_teave - 7.4, y_teave - 5.4,
                    2.5, 0.28, ang, "BernGoldAccent", uv_scale=1.4, cap_top=True
                )
            # Octagonal copper patina cupola & gold finial (total ~34m height)
            _add_cylinder_approx(scene, tower_x, tower_z, y_teave + 0.6, y_teave + 2.1, 4.4, 8, "BernCopperPatina", 2.0, cap_top=True)
            _add_cylinder_approx(scene, tower_x, tower_z, y_teave + 2.1, y_teave + 4.2, 3.2, 8, "BernCopperPatina", 2.0, cap_top=False)
            _add_cone_roof(scene, tower_x, tower_z, y_teave + 4.2, y_teave + 8.2, 3.35, 8, "BernCopperPatina", 2.2)
            _add_oriented_box(scene, tower_x, tower_z, y_teave + 8.2, y_teave + 9.6, 0.22, 0.22, 0.0, "BernGoldAccent", 1.2)

    # B. Viktoriastrasse 40 neo-Baroque sandstone pavilion wing (ID 1239393, eave 26.9m, ridge 31.7m)
    # GT cx=-145513.33, cz=476804.02, poly bbox [-145525.8, 476790.7, -145502.9, 476815.0]
    v40_x, v40_z = -145513.0, 476803.0
    gy40 = scene.ground_y(v40_x, v40_z)
    y40_base = min(gy40 - BURIED_SKIRT, 560.0 - BURIED_SKIRT)
    y40_plinth = gy40 + 1.4
    y40_eave = y40_plinth + 21.5
    y40_ridge = y40_eave + 6.2
    yaw40 = 0.48  # Oriented along the Viktoriastrasse contour
    _add_oriented_box(
        scene, v40_x, v40_z, y40_base, y40_plinth, 19.5, 16.0, yaw40,
        "BernSandstoneDark", uv_scale=2.4, cap_top=False
    )
    _add_oriented_box(
        scene, v40_x, v40_z, y40_plinth, y40_eave, 18.4, 15.2, yaw40,
        "bern_sandstone_warm", uv_scale=2.2, cap_top=False
    )
    for sc_off in (1.0, 10.5, 20.8):
        _add_oriented_box(
            scene, v40_x, v40_z, y40_plinth + sc_off, y40_plinth + sc_off + 0.48,
            19.0, 15.8, yaw40, "BernSandstoneTrim", uv_scale=1.8, cap_top=True, cap_bottom=True
        )
    # Steep neo-Baroque slate hipped roof
    _add_pyramid_roof(scene, v40_x, v40_z, y40_eave, y40_ridge, 19.6, 16.4, yaw40, "BernRoofSlate", uv_scale=2.4)
    # Central copper patina ridge turret & dormers
    _add_cylinder_approx(scene, v40_x, v40_z, y40_ridge - 0.4, y40_ridge + 1.8, 1.55, 8, "BernCopperPatina", 1.8, cap_top=False)
    _add_cone_roof(scene, v40_x, v40_z, y40_ridge + 1.8, y40_ridge + 4.6, 1.85, 8, "BernCopperPatina", 2.0)
    _add_oriented_box(scene, v40_x, v40_z, y40_ridge + 4.6, y40_ridge + 5.5, 0.16, 0.16, 0.0, "BernGoldAccent", 1.2)
    # Dormer windows along Viktoriastrasse 40 roof
    c40, s40 = math.cos(yaw40), math.sin(yaw40)
    for lx_d in (-5.0, 0.0, 5.0):
        lz_d = 2.6
        dx_d = v40_x + lx_d * c40 - lz_d * s40
        dz_d = v40_z + lx_d * s40 + lz_d * c40
        _add_oriented_box(scene, dx_d, dz_d, y40_eave + 0.5, y40_eave + 2.8, 1.6, 1.8, yaw40, "bern_sandstone_warm", 1.8)
        _add_pyramid_roof(scene, dx_d, dz_d, y40_eave + 2.8, y40_eave + 3.8, 2.0, 2.2, yaw40, "BernCopperPatina", 1.8)
    # Front window bays on Viktoriastrasse 40
    for lx_w in (-6.2, -2.1, 2.1, 6.2):
        for fl_y in (y40_plinth + 2.4, y40_plinth + 8.2, y40_plinth + 14.0):
            lz_w = 7.68
            wx_w = v40_x + lx_w * c40 - lz_w * s40
            wz_w = v40_z + lx_w * s40 + lz_w * c40
            _add_oriented_box(scene, wx_w, wz_w, fl_y, fl_y + 2.5, 1.6, 0.24, yaw40, "BernGlassModern", 1.5, cap_top=True)

    # Register tight disjoint masks within BN-012 bbox for both Viktoria wings
    _register_clipped_mask(scene, -145414.0, 476854.0, -145267.0, 476948.0, sector_bbox)
    _register_clipped_mask(scene, -145528.0, 476789.0, -145501.0, 476817.0, sector_bbox)
    # Off-asphalt collision boxes
    _register_safe_collision_box(
        scene, -145344.0, 476902.0, -145375.0, -145285.0, 476880.0, 476928.0, 569.0, 594.6
    )
    _register_safe_collision_box(
        scene, v40_x, v40_z, -145525.0, -145502.0, 476791.0, 476815.0, 559.0, 588.0
    )


# ---------------------------------------------------------------------------
# Main builder entry point
# ---------------------------------------------------------------------------

def build_bn012(max_trees: int = 150) -> None:
    tiles = bern_kit.tiles_for_bbox(SECTOR_BBOX, pad=140.0)
    if not tiles:
        raise RuntimeError(f"No ch-bern FSB tiles found for {SECTOR_ID}")

    scene = MapScene(
        name="bn012_hero",
        tiles=tiles,
        anchor_xz=ANCHOR_XZ,
        radius=700.0,
    )
    bern_kit.register_bern_materials(scene)

    # 1. Bespoke 1:1 hero landmarks
    add_rosengarten_pavilion(scene, SECTOR_BBOX)
    add_aargauerstalden_retaining_walls(scene, SECTOR_BBOX)
    add_viktoria_hospital_wing(scene, SECTOR_BBOX)

    # 2. Export hero GLB (<= 3.45 MiB, tight clipped disjoint masks, buried -1.8m skirts)
    hero_entry = bern_kit.export_bern_scene_glb(
        scene,
        block_id="bn012_hero",
        sector_id=SECTOR_ID,
        display_name="BN-012 Hero: Rosengarten Overlook, Aargauerstalden Walls & Viktoria Spital",
        sector_bbox=SECTOR_BBOX,
        max_mib=3.45,
        radius=700.0,
    )

    # 3. Delegate remaining BN-012 urban fabric, fountains, Swiss furniture & native trees
    generic.build_sector(
        SECTOR_ID,
        exclude_building_ids=HERO_IDS,
        extra_entries=[hero_entry],
        max_trees=max_trees,
        register=True,
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Build BN-012 hero landmark GLB.")
    parser.add_argument("--max-trees", type=int, default=150, help="Maximum native municipal trees.")
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    args = parser.parse_args(argv)
    build_bn012(max_trees=args.max_trees)
