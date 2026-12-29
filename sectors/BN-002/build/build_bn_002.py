#!/usr/bin/env python3
"""Bespoke 1:1 Hero Architect builder for Bern Tier-1 Sector BN-002:
Bundeshaus (Swiss Federal Palace, 66.5 m copper dome), Bundesplatz 26-Jet Water
Plaza, and Kaefigturm (Historic Prison Gate Tower, 44.0 m) with open pass-through
archway over Marktgasse/Spitalgasse.

Strictly follows DriveSim 3.3.6 hard gates (<= 3.45 MiB, buried skirts -1.8 m,
outward normals, planar UVs on textured caps, 0 baked trees, 0 Cyrillic, tight
disjoint masks clipped inside BN-002 bbox, zero road collision boxes).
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

SECTOR_ID = "BN-002"
SECTOR_BBOX = [-146550.0, 477250.0, -146250.0, 477700.0]
ANCHOR_XZ = (-146400.0, 477510.0)
HERO_IDS = {"2242547", "2244315"}


def _loc(scene: MapScene, wx: float, wy: float, wz: float):
    return scene.to_local(wx, wy, wz)


def _add_box(
    scene: MapScene,
    cx: float,
    cz: float,
    y0: float,
    y1: float,
    size_x: float,
    size_z: float,
    mat: str,
    uv_scale: float = 2.4,
    cap_top: bool = True,
    cap_bottom: bool = False,
) -> None:
    """Axis-aligned world box with verified outward CCW winding and meter-scaled planar UVs."""
    hx, hz = size_x * 0.5, size_z * 0.5
    x0, x1 = cx - hx, cx + hx
    z0, z1 = cz - hz, cz + hz
    m = scene.mesh
    # Four vertical sides (outward normals verified against Blender Y = -(wz - az))
    # South (+Z): x0 -> x1
    m.add_quad_auto_uv(_loc(scene, x0, y0, z1), _loc(scene, x1, y0, z1), _loc(scene, x1, y1, z1), _loc(scene, x0, y1, z1), mat, uv_scale=uv_scale)
    # North (-Z): x1 -> x0
    m.add_quad_auto_uv(_loc(scene, x1, y0, z0), _loc(scene, x0, y0, z0), _loc(scene, x0, y1, z0), _loc(scene, x1, y1, z0), mat, uv_scale=uv_scale)
    # East (+X): z1 -> z0
    m.add_quad_auto_uv(_loc(scene, x1, y0, z1), _loc(scene, x1, y0, z0), _loc(scene, x1, y1, z0), _loc(scene, x1, y1, z1), mat, uv_scale=uv_scale)
    # West (-X): z0 -> z1
    m.add_quad_auto_uv(_loc(scene, x0, y0, z0), _loc(scene, x0, y0, z1), _loc(scene, x0, y1, z1), _loc(scene, x0, y1, z0), mat, uv_scale=uv_scale)
    if cap_top:
        # Upward (+Z in Blender): (x0,z1) -> (x1,z1) -> (x1,z0) -> (x0,z0)
        pts = [_loc(scene, x0, y1, z1), _loc(scene, x1, y1, z1), _loc(scene, x1, y1, z0), _loc(scene, x0, y1, z0)]
        uvs = [(0.0, 0.0), (size_x / uv_scale, 0.0), (size_x / uv_scale, size_z / uv_scale), (0.0, size_z / uv_scale)]
        m.add_poly_world(pts, mat, uvs=uvs)
    if cap_bottom:
        pts = [_loc(scene, x0, y0, z0), _loc(scene, x1, y0, z0), _loc(scene, x1, y0, z1), _loc(scene, x0, y0, z1)]
        uvs = [(0.0, 0.0), (size_x / uv_scale, 0.0), (size_x / uv_scale, size_z / uv_scale), (0.0, size_z / uv_scale)]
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
    """Vertical frustum/cylinder with verified outward winding and planar UVs on top cap."""
    ring0 = []
    ring1 = []
    for k in range(sides):
        # Negative angle traversal in XZ -> CCW in Blender (lx, ly=-dz)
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


def _add_hipped_roof(
    scene: MapScene,
    cx: float,
    cz: float,
    size_x: float,
    size_z: float,
    y_eave: float,
    y_ridge: float,
    mat: str,
    uv_scale: float = 2.4,
    overhang: float = 0.45,
) -> None:
    """Four-slope hipped roof with planar UVs on all 4 slopes (zero dark corners)."""
    hx = size_x * 0.5 + overhang
    hz = size_z * 0.5 + overhang
    m = scene.mesh
    sw = _loc(scene, cx - hx, y_eave, cz + hz)
    se = _loc(scene, cx + hx, y_eave, cz + hz)
    ne = _loc(scene, cx + hx, y_eave, cz - hz)
    nw = _loc(scene, cx - hx, y_eave, cz - hz)
    if hx >= hz:
        rl = max(0.15, hx - hz * 0.85)
        rw = _loc(scene, cx - rl, y_ridge, cz)
        re = _loc(scene, cx + rl, y_ridge, cz)
        m.add_quad_auto_uv(sw, se, re, rw, mat, uv_scale=uv_scale)
        m.add_quad_auto_uv(ne, nw, rw, re, mat, uv_scale=uv_scale)
        rh = math.hypot(hz, y_ridge - y_eave)
        tuv = [(0.0, 0.0), (2.0 * hz / uv_scale, 0.0), (hz / uv_scale, rh / uv_scale)]
        m.add_poly_world([se, ne, re], mat, uvs=tuv)
        m.add_poly_world([nw, sw, rw], mat, uvs=tuv)
    else:
        rl = max(0.15, hz - hx * 0.85)
        rn = _loc(scene, cx, y_ridge, cz - rl)
        rs = _loc(scene, cx, y_ridge, cz + rl)
        m.add_quad_auto_uv(se, ne, rn, rs, mat, uv_scale=uv_scale)
        m.add_quad_auto_uv(nw, sw, rs, rn, mat, uv_scale=uv_scale)
        rh = math.hypot(hx, y_ridge - y_eave)
        tuv = [(0.0, 0.0), (2.0 * hx / uv_scale, 0.0), (hx / uv_scale, rh / uv_scale)]
        m.add_poly_world([sw, se, rs], mat, uvs=tuv)
        m.add_poly_world([ne, nw, rn], mat, uvs=tuv)


def _add_window_row(
    scene: MapScene,
    cx: float,
    cz: float,
    span: float,
    y0: float,
    y1: float,
    count: int,
    face: str,
    win_w: float = 1.65,
    frame_mat: str = "BernSandstoneTrim",
) -> None:
    """Place a rhythmic row of glowing THA7WindowAtlasDE windows with stone frames & sills."""
    m = scene.mesh
    for i in range(count):
        t = (i + 0.5) / max(1, count)
        off = (t - 0.5) * span
        hw = win_w * 0.5
        if face == "N":
            wx = cx + off
            # Facing -Z (North) -> right-to-left x1->x0
            m.add_quad_auto_uv(_loc(scene, wx + hw + 0.16, y0 - 0.14, cz - 0.05), _loc(scene, wx - hw - 0.16, y0 - 0.14, cz - 0.05),
                               _loc(scene, wx - hw - 0.16, y1 + 0.22, cz - 0.05), _loc(scene, wx + hw + 0.16, y1 + 0.22, cz - 0.05), frame_mat, uv_scale=1.5)
            m.add_quad_auto_uv(_loc(scene, wx + hw, y0, cz - 0.09), _loc(scene, wx - hw, y0, cz - 0.09),
                               _loc(scene, wx - hw, y1, cz - 0.09), _loc(scene, wx + hw, y1, cz - 0.09), "THA7WindowAtlasDE", uv_scale=2.2)
        elif face == "S":
            wx = cx + off
            m.add_quad_auto_uv(_loc(scene, wx - hw - 0.16, y0 - 0.14, cz + 0.05), _loc(scene, wx + hw + 0.16, y0 - 0.14, cz + 0.05),
                               _loc(scene, wx + hw + 0.16, y1 + 0.22, cz + 0.05), _loc(scene, wx - hw - 0.16, y1 + 0.22, cz + 0.05), frame_mat, uv_scale=1.5)
            m.add_quad_auto_uv(_loc(scene, wx - hw, y0, cz + 0.09), _loc(scene, wx + hw, y0, cz + 0.09),
                               _loc(scene, wx + hw, y1, cz + 0.09), _loc(scene, wx - hw, y1, cz + 0.09), "THA7WindowAtlasDE", uv_scale=2.2)
        elif face == "E":
            wz = cz + off
            m.add_quad_auto_uv(_loc(scene, cx + 0.05, y0 - 0.14, wz + hw + 0.16), _loc(scene, cx + 0.05, y0 - 0.14, wz - hw - 0.16),
                               _loc(scene, cx + 0.05, y1 + 0.22, wz - hw - 0.16), _loc(scene, cx + 0.05, y1 + 0.22, wz + hw + 0.16), frame_mat, uv_scale=1.5)
            m.add_quad_auto_uv(_loc(scene, cx + 0.09, y0, wz + hw), _loc(scene, cx + 0.09, y0, wz - hw),
                               _loc(scene, cx + 0.09, y1, wz - hw), _loc(scene, cx + 0.09, y1, wz + hw), "THA7WindowAtlasDE", uv_scale=2.2)
        elif face == "W":
            wz = cz + off
            m.add_quad_auto_uv(_loc(scene, cx - 0.05, y0 - 0.14, wz - hw - 0.16), _loc(scene, cx - 0.05, y0 - 0.14, wz + hw + 0.16),
                               _loc(scene, cx - 0.05, y1 + 0.22, wz + hw + 0.16), _loc(scene, cx - 0.05, y1 + 0.22, wz - hw - 0.16), frame_mat, uv_scale=1.5)
            m.add_quad_auto_uv(_loc(scene, cx - 0.09, y0, wz - hw), _loc(scene, cx - 0.09, y0, wz + hw),
                               _loc(scene, cx - 0.09, y1, wz + hw), _loc(scene, cx - 0.09, y1, wz - hw), "THA7WindowAtlasDE", uv_scale=2.2)


# ---------------------------------------------------------------------------
# 1. Bundeshaus (Swiss Federal Parliament Building, 66.5 m Copper Dome)
# ---------------------------------------------------------------------------

def add_bundeshaus_and_bundesplatz(scene: MapScene) -> None:
    """Build the iconic Swiss Federal Palace (Bundesplatz 3, ID 2242547) with
    Neo-Renaissance sandstone facades, hexastyle North portico, twin side copper
    domes, soaring 66.5 m central patinated copper dome + gilded finial, and the
    Bundesplatz 26-canton water-jet plaza."""
    cx, cz = -146394.0, 477606.5
    # Footprint strictly inside [-146434.5, 477570.9, -146354.1, 477642.5]
    gy_n = scene.ground_y(cx, cz - 32.0)
    gy_c = scene.ground_y(cx, cz)
    gy_s = scene.ground_y(cx, cz + 30.0)
    y_base = max(gy_n, gy_c)
    y_skirt = min(gy_n, gy_c, gy_s) - 2.2

    # A. Rusticated dark Molasse sandstone plinth & grand base terrace
    _add_box(scene, cx, cz, y_skirt, y_base + 5.2, 76.0, 58.0, "BernSandstoneDark", uv_scale=2.6)
    # South Bundesterrasse projecting semicircular/polygonal viewing bay overlooking Aare & Alps
    _add_box(scene, cx, cz + 29.0, y_skirt, y_base + 5.6, 36.0, 12.0, "BernSandstoneDark", uv_scale=2.4)
    _add_box(scene, cx, cz + 29.0, y_base + 5.6, y_base + 23.8, 33.0, 10.5, "bern_sandstone_warm", uv_scale=2.6)

    # B. Monumental 3-story Neo-Renaissance warm Bernese sandstone main block
    _add_box(scene, cx, cz, y_base + 5.2, y_base + 24.4, 74.0, 54.0, "bern_sandstone_warm", uv_scale=2.8)
    # Rusticated string courses & heavy projecting entablature cornice + stone parapet balustrade
    _add_box(scene, cx, cz, y_base + 11.4, y_base + 12.2, 75.2, 55.2, "BernSandstoneTrim", uv_scale=2.0)
    _add_box(scene, cx, cz, y_base + 23.8, y_base + 25.4, 76.2, 56.2, "BernSandstoneTrim", uv_scale=2.0)
    _add_box(scene, cx, cz, y_base + 25.4, y_base + 26.8, 74.8, 54.8, "bern_sandstone_grey", uv_scale=2.0)

    # Rhythmic Parliament chamber windows on all 4 facades (3 stories, glowing warmly at night)
    for fy0, fy1 in [(y_base + 6.8, y_base + 10.2), (y_base + 13.4, y_base + 17.6), (y_base + 19.2, y_base + 22.8)]:
        _add_window_row(scene, cx - 22.0, cz - 27.0, 24.0, fy0, fy1, 5, "N", win_w=1.8)
        _add_window_row(scene, cx + 22.0, cz - 27.0, 24.0, fy0, fy1, 5, "N", win_w=1.8)
        _add_window_row(scene, cx, cz + 34.25, 28.0, fy0, fy1, 6, "S", win_w=1.9)
        _add_window_row(scene, cx - 25.0, cz + 27.0, 18.0, fy0, fy1, 4, "S", win_w=1.7)
        _add_window_row(scene, cx + 25.0, cz + 27.0, 18.0, fy0, fy1, 4, "S", win_w=1.7)
        _add_window_row(scene, cx + 37.0, cz, 44.0, fy0, fy1, 8, "E", win_w=1.8)
        _add_window_row(scene, cx - 37.0, cz, 44.0, fy0, fy1, 8, "W", win_w=1.8)

    # C. Grand Hexastyle Corinthian North Portico facing Bundesplatz (-Z)
    pz_front = cz - 29.5
    _add_box(scene, cx, cz - 28.0, y_skirt, y_base + 5.2, 24.0, 9.0, "BernSandstoneDark", uv_scale=2.2)
    _add_box(scene, cx, cz - 27.0, y_base + 5.2, y_base + 24.8, 22.0, 6.2, "bern_sandstone_warm", uv_scale=2.4)
    # 6 monumental Corinthian columns along North portico
    for k in range(6):
        col_x = cx - 9.2 + k * 3.68
        _add_cylinder(scene, col_x, pz_front - 1.2, y_base + 5.2, y_base + 21.8, 0.72, 0.62, 10, "BernSandstoneTrim", cap_top=True)
        _add_box(scene, col_x, pz_front - 1.2, y_base + 21.8, y_base + 22.6, 1.55, 1.55, "BernGoldAccent", uv_scale=1.2)
    # Entablature frieze ("CURIA CONFOEDERATIONIS HELVETICAE") & monumental triangular pediment
    _add_box(scene, cx, pz_front - 0.6, y_base + 22.6, y_base + 25.4, 23.6, 4.4, "BernSandstoneTrim", uv_scale=2.0)
    _add_box(scene, cx, pz_front - 2.9, y_base + 23.6, y_base + 24.5, 19.0, 0.22, "BernGoldAccent", uv_scale=1.6)
    # Pediment stepped gable crown
    m = scene.mesh
    y_ped0, y_ped1 = y_base + 25.4, y_base + 31.2
    zf, zb = pz_front - 2.6, pz_front + 1.4
    puv = [(0.0, 0.0), (9.0, 0.0), (4.5, 2.5)]
    m.add_poly_world([_loc(scene, cx + 11.8, y_ped0, zf), _loc(scene, cx - 11.8, y_ped0, zf), _loc(scene, cx, y_ped1, zf)], "BernSandstoneTrim", uvs=puv)
    m.add_poly_world([_loc(scene, cx - 11.8, y_ped0, zb), _loc(scene, cx + 11.8, y_ped0, zb), _loc(scene, cx, y_ped1, zb)], "BernSandstoneTrim", uvs=puv)
    m.add_quad_auto_uv(_loc(scene, cx - 12.2, y_ped0, zf - 0.2), _loc(scene, cx, y_ped1 + 0.2, zf - 0.2),
                       _loc(scene, cx, y_ped1 + 0.2, zb + 0.2), _loc(scene, cx - 12.2, y_ped0, zb + 0.2), "BernCopperPatina", uv_scale=2.0)
    m.add_quad_auto_uv(_loc(scene, cx, y_ped1 + 0.2, zf - 0.2), _loc(scene, cx + 12.2, y_ped0, zf - 0.2),
                       _loc(scene, cx + 12.2, y_ped0, zb + 0.2), _loc(scene, cx, y_ped1 + 0.2, zb + 0.2), "BernCopperPatina", uv_scale=2.0)

    # D. Steep Slate Roof Pavilions + Twin Flanking Copper-Patina Wing Domes (East & West)
    _add_hipped_roof(scene, cx, cz, 72.0, 50.0, y_base + 25.6, y_base + 31.8, "BernRoofSlate", uv_scale=2.6, overhang=0.5)
    for sx in (-26.5, 26.5):
        wx_d = cx + sx
        _add_box(scene, wx_d, cz, y_base + 25.0, y_base + 33.2, 16.5, 16.5, "bern_sandstone_warm", uv_scale=2.2)
        _add_cylinder(scene, wx_d, cz, y_base + 33.2, y_base + 37.5, 7.6, 5.8, 12, "BernCopperPatina", uv_scale=2.0, cap_top=False)
        _add_cylinder(scene, wx_d, cz, y_base + 37.5, y_base + 41.0, 5.8, 1.4, 12, "BernCopperPatina", uv_scale=2.0, cap_top=True)
        _add_cylinder(scene, wx_d, cz, y_base + 41.0, y_base + 44.5, 0.35, 0.08, 8, "BernGoldAccent", cap_top=True)

    # E. ICONIC CENTRAL 66.5 m BUNDESHAUS COPPER DOME & LANTERN
    # Square-to-octagonal drum plinth (+25.5 -> +34.0 m)
    _add_box(scene, cx, cz, y_base + 25.5, y_base + 33.8, 25.0, 25.0, "bern_sandstone_warm", uv_scale=2.4)
    _add_box(scene, cx, cz, y_base + 33.2, y_base + 34.4, 26.2, 26.2, "BernSandstoneTrim", uv_scale=2.0)
    # 12-sided colonnaded sandstone rotunda drum (+34.4 -> +43.5 m)
    _add_cylinder(scene, cx, cz, y_base + 34.4, y_base + 43.2, 11.4, 11.2, 12, "bern_sandstone_warm", uv_scale=2.2, cap_top=True)
    _add_cylinder(scene, cx, cz, y_base + 42.6, y_base + 43.8, 12.1, 12.1, 12, "BernSandstoneTrim", uv_scale=2.0, cap_top=True)
    for k in range(12):
        ang = 2.0 * math.pi * k / 12.0
        px = cx + math.cos(ang) * 11.65
        pz = cz + math.sin(ang) * 11.65
        _add_cylinder(scene, px, pz, y_base + 34.5, y_base + 42.6, 0.55, 0.48, 8, "BernSandstoneTrim", cap_top=False)
    # Multi-tier ribbed green patinated copper dome (+43.8 -> +57.8 m)
    dome_profile = [
        (43.8, 11.6, 47.4, 11.1),
        (47.4, 11.1, 51.2, 9.6),
        (51.2, 9.6, 54.8, 6.8),
        (54.8, 6.8, 57.6, 3.2),
    ]
    for dy0, dr0, dy1, dr1 in dome_profile:
        _add_cylinder(scene, cx, cz, y_base + dy0, y_base + dy1, dr0, dr1, 16, "BernCopperPatina", uv_scale=2.0, cap_top=False)
    # Openwork lantern cupola (+57.6 -> +62.8 m) & gilded spire + Swiss cross reaching 66.5 m!
    _add_cylinder(scene, cx, cz, y_base + 57.4, y_base + 58.2, 3.5, 3.5, 12, "BernSandstoneTrim", cap_top=True)
    _add_cylinder(scene, cx, cz, y_base + 58.2, y_base + 61.6, 2.55, 2.45, 12, "BernGlassModern", cap_top=True)
    for k in range(8):
        ang = 2.0 * math.pi * k / 8.0
        _add_cylinder(scene, cx + math.cos(ang) * 2.75, cz + math.sin(ang) * 2.75, y_base + 58.2, y_base + 61.6, 0.22, 0.20, 6, "BernSandstoneTrim", cap_top=False)
    _add_cylinder(scene, cx, cz, y_base + 61.6, y_base + 63.6, 2.8, 0.42, 12, "BernCopperPatina", cap_top=True)
    _add_cylinder(scene, cx, cz, y_base + 63.6, y_base + 66.5, 0.28, 0.08, 8, "BernGoldAccent", cap_top=True)
    # Gilded Swiss cross arms at top of dome
    _add_box(scene, cx, cz, y_base + 65.1, y_base + 65.5, 1.4, 0.22, "BernGoldAccent", uv_scale=1.0)
    _add_box(scene, cx, cz, y_base + 65.1, y_base + 65.5, 0.22, 1.4, "BernGoldAccent", uv_scale=1.0)

    # F. Bundesplatz 26-Canton Water-Jet Fountain Plaza (north of portico, strictly off asphalt!)
    fx_c, fz_c = -146394.0, 477550.0
    fgy = scene.ground_y(fx_c, fz_c)
    if not scene.is_asphalt(fx_c, fz_c):
        _add_box(scene, fx_c, fz_c, fgy - 0.4, fgy + 0.08, 22.0, 14.0, "BernGraniteCurb", uv_scale=2.0)
        for ix in range(6):
            for iz in range(4):
                jx = fx_c - 7.5 + ix * 3.0
                jz = fz_c - 4.5 + iz * 3.0
                if not scene.is_asphalt(jx, jz):
                    jgy = scene.ground_y(jx, jz)
                    jh = 1.6 + 0.9 * math.sin((ix + iz) * 0.9)
                    _add_cylinder(scene, jx, jz, jgy + 0.06, jgy + jh, 0.14, 0.06, 6, "BernWaterAare", cap_top=True)

    # Tight mask covering Bundeshaus Parlamentsgebaeude footprint strictly inside BN-002 bbox
    scene.masks.append({"minX": -146435.5, "maxX": -146353.0, "minZ": 477570.0, "maxZ": 477644.0})
    scene.collision_boxes.append({"cx": cx, "cz": cz, "hx": 37.5, "hz": 28.0, "minY": y_base - 1.0, "maxY": y_base + 30.0})


# ---------------------------------------------------------------------------
# 2. Kaefigturm (Historic Prison Gate Tower, Marktgasse 67, ID 2244315, 44.0 m)
# ---------------------------------------------------------------------------

def add_kaefigturm(scene: MapScene) -> None:
    """Build Kaefigturm (44.0 m) spanning Marktgasse/Spitalgasse with a wide open
    East-West vaulted tram/traffic pass-through tunnel (ZERO road collision box)."""
    cx, cz = -146410.7, 477424.3
    gy = scene.ground_y(cx, cz)
    y_skirt = min(gy, scene.ground_y(cx, cz - 9.0), scene.ground_y(cx, cz + 9.0)) - 1.8

    # Twin massive sandstone side piers flanking open 7.6 m wide East-West road/tram tunnel
    # Tunnel clear opening along Z: [cz - 3.8, cz + 3.8], height +5.8 m
    _add_box(scene, cx, cz - 6.6, y_skirt, gy + 6.2, 13.4, 5.6, "bern_sandstone_grey", uv_scale=2.2)
    _add_box(scene, cx, cz + 6.6, y_skirt, gy + 6.2, 13.4, 5.6, "bern_sandstone_grey", uv_scale=2.2)
    # Vaulted arch soffit & spandrel lintel bridging cleanly over the open roadway
    _add_box(scene, cx, cz, gy + 5.8, gy + 8.0, 13.6, 18.8, "bern_sandstone_grey", uv_scale=2.2, cap_bottom=True)
    # Main Baroque Molasse sandstone tower shaft (+8.0 -> +26.8 m)
    _add_box(scene, cx, cz, gy + 8.0, gy + 26.5, 13.0, 13.8, "bern_sandstone_warm", uv_scale=2.4)
    # Corner sandstone rusticated quoins & horizontal Baroque string cornices
    _add_box(scene, cx, cz, gy + 16.0, gy + 16.7, 13.8, 14.6, "BernSandstoneTrim", uv_scale=1.8)
    _add_box(scene, cx, cz, gy + 25.8, gy + 27.0, 14.2, 15.0, "BernSandstoneTrim", uv_scale=1.8)

    # Ornate gilded Kaefigturm clock dials facing East (Marktgasse) and West (Spitalgasse)!
    m = scene.mesh
    for face_sign in (-1.0, 1.0):
        fx = cx + face_sign * 6.62
        # Blue-and-gold octagonal clock face
        for r_ring, mat_r, dx_off in [(2.35, "BernGoldAccent", 0.02), (2.05, "SwissSignBlue", 0.05), (1.35, "SwissSignWhite", 0.08), (0.32, "BernGoldAccent", 0.11)]:
            pts = []
            uvs = []
            for k in range(12):
                a = 2.0 * math.pi * k / 12.0 * (-face_sign)
                py = gy + 21.2 + math.sin(a) * r_ring
                pz = cz + math.cos(a) * r_ring
                pts.append(_loc(scene, fx + face_sign * dx_off, py, pz))
                uvs.append((0.5 + 0.5 * math.cos(a), 0.5 + 0.5 * math.sin(a)))
            m.add_poly_world(pts, mat_r, uvs=uvs)
    # Tower windows (glowing at night)
    for fy0, fy1 in [(gy + 10.4, gy + 13.8), (gy + 17.6, gy + 20.0)]:
        _add_window_row(scene, cx, cz - 6.9, 8.0, fy0, fy1, 2, "N", win_w=1.4)
        _add_window_row(scene, cx, cz + 6.9, 8.0, fy0, fy1, 2, "S", win_w=1.4)

    # Steep hipped terracotta clay roof (+27.0 -> +34.4 m)
    _add_hipped_roof(scene, cx, cz, 13.4, 14.2, gy + 26.8, gy + 34.4, "bern_roof_clay", uv_scale=2.2, overhang=0.55)
    # Octagonal Baroque copper-patina belfry turret, bulbous dome & gilded spire reaching 44.0 m!
    _add_cylinder(scene, cx, cz, gy + 33.8, gy + 37.8, 2.55, 2.45, 8, "BernSandstoneTrim", cap_top=True)
    _add_cylinder(scene, cx, cz, gy + 37.8, gy + 40.4, 2.95, 2.15, 8, "BernCopperPatina", cap_top=False)
    _add_cylinder(scene, cx, cz, gy + 40.4, gy + 42.4, 2.15, 0.32, 8, "BernCopperPatina", cap_top=True)
    _add_cylinder(scene, cx, cz, gy + 42.4, gy + 44.0, 0.16, 0.04, 6, "BernGoldAccent", cap_top=True)

    # Tight mask covering Kaefigturm footprint; ZERO collision box on roadway tunnel!
    scene.masks.append({"minX": -146420.5, "maxX": -146399.5, "minZ": 477413.0, "maxZ": 477433.0})


def build_bn002(max_trees: int = 120) -> None:
    tiles = bern_kit.tiles_for_bbox(SECTOR_BBOX, pad=140.0)
    scene = MapScene(name="bn002_hero", tiles=tiles, anchor_xz=ANCHOR_XZ, radius=750.0)
    bern_kit.register_bern_materials(scene)

    add_bundeshaus_and_bundesplatz(scene)
    add_kaefigturm(scene)

    hero_entry = bern_kit.export_bern_scene_glb(
        scene,
        block_id="bn002_hero",
        sector_id=SECTOR_ID,
        display_name="BN-002 Hero: Bundeshaus (66.5 m Copper Dome), Bundesplatz & Kaefigturm",
        sector_bbox=SECTOR_BBOX,
        max_mib=3.45,
        radius=750.0,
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
    ap = argparse.ArgumentParser(description="Build BN-002 Bundeshaus & Kaefigturm hero sector.")
    ap.add_argument("--max-trees", type=int, default=120)
    args = ap.parse_args(argv)
    build_bn002(max_trees=args.max_trees)


if __name__ == "__main__":
    main()
