#!/usr/bin/env python3
"""Bespoke 1:1 hero architectural builder for Sector BN-001 (Zytglogge Clock Tower,
Berner Muenster 100.6 m, Rathaus Bern, Kornhaus, Einstein Haus at Kramgasse 49, and
Muensterplattform sandstone retaining wall with black railing).

Produces `qa_data_root/game_assets/landmarks/bn001_hero.glb` (<= 3.45 MiB, buried skirts
-1.8 m below ground, tight non-overlapping masks strictly inside BN-001 bbox, zero
gateway road obstruction at Zytglogge) and delegates remaining urban fabric, fountains,
tram corridors, Swiss street furniture, and native trees to
`build_bern_sector_generic.build_sector`.
"""

from __future__ import annotations

import argparse
import json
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
#   2246933 -> Bim Zytglogge 3 (Zytglogge Clock Tower, ~54.5 m incl. octagonal copper spire)
#   1230337 -> Muensterplatz 1 (Berner Muenster, 100.6 m Gothic spire)
#   2245180 -> Rathausplatz 2 (Rathaus Bern, late-Gothic civic palace with twin staircases)
#   1230631 -> Kornhausplatz 18 (Kornhaus, Baroque granary + vaulted arcade + hipped roof)
#   1230393 -> Kramgasse 49 (Einstein Haus, ochre Bernese sandstone patrician townhouse)
HERO_IDS: set[str] = {
    "2246933",
    "1230337",
    "2245180",
    "1230631",
    "1230393",
}

SECTOR_ID = "BN-001"
SECTOR_BBOX = [-146250.0, 477250.0, -145600.0, 477700.0]
ANCHOR_XZ = (-145925.0, 477475.0)


# ---------------------------------------------------------------------------
# Low-level geometric helpers (strictly outward CCW normals, buried skirts)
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
    """Add a vertical wall quad along world segment p0->p1 with outward normal to the right."""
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


def _add_poly_faces(
    scene: MapScene,
    pts_w: list[tuple[float, float, float]],
    mat: str,
    uv_scale: float = 2.2,
) -> None:
    """Add an outward CCW 3D polygon defined by world (wx, wy, wz) vertices with planar UVs."""
    if len(pts_w) < 3:
        return
    p0 = pts_w[0]
    u_axis = (pts_w[1][0] - p0[0], pts_w[1][1] - p0[1], pts_w[1][2] - p0[2])
    u_len = math.sqrt(u_axis[0] ** 2 + u_axis[1] ** 2 + u_axis[2] ** 2)
    if u_len < 1e-4:
        return
    ux, uy, uz = u_axis[0] / u_len, u_axis[1] / u_len, u_axis[2] / u_len
    # Normal from first non-collinear pair
    v_ref = (pts_w[-1][0] - p0[0], pts_w[-1][1] - p0[1], pts_w[-1][2] - p0[2])
    nx = uy * v_ref[2] - uz * v_ref[1]
    ny = uz * v_ref[0] - ux * v_ref[2]
    nz = ux * v_ref[1] - uy * v_ref[0]
    vx = ny * uz - nz * uy
    vy = nz * ux - nx * uz
    vz = nx * uy - ny * ux
    v_len = math.sqrt(vx * vx + vy * vy + vz * vz) or 1.0
    vx, vy, vz = vx / v_len, vy / v_len, vz / v_len
    uvs = []
    loc_pts = []
    for px, py, pz in pts_w:
        dx, dy, dz = px - p0[0], py - p0[1], pz - p0[2]
        uvs.append(((dx * ux + dy * uy + dz * uz) * uv_scale, (dx * vx + dy * vy + dz * vz) * uv_scale))
        loc_pts.append(_loc(scene, px, py, pz))
    scene.mesh.add_poly_world(loc_pts, mat, uvs=uvs)


def _add_oriented_box(
    scene: MapScene,
    cx: float,
    cz: float,
    y0: float,
    y1: float,
    length: float,
    width: float,
    yaw_rad: float,
    mat: str,
    uv_scale: float = 2.2,
    cap_top: bool = True,
    cap_bottom: bool = False,
) -> None:
    """Oriented rectangular prism in world XZ with verified outward normals."""
    hl = length * 0.5
    hw = width * 0.5
    c = math.cos(yaw_rad)
    s = math.sin(yaw_rad)
    px, pz = -s, c
    # Order with negative signed area in (wx, wz) so each edge has outward (-dz, dx) normal
    corners = [
        (cx - c * hl + px * hw, cz - s * hl + pz * hw),
        (cx + c * hl + px * hw, cz + s * hl + pz * hw),
        (cx + c * hl - px * hw, cz + s * hl - pz * hw),
        (cx - c * hl - px * hw, cz - s * hl - pz * hw),
    ]
    area = 0.0
    for i in range(4):
        x0, z0 = corners[i]
        x1, z1 = corners[(i + 1) % 4]
        area += x0 * z1 - x1 * z0
    if area > 0.0:
        corners.reverse()
    m = scene.mesh
    loc = scene.to_local
    for i in range(4):
        _add_wall_quad(scene, corners[i], corners[(i + 1) % 4], y0, y1, mat, uv_scale=uv_scale)
    if cap_top and y1 > y0:
        top_uvs = [((x - cx) * uv_scale * 0.45, (z - cz) * uv_scale * 0.45) for x, z in corners]
        m.add_poly_world([loc(x, y1, z) for x, z in corners], mat, uvs=top_uvs)
    if cap_bottom and y1 > y0:
        bot_uvs = [((x - cx) * uv_scale * 0.45, (z - cz) * uv_scale * 0.45) for x, z in reversed(corners)]
        m.add_poly_world([loc(x, y0, z) for x, z in reversed(corners)], mat, uvs=bot_uvs)


def _add_hipped_roof(
    scene: MapScene,
    cx: float,
    cz: float,
    y0: float,
    y1: float,
    length: float,
    width: float,
    yaw_rad: float,
    mat: str,
    ridge_frac: float = 0.55,
    uv_scale: float = 1.0,
) -> None:
    """Add a 4-sided hipped roof with outward-facing trapezoid/triangle facets."""
    hl = length * 0.5
    hw = width * 0.5
    hl_r = max(0.25, hl * ridge_frac)
    c = math.cos(yaw_rad)
    s = math.sin(yaw_rad)
    ux, uz = c, s
    px, pz = -s, c

    def pt(u: float, v: float, y: float) -> tuple[float, float, float]:
        return (cx + ux * u + px * v, y, cz + uz * u + pz * v)

    # Eave corners in CCW-from-outside sequence (negative area in XZ)
    c_mv = pt(-hl, hw, y0)
    c_pv = pt(hl, hw, y0)
    c_pn = pt(hl, -hw, y0)
    c_mn = pt(-hl, -hw, y0)
    r_p = pt(hl_r, 0.0, y1)
    r_m = pt(-hl_r, 0.0, y1)

    # South trapezoid (v = +hw)
    _add_poly_faces(scene, [c_mv, c_pv, r_p, r_m], mat, uv_scale=uv_scale)
    # East hip triangle (u = +hl)
    _add_poly_faces(scene, [c_pv, c_pn, r_p], mat, uv_scale=uv_scale)
    # North trapezoid (v = -hw)
    _add_poly_faces(scene, [c_pn, c_mn, r_m, r_p], mat, uv_scale=uv_scale)
    # West hip triangle (u = -hl)
    _add_poly_faces(scene, [c_mn, c_mv, r_m], mat, uv_scale=uv_scale)


def _add_dial_disc(
    scene: MapScene,
    cx: float,
    cz: float,
    y_center: float,
    radius: float,
    yaw_out_rad: float,
    mat: str,
    offset: float = 0.0,
    sides: int = 24,
    uv_scale: float = 0.35,
) -> None:
    """Add a vertical outward-facing circular medallion/clock dial disc on a facade."""
    ox, oz = math.cos(yaw_out_rad), math.sin(yaw_out_rad)
    # Tangent chosen so (T x Up) = outward normal in Blender local space -> CCW from outside
    tx, tz = math.sin(yaw_out_rad), -math.cos(yaw_out_rad)
    bx = cx + ox * offset
    bz = cz + oz * offset
    pts = []
    uvs = []
    # Divide into triangles fan? add_poly_world supports polygon; 24-gon works cleanly.
    for i in range(sides):
        ang = 2.0 * math.pi * i / sides
        ca, sa = math.cos(ang), math.sin(ang)
        wx = bx + tx * ca * radius
        wz = bz + tz * ca * radius
        wy = y_center + sa * radius
        pts.append(_loc(scene, wx, wy, wz))
        uvs.append((ca * radius * uv_scale, sa * radius * uv_scale))
    scene.mesh.add_poly_world(pts, mat, uvs=uvs)


def _add_arch_gateway_bay(
    scene: MapScene,
    cx: float,
    cz: float,
    y_base: float,
    width: float,
    pier_h: float,
    pier_thick: float,
    depth: float,
    yaw_rad: float,
    wall_mat: str,
    trim_mat: str,
) -> None:
    """Add a vaulted pass-through sandstone arch bay (two side piers + corbelled arch lintel + soffit)."""
    c = math.cos(yaw_rad)
    s = math.sin(yaw_rad)
    ux, uz = c, s
    px, pz = -s, c
    half_w = width * 0.5
    side_off = half_w + pier_thick * 0.5
    # Two solid masonry piers flanking the clear passage
    for sign in (-1.0, 1.0):
        if sign < 0:
            # North/left side
            pass
        _add_oriented_box(
            scene,
            cx + px * (sign * side_off),
            cz + pz * (sign * side_off),
            y_base,
            y_base + pier_h,
            depth,
            pier_thick,
            yaw_rad,
            wall_mat,
            uv_scale=2.2,
            cap_top=True,
        )
    # Stepped corbelled arch header above passage
    _add_oriented_box(
        scene,
        cx,
        cz,
        y_base + pier_h,
        y_base + pier_h + 2.6,
        depth + 0.1,
        width + pier_thick * 2.0 + 0.1,
        yaw_rad,
        wall_mat,
        uv_scale=2.2,
        cap_top=True,
    )
    # Arch voussoir trim frame around portal mouth (both ends)
    for end_s in (-1.0, 1.0):
        ex = cx + ux * (end_s * (depth * 0.5 + 0.08))
        ez = cz + uz * (end_s * (depth * 0.5 + 0.08))
        _add_oriented_box(
            scene,
            ex,
            ez,
            y_base + pier_h - 0.15,
            y_base + pier_h + 0.55,
            width + pier_thick * 2.0 + 0.35,
            0.28,
            yaw_rad,
            trim_mat,
            uv_scale=1.4,
            cap_top=True,
        )
        # Vault soffit underside inside passage
        _add_poly_faces(
            scene,
            [
                (cx - ux * depth * 0.5 - px * half_w, y_base + pier_h, cz - uz * depth * 0.5 - pz * half_w),
                (cx + ux * depth * 0.5 - px * half_w, y_base + pier_h, cz + uz * depth * 0.5 - pz * half_w),
                (cx + ux * depth * 0.5 + px * half_w, y_base + pier_h, cz + uz * depth * 0.5 + pz * half_w),
                (cx - ux * depth * 0.5 + px * half_w, y_base + pier_h, cz - uz * depth * 0.5 + pz * half_w),
            ],
            wall_mat,
            uv_scale=2.0,
        )
        break


def _add_recessed_window(
    scene: MapScene,
    cx: float,
    cz: float,
    y0: float,
    y1: float,
    width: float,
    yaw_out: float,
    frame_mat: str = "SwissSignWhite",
    glass_mat: str = "THA7WindowAtlasDE",
    arch_mat: str = "BernSandstoneTrim",
    shutter_mat: str | None = None,
    pointed: bool = False,
) -> None:
    """Add an outward-facing window with frame, glass, sill, optional shutters and Gothic header."""
    ox, oz = math.cos(yaw_out), math.sin(yaw_out)
    # Tangent along facade such that local quad is CCW viewed from outside
    tx, tz = math.sin(yaw_out), -math.cos(yaw_out)
    hw = width * 0.5

    def quad(off: float, u0: float, u1: float, v0: float, v1: float, mat: str, uvs_scale: float = 1.0):
        p0 = (cx + tx * u0 + ox * off, v0, cz + tz * u0 + oz * off)
        p1 = (cx + tx * u1 + ox * off, v0, cz + tz * u1 + oz * off)
        p2 = (cx + tx * u1 + ox * off, v1, cz + tz * u1 + oz * off)
        p3 = (cx + tx * u0 + ox * off, v1, cz + tz * u0 + oz * off)
        _add_poly_faces(scene, [p0, p1, p2, p3], mat, uv_scale=uvs_scale)

    # Stone architrave surround
    quad(0.05, -hw - 0.16, hw + 0.16, y0 - 0.16, y1 + 0.16, arch_mat, 1.0)
    # Glass
    quad(0.085, -hw, hw, y0, y1, glass_mat, 1.4)
    # Central mullion & transom
    quad(0.105, -0.05, 0.05, y0, y1, frame_mat, 1.0)
    quad(0.11, -hw, hw, 0.5 * (y0 + y1) - 0.04, 0.5 * (y0 + y1) + 0.04, frame_mat, 1.0)
    # Sandstone sill
    quad(0.14, -hw - 0.22, hw + 0.22, y0 - 0.18, y0 - 0.02, arch_mat, 1.2)
    if pointed:
        # Gothic pointed lintel accent
        quad(0.11, -hw - 0.18, hw + 0.18, y1 + 0.06, y1 + 0.58, arch_mat, 1.2)
    else:
        quad(0.12, -hw - 0.18, hw + 0.18, y1 + 0.05, y1 + 0.30, arch_mat, 1.2)
    if shutter_mat:
        quad(0.11, -hw - 0.52, -hw - 0.04, y0, y1, shutter_mat, 1.0)
        quad(0.11, hw + 0.04, hw + 0.52, y0, y1, shutter_mat, 1.0)


def _add_cantonal_banner_offset(
    scene: MapScene,
    wx: float,
    wz: float,
    y_mount: float,
    out_nx: float,
    out_nz: float,
) -> None:
    furn.add_bern_cantonal_banner(scene, wx, wz, y_mount, out_nx, out_nz)


def _register_clipped_mask(scene: MapScene, x0: float, z0: float, x1: float, z1: float, bbox: list[float]) -> None:
    sx0, sz0, sx1, sz1 = bbox
    mx0 = max(sx0 + 0.15, min(x0, x1) - 0.3)
    mx1 = min(sx1 - 0.15, max(x0, x1) + 0.3)
    mz0 = max(sz0 + 0.15, min(z0, z1) - 0.3)
    mz1 = min(sz1 - 0.15, max(z0, z1) + 0.3)
    if mx1 > mx0 + 0.5 and mz1 > mz0 + 0.5:
        scene.masks.append({
            "minX": round(mx0, 2),
            "maxX": round(mx1, 2),
            "minZ": round(mz0, 2),
            "maxZ": round(mz1, 2),
        })


def _register_safe_collision_box(
    scene: MapScene,
    cx: float,
    cz: float,
    min_x: float,
    max_x: float,
    min_z: float,
    max_z: float,
    min_y: float,
    max_y: float,
) -> None:
    if scene.is_asphalt(cx, cz):
        return
    scene.collision_boxes.append({
        "cx": round(cx, 2),
        "cz": round(cz, 2),
        "length": round(max(2.0, max_z - min_z), 2),
        "width": round(max(2.0, max_x - min_x), 2),
        "yawDeg": 0.0,
        "minX": round(min_x + 0.2, 2),
        "maxX": round(max_x - 0.2, 2),
        "minZ": round(min_z + 0.2, 2),
        "maxZ": round(max_z - 0.2, 2),
        "minY": round(min_y, 2),
        "maxY": round(max_y, 2),
        "relativeY": False,
    })


# ---------------------------------------------------------------------------
# 1. Zytglogge Clock Tower (ID 2246933, Bim Zytglogge 3)
# ---------------------------------------------------------------------------

def add_zytglogge(scene: MapScene, sector_bbox: list[float]) -> None:
    """Build Zytglogge (~54.5 m): massive Berner Sandstein tower with open pass-through
    vaulted gateway arch (ZERO road collision box!), gilded astronomical clock dials on
    both East/West Kramgasse facades, belfry, and octagonal copper patina spire."""
    cx, cz = -146115.65, 477453.10
    gy = scene.ground_y(cx, cz)
    y_base = gy
    y_skirt = min(
        gy,
        scene.ground_y(cx - 8.0, cz - 8.0),
        scene.ground_y(cx + 8.0, cz + 8.0),
    ) - 1.80

    # Orient along Kramgasse street axis (WSW -> ENE, ~9.5 deg)
    yaw = math.radians(9.5)
    ux, uz = math.cos(yaw), math.sin(yaw)   # along Kramgasse (East/West passage)
    px, pz = -uz, ux                        # perpendicular (North/South)

    # --- A. Pass-through gateway arch (clear 6.4 m wide vaulted carriageway, NO collision box) ---
    passage_w = 6.4
    pier_t = 3.6
    base_dep = 12.8
    _add_arch_gateway_bay(
        scene,
        cx,
        cz,
        y_skirt,
        width=passage_w,
        pier_h=6.8,
        pier_thick=pier_t,
        depth=base_dep,
        yaw_rad=yaw,
        wall_mat="bern_sandstone_grey",
        trim_mat="BernSandstoneTrim",
    )
    # Rusticated corner quoin pilasters at all 4 base corners
    for su in (-1.0, 1.0):
        for sv in (-1.0, 1.0):
            qx = cx + ux * (su * 6.25) + px * (sv * 5.0)
            qz = cz + uz * (su * 6.25) + pz * (sv * 5.0)
            _add_oriented_box(
                scene, qx, qz, y_skirt, y_base + 7.2, 1.45, 1.45, yaw, "BernSandstoneTrim", uv_scale=1.8, cap_top=True
            )
    # Belfry/clock level stone belt cornice above gateway (6.8 -> 8.2 m)
    _add_oriented_box(
        scene, cx, cz, y_base + 6.85, y_base + 7.65, 13.4, 12.8, yaw, "BernSandstoneTrim", uv_scale=1.6, cap_top=True
    )
    # Ground-floor arched pass-through interior side walls & ceiling
    for sv in (-1.0, 1.0):
        wx_p = cx + px * (sv * passage_w * 0.5)
        wz_p = cz + pz * (sv * passage_w * 0.5)
        _add_oriented_box(
            scene,
            wx_p,
            wz_p,
            y_skirt,
            y_base + 6.8,
            0.35,
            base_dep + 0.4,
            yaw,
            "BernSandstoneDark",
            uv_scale=2.0,
            cap_top=False,
        )

    # --- B. Upper sandstone shaft (8.2 -> 32.5 m) ---
    shaft_w_u = 13.0
    shaft_w_v = 12.2
    shaft_y0 = y_base + 7.65
    shaft_y1 = y_base + 32.50
    _add_oriented_box(
        scene, cx, cz, shaft_y0, shaft_y1, shaft_w_u, shaft_w_v, yaw, "bern_sandstone_grey", uv_scale=2.4, cap_top=False
    )
    # Corner tourelle/balcony gallery ring at clock level
    _add_oriented_box(
        scene, cx, cz, y_base + 16.2, y_base + 16.7, 13.8, 13.0, yaw, "BernSandstoneTrim", uv_scale=1.5, cap_top=True
    )
    _add_oriented_box(
        scene, cx, cz, y_base + 24.8, y_base + 25.45, 13.8, 13.0, yaw, "BernSandstoneTrim", uv_scale=1.5, cap_top=True
    )
    _add_oriented_box(
        scene, cx, cz, shaft_y1 - 0.6, shaft_y1 + 0.35, 14.2, 13.4, yaw, "BernSandstoneTrim", uv_scale=1.5, cap_top=True
    )

    # Angle-cut corner bevel turrets on the square shaft
    for su in (-1.0, 1.0):
        for sv in (-1.0, 1.0):
            tx = cx + ux * (su * 6.2) + px * (sv * 5.8)
            tz = cz + uz * (su * 6.2) + pz * (sv * 5.8)
            furn._cylinder_prism(
                scene, tx, tz, y_base + 16.7, y_base + 32.2, 1.15, 1.05, 8, "bern_sandstone_warm", cap_top=True, uv_scale=1.8
            )

    # --- C. Gilded astronomical clock dials on East (+ux) and West (-ux) Kramgasse facades ---
    for end_sign in (-1.0, 1.0):
        out_nx, out_nz = ux * end_sign, uz * end_sign
        out_yaw = math.atan2(out_nz, out_nx)
        face_cx = cx + out_nx * (shaft_w_u * 0.5)
        face_cz = cz + out_nz * (shaft_w_u * 0.5)
        dial_y = y_base + 17.2

        # Dark sandstone recessed fresco panel frame
        _add_dial_disc(scene, face_cx, face_cz, dial_y, 3.55, out_yaw, "BernSandstoneDark", offset=0.08, sides=24)
        # Blue astrolabe dial ring
        _add_dial_disc(scene, face_cx, face_cz, dial_y, 3.25, out_yaw, "SwissSignBlue", offset=0.14, sides=24)
        # White Roman numeral outer track
        _add_dial_disc(scene, face_cx, face_cz, dial_y, 2.85, out_yaw, "SwissSignWhite", offset=0.18, sides=24)
        # Red heraldic zodiac band
        _add_dial_disc(scene, face_cx, face_cz, dial_y, 2.25, out_yaw, "BernBannerRed", offset=0.22, sides=20)
        # Gilded astrolabe core
        _add_dial_disc(scene, face_cx, face_cz, dial_y, 1.75, out_yaw, "BernGoldAccent", offset=0.26, sides=20)
        # Inner blue celestial center
        _add_dial_disc(scene, face_cx, face_cz, dial_y, 1.05, out_yaw, "SwissSignBlue", offset=0.30, sides=16)
        # Gilded sun/moon & clock hands at 10:10 (Bernese astronomical time)
        _add_dial_disc(scene, face_cx, face_cz, dial_y + 0.35, 0.42, out_yaw, "BernGoldAccent", offset=0.35, sides=12)
        tx_t, tz_t = math.sin(out_yaw), -math.cos(out_yaw)
        for hand_len, hand_ang, hand_off in ((2.5, math.radians(52.0), 0.38), (3.4, math.radians(-142.0), 0.34)):
            ca, sa = math.cos(hand_ang), math.sin(hand_ang)
            hx = face_cx + out_nx * hand_off + (tx_t * ca) * (hand_len * 0.45)
            hz = face_cz + out_nz * hand_off + (tz_t * ca) * (hand_len * 0.45)
            _add_oriented_box(
                scene, hx, hz, dial_y + sa * (hand_len * 0.45) - 0.11, dial_y + sa * (hand_len * 0.45) + 0.11,
                hand_len, 0.16, out_yaw, "BernGoldAccent", uv_scale=1.0, cap_top=True
            )
        # Upper gilded Hans von Thann Jack figure niche above dial + strike bell
        _add_oriented_box(
            scene, face_cx + out_nx * 0.35, face_cz + out_nz * 0.35,
            y_base + 21.6, y_base + 24.4, 4.4, 0.85, yaw, "BernSandstoneDark", uv_scale=1.5, cap_top=True
        )
        _add_dial_disc(scene, face_cx, face_cz, y_base + 23.0, 0.85, out_yaw, "BernGoldAccent", offset=0.52, sides=12)
        # Flanking wooden shutter strike doors
        for side_s in (-1.0, 1.0):
            dx_s = cx + px * (side_s * 2.8) + out_nx * (shaft_w_u * 0.5 + 0.15)
            dz_s = cz + pz * (side_s * 2.8) + out_nz * (shaft_w_u * 0.5 + 0.15)
            _add_oriented_box(
                scene, dx_s, dz_s, y_base + 18.0, y_base + 22.4, 0.35, 1.5, yaw, "BernWoodDark", uv_scale=1.2, cap_top=True
            )
        # Tall Gothic arched windows at upper shaft
        for w_level in (y_base + 26.8, y_base + 29.6):
            _add_recessed_window(
                scene, face_cx, face_cz, w_level, w_level + 2.0, 1.25, out_yaw,
                frame_mat="BernSandstoneTrim", glass_mat="THA7WindowAtlasDE", arch_mat="BernGoldAccent", pointed=True
            )

    # --- D. Belfry stage (32.5 -> 39.2 m) with Gothic open belfry arches & gilded bell ---
    belfry_y0 = shaft_y1 + 0.35
    belfry_y1 = y_base + 39.20
    _add_oriented_box(
        scene, cx, cz, belfry_y0, belfry_y1, 12.2, 11.4, yaw, "bern_sandstone_warm", uv_scale=2.2, cap_top=True
    )
    _add_oriented_box(
        scene, cx, cz, belfry_y1 - 0.35, belfry_y1 + 0.45, 12.8, 12.0, yaw, "BernSandstoneTrim", uv_scale=1.5, cap_top=True
    )
    # Belfry gilded dome/bell canopy visible above parapet
    for end_sign in (-1.0, 1.0):
        out_nx, out_nz = ux * end_sign, uz * end_sign
        out_yaw = math.atan2(out_nz, out_nx)
        face_cx = cx + out_nx * 6.15
        face_cz = cz + out_nz * 6.15
        _add_recessed_window(
            scene, face_cx, face_cz, belfry_y0 + 1.2, belfry_y1 - 1.1, 2.6, out_yaw,
            frame_mat="BernIronBlack", glass_mat="BernIronBlack", arch_mat="BernSandstoneTrim", pointed=True
        )
    furn._cylinder_prism(
        scene, cx, cz, belfry_y1 + 0.4, belfry_y1 + 1.8, 3.1, 1.6, 12, "BernGoldAccent", cap_top=True, uv_scale=1.4
    )

    # --- E. Copper patina octagonal drum + octagonal spire (39.6 -> 55.2 m) ---
    drum_y0 = belfry_y1 + 0.45
    drum_y1 = y_base + 43.20
    furn._cylinder_prism(
        scene, cx, cz, drum_y0, drum_y1, 5.45, 5.05, 8, "BernCopperPatina", cap_top=True, uv_scale=2.0
    )
    # Octagonal eaves collar
    furn._cylinder_prism(
        scene, cx, cz, drum_y1 - 0.35, drum_y1 + 0.25, 5.55, 5.55, 8, "BernSandstoneTrim", cap_top=True, uv_scale=1.4
    )
    # Two-stage faceted octagonal copper patina spire
    mid_spire_y = y_base + 48.80
    spire_top_y = y_base + 53.80
    furn._cylinder_prism(
        scene, cx, cz, drum_y1 + 0.20, mid_spire_y, 5.15, 2.65, 8, "BernCopperPatina", cap_top=True, uv_scale=2.2
    )
    furn._cylinder_prism(
        scene, cx, cz, mid_spire_y, spire_top_y, 2.75, 0.42, 8, "BernCopperPatina", cap_top=True, uv_scale=2.0
    )
    # 4 miniature gilded corner pinnacles on the octagonal drum
    for k in range(4):
        ang = math.radians(45.0 + 90.0 * k)
        px_k = cx + math.cos(ang) * 5.1
        pz_k = cz + math.sin(ang) * 5.1
        furn._cylinder_prism(
            scene, px_k, pz_k, drum_y1, drum_y1 + 2.6, 0.46, 0.14, 6, "BernCopperPatina", cap_top=True, uv_scale=1.2
        )
        furn._cylinder_prism(
            scene, px_k, pz_k, drum_y1 + 2.6, drum_y1 + 3.2, 0.16, 0.12, 6, "BernGoldAccent", cap_top=True, uv_scale=1.0
        )
    # Gilded finial orb & weathervane spire
    furn._cylinder_prism(
        scene, cx, cz, spire_top_y - 0.1, spire_top_y + 0.85, 0.52, 0.52, 10, "BernGoldAccent", cap_top=True, uv_scale=1.0
    )
    furn._cylinder_prism(
        scene, cx, cz, spire_top_y + 0.85, spire_top_y + 2.45, 0.14, 0.05, 6, "BernGoldAccent", cap_top=True, uv_scale=1.0
    )

    # Tight mask for Zytglogge footprint (pass-through arch has NO collision box!)
    _register_clipped_mask(scene, cx - 7.8, cz - 7.6, cx + 7.8, cz + 7.6, sector_bbox)


# ---------------------------------------------------------------------------
# 2. Berner Muenster (ID 1230337, Muensterplatz 1, 100.6 m Gothic spire)
# ---------------------------------------------------------------------------

def add_berner_muenster(scene: MapScene, sector_bbox: list[float]) -> None:
    """Build Berner Muenster (100.6 m): Gothic Berner Sandstein nave, side aisles,
    rhythmic exterior buttresses, polygonal East apse, colossal square West/South tower
    transitioning to octagonal bell stage and soaring openwork Gothic spire."""
    # Ground truth Muensterplatz 1 bbox: x [-145877.05, -145789.38], z [477514.93, 477555.16]
    # Nave axis runs roughly E-W at z ~ 477533, tilted -3 deg (matching polygon alignment).
    nv_cx, nv_cz = -145842.0, 477533.0
    gy_nave = scene.ground_y(nv_cx, nv_cz)
    y_skirt_nave = min(
        gy_nave,
        scene.ground_y(nv_cx - 30.0, nv_cz),
        scene.ground_y(nv_cx + 30.0, nv_cz),
        scene.ground_y(nv_cx, nv_cz - 10.0),
        scene.ground_y(nv_cx, nv_cz + 10.0),
    ) - 1.80
    y_base = gy_nave
    yaw = math.radians(-3.0)
    ux, uz = math.cos(yaw), math.sin(yaw)   # along nave (East = +u, West = -u)
    px, pz = -uz, ux                        # South = +v, North = -v

    # --- A. Central Gothic nave (length 54 m, width 14.4 m, eave 24.5 m, ridge 38.2 m) ---
    nave_len = 54.0
    nave_w = 14.4
    eave_h = 24.5
    ridge_h = 38.2
    _add_oriented_box(
        scene, nv_cx, nv_cz, y_skirt_nave, y_base + 2.2, nave_len + 1.0, nave_w + 1.0, yaw,
        "BernSandstoneDark", uv_scale=2.4, cap_top=False
    )
    _add_oriented_box(
        scene, nv_cx, nv_cz, y_base + 2.2, y_base + eave_h, nave_len, nave_w, yaw,
        "bern_sandstone_grey", uv_scale=2.6, cap_top=False
    )
    # Clerestory cornice & steep Gothic pitched clay roof
    _add_oriented_box(
        scene, nv_cx, nv_cz, y_base + eave_h - 0.55, y_base + eave_h + 0.25, nave_len + 0.9, nave_w + 0.9, yaw,
        "BernSandstoneTrim", uv_scale=1.6, cap_top=True
    )
    # Main steep pitched roof as triangular prism (gable at West/East ends)
    hl_n = nave_len * 0.5
    hw_n = nave_w * 0.5
    def npt(u: float, v: float, y: float) -> tuple[float, float, float]:
        return (nv_cx + ux * u + px * v, y, nv_cz + uz * u + pz * v)
    e_y = y_base + eave_h + 0.15
    r_y = y_base + ridge_h
    # West gable triangle (facing -u)
    _add_poly_faces(scene, [npt(-hl_n, -hw_n, e_y), npt(-hl_n, hw_n, e_y), npt(-hl_n, 0.0, r_y)], "bern_sandstone_warm", 2.2)
    # East gable triangle (facing +u)
    _add_poly_faces(scene, [npt(hl_n, hw_n, e_y), npt(hl_n, -hw_n, e_y), npt(hl_n, 0.0, r_y)], "bern_sandstone_warm", 2.2)
    # South roof slope (+v)
    _add_poly_faces(scene, [npt(-hl_n, hw_n, e_y), npt(hl_n, hw_n, e_y), npt(hl_n, 0.0, r_y), npt(-hl_n, 0.0, r_y)], "bern_roof_clay_red", 1.4)
    # North roof slope (-v)
    _add_poly_faces(scene, [npt(hl_n, -hw_n, e_y), npt(-hl_n, -hw_n, e_y), npt(-hl_n, 0.0, r_y), npt(hl_n, 0.0, r_y)], "bern_roof_clay_red", 1.4)

    # --- B. Flanking Gothic side aisles (North & South, eave 16.0 m) ---
    aisle_w = 5.4
    aisle_h = 16.0
    for sv in (-1.0, 1.0):
        acx = nv_cx + px * (sv * (nave_w * 0.5 + aisle_w * 0.5))
        acz = nv_cz + pz * (sv * (nave_w * 0.5 + aisle_w * 0.5))
        _add_oriented_box(
            scene, acx, acz, y_skirt_nave, y_base + aisle_h, nave_len - 4.0, aisle_w, yaw,
            "bern_sandstone_warm", uv_scale=2.4, cap_top=False
        )
        # Lean-to aisle roof slope connecting aisle wall to nave clerestory
        v_in = sv * (nave_w * 0.5)
        v_out = sv * (nave_w * 0.5 + aisle_w + 0.25)
        y_out = y_base + aisle_h + 0.15
        y_in = y_base + aisle_h + 3.6
        u0, u1 = -hl_n + 2.0, hl_n - 2.0
        if sv > 0:
            _add_poly_faces(scene, [npt(u0, v_out, y_out), npt(u1, v_out, y_out), npt(u1, v_in, y_in + 1.2), npt(u0, v_in, y_in + 1.2)], "bern_roof_clay", 1.6)
        else:
            _add_poly_faces(scene, [npt(u1, v_out, y_out), npt(u0, v_out, y_out), npt(u0, v_in, y_in + 1.2), npt(u1, v_in, y_in + 1.2)], "bern_roof_clay", 1.6)
        # Rhythmic exterior Gothic buttresses with stone pinnacles
        for bi in range(11):
            u_b = -hl_n + 3.0 + (2.0 * (hl_n - 3.0) * bi) / 10.0
            bx = nv_cx + ux * u_b + px * (sv * (nave_w * 0.5 + aisle_w + 0.55))
            bz = nv_cz + uz * u_b + pz * (sv * (nave_w * 0.5 + aisle_w + 0.55))
            _add_oriented_box(
                scene, bx, bz, y_skirt_nave, y_base + aisle_h + 0.8, 1.05, 1.25, yaw,
                "bern_sandstone_grey", uv_scale=2.0, cap_top=True
            )
            # Upper flier pier & pinnacle against clerestory
            bx2 = nv_cx + ux * u_b + px * (sv * (nave_w * 0.5 + 0.55))
            bz2 = nv_cz + uz * u_b + pz * (sv * (nave_w * 0.5 + 0.55))
            _add_oriented_box(
                scene, bx2, bz2, y_base + aisle_h + 0.8, y_base + eave_h + 1.4, 0.85, 0.95, yaw,
                "bern_sandstone_grey", uv_scale=2.0, cap_top=True
            )
            furn._cylinder_prism(
                scene, bx2, bz2, y_base + eave_h + 1.4, y_base + eave_h + 3.6, 0.36, 0.08, 6,
                "BernSandstoneTrim", cap_top=True, uv_scale=1.2
            )
        # Tall pointed Gothic lancet windows between buttresses
        for wi in range(10):
            u_w = -hl_n + 3.0 + (2.0 * (hl_n - 3.0) * (wi + 0.5)) / 10.0
            wx_w = nv_cx + ux * u_w + px * (sv * (nave_w * 0.5 + aisle_w))
            wz_w = nv_cz + uz * u_w + pz * (sv * (nave_w * 0.5 + aisle_w))
            out_yaw = math.atan2(pz * sv, px * sv)
            _add_recessed_window(
                scene, wx_w, wz_w, y_base + 5.2, y_base + 13.8, 1.75, out_yaw,
                frame_mat="BernSandstoneTrim", glass_mat="SwissSignBlue", arch_mat="BernSandstoneTrim", pointed=True
            )

    # --- C. Polygonal Gothic apse / choir on East end (x ~ -145804) with flying buttresses ---
    apse_cx = nv_cx + ux * (hl_n + 2.8)
    apse_cz = nv_cz + uz * (hl_n + 2.8)
    apse_r = 8.4
    apse_sides = 8
    # Apse polygonal stone drum (buried skirt to eave)
    furn._cylinder_prism(
        scene, apse_cx, apse_cz, y_skirt_nave, y_base + eave_h, apse_r, apse_r, apse_sides,
        "bern_sandstone_grey", cap_top=True, uv_scale=2.4
    )
    # Apse octagonal hipped conical roof
    furn._cylinder_prism(
        scene, apse_cx, apse_cz, y_base + eave_h, y_base + ridge_h, apse_r + 0.35, 0.45, apse_sides,
        "bern_roof_clay_red", cap_top=True, uv_scale=1.8
    )
    # Apse radial buttresses & lancet windows
    for ai in range(6):
        ang = math.radians(-15.0 + 60.0 * ai / 5.0)
        bx = apse_cx + math.cos(ang) * (apse_r + 0.45)
        bz = apse_cz + math.sin(ang) * (apse_r + 0.45)
        _add_oriented_box(
            scene, bx, bz, y_skirt_nave, y_base + eave_h - 1.5, 1.1, 1.3, ang + math.pi * 0.5,
            "bern_sandstone_grey", uv_scale=2.0, cap_top=True
        )
        wx_i = apse_cx + math.cos(ang + 0.25) * apse_r
        wz_i = apse_cz + math.sin(ang + 0.25) * apse_r
        _add_recessed_window(
            scene, wx_i, wz_i, y_base + 8.0, y_base + 19.5, 1.65, ang + 0.25,
            frame_mat="BernSandstoneTrim", glass_mat="SwissSignBlue", arch_mat="BernSandstoneTrim", pointed=True
        )

    # --- D. Colossal 100.6 m Gothic Tower (square shaft -> octagonal bell stage -> openwork spire) ---
    # Positioned on South flank near West end (facing Muensterplatz) inside ground-truth bbox
    tw_cx = -145848.5
    tw_cz = 477543.5
    gy_tw = scene.ground_y(tw_cx, tw_cz)
    y_tw_skirt = min(gy_tw, scene.ground_y(tw_cx - 8.0, tw_cz), scene.ground_y(tw_cx + 8.0, tw_cz)) - 1.80
    y_tw0 = gy_tw
    # Target top = y_tw0 + 100.6 m (real Bern Minster height 100.6 m)
    tw_yaw = yaw

    # Square tower base shaft (12.6 m x 12.6 m, height 0 -> 56.5 m) with stepped setbacks
    tw_sq_h = 56.5
    _add_oriented_box(
        scene, tw_cx, tw_cz, y_tw_skirt, y_tw0 + 2.4, 13.4, 13.4, tw_yaw,
        "BernSandstoneDark", uv_scale=2.4, cap_top=False
    )
    _add_oriented_box(
        scene, tw_cx, tw_cz, y_tw0 + 2.4, y_tw0 + 28.0, 12.6, 12.6, tw_yaw,
        "bern_sandstone_grey", uv_scale=2.6, cap_top=False
    )
    _add_oriented_box(
        scene, tw_cx, tw_cz, y_tw0 + 28.0, y_tw0 + 30.0, 13.2, 13.2, tw_yaw,
        "BernSandstoneTrim", uv_scale=1.6, cap_top=True
    )
    _add_oriented_box(
        scene, tw_cx, tw_cz, y_tw0 + 30.0, y_tw0 + tw_sq_h, 11.6, 11.6, tw_yaw,
        "bern_sandstone_grey", uv_scale=2.6, cap_top=False
    )
    # Tower corner buttress columns (4 corners rising to 54 m)
    for su in (-1.0, 1.0):
        for sv in (-1.0, 1.0):
            btx = tw_cx + ux * (su * 5.9) + px * (sv * 5.9)
            btz = tw_cz + uz * (su * 5.9) + pz * (sv * 5.9)
            _add_oriented_box(
                scene, btx, btz, y_tw_skirt, y_tw0 + 54.0, 1.8, 1.8, tw_yaw,
                "bern_sandstone_warm", uv_scale=2.2, cap_top=True
            )
            # Spire corner pinnacles at square-to-octagon transition (54 -> 61 m)
            furn._cylinder_prism(
                scene, btx, btz, y_tw0 + 54.0, y_tw0 + 61.5, 0.95, 0.14, 6,
                "BernSandstoneTrim", cap_top=True, uv_scale=1.4
            )
    # Tower stringcourse cornices & Gothic portal/window faces
    for y_cor, w_cor in ((29.0, 13.6), (42.5, 12.6), (tw_sq_h - 0.5, 12.8)):
        _add_oriented_box(
            scene, tw_cx, tw_cz, y_tw0 + y_cor, y_tw0 + y_cor + 0.85, w_cor, w_cor, tw_yaw,
            "BernSandstoneTrim", uv_scale=1.5, cap_top=True
        )
    # Four cardinal faces of square tower: tall Gothic lancets & clock/belfry drapery
    face_dirs = [(ux, uz), (-ux, -uz), (px, pz), (-px, -pz)]
    for fnx, fnz in face_dirs:
        fyaw = math.atan2(fnz, fnx)
        fcx = tw_cx + fnx * 6.25
        fcz = tw_cz + fnz * 6.25
        # Tall Gothic portal arch & twin lancets on lower shaft
        for wy in (6.5, 14.5, 22.0, 33.5, 39.5):
            _add_recessed_window(
                scene, fcx, fcz, y_tw0 + wy, y_tw0 + wy + 4.6, 2.1, fyaw,
                frame_mat="BernSandstoneTrim", glass_mat="SwissSignBlue", arch_mat="BernSandstoneTrim", pointed=True
            )
        # Gilded louvered belfry louvres (45 -> 54 m)
        _add_recessed_window(
            scene, fcx - fnx * 0.45, fcz - fnz * 0.45, y_tw0 + 45.2, y_tw0 + 53.0, 3.2, fyaw,
            frame_mat="BernIronBlack", glass_mat="BernIronBlack", arch_mat="BernGoldAccent", pointed=True
        )

    # --- Octagonal bell stage (56.5 -> 74.5 m, r 6.4 -> 5.2 m) ---
    oct_y0 = y_tw0 + tw_sq_h
    oct_y1 = y_tw0 + 74.5
    furn._cylinder_prism(
        scene, tw_cx, tw_cz, oct_y0, oct_y0 + 4.2, 7.6, 6.4, 8, "bern_sandstone_warm", cap_top=True, uv_scale=2.4
    )
    furn._cylinder_prism(
        scene, tw_cx, tw_cz, oct_y0 + 4.2, oct_y1, 6.4, 5.3, 8, "bern_sandstone_grey", cap_top=True, uv_scale=2.4
    )
    # Octagonal cornice gallery at 74.5 m
    furn._cylinder_prism(
        scene, tw_cx, tw_cz, oct_y1 - 0.4, oct_y1 + 0.55, 5.8, 5.8, 8, "BernSandstoneTrim", cap_top=True, uv_scale=1.4
    )
    # Tall open belfry lancets around octagonal stage
    for oi in range(8):
        ang = math.radians(22.5 + 45.0 * oi)
        ox_i = tw_cx + math.cos(ang) * 5.85
        oz_i = tw_cz + math.sin(ang) * 5.85
        _add_recessed_window(
            scene, ox_i, oz_i, y_tw0 + 64.0, y_tw0 + 73.4, 2.3, ang,
            frame_mat="BernSandstoneTrim", glass_mat="BernIronBlack", arch_mat="BernGoldAccent", pointed=True
        )

    # --- Soaring openwork Gothic octagonal spire (74.5 -> 98.8 m) + gilded cross to 100.6 m ---
    spire_mid = y_tw0 + 88.0
    spire_top = y_tw0 + 98.8
    furn._cylinder_prism(
        scene, tw_cx, tw_cz, oct_y1 + 0.45, spire_mid, 5.25, 2.85, 8, "bern_sandstone_grey", cap_top=True, uv_scale=2.4
    )
    furn._cylinder_prism(
        scene, tw_cx, tw_cz, spire_mid, spire_top, 2.95, 0.38, 8, "bern_sandstone_warm", cap_top=True, uv_scale=2.2
    )
    # Openwork Gothic crocket ribs & spirelet pinnacles rising around octagonal spire base
    for oi in range(8):
        ang = math.radians(22.5 + 45.0 * oi)
        rx_p = tw_cx + math.cos(ang) * 4.85
        rz_p = tw_cz + math.sin(ang) * 4.85
        furn._cylinder_prism(
            scene, rx_p, rz_p, oct_y1 + 0.55, y_tw0 + 82.5, 0.68, 0.18, 6,
            "BernSandstoneTrim", cap_top=True, uv_scale=1.3
        )
    # Gilded finial orb & cross reaching 100.6 m (98.8 -> 100.6 m)
    furn._cylinder_prism(
        scene, tw_cx, tw_cz, spire_top - 0.1, y_tw0 + 99.45, 0.46, 0.46, 10, "BernGoldAccent", cap_top=True, uv_scale=1.0
    )
    _add_oriented_box(
        scene, tw_cx, tw_cz, y_tw0 + 99.1, y_tw0 + 100.6, 0.22, 0.22, tw_yaw,
        "BernGoldAccent", uv_scale=1.0, cap_top=True
    )
    _add_oriented_box(
        scene, tw_cx, tw_cz, y_tw0 + 99.95, y_tw0 + 100.35, 1.15, 0.22, tw_yaw,
        "BernGoldAccent", uv_scale=1.0, cap_top=True
    )

    # Tight mask covering entire Muenster + apse + tower footprint (capped so East terrace wall is outside)
    _register_clipped_mask(scene, -145876.5, 477515.5, -145790.8, 477554.5, sector_bbox)
    _register_safe_collision_box(scene, tw_cx, tw_cz, tw_cx - 6.8, tw_cx + 6.8, tw_cz - 6.8, tw_cz + 6.4, y_tw0 - 0.5, y_tw0 + 40.0)
    _register_safe_collision_box(scene, nv_cx, nv_cz, nv_cx - 27.0, nv_cx + 27.0, nv_cz - 9.0, nv_cz + 9.0, y_base - 0.5, y_base + 24.0)


# ---------------------------------------------------------------------------
# 3. Rathaus Bern (ID 2245180, Rathausplatz 2)
# ---------------------------------------------------------------------------

def add_rathaus_bern(scene: MapScene, sector_bbox: list[float]) -> None:
    """Build Rathaus Bern (late-Gothic sandstone civic palace): main hall block with
    vaulted ground-floor arcade, twin covered exterior ceremonial staircases with arcade
    porches, steep hipped clay roof with ridge dormers & copper ridge lantern, and
    projecting red-gold Bernese cantonal banners."""
    # Ground truth Rathausplatz 2 bbox: x [-145790.45, -145748.85], z [477354.32, 477388.44]
    cx, cz = -145761.0, 477374.5
    gy = scene.ground_y(cx, cz)
    y_base = gy
    y_skirt = min(gy, scene.ground_y(cx - 16.0, cz), scene.ground_y(cx + 16.0, cz), scene.ground_y(cx, cz + 12.0)) - 1.80

    # Front (plaza) facade faces North-Northwest (-Z, slight tilt along street/polygon ~ -7 deg)
    yaw = math.radians(-7.0)
    ux, uz = math.cos(yaw), math.sin(yaw)   # along frontage East/West
    px, pz = -uz, ux                        # South (+px, +pz) into building; North is -px, -pz

    # --- A. Main civic palace hall (length 34.0 m, depth 21.0 m, eave 27.5 m, ridge 39.5 m) ---
    main_len = 34.0
    main_dep = 21.0
    eave_h = 27.5
    ridge_h = 39.5
    # Shift slightly South so front staircases project cleanly toward Rathausplatz within bbox
    main_cx = cx - px * 2.0
    main_cz = cz - pz * 2.0

    _add_oriented_box(
        scene, main_cx, main_cz, y_skirt, y_base + 2.6, main_len + 0.8, main_dep + 0.8, yaw,
        "BernSandstoneDark", uv_scale=2.4, cap_top=False
    )
    _add_oriented_box(
        scene, main_cx, main_cz, y_base + 2.6, y_base + eave_h, main_len, main_dep, yaw,
        "bern_sandstone_grey", uv_scale=2.6, cap_top=False
    )
    # Carved Gothic sandstone stringcourses & grand eaves cornice
    for yb_h, hh, outp in ((3.0, 0.55, 0.38), (12.8, 0.38, 0.28), (21.8, 0.42, 0.34), (eave_h - 0.5, 0.85, 0.72)):
        _add_oriented_box(
            scene, main_cx, main_cz, y_base + yb_h, y_base + yb_h + hh,
            main_len + 2.0 * outp, main_dep + 2.0 * outp, yaw,
            "BernSandstoneTrim", uv_scale=1.6, cap_top=True
        )

    # --- B. Ground-floor vaulted sandstone arcade along front (North) & East facades ---
    n_bays = 7
    bay_w = 4.6
    arc_front_cx = main_cx - px * (main_dep * 0.5 + 0.85)
    arc_front_cz = main_cz - pz * (main_dep * 0.5 + 0.85)
    # Arcade back wall & projecting pier columns
    _add_oriented_box(
        scene, arc_front_cx, arc_front_cz, y_skirt, y_base + 6.6, main_len - 2.0, 1.55, yaw,
        "BernSandstoneDark", uv_scale=2.0, cap_top=True
    )
    for bi in range(n_bays + 1):
        u_b = -((n_bays * bay_w) * 0.5) + bi * bay_w
        col_x = arc_front_cx + ux * u_b - px * 0.65
        col_z = arc_front_cz + uz * u_b - pz * 0.65
        _add_oriented_box(
            scene, col_x, col_z, y_skirt, y_base + 6.4, 1.15, 1.05, yaw,
            "BernSandstoneTrim", uv_scale=1.8, cap_top=True
        )
    # Arcade lintel entablature
    _add_oriented_box(
        scene, arc_front_cx, arc_front_cz, y_base + 6.2, y_base + 7.1, main_len - 1.2, 2.3, yaw,
        "BernSandstoneTrim", uv_scale=1.6, cap_top=True
    )

    # --- C. Iconic Twin Covered Exterior Ceremonial Staircases (2 symmetrical projecting loggias) ---
    for stair_u in (-9.8, 9.8):
        st_len = 8.4
        st_dep = 6.8
        st_cx = arc_front_cx + ux * stair_u - px * (st_dep * 0.5 + 0.25)
        st_cz = arc_front_cz + uz * stair_u - pz * (st_dep * 0.5 + 0.25)
        # Solid stone stair base plinth & upper stair landing walls
        _add_oriented_box(
            scene, st_cx, st_cz, y_skirt, y_base + 4.2, st_len, st_dep, yaw,
            "bern_sandstone_warm", uv_scale=2.2, cap_top=True
        )
        _add_oriented_box(
            scene, st_cx + px * 1.6, st_cz + pz * 1.6, y_base + 4.2, y_base + 11.4, st_len, st_dep - 3.2, yaw,
            "bern_sandstone_grey", uv_scale=2.2, cap_top=True
        )
        # Open arcaded stair porch columns supporting the covered upper gallery (3 bays)
        for ci in (-1.0, 0.0, 1.0):
            clx = st_cx + ux * (ci * 3.1) - px * (st_dep * 0.5 - 0.55)
            clz = st_cz + uz * (ci * 3.1) - pz * (st_dep * 0.5 - 0.55)
            _add_oriented_box(
                scene, clx, clz, y_base + 4.2, y_base + 11.2, 0.95, 0.95, yaw,
                "BernSandstoneTrim", uv_scale=1.6, cap_top=True
            )
        # Covered stair gallery frieze & pointed-arch parapet balustrade
        _add_oriented_box(
            scene, st_cx, st_cz, y_base + 10.8, y_base + 12.4, st_len + 0.5, st_dep + 0.4, yaw,
            "BernSandstoneTrim", uv_scale=1.6, cap_top=True
        )
        # Sloped copper patina shed roof over exterior staircase
        roof_pts = [
            (st_cx - ux * (st_len * 0.5 + 0.35) - px * (st_dep * 0.5 + 0.35), y_base + 12.4, st_cz - uz * (st_len * 0.5 + 0.35) - pz * (st_dep * 0.5 + 0.35)),
            (st_cx + ux * (st_len * 0.5 + 0.35) - px * (st_dep * 0.5 + 0.35), y_base + 12.4, st_cz + uz * (st_len * 0.5 + 0.35) - pz * (st_dep * 0.5 + 0.35)),
            (st_cx + ux * (st_len * 0.5 + 0.35) + px * (st_dep * 0.5 + 0.35), y_base + 14.8, st_cz + uz * (st_len * 0.5 + 0.35) + pz * (st_dep * 0.5 + 0.35)),
            (st_cx - ux * (st_len * 0.5 + 0.35) + px * (st_dep * 0.5 + 0.35), y_base + 14.8, st_cz - uz * (st_len * 0.5 + 0.35) + pz * (st_dep * 0.5 + 0.35)),
        ]
        _add_poly_faces(scene, roof_pts, "BernCopperPatina", uv_scale=1.8)
        _add_poly_faces(scene, list(reversed(roof_pts)), "BernWoodDark", uv_scale=1.6)

    # --- D. Steep hipped clay roof with large dormers & octagonal copper ridge lantern ---
    _add_hipped_roof(
        scene, main_cx, main_cz, y_base + eave_h + 0.15, y_base + ridge_h,
        main_len + 1.4, main_dep + 1.4, yaw, "bern_roof_clay", ridge_frac=0.52, uv_scale=1.3
    )
    # Three monumental gabled roof dormers on front roof slope
    for du in (-10.5, 0.0, 10.5):
        dx_d = main_cx + ux * du - px * 6.2
        dz_d = main_cz + uz * du - pz * 6.2
        _add_oriented_box(
            scene, dx_d, dz_d, y_base + eave_h + 0.4, y_base + eave_h + 5.4, 4.4, 4.2, yaw,
            "bern_sandstone_warm", uv_scale=1.8, cap_top=True
        )
        _add_hipped_roof(
            scene, dx_d, dz_d, y_base + eave_h + 5.4, y_base + eave_h + 7.8,
            4.8, 4.6, yaw, "bern_roof_clay", ridge_frac=0.15, uv_scale=1.2
        )
        _add_recessed_window(
            scene, dx_d - px * 2.12, dz_d - pz * 2.12, y_base + eave_h + 1.6, y_base + eave_h + 4.6,
            1.8, math.atan2(-pz, -px), frame_mat="SwissSignWhite", glass_mat="THA7WindowAtlasDE", arch_mat="BernSandstoneTrim"
        )
    # Octagonal ridge fleche / lantern cupola + gilded finial
    fleche_cx = main_cx + ux * 1.5
    fleche_cz = main_cz + uz * 1.5
    furn._cylinder_prism(
        scene, fleche_cx, fleche_cz, y_base + ridge_h - 1.8, y_base + ridge_h + 3.2, 1.55, 1.45, 8,
        "BernCopperPatina", cap_top=True, uv_scale=1.6
    )
    furn._cylinder_prism(
        scene, fleche_cx, fleche_cz, y_base + ridge_h + 3.2, y_base + ridge_h + 6.4, 1.65, 0.16, 8,
        "BernCopperPatina", cap_top=True, uv_scale=1.6
    )
    furn._cylinder_prism(
        scene, fleche_cx, fleche_cz, y_base + ridge_h + 6.4, y_base + ridge_h + 7.9, 0.14, 0.05, 6,
        "BernGoldAccent", cap_top=True, uv_scale=1.0
    )

    # --- E. Facade Gothic windows, corner oriel & red-gold Bernese cantonal banners ---
    for row_y, w_h in ((8.6, 3.6), (15.4, 3.6), (22.2, 3.2)):
        for wi in range(7):
            wu = -13.5 + 4.5 * wi
            # Skip center bays covered by twin staircases lower down
            if row_y < 10.0 and abs(abs(wu) - 9.8) < 3.2:
                continue
            wx_w = main_cx - px * (main_dep * 0.5) + ux * wu
            wz_w = main_cz - pz * (main_dep * 0.5) + uz * wu
            _add_recessed_window(
                scene, wx_w, wz_w, y_base + row_y, y_base + row_y + w_h, 1.75,
                math.atan2(-pz, -px), frame_mat="SwissSignWhite", glass_mat="THA7WindowAtlasDE",
                arch_mat="BernSandstoneTrim", shutter_mat="BernShutterGreen", pointed=(row_y > 14.0)
            )
    # Mount 4 iconic red-gold Bernese cantonal banners along the Rathaus front & stair gables
    for bu, b_y in ((-13.5, 15.5), (-4.5, 16.5), (4.5, 16.5), (13.5, 15.5)):
        bx_b = main_cx - px * (main_dep * 0.5) + ux * bu
        bz_b = main_cz - pz * (main_dep * 0.5) + uz * bu
        _add_cantonal_banner_offset(scene, bx_b, bz_b, y_base + b_y, -px, -pz)

    # Tight mask strictly clipped inside Rathausplatz 2 bbox
    _register_clipped_mask(scene, -145790.0, 477354.5, -145749.2, 477388.2, sector_bbox)
    _register_safe_collision_box(scene, cx, cz, cx - 19.0, cx + 19.0, cz - 16.5, cz + 16.5, y_base - 0.5, y_base + eave_h)


# ---------------------------------------------------------------------------
# 4. Kornhaus (ID 1230631, Kornhausplatz 18)
# ---------------------------------------------------------------------------

def add_kornhaus(scene: MapScene, sector_bbox: list[float]) -> None:
    """Build Kornhaus (1711-1718 Baroque granary / concert hall): monumental sandstone
    body with vaulted ground-floor Baroque arcade along Kornhausplatz, rhythmic Baroque
    windows, steep hipped clay dormer roof, and central Baroque ridge lantern."""
    # Ground truth Kornhausplatz 18 bbox: [-146175.01, 477321.37, -146140.0, 477384.96]
    # Long axis runs roughly NNW -> SSE (~102.4 deg)
    cx, cz = -146154.5, 477356.0
    gy = scene.ground_y(cx, cz)
    y_base = gy
    y_skirt = min(gy, scene.ground_y(cx - 12.0, cz - 16.0), scene.ground_y(cx + 12.0, cz + 16.0)) - 1.80

    yaw = math.radians(102.4)
    ux, uz = math.cos(yaw), math.sin(yaw)   # along granary length (~46 m)
    px, pz = -uz, ux                        # across width (West facade = -px/-pz toward Kornhausplatz)
    # Check: ux=cos(102.4)=-0.215, uz=sin(102.4)=+0.977. px=-0.977, pz=-0.215 (West/Northwest).
    # So +px/+pz points West-Northwest toward Kornhausplatz!

    main_len = 44.0
    main_wid = 20.4
    eave_h = 26.6
    ridge_h = 34.8

    # Buried skirt + Baroque sandstone main granary body
    _add_oriented_box(
        scene, cx, cz, y_skirt, y_base + 2.6, main_len + 1.0, main_wid + 1.0, yaw,
        "BernSandstoneDark", uv_scale=2.4, cap_top=False
    )
    _add_oriented_box(
        scene, cx, cz, y_base + 2.6, y_base + eave_h, main_len, main_wid, yaw,
        "bern_sandstone_warm", uv_scale=2.6, cap_top=False
    )
    # Baroque horizontal sandstone cornice & pilaster bands
    for yb_h, hh, outp in ((2.8, 0.55, 0.40), (10.2, 0.38, 0.28), (18.6, 0.42, 0.34), (eave_h - 0.55, 0.90, 0.75)):
        _add_oriented_box(
            scene, cx, cz, y_base + yb_h, y_base + yb_h + hh,
            main_len + 2.0 * outp, main_wid + 2.0 * outp, yaw,
            "BernSandstoneTrim", uv_scale=1.6, cap_top=True
        )

    # --- A. Vaulted ground-floor Baroque arcade along West (Kornhausplatz) & South facades ---
    n_arc = 9
    bay_len = 4.6
    arc_offset = main_wid * 0.5 + 0.85
    arc_cx = cx + px * arc_offset
    arc_cz = cz + pz * arc_offset
    _add_oriented_box(
        scene, arc_cx, arc_cz, y_skirt, y_base + 6.2, main_len - 2.0, 1.55, yaw,
        "BernSandstoneDark", uv_scale=2.0, cap_top=True
    )
    for bi in range(n_arc + 1):
        u_b = -((n_arc * bay_len) * 0.5) + bi * bay_len
        px_c = arc_cx + ux * u_b + px * 0.65
        pz_c = arc_cz + uz * u_b + pz * 0.65
        _add_oriented_box(
            scene, px_c, pz_c, y_skirt, y_base + 6.0, 1.15, 1.05, yaw,
            "BernSandstoneTrim", uv_scale=1.8, cap_top=True
        )
    # Arcade upper eaves belt & keystones
    _add_oriented_box(
        scene, arc_cx, arc_cz, y_base + 5.8, y_base + 6.7, main_len - 1.0, 2.3, yaw,
        "BernSandstoneTrim", uv_scale=1.6, cap_top=True
    )

    # --- B. Steep hipped Baroque granary roof & prominent steep roof dormers ---
    _add_hipped_roof(
        scene, cx, cz, y_base + eave_h + 0.15, y_base + ridge_h,
        main_len + 1.5, main_wid + 1.5, yaw, "bern_roof_clay", ridge_frac=0.58, uv_scale=1.3
    )
    # 5 monumental steep dormers along West/east flanks
    for du in (-16.0, -8.0, 0.0, 8.0, 16.0):
        dx_d = cx + ux * du + px * 6.4
        dz_d = cz + uz * du + pz * 6.4
        _add_oriented_box(
            scene, dx_d, dz_d, y_base + eave_h + 0.5, y_base + eave_h + 5.2, 3.8, 3.8, yaw,
            "bern_sandstone_warm", uv_scale=1.8, cap_top=True
        )
        _add_hipped_roof(
            scene, dx_d, dz_d, y_base + eave_h + 5.2, y_base + eave_h + 7.4,
            4.2, 4.2, yaw, "bern_roof_clay", ridge_frac=0.15, uv_scale=1.2
        )
        _add_recessed_window(
            scene, dx_d + px * 1.92, dz_d + pz * 1.92, y_base + eave_h + 1.5, y_base + eave_h + 4.4,
            1.55, math.atan2(pz, px), frame_mat="SwissSignWhite", glass_mat="THA7WindowAtlasDE", arch_mat="BernSandstoneTrim"
        )
    # Central Baroque octagonal ridge cupola / lantern
    furn._cylinder_prism(
        scene, cx, cz, y_base + ridge_h - 1.4, y_base + ridge_h + 3.6, 1.65, 1.5, 8,
        "BernCopperPatina", cap_top=True, uv_scale=1.6
    )
    furn._cylinder_prism(
        scene, cx, cz, y_base + ridge_h + 3.6, y_base + ridge_h + 6.8, 1.7, 0.14, 8,
        "BernCopperPatina", cap_top=True, uv_scale=1.6
    )
    furn._cylinder_prism(
        scene, cx, cz, y_base + ridge_h + 6.8, y_base + ridge_h + 8.2, 0.14, 0.04, 6,
        "BernGoldAccent", cap_top=True, uv_scale=1.0
    )

    # --- C. Rhythmic Baroque windows & pilasters on West/Kornhausplatz facade ---
    west_yaw = math.atan2(pz, px)
    for row_y, w_h in ((8.5, 3.4), (14.8, 3.4), (21.2, 3.0)):
        for wi in range(9):
            wu = -17.6 + 4.4 * wi
            wx_w = cx + ux * wu + px * (main_wid * 0.5)
            wz_w = cz + uz * wu + pz * (main_wid * 0.5)
            _add_recessed_window(
                scene, wx_w, wz_w, y_base + row_y, y_base + row_y + w_h, 1.7, west_yaw,
                frame_mat="SwissSignWhite", glass_mat="THA7WindowAtlasDE", arch_mat="BernSandstoneTrim",
                shutter_mat="BernShutterGreen"
            )
    # 4 cantonal banners along Kornhausplatz arcade facade
    for bu in (-16.5, -5.5, 5.5, 16.5):
        bx_b = cx + ux * bu + px * (main_wid * 0.5)
        bz_b = cz + uz * bu + pz * (main_wid * 0.5)
        _add_cantonal_banner_offset(scene, bx_b, bz_b, y_base + 13.0, px, pz)

    # Tight mask clipped strictly inside Kornhausplatz 18 bbox
    _register_clipped_mask(scene, -146174.5, 477321.8, -146140.5, 477384.5, sector_bbox)
    _register_safe_collision_box(scene, cx, cz, cx - 13.5, cx + 13.5, cz - 22.5, cz + 22.5, y_base - 0.5, y_base + eave_h)


# ---------------------------------------------------------------------------
# 5. Einstein Haus (ID 1230393, Kramgasse 49)
# ---------------------------------------------------------------------------

def add_einstein_haus(scene: MapScene, sector_bbox: list[float]) -> None:
    """Build Einstein Haus (Kramgasse 49, 23.9 m eave / 28.5 m ridge): warm ochre Berner
    sandstone patrician townhouse with ground-floor Kramgasse Lauben arcade, green
    shutters, stepped sandstone gable, steep clay roof, and cantonal banner."""
    # Ground truth Kramgasse 49 bbox: [-145960.14, 477458.74, -145951.38, 477488.88]
    # Narrow long plot along NNW-SSE axis (~84.0 deg), street frontage on North/West Kramgasse side
    cx, cz = -145955.6, 477473.8
    gy = scene.ground_y(cx, cz)
    y_base = gy
    y_skirt = min(gy, scene.ground_y(cx - 4.0, cz - 13.0), scene.ground_y(cx + 4.0, cz + 13.0)) - 1.80

    yaw = math.radians(84.0)
    ux, uz = math.cos(yaw), math.sin(yaw)   # along depth of townhouse (27 m, NNW -> SSE)
    px, pz = -uz, ux                        # perpendicular (-0.995, 0.105) = West-Kramgasse facade!

    house_len = 26.8
    house_wid = 8.4
    eave_h = 23.9
    ridge_h = 28.5

    # Buried foundation skirt & Bernes sandstone dark plinth
    _add_oriented_box(
        scene, cx, cz, y_skirt, y_base + 3.6, house_len + 0.3, house_wid + 0.3, yaw,
        "BernSandstoneDark", uv_scale=2.2, cap_top=False
    )
    # Main warm ochre / sandstone body
    _add_oriented_box(
        scene, cx, cz, y_base + 3.6, y_base + eave_h, house_len, house_wid, yaw,
        "BernPlasterOchre", uv_scale=2.4, cap_top=False
    )
    # Continuous Bernese sandstone horizontal window-box / frieze bands & eaves cornice
    for yb_h, hh, outp in ((3.6, 0.45, 0.24), (10.6, 0.35, 0.20), (17.2, 0.38, 0.22), (eave_h - 0.45, 0.78, 0.58)):
        _add_oriented_box(
            scene, cx, cz, y_base + yb_h, y_base + yb_h + hh,
            house_len + 2.0 * outp, house_wid + 2.0 * outp, yaw,
            "BernSandstoneTrim", uv_scale=1.6, cap_top=True
        )

    # --- A. Ground-floor Altstadt Lauben arcade along Kramgasse street facade (-px/-pz) ---
    n_bays = 5
    bay_l = 4.6
    arc_offset = house_wid * 0.5 + 0.65
    arc_cx = cx - px * arc_offset
    arc_cz = cz - pz * arc_offset
    _add_oriented_box(
        scene, arc_cx, arc_cz, y_skirt, y_base + 4.2, house_len - 2.0, 1.25, yaw,
        "BernSandstoneDark", uv_scale=2.0, cap_top=True
    )
    for bi in range(n_bays + 1):
        u_b = -((n_bays * bay_l) * 0.5) + bi * bay_l
        col_x = arc_cx + ux * u_b - px * 0.45
        col_z = arc_cz + uz * u_b - pz * 0.45
        _add_oriented_box(
            scene, col_x, col_z, y_skirt, y_base + 4.0, 1.05, 0.95, yaw,
            "BernSandstoneTrim", uv_scale=1.8, cap_top=True
        )
    _add_oriented_box(
        scene, arc_cx, arc_cz, y_base + 3.9, y_base + 4.5, house_len - 1.0, 1.75, yaw,
        "BernSandstoneTrim", uv_scale=1.6, cap_top=True
    )

    # --- B. Steep Altstadt clay roof with traditional Bernese stepped/scrolled gable ---
    furn._box_rotated(
        scene, cx, cz, y_base + eave_h + 0.1, y_base + ridge_h,
        house_len + 0.8, house_wid + 0.9, yaw, "bern_roof_clay_red", uv_scale=1.6
    )
    # Stepped sandstone roof capping / ornamental ridge (front & rear gable steps)
    _add_oriented_box(
        scene, cx, cz, y_base + ridge_h - 0.15, y_base + ridge_h + 0.85, house_len + 0.3, 1.15, yaw,
        "BernSandstoneTrim", uv_scale=1.4, cap_top=True
    )
    # Ornamental central front gable pediment on street facade
    front_cx = cx - px * (house_wid * 0.5 + 0.12)
    front_cz = cz - pz * (house_wid * 0.5 + 0.12)
    _add_oriented_box(
        scene, front_cx, front_cz, y_base + eave_h - 0.6, y_base + eave_h + 2.4, house_len + 0.2, 0.32, yaw,
        "BernSandstoneTrim", uv_scale=1.5, cap_top=True
    )
    # Twin roof dormers
    for du in (-7.5, 7.5):
        dx_d = cx + ux * du
        dz_d = cz + uz * du
        furn._box_rotated(
            scene, dx_d, dz_d, y_base + eave_h + 0.3, y_base + ridge_h + 1.3,
            2.8, house_wid - 1.6, yaw, "bern_sandstone_warm", uv_scale=1.6
        )

    # --- C. Three tiers of recessed Altstadt windows with green shutters & stone sills ---
    street_yaw = math.atan2(-pz, -px)
    for row_y, w_h in ((7.8, 3.2), (13.8, 3.3), (19.2, 2.8)):
        for wi in range(5):
            wu = -9.6 + 4.8 * wi
            wx_w = cx + ux * wu - px * (house_wid * 0.5)
            wz_w = cz + uz * wu - pz * (house_wid * 0.5)
            _add_recessed_window(
                scene, wx_w, wz_w, y_base + row_y, y_base + row_y + w_h, 1.55, street_yaw,
                frame_mat="SwissSignWhite", glass_mat="THA7WindowAtlasDE", arch_mat="BernSandstoneTrim",
                shutter_mat="BernShutterGreen", pointed=False
            )
    # Cantonal Bernese banner projecting proudly above the Kramgasse Lauben
    _add_cantonal_banner_offset(
        scene, cx + ux * 2.0 - px * (house_wid * 0.5), cz + uz * 2.0 - pz * (house_wid * 0.5),
        y_base + 15.5, -px, -pz
    )
    _add_cantonal_banner_offset(
        scene, cx - ux * 2.0 - px * (house_wid * 0.5), cz - uz * 2.0 - pz * (house_wid * 0.5),
        y_base + 15.5, -px, -pz
    )

    # Tight mask strictly clipped inside Kramgasse 49 bbox
    _register_clipped_mask(scene, -145960.0, 477459.0, -145951.6, 477488.6, sector_bbox)
    _register_safe_collision_box(scene, cx, cz, cx - 4.8, cx + 4.4, cz - 13.8, cz + 13.8, y_base - 0.5, y_base + eave_h)


# ---------------------------------------------------------------------------
# 6. Muensterplattform sandstone retaining wall with black iron railing
# ---------------------------------------------------------------------------

def add_muensterplattform_wall(scene: MapScene) -> None:
    """Build Muensterplattform sandstone retaining wall with black iron railing along the
    north cliffside terrace overlooking the Aare gorge, plus terrace bastion piers."""
    wall_pts = [
        (-145874.0, 477517.2),
        (-145860.0, 477516.2),
        (-145842.0, 477515.6),
        (-145822.0, 477515.8),
        (-145806.0, 477517.2),
        (-145793.0, 477520.2),
    ]
    furn.add_bern_retaining_wall(
        scene,
        wall_pts,
        height=2.6,
        thickness=0.72,
        mat="bern_sandstone_grey",
        with_railing=True,
    )
    # Stone parapet bastion piers along the terrace rim
    for px_b, pz_b in wall_pts:
        gy_b = scene.ground_y(px_b, pz_b)
        furn._cylinder_prism(
            scene, px_b, pz_b, gy_b - 1.8, gy_b + 2.85, 0.58, 0.50, 8,
            "BernSandstoneTrim", cap_top=True, uv_scale=1.6
        )


# ---------------------------------------------------------------------------
# Main builder entry point
# ---------------------------------------------------------------------------

def _parse_max_trees(default: int = 150) -> int:
    parser = argparse.ArgumentParser(add_help=False)
    parser.add_argument("--max-trees", type=int, default=default)
    args, _ = parser.parse_known_args()
    return max(0, int(args.max_trees))


def build_bn001(max_trees: int = 150) -> None:
    sectors_meta = {
        s["id"]: s for s in json.loads((META / "bern_sectors.json").read_text(encoding="utf-8"))["sectors"]
    }
    sec = sectors_meta[SECTOR_ID]
    sector_bbox = [float(v) for v in sec["bbox"]]

    tiles = bern_kit.tiles_for_bbox(sector_bbox, pad=140.0)
    if not tiles:
        raise RuntimeError(f"No ch-bern FSB tiles found for {SECTOR_ID}")

    scene = MapScene(
        name="bn001_hero",
        tiles=tiles,
        anchor_xz=ANCHOR_XZ,
        radius=750.0,
    )
    bern_kit.register_bern_materials(scene)

    # 1. Bespoke 1:1 hero landmarks (Zytglogge, Berner Muenster, Rathaus, Kornhaus, Einstein Haus, Muensterplattform)
    add_zytglogge(scene, sector_bbox)
    add_berner_muenster(scene, sector_bbox)
    add_rathaus_bern(scene, sector_bbox)
    add_kornhaus(scene, sector_bbox)
    add_einstein_haus(scene, sector_bbox)
    add_muensterplattform_wall(scene)

    # 2. Export bn001_hero GLB (<= 3.45 MiB, tight disjoint masks clipped inside BN-001 bbox)
    hero_entry = bern_kit.export_bern_scene_glb(
        scene,
        "bn001_hero",
        "BN-001",
        "BN-001 Hero Landmarks",
        sec["bbox"],
        max_mib=3.45,
        radius=750.0,
    )

    # 3. Delegate remaining BN-001 urban fabric, fountains, tram corridors, Swiss furniture & native trees
    generic.build_sector(
        "BN-001",
        exclude_building_ids=HERO_IDS,
        extra_entries=[hero_entry],
        max_trees=max_trees,
        register=True,
    )


def main() -> None:
    max_trees = _parse_max_trees(150)
    build_bn001(max_trees=max_trees)


if __name__ == "__main__":
    main()
