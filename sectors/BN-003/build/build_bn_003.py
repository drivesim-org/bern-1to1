#!/usr/bin/env python3
"""Bespoke 1:1 Hero Architect builder for Sector BN-003 (Bahnhofplatz, Spitalgasse & Heiliggeistkirche, Bern).

Built landmarks in `bn003_hero`:
  - Heiliggeistkirche (Spitalgasse 44, id 2245881): Swiss Baroque sandstone nave, arched windows,
    Corinthian pedimented front, steep hipped roof, and soaring multi-tier Baroque belfry tower
    crowned by an octagonal copper-patina lantern dome (BernCopperPatina) & gilded finial
    (BernGoldAccent) reaching 59.0 m.
  - Bahnhofplatz Iconic Glass Baldachin Canopy: sweeping curved-steel & blue-tinted glass wave canopy
    (BernGlassModern, BernmobilGrey, BernSteelBridge) hovering at +7.5 m .. +9.5 m over Bahnhofplatz
    supported on slender twin steel columns strictly OFF road asphalt (NO collision boxes).
  - Bern Hauptbahnhof Main Facade & Station Block (Bahnhofplatz 10, id 2241912 & Bahnhofplatz 2,
    id 1230770): SBB modern limestone/glass rhythm with red station accents (BernmobilRed).
  - Loeb Department Store (Spitalgasse 47, id 2245882 & Bubenbergplatz 11, id 2242428): sandstone
    arcades, glass vitrine bays, modern department store cornice and roofline.

Run inside Blender:
    python3 sectors/BN-003/build/build_bn_003.py --max-trees 140
"""
from __future__ import annotations

import argparse
import json
import math
import sys
from pathlib import Path

BASE = Path("/home/user/.gemini/antigravity/scratch/drivesim-bern-1to1")
SCRIPTS_DIR = BASE / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

import bern_kit
import bern_furniture_ch as furn
from build_bern_sector_generic import build_sector

SECTOR_ID = "BN-003"
SECTOR_BBOX = [-147100.0, 477250.0, -146550.0, 477700.0]
BLOCK_ID = "bn003_hero"

# Exact Stadt Bern LoD2 IDs replaced by bespoke hero architectures in bn003_hero.
HERO_IDS = {
    "2245881",  # Spitalgasse 44 - Heiliggeistkirche (59 m Baroque tower)
    "2241912",  # Bahnhofplatz 10 - Bern Hauptbahnhof main facade block
    "1230770",  # Bahnhofplatz 2 - Bern Hauptbahnhof station hall flanking Baldachin
    "2245882",  # Spitalgasse 47/49/51/57 - Loeb Department Store
    "2242428",  # Bubenbergplatz 11 - Loeb Bubenbergplatz corner wing
}

UV_STONE = 2.4
UV_TRIM = 1.4
UV_GLASS = 2.0
UV_METAL = 1.8


def _loc(scene, x: float, y: float, z: float) -> tuple[float, float, float]:
    return scene.to_local(x, y, z)


def _add_wall_quad(
    scene,
    p0: tuple[float, float],
    p1: tuple[float, float],
    y0: float,
    y1: float,
    mat: str,
    uv_scale: float = 2.0,
) -> None:
    """Vertical wall quad from p0 to p1 with outward normal (-dz, dx) convention."""
    scene.mesh.add_quad_auto_uv(
        _loc(scene, p0[0], y0, p0[1]),
        _loc(scene, p1[0], y0, p1[1]),
        _loc(scene, p1[0], y1, p1[1]),
        _loc(scene, p0[0], y1, p0[1]),
        mat,
        uv_scale=uv_scale,
    )


def _add_quad_custom(scene, p0, p1, p2, p3, mat: str, uv_scale: float = 2.0, force_up: bool = False) -> None:
    scene.mesh.add_quad_auto_uv(
        _loc(scene, p0[0], p0[1], p0[2]),
        _loc(scene, p1[0], p1[1], p1[2]),
        _loc(scene, p2[0], p2[1], p2[2]),
        _loc(scene, p3[0], p3[1], p3[2]),
        mat,
        uv_scale=uv_scale,
        force_up=force_up,
    )


def _add_box_axis_aligned(
    scene,
    xa: float,
    xb: float,
    za: float,
    zb: float,
    y0: float,
    y1: float,
    mat: str,
    uv_scale: float = UV_STONE,
    cap_top: bool = True,
    cap_bottom: bool = False,
) -> None:
    if xb < xa:
        xa, xb = xb, xa
    if zb < za:
        za, zb = zb, za
    if y1 < y0:
        y0, y1 = y1, y0
    walls = [
        ((xa, za), (xb, za)),
        ((xb, zb), (xb, za)),
        ((xb, zb), (xa, zb)),
        ((xa, za), (xa, zb)),
    ]
    for p0, p1 in walls:
        _add_wall_quad(scene, p0, p1, y0, y1, mat, uv_scale=uv_scale)
    if cap_top and y1 > y0:
        _add_quad_custom(
            scene,
            (xa, y1, za),
            (xb, y1, za),
            (xb, y1, zb),
            (xa, y1, zb),
            mat,
            uv_scale=uv_scale,
            force_up=True,
        )
    if cap_bottom and y1 > y0:
        _add_quad_custom(
            scene,
            (xa, y0, zb),
            (xb, y0, zb),
            (xb, y0, za),
            (xa, y0, za),
            mat,
            uv_scale=uv_scale,
        )


def _add_oriented_box(
    scene,
    cx: float,
    cz: float,
    y0: float,
    y1: float,
    length: float,
    width: float,
    yaw_rad: float,
    mat: str,
    uv_scale: float = UV_STONE,
    cap_top: bool = True,
    cap_bottom: bool = False,
) -> None:
    """Oriented rectangular prism in world XZ (length along ux=cos(yaw), uz=sin(yaw))."""
    hl = length * 0.5
    hw = width * 0.5
    c = math.cos(yaw_rad)
    s = math.sin(yaw_rad)
    px, pz = -s, c
    corners = [
        (cx - c * hl - px * hw, cz - s * hl - pz * hw),
        (cx + c * hl - px * hw, cz + s * hl - pz * hw),
        (cx + c * hl + px * hw, cz + s * hl + pz * hw),
        (cx - c * hl + px * hw, cz - s * hl + pz * hw),
    ]
    area = 0.0
    for i in range(4):
        x0, z0 = corners[i]
        x1, z1 = corners[(i + 1) % 4]
        area += x0 * z1 - x1 * z0
    if area > 0.0:
        corners.reverse()
    for i in range(4):
        _add_wall_quad(scene, corners[i], corners[(i + 1) % 4], y0, y1, mat, uv_scale=uv_scale)
    if cap_top and y1 > y0:
        _add_quad_custom(
            scene,
            (corners[0][0], y1, corners[0][1]),
            (corners[1][0], y1, corners[1][1]),
            (corners[2][0], y1, corners[2][1]),
            (corners[3][0], y1, corners[3][1]),
            mat,
            uv_scale=uv_scale,
            force_up=True,
        )
    if cap_bottom and y1 > y0:
        _add_quad_custom(
            scene,
            (corners[3][0], y0, corners[3][1]),
            (corners[2][0], y0, corners[2][1]),
            (corners[1][0], y0, corners[1][1]),
            (corners[0][0], y0, corners[0][1]),
            mat,
            uv_scale=uv_scale,
        )


def _add_cylinder(
    scene,
    cx: float,
    cz: float,
    y0: float,
    y1: float,
    r0: float,
    r1: float,
    sides: int,
    mat: str,
    uv_scale: float = UV_METAL,
    cap_top: bool = True,
) -> None:
    """Vertical N-sided prism/column frustum with outward normals."""
    ring0 = []
    ring1 = []
    for i in range(sides):
        ang = -2.0 * math.pi * i / sides
        ring0.append((cx + math.cos(ang) * r0, cz + math.sin(ang) * r0))
        ring1.append((cx + math.cos(ang) * r1, cz + math.sin(ang) * r1))
    for i in range(sides):
        j = (i + 1) % sides
        scene.mesh.add_quad_auto_uv(
            _loc(scene, ring0[i][0], y0, ring0[i][1]),
            _loc(scene, ring0[j][0], y0, ring0[j][1]),
            _loc(scene, ring1[j][0], y1, ring1[j][1]),
            _loc(scene, ring1[i][0], y1, ring1[i][1]),
            mat,
            uv_scale=uv_scale,
        )
    if cap_top and r1 > 0.03:
        pts = [_loc(scene, x, y1, z) for x, z in ring1]
        uvs = [(x / max(0.5, uv_scale), z / max(0.5, uv_scale)) for x, z in ring1]
        scene.mesh.add_poly_world(pts, mat, uvs=uvs)


def _add_baroque_window(
    scene,
    cx: float,
    cz: float,
    y0: float,
    y1: float,
    width: float,
    yaw_rad: float,
    frame_mat: str = "BernSandstoneTrim",
    glass_mat: str = "THA7WindowAtlasDE",
    pediment: bool = True,
) -> None:
    """Recessed Baroque window with stone surround, sill, keystone arch header, and optional cornice."""
    ux, uz = math.cos(yaw_rad), math.sin(yaw_rad)
    px, pz = -uz, ux
    hw = width * 0.5

    def place(off: float, u0: float, u1: float, v0: float, v1: float, mat: str, uv: float = UV_TRIM) -> None:
        x0, z0 = cx + ux * u0 + px * off, cz + uz * u0 + pz * off
        x1, z1 = cx + ux * u1 + px * off, cz + uz * u1 + pz * off
        scene.mesh.add_quad_auto_uv(
            _loc(scene, x0, v0, z0),
            _loc(scene, x1, v0, z1),
            _loc(scene, x1, v1, z1),
            _loc(scene, x0, v1, z0),
            mat,
            uv_scale=uv,
        )

    place(0.06, -hw - 0.18, hw + 0.18, y0 - 0.16, y1 + 0.22, frame_mat, UV_TRIM)
    place(0.095, -hw, hw, y0, y1, glass_mat, UV_GLASS)
    place(0.14, -hw - 0.24, hw + 0.24, y0 - 0.22, y0 - 0.02, frame_mat, UV_TRIM)
    place(0.115, -0.06, 0.06, y0, y1, "WhiteFrameDE", 1.0)
    place(0.115, -hw, hw, y0 + (y1 - y0) * 0.52 - 0.04, y0 + (y1 - y0) * 0.52 + 0.04, "WhiteFrameDE", 1.0)
    # Semicircular/segmented arch header approximation with 3 crisp stone crowns
    place(0.15, -0.22, 0.22, y1 + 0.06, y1 + 0.42, frame_mat, UV_TRIM)
    place(0.14, -hw - 0.12, -0.22, y1 + 0.04, y1 + 0.28, frame_mat, UV_TRIM)
    place(0.14, 0.22, hw + 0.12, y1 + 0.04, y1 + 0.28, frame_mat, UV_TRIM)
    if pediment:
        place(0.20, -hw - 0.34, hw + 0.34, y1 + 0.48, y1 + 0.62, frame_mat, UV_TRIM)


def _add_stepped_pyramid_roof(
    scene,
    cx: float,
    cz: float,
    half_l: float,
    half_w: float,
    y_eave: float,
    y_ridge: float,
    yaw_rad: float,
    mat: str,
    uv_scale: float = 2.6,
    overhang: float = 0.45,
) -> None:
    """Four-slope hipped roof with eave overhang and ridge crest."""
    c = math.cos(yaw_rad)
    s = math.sin(yaw_rad)

    def pt(lx: float, lz: float, y: float) -> tuple[float, float, float]:
        return (cx + c * lx - s * lz, y, cz + s * lx + c * lz)

    hl = half_l + overhang
    hw = half_w + overhang
    # Eave corners
    nw = pt(-hl, -hw, y_eave)
    ne = pt(hl, -hw, y_eave)
    se = pt(hl, hw, y_eave)
    sw = pt(-hl, hw, y_eave)
    # Ridge endpoints along local X
    rl = max(0.15, hl - hw * 0.85)
    rnw = pt(-rl, 0.0, y_ridge)
    rne = pt(rl, 0.0, y_ridge)
    # North & South slopes (trapezoids)
    _add_quad_custom(scene, sw, se, rne, rnw, mat, uv_scale=uv_scale, force_up=True)
    _add_quad_custom(scene, ne, nw, rnw, rne, mat, uv_scale=uv_scale, force_up=True)
    # West & East hip triangles with explicit meter-scaled planar UVs (prevents dark (0,0) tile corner sampling)
    rh = max(0.5, y_ridge - y_eave)
    hip_uvs = [(0.0, 0.0), (hw / max(0.5, uv_scale), rh / max(0.5, uv_scale)), (2.0 * hw / max(0.5, uv_scale), 0.0)]
    scene.mesh.add_poly_world([_loc(scene, *sw), _loc(scene, *rnw), _loc(scene, *nw)], mat, uvs=hip_uvs)
    scene.mesh.add_poly_world([_loc(scene, *ne), _loc(scene, *rne), _loc(scene, *se)], mat, uvs=hip_uvs)
    # Eave soffit underside
    _add_quad_custom(scene, nw, ne, se, sw, "BernSandstoneTrim", uv_scale=UV_TRIM)


def _add_gable_pediment(
    scene,
    cx: float,
    cz: float,
    y_base: float,
    span: float,
    height: float,
    thickness: float,
    yaw_rad: float,
    mat_face: str = "BernSandstoneTrim",
    mat_recess: str = "BernPlasterCream",
) -> None:
    """Triangular Corinthian/Baroque pediment facade element oriented along yaw_rad."""
    ux, uz = math.cos(yaw_rad), math.sin(yaw_rad)
    px, pz = -uz, ux
    hw = span * 0.5
    ht = thickness * 0.5

    def p(u: float, off: float, y: float) -> tuple[float, float, float]:
        return (cx + ux * u - px * off, y, cz + uz * u - pz * off)

    # Outer front and back triangular faces
    f_l = p(-hw, ht, y_base)
    f_r = p(hw, ht, y_base)
    f_t = p(0.0, ht, y_base + height)
    b_l = p(-hw, -ht, y_base)
    b_r = p(hw, -ht, y_base)
    b_t = p(0.0, -ht, y_base + height)
    scene.mesh.add_poly_world([_loc(scene, *f_l), _loc(scene, *f_r), _loc(scene, *f_t)], mat_face)
    scene.mesh.add_poly_world([_loc(scene, *b_r), _loc(scene, *b_l), _loc(scene, *b_t)], mat_face)
    # Inset tympanum triangle slightly proud on front face
    inset = 0.72
    iw = hw * inset
    ih = height * inset
    t_l = p(-iw, ht + 0.08, y_base + 0.18)
    t_r = p(iw, ht + 0.08, y_base + 0.18)
    t_t = p(0.0, ht + 0.08, y_base + 0.18 + ih)
    scene.mesh.add_poly_world([_loc(scene, *t_l), _loc(scene, *t_r), _loc(scene, *t_t)], mat_recess)
    # Sloped stone cornice roof lips (left & right)
    ov = 0.45
    _add_quad_custom(
        scene,
        p(-hw - ov, ht + 0.32, y_base - 0.08),
        p(0.0, ht + 0.32, y_base + height + 0.16),
        p(0.0, -ht - 0.32, y_base + height + 0.16),
        p(-hw - ov, -ht - 0.32, y_base - 0.08),
        mat_face,
        uv_scale=UV_TRIM,
        force_up=True,
    )
    _add_quad_custom(
        scene,
        p(0.0, ht + 0.32, y_base + height + 0.16),
        p(hw + ov, ht + 0.32, y_base - 0.08),
        p(hw + ov, -ht - 0.32, y_base - 0.08),
        p(0.0, -ht - 0.32, y_base + height + 0.16),
        mat_face,
        uv_scale=UV_TRIM,
        force_up=True,
    )
    # Corner acroteria blocks & apex finial
    for sx in (-1.0, 1.0):
        _add_oriented_box(scene, p(sx * hw, ht + 0.1, y_base + 0.35)[0], p(sx * hw, ht + 0.1, y_base + 0.35)[2],
                          y_base, y_base + 0.75, 0.55, 0.55, yaw_rad, mat_face, UV_TRIM)
    apex = p(0.0, ht + 0.1, y_base + height + 0.45)
    _add_cylinder(scene, apex[0], apex[2], y_base + height, y_base + height + 1.25, 0.38, 0.26, 8, mat_face, UV_TRIM)
    _add_cylinder(scene, apex[0], apex[2], y_base + height + 1.25, y_base + height + 1.95, 0.18, 0.08, 8, "BernGoldAccent", 1.2)


def _register_clipped_mask(scene, x0: float, z0: float, x1: float, z1: float) -> None:
    sx0, sz0, sx1, sz1 = SECTOR_BBOX
    mx0 = max(sx0 + 0.15, min(x0, x1) - 0.25)
    mx1 = min(sx1 - 0.15, max(x0, x1) + 0.25)
    mz0 = max(sz0 + 0.15, min(z0, z1) - 0.25)
    mz1 = min(sz1 - 0.15, max(z0, z1) + 0.25)
    if mx1 > mx0 + 0.5 and mz1 > mz0 + 0.5:
        scene.masks.append({
            "minX": round(mx0, 2),
            "maxX": round(mx1, 2),
            "minZ": round(mz0, 2),
            "maxZ": round(mz1, 2),
        })


# ---------------------------------------------------------------------------
# 1. Heiliggeistkirche (Spitalgasse 44, id 2245881, tower = 59.0 m)
# ---------------------------------------------------------------------------
def _build_heiliggeistkirche(scene) -> None:
    """Swiss Baroque sandstone church with Corinthian pedimented front & 59 m copper-domed belfry."""
    # Exact GT footprint center (-146657.54, 477433.83), bbox [-146674.8, 477407.8, -146641.8, 477453.3]
    yaw = math.radians(-18.0)  # NNE nave orientation along Spitalgasse / Bahnhofplatz corner
    cx_nave, cz_nave = -146660.8, 477424.5
    nave_len, nave_w = 31.5, 16.4
    y_g_list = [
        scene.ground_y(cx_nave, cz_nave),
        scene.ground_y(-146668.0, 477414.0),
        scene.ground_y(-146652.0, 477434.0),
    ]
    y_base = sum(y_g_list) / len(y_g_list)
    y_min = min(y_g_list)
    y_skirt = y_min - 1.8

    # B. Buried plinth skirt & grand sandstone nave walls
    _add_oriented_box(scene, cx_nave, cz_nave, y_skirt, y_base + 1.4, nave_len + 0.5, nave_w + 0.5, yaw,
                      "BernSandstoneDark", UV_STONE, cap_top=True)
    y_eave = y_base + 21.0
    _add_oriented_box(scene, cx_nave, cz_nave, y_base + 1.4, y_eave, nave_len, nave_w, yaw,
                      "bern_sandstone_warm", UV_STONE, cap_top=True)

    # Horizontal sandstone string courses & cornice
    for y_band, w_ext, h_band, mat in [
        (y_base + 6.2, 0.35, 0.45, "BernSandstoneTrim"),
        (y_base + 14.8, 0.32, 0.42, "BernSandstoneTrim"),
        (y_eave - 0.55, 0.65, 0.75, "BernSandstoneTrim"),
    ]:
        _add_oriented_box(scene, cx_nave, cz_nave, y_band, y_band + h_band, nave_len + w_ext, nave_w + w_ext,
                          yaw, mat, UV_TRIM, cap_top=True)

    # Side pilasters along nave flanks
    c, s = math.cos(yaw), math.sin(yaw)
    for side in (-1.0, 1.0):
        for frac in (-0.40, -0.20, 0.0, 0.20, 0.40):
            lx = frac * nave_len
            lz = side * (nave_w * 0.5 + 0.22)
            px = cx_nave + c * lx - s * lz
            pz = cz_nave + s * lx + c * lz
            _add_oriented_box(scene, px, pz, y_base + 1.5, y_eave - 0.6, 1.05, 0.42, yaw,
                              "BernSandstoneTrim", UV_TRIM, cap_top=False)

    # Tall Baroque arched windows on both nave flanks (two tiers)
    for side in (-1.0, 1.0):
        wall_nx, wall_nz = s * side, -c * side
        for frac in (-0.32, -0.16, 0.0, 0.16, 0.32):
            lx = frac * nave_len
            lz = side * (nave_w * 0.5 + 0.08)
            wx = cx_nave + c * lx - s * lz
            wz = cz_nave + s * lx + c * lz
            _add_baroque_window(scene, wx, wz, y_base + 3.2, y_base + 10.2, 2.25, yaw + side * math.pi * 0.5,
                                pediment=False)
            if abs(frac) <= 0.18:
                _add_baroque_window(scene, wx, wz, y_base + 12.0, y_base + 18.4, 2.05, yaw + side * math.pi * 0.5,
                                    pediment=True)

    # C. Steep Baroque hipped clay roof over nave
    _add_stepped_pyramid_roof(scene, cx_nave, cz_nave, nave_len * 0.5, nave_w * 0.5, y_eave, y_base + 29.8,
                              yaw, "bern_roof_clay", uv_scale=2.8, overhang=0.55)
    # Transverse choir/sanctuary apse volume toward NE end
    apse_dx = c * (nave_len * 0.46)
    apse_dz = s * (nave_len * 0.46)
    _add_oriented_box(scene, cx_nave + apse_dx, cz_nave + apse_dz, y_skirt, y_base + 18.2, 5.8, 13.0, yaw,
                      "bern_sandstone_warm", UV_STONE, cap_top=True)
    _add_stepped_pyramid_roof(scene, cx_nave + apse_dx, cz_nave + apse_dz, 2.9, 6.5, y_base + 18.2, y_base + 25.4,
                              yaw, "bern_roof_clay", uv_scale=2.6, overhang=0.4)

    # D. Corinthian pedimented Baroque front facade at SW/Bahnhofplatz end of nave
    front_dist = nave_len * 0.5 + 0.35
    # Front normal points along (-c, -s) = SW toward Bahnhofplatz; yaw_front = yaw + pi
    yaw_front = yaw + math.pi
    fcx = cx_nave - c * front_dist
    fcz = cz_nave - s * front_dist
    # Slightly projecting central risalit with paired Corinthian columns/pilasters
    _add_oriented_box(scene, fcx + c * 0.6, fcz + s * 0.6, y_base + 1.0, y_eave + 0.4, 1.6, nave_w * 0.74,
                      yaw, "bern_sandstone_warm", UV_STONE, cap_top=True)
    # Paired giant Corinthian half-columns along front facade
    for lat in (-5.6, -3.5, 3.5, 5.6):
        px = fcx + s * lat - c * 0.35
        pz = fcz - c * lat - s * 0.35
        _add_cylinder(scene, px, pz, y_base + 1.4, y_base + 16.2, 0.62, 0.56, 10, "BernSandstoneTrim", 1.4, cap_top=False)
        _add_cylinder(scene, px, pz, y_base + 16.2, y_base + 17.0, 0.84, 0.78, 10, "BernSandstoneTrim", 1.4, cap_top=True)
        # Corinthian capital block
        _add_oriented_box(scene, px, pz, y_base + 17.0, y_base + 17.55, 1.25, 1.25, yaw, "BernGoldAccent", 1.2, cap_top=True)
    # Grand arched portal & oculus window
    fx_out = fcx - c * 0.48
    fz_out = fcz - s * 0.48
    _add_baroque_window(scene, fx_out, fz_out, y_base + 2.2, y_base + 8.8, 3.4, yaw_front, pediment=True)
    _add_baroque_window(scene, fx_out, fz_out, y_base + 10.6, y_base + 15.8, 2.4, yaw_front, pediment=True)
    _add_cylinder(scene, fx_out - c * 0.12, fz_out - s * 0.12, y_base + 17.4, y_base + 19.4, 1.35, 1.35, 12,
                  "BernGlassModern", UV_GLASS, cap_top=True)
    # Grand triangular Corinthian pediment crowning the front facade (spanning ACROSS front facade = yaw + pi/2)
    _add_gable_pediment(scene, fcx - c * 0.25, fcz - s * 0.25, y_eave + 0.15, nave_w + 1.2, 4.6, 1.8,
                        yaw + math.pi * 0.5, "BernSandstoneTrim", "BernPlasterCream")

    # E. Soaring multi-tier Baroque Belfry Tower reaching exact 59.0 m above y_base
    # Positioned at front-east corner of Heiliggeistkirche footprint (-146656.2, 477439.2)
    tcx, tcz = -146656.2, 477439.2
    y_tower_base = scene.ground_y(tcx, tcz)
    y_top = y_tower_base + 59.0
    y_sk_t = min(y_tower_base, y_min) - 1.8

    # Tier 1: Monumental sandstone tower shaft (0 -> 29.5 m)
    _add_box_axis_aligned(scene, tcx - 3.6, tcx + 3.6, tcz - 3.6, tcz + 3.6, y_sk_t, y_tower_base + 29.5,
                          "bern_sandstone_warm", UV_STONE, cap_top=True)
    _add_box_axis_aligned(scene, tcx - 3.85, tcx + 3.85, tcz - 3.85, tcz + 3.85, y_tower_base + 27.8,
                          y_tower_base + 29.6, "BernSandstoneTrim", UV_TRIM, cap_top=True)
    # Corner pilasters & belfry arched windows on all 4 faces
    for side_idx in range(4):
        ang = side_idx * math.pi * 0.5
        nx, nz = math.cos(ang), math.sin(ang)
        tx, tz = -nz, nx
        # Arched belfry openings low & mid
        wx1, wz1 = tcx + nx * 3.68, tcz + nz * 3.68
        _add_baroque_window(scene, wx1, wz1, y_tower_base + 17.5, y_tower_base + 24.5, 2.3, ang, pediment=True)
        _add_baroque_window(scene, wx1, wz1, y_tower_base + 7.2, y_tower_base + 13.4, 1.9, ang, pediment=False)

    # Tier 2: Cantilevered cornice & ornate clock/belfry chamber (29.5 -> 40.5 m)
    _add_box_axis_aligned(scene, tcx - 3.15, tcx + 3.15, tcz - 3.15, tcz + 3.15, y_tower_base + 29.5,
                          y_tower_base + 40.2, "BernSandstoneTrim", UV_TRIM, cap_top=True)
    for side_idx in range(4):
        ang = side_idx * math.pi * 0.5
        nx, nz = math.cos(ang), math.sin(ang)
        cx_face, cz_face = tcx + nx * 3.22, tcz + nz * 3.22
        # Illuminated clock dial (gold & glass)
        _add_oriented_box(scene, cx_face, cz_face, y_tower_base + 34.2, y_tower_base + 37.4, 2.5, 0.24,
                          ang + math.pi * 0.5, "BernGlassModern", UV_GLASS, cap_top=True)
        _add_oriented_box(scene, cx_face + nx * 0.1, cz_face + nz * 0.1, y_tower_base + 35.6, y_tower_base + 36.1,
                          2.2, 0.12, ang + math.pi * 0.5, "BernGoldAccent", 1.0, cap_top=False)
        # Louvered belfry opening above clock (37.8 -> 39.7 m)
        _add_baroque_window(scene, cx_face + nx * 0.05, cz_face + nz * 0.05, y_tower_base + 37.8,
                            y_tower_base + 39.6, 1.65, ang, pediment=False)

    # Tier 3: Upper octagonal Baroque turret drum (40.2 -> 44.4 m)
    _add_cylinder(scene, tcx, tcz, y_tower_base + 40.2, y_tower_base + 40.9, 3.45, 3.45, 8, "BernSandstoneTrim", UV_TRIM,
                  cap_top=True)
    _add_cylinder(scene, tcx, tcz, y_tower_base + 40.9, y_tower_base + 44.4, 2.65, 2.55, 8, "bern_sandstone_warm", UV_STONE,
                  cap_top=True)
    _add_cylinder(scene, tcx, tcz, y_tower_base + 44.4, y_tower_base + 45.0, 2.95, 2.95, 8, "BernSandstoneTrim", UV_TRIM,
                  cap_top=True)
    # Slender drum colonnade pilasters
    for k in range(8):
        a = k * math.pi * 0.25 + math.pi / 8.0
        px, pz = tcx + math.cos(a) * 2.78, tcz + math.sin(a) * 2.78
        _add_cylinder(scene, px, pz, y_tower_base + 40.95, y_tower_base + 44.35, 0.22, 0.20, 6, "BernSandstoneTrim",
                      UV_TRIM, cap_top=False)

    # Tier 4: Iconic octagonal copper-patina lantern dome (45.0 -> 52.8 m)
    _add_cylinder(scene, tcx, tcz, y_tower_base + 45.0, y_tower_base + 48.0, 2.85, 3.15, 8, "BernCopperPatina", 1.8,
                  cap_top=False)
    _add_cylinder(scene, tcx, tcz, y_tower_base + 48.0, y_tower_base + 50.6, 3.15, 2.05, 8, "BernCopperPatina", 1.8,
                  cap_top=False)
    _add_cylinder(scene, tcx, tcz, y_tower_base + 50.6, y_tower_base + 52.8, 2.05, 0.45, 8, "BernCopperPatina", 1.8,
                  cap_top=True)
    # Copper rib crests along octagonal dome edges
    for k in range(8):
        a = k * math.pi * 0.25
        rx, rz = math.cos(a), math.sin(a)
        for r0, y0, r1, y1 in [(2.9, 45.05, 3.2, 48.0), (3.2, 48.0, 2.1, 50.6)]:
            _add_quad_custom(
                scene,
                (tcx + rx * r0 - rz * 0.14, y_tower_base + y0, tcz + rz * r0 + rx * 0.14),
                (tcx + rx * r0 + rz * 0.14, y_tower_base + y0, tcz + rz * r0 - rx * 0.14),
                (tcx + rx * r1 + rz * 0.12, y_tower_base + y1, tcz + rz * r1 - rx * 0.12),
                (tcx + rx * r1 - rz * 0.12, y_tower_base + y1, tcz + rz * r1 + rx * 0.12),
                "BernCopperPatina",
                uv_scale=1.4,
            )

    # Tier 5: Upper lantern lantern cupola & gilded finial reaching EXACT 59.0 m!
    _add_cylinder(scene, tcx, tcz, y_tower_base + 52.6, y_tower_base + 55.4, 1.02, 0.95, 8, "BernSandstoneTrim",
                  UV_TRIM, cap_top=False)
    _add_cylinder(scene, tcx, tcz, y_tower_base + 55.4, y_tower_base + 57.0, 1.18, 0.18, 8, "BernCopperPatina", 1.6,
                  cap_top=True)
    # Gilded orb & cross finial topping out at 59.0 m
    _add_cylinder(scene, tcx, tcz, y_tower_base + 57.0, y_tower_base + 57.6, 0.32, 0.36, 8, "BernGoldAccent", 1.0,
                  cap_top=True)
    _add_cylinder(scene, tcx, tcz, y_tower_base + 57.6, y_top, 0.10, 0.04, 6, "BernGoldAccent", 1.0, cap_top=True)
    _add_box_axis_aligned(scene, tcx - 0.42, tcx + 0.42, tcz - 0.06, tcz + 0.06, y_tower_base + 57.95,
                          y_tower_base + 58.08, "BernGoldAccent", 1.0, cap_top=True)

    # Tight floor mask for Heiliggeistkirche + tower inside BN-003 bbox
    _register_clipped_mask(scene, -146675.0, 477407.5, -146641.5, 477453.5)


# ---------------------------------------------------------------------------
# 2. Bahnhofplatz Iconic Glass Baldachin Canopy (hovering +7.5m .. +9.5m)
# ---------------------------------------------------------------------------
def _find_non_asphalt_col(scene, x: float, z: float, dx: float = 0.0, dz: float = 0.0) -> tuple[float, float]:
    """Nudge a column base slightly off road asphalt/tramway onto adjacent plaza sidewalk."""
    if not scene.is_asphalt(x, z):
        return x, z
    for step in (1.2, 2.2, 3.2, 4.5, 6.0):
        for sx, sz in ((dz, -dx), (-dz, dx), (dx, dz), (-dx, -dz)):
            norm = math.hypot(sx, sz) or 1.0
            cand_x = x + (sx / norm) * step
            cand_z = z + (sz / norm) * step
            if not scene.is_asphalt(cand_x, cand_z):
                return cand_x, cand_z
    return x, z


def _build_bahnhofplatz_baldachin(scene) -> None:
    """Iconic sweeping steel-and-glass wave canopy hovering over Bahnhofplatz (+7.5m..+9.5m).

    Supported on slender twin steel columns strictly OFF road asphalt; deliberately emits
    ZERO collision boxes so trams and vehicular traffic pass unobstructed beneath.
    """
    # Sweep along Bahnhofplatz north-south arc between Bahnhofplatz 2 and Spitalgasse/Bubenbergplatz
    # Centerline runs from (-146724, 477438) through (-146716, 477455) to (-146708, 477472).
    y_ground = scene.ground_y(-146716.5, 477455.5)
    n_seg = 14
    half_span = 11.8  # canopy width ~23.6 m across plaza
    pts_center = []
    half_widths = []
    for i in range(n_seg + 1):
        t = i / n_seg
        # Gentle S-wave spine curve
        xc = -146728.5 + 22.5 * t + 3.2 * math.sin(t * math.pi)
        zc = 477437.0 + 34.0 * t
        # Organic teardrop/oval width profile (broad in middle, tapered at ends)
        w = half_span * (0.42 + 0.58 * math.sin(t * math.pi) ** 0.65)
        pts_center.append((xc, zc))
        half_widths.append(w)

    # Compute smooth horizontal & vertical wave height (+7.5m at edges -> +9.5m at crown)
    left_edge = []
    right_edge = []
    crown_pts = []
    for i, (xc, zc) in enumerate(pts_center):
        t = i / n_seg
        # Tangent
        if i == 0:
            tx, tz = pts_center[1][0] - xc, pts_center[1][1] - zc
        elif i == n_seg:
            tx, tz = xc - pts_center[i - 1][0], zc - pts_center[i - 1][1]
        else:
            tx, tz = pts_center[i + 1][0] - pts_center[i - 1][0], pts_center[i + 1][1] - pts_center[i - 1][1]
        tl = math.hypot(tx, tz) or 1.0
        tx, tz = tx / tl, tz / tl
        nx, nz = -tz, tx
        hw = half_widths[i]
        # Sweeping architectural wave profile along length & across width
        y_crown = y_ground + 9.5 * (0.88 + 0.12 * math.sin(t * math.pi * 1.2))
        y_edge = y_ground + 7.5 + 0.35 * math.sin(t * math.pi)
        left_edge.append((xc - nx * hw, y_edge, zc - nz * hw))
        right_edge.append((xc + nx * hw, y_edge, zc + nz * hw))
        crown_pts.append((xc, y_crown, zc))

    # Build curved glass panels on both halves of the wave canopy
    for i in range(n_seg):
        # Left half roof panel (BernGlassModern)
        _add_quad_custom(
            scene,
            left_edge[i],
            crown_pts[i],
            crown_pts[i + 1],
            left_edge[i + 1],
            "BernGlassModern",
            uv_scale=UV_GLASS,
            force_up=True,
        )
        # Right half roof panel
        _add_quad_custom(
            scene,
            crown_pts[i],
            right_edge[i],
            right_edge[i + 1],
            crown_pts[i + 1],
            "BernGlassModern",
            uv_scale=UV_GLASS,
            force_up=True,
        )
        # Underside shadow backing panels (facing down) for solid appearance from street level
        _add_quad_custom(
            scene,
            (left_edge[i + 1][0], left_edge[i + 1][1] - 0.14, left_edge[i + 1][2]),
            (crown_pts[i + 1][0], crown_pts[i + 1][1] - 0.14, crown_pts[i + 1][2]),
            (crown_pts[i][0], crown_pts[i][1] - 0.14, crown_pts[i][2]),
            (left_edge[i][0], left_edge[i][1] - 0.14, left_edge[i][2]),
            "BernmobilGrey",
            uv_scale=UV_METAL,
        )
        # Structural curved-steel ribs at every second segment (BernSteelBridge / BernmobilGrey)
        if i % 2 == 0:
            # Spine arch rib
            _add_quad_custom(
                scene,
                (left_edge[i][0], left_edge[i][1] + 0.06, left_edge[i][2]),
                (crown_pts[i][0], crown_pts[i][1] + 0.14, crown_pts[i][2]),
                (crown_pts[i][0], crown_pts[i][1] + 0.34, crown_pts[i][2]),
                (left_edge[i][0], left_edge[i][1] + 0.26, left_edge[i][2]),
                "BernmobilGrey",
                uv_scale=UV_METAL,
            )
            _add_quad_custom(
                scene,
                (crown_pts[i][0], crown_pts[i][1] + 0.14, crown_pts[i][2]),
                (right_edge[i][0], right_edge[i][1] + 0.06, right_edge[i][2]),
                (right_edge[i][0], right_edge[i][1] + 0.26, right_edge[i][2]),
                (crown_pts[i][0], crown_pts[i][1] + 0.34, crown_pts[i][2]),
                "BernmobilGrey",
                uv_scale=UV_METAL,
            )
        # Perimeter dual-edge steel fascia curves along left & right rims
        _add_quad_custom(
            scene,
            (left_edge[i][0], left_edge[i][1] - 0.38, left_edge[i][2]),
            (left_edge[i + 1][0], left_edge[i + 1][1] - 0.38, left_edge[i + 1][2]),
            (left_edge[i + 1][0], left_edge[i + 1][1] + 0.22, left_edge[i + 1][2]),
            (left_edge[i][0], left_edge[i][1] + 0.22, left_edge[i][2]),
            "BernmobilGrey",
            uv_scale=UV_METAL,
        )
        _add_quad_custom(
            scene,
            (right_edge[i][0], right_edge[i][1] - 0.38, right_edge[i][2]),
            (right_edge[i][0], right_edge[i][1] + 0.22, right_edge[i][2]),
            (right_edge[i + 1][0], right_edge[i + 1][1] + 0.22, right_edge[i + 1][2]),
            (right_edge[i + 1][0], right_edge[i + 1][1] - 0.38, right_edge[i + 1][2]),
            "BernmobilGrey",
            uv_scale=UV_METAL,
        )

    # Longitudinal spine steel girder & secondary purlins
    for i in range(n_seg):
        p0, p1 = crown_pts[i], crown_pts[i + 1]
        _add_quad_custom(
            scene,
            (p0[0], p0[1] - 0.30, p0[2]),
            (p1[0], p1[1] - 0.30, p1[2]),
            (p1[0], p1[1] + 0.24, p1[2]),
            (p0[0], p0[1] + 0.24, p0[2]),
            "BernSteelBridge",
            uv_scale=UV_METAL,
        )

    # Slender twin steel support columns strictly OFF road asphalt (NO collision boxes!)
    # Placed at 3 interior spine stations + tapered end piers on sidewalk/plaza islands.
    col_stations = [2, 6, 10, 12]
    for idx in col_stations:
        xc, yc, zc = crown_pts[idx]
        t = idx / n_seg
        tx = pts_center[min(n_seg, idx + 1)][0] - pts_center[max(0, idx - 1)][0]
        tz = pts_center[min(n_seg, idx + 1)][1] - pts_center[max(0, idx - 1)][1]
        tl = math.hypot(tx, tz) or 1.0
        nx, nz = -tz / tl, tx / tl
        # Check twin column offsets of +/- 2.6m along normal so both feet sit off asphalt
        for sign in (-1.0, 1.0):
            raw_x = xc + nx * sign * 2.6
            raw_z = zc + nz * sign * 2.6
            fx, fz = _find_non_asphalt_col(scene, raw_x, raw_z, tx / tl, tz / tl)
            # Skip if still on asphalt (protects tram lanes strictly!)
            if scene.is_asphalt(fx, fz):
                continue
            yg = scene.ground_y(fx, fz)
            yt = yc - 0.15
            if yt <= yg + 6.0:
                continue
            # Buried footing plate (-0.5m) + slender twin steel shaft
            _add_cylinder(scene, fx, fz, yg - 0.45, yg + 0.28, 0.42, 0.36, 8, "BernmobilGrey", UV_METAL, cap_top=True)
            _add_cylinder(scene, fx, fz, yg + 0.28, yt, 0.26, 0.20, 8, "BernmobilGrey", UV_METAL, cap_top=False)
            # Inclined steel yoke branching from shaft to spine crown
            _add_oriented_box(
                scene,
                fx + nx * sign * 0.95,
                fz + nz * sign * 0.95,
                yt - 0.45,
                yt + 0.10,
                2.4,
                0.28,
                math.atan2(nz, nx),
                "BernSteelBridge",
                UV_METAL,
                cap_top=True,
            )

    # Mask out the base OSM `building=roof` extrusion of the Bahnhofplatz Baldachin so our bespoke
    # floating curved glass canopy replaces the solid grey OSM slab cleanly above open tram tracks!
    _register_clipped_mask(scene, -146744.0, 477432.0, -146666.0, 477498.0)

    # Deliberately NO scene.collision_boxes and NO ground mask blocking Bahnhofplatz tram/road lanes!


# ---------------------------------------------------------------------------
# 3. Bern Hauptbahnhof Main Facade (Bahnhofplatz 10, id 2241912 & Bahnhofplatz 2, id 1230770)
# ---------------------------------------------------------------------------
def _build_hauptbahnhof_facade(scene) -> None:
    """SBB Bern Hauptbahnhof limestone/glass rhythm with BernmobilRed station accents."""
    # A. Bahnhofplatz 10 (id 2241912): main station facade wing strictly inside BN-003 bbox
    # GT bbox [-146753.96, 477170.78, -146673.94, 477378.59], eave 37.06m, ridge 41.39m
    # Clip north visible block to z >= 477302.5 so footprint stays strictly inside BN-003 (sz0=477250).
    xa, xb = -146742.0, -146682.0
    za, zb = 477306.0, 477374.0
    yg_h = scene.ground_y(0.5 * (xa + xb), 0.5 * (za + zb))
    y_sk = min(scene.ground_y(xa, za), scene.ground_y(xb, zb), yg_h) - 1.8
    y_eave = yg_h + 36.2
    y_parapet = yg_h + 39.2
    y_crest = yg_h + 41.39

    # Main limestone-clad SBB hall volume + buried podium skirt
    _add_box_axis_aligned(scene, xa - 0.6, xb + 0.6, za - 0.6, zb + 0.6, y_sk, yg_h + 6.8,
                          "BernSandstoneDark", UV_STONE, cap_top=True)
    _add_box_axis_aligned(scene, xa, xb, za, zb, yg_h + 6.8, y_eave, "BernPlasterWhite", UV_STONE, cap_top=True)
    _add_box_axis_aligned(scene, xa - 0.25, xb + 0.25, za - 0.25, zb + 0.25, y_eave, y_parapet,
                          "BernSandstoneTrim", UV_TRIM, cap_top=True)
    # Stepped roof pavilion (ridge h = 41.39m)
    _add_box_axis_aligned(scene, xa + 8.0, xb - 8.0, za + 5.0, zb - 5.0, y_parapet, y_crest,
                          "BernRoofFlatGravel", UV_STONE, cap_top=True)

    # SBB modern limestone/glass rhythm along East facade (facing Bahnhofplatz) & North facade
    bay_count = 9
    bay_w = (zb - za - 4.0) / bay_count
    for i in range(bay_count):
        cz_b = za + 2.0 + (i + 0.5) * bay_w
        # East facade (x = xb, facing +X): vertical limestone piers & tall glass curtain bays
        _add_oriented_box(scene, xb + 0.18, cz_b, yg_h + 6.8, y_eave - 1.8, 2.55, 0.32, math.pi * 0.5,
                          "BernGlassModern", UV_GLASS, cap_top=False)
        _add_oriented_box(scene, xb + 0.35, cz_b, yg_h + 7.0, yg_h + 10.2, bay_w - 0.5, 0.42, math.pi * 0.5,
                          "BernmobilRed", UV_TRIM, cap_top=False)
        # West facade (x = xa, facing -X): arched concourse bays
        _add_baroque_window(scene, xa - 0.05, cz_b, yg_h + 8.2, yg_h + 18.5, 2.8, math.pi, pediment=False)
        _add_baroque_window(scene, xa - 0.05, cz_b, yg_h + 23.0, yg_h + 33.8, 2.6, math.pi, pediment=False)
    # Limestone vertical fins on East & West longitudinal facades
    for frac in range(bay_count + 1):
        zf = za + 2.0 + frac * bay_w
        _add_box_axis_aligned(scene, xb + 0.05, xb + 0.65, zf - 0.38, zf + 0.38, yg_h + 6.8, y_eave,
                              "BernSandstoneTrim", UV_TRIM, cap_top=True)
        _add_box_axis_aligned(scene, xa - 0.65, xa - 0.05, zf - 0.38, zf + 0.38, yg_h + 6.8, y_eave,
                              "BernSandstoneTrim", UV_TRIM, cap_top=True)

    # North main portal facade (z = za, facing -Z toward Bahnhofplatz square)
    portal_bays = 6
    pw = (xb - xa - 6.0) / portal_bays
    for i in range(portal_bays):
        cx_p = xa + 3.0 + (i + 0.5) * pw
        _add_oriented_box(scene, cx_p, za - 0.18, yg_h + 7.2, yg_h + 26.0, pw - 1.8, 0.30, 0.0,
                          "BernGlassModern", UV_GLASS, cap_top=False)
        _add_oriented_box(scene, cx_p, za - 0.36, yg_h + 18.2, yg_h + 21.4, pw - 0.8, 0.38, 0.0,
                          "BernmobilRed", UV_TRIM, cap_top=False)
    # Cantilevered SBB station entrance canopy (BernmobilRed + BernmobilGrey)
    _add_box_axis_aligned(scene, xa + 4.0, xb - 4.0, za - 4.6, za - 0.1, yg_h + 6.5, yg_h + 7.1,
                          "BernmobilRed", UV_TRIM, cap_top=True)
    _add_box_axis_aligned(scene, xa + 4.0, xb - 4.0, za - 4.6, za - 0.1, yg_h + 6.32, yg_h + 6.5,
                          "BernmobilGrey", UV_METAL, cap_top=False)
    for cx_c in (xa + 8.0, xa + 22.0, xb - 22.0, xb - 8.0):
        if not scene.is_asphalt(cx_c, za - 4.1):
            _add_cylinder(scene, cx_c, za - 4.1, yg_h - 0.3, yg_h + 6.4, 0.22, 0.20, 8, "BernmobilGrey", UV_METAL)
    _register_clipped_mask(scene, xa - 1.0, za - 1.0, xb + 1.0, zb + 1.0)

    # B. Bahnhofplatz 2 (id 1230770): SBB main station building flanking the Baldachin
    # GT bbox [-146806.11, 477391.19, -146727.40, 477480.28], cx=-146762.61, cz=477453.44,
    # eave 21.26m, ridge 29.45m.
    x2a, x2b = -146805.0, -146731.5
    z2a, z2b = 477395.0, 477477.0
    yg2 = scene.ground_y(-146766.0, 477436.0)
    y_sk2 = min(scene.ground_y(x2a, z2a), scene.ground_y(x2b, z2b), yg2) - 1.8
    y_e2 = yg2 + 21.26
    y_r2 = yg2 + 29.45

    # Main station block with central glass skylight atrium (visible in SWISSIMAGE aerial)
    _add_box_axis_aligned(scene, x2a, x2b, z2a, z2b, y_sk2, yg2 + 6.5, "BernSandstoneDark", UV_STONE, cap_top=True)
    _add_box_axis_aligned(scene, x2a, x2b, z2a, z2b, yg2 + 6.5, y_e2, "bern_sandstone_warm", UV_STONE, cap_top=True)
    _add_box_axis_aligned(scene, x2a - 0.25, x2b + 0.25, z2a - 0.25, z2b + 0.25, y_e2 - 0.5, y_e2 + 0.35,
                          "BernSandstoneTrim", UV_TRIM, cap_top=True)

    # Perimeter pitched roof ring around recessed central glazed atrium (matching aerial photo!)
    # North & South roof slopes
    _add_box_axis_aligned(scene, x2a + 6.0, x2b - 6.0, z2a + 5.0, z2b - 5.0, y_e2 + 0.35, y_e2 + 3.6,
                          "BernRoofSlate", UV_STONE, cap_top=True)
    # Central glazed atrium skylight (BernGlassModern)
    _add_box_axis_aligned(scene, x2a + 12.0, x2b - 12.0, z2a + 13.0, z2b - 13.0, y_e2 + 2.2, y_e2 + 4.4,
                          "BernGlassModern", UV_GLASS, cap_top=True)
    # Corner/roof pavilions reaching ridge height 29.45m
    _add_box_axis_aligned(scene, x2a + 14.0, x2a + 25.0, z2a + 10.0, z2a + 21.0, y_e2 + 3.6, y_r2,
                          "BernRoofSlate", UV_STONE, cap_top=True)
    _add_box_axis_aligned(scene, x2b - 25.0, x2b - 14.0, z2a + 10.0, z2a + 21.0, y_e2 + 3.6, y_r2,
                          "BernRoofSlate", UV_STONE, cap_top=True)
    _add_box_axis_aligned(scene, x2a + 14.0, x2a + 25.0, z2b - 21.0, z2b - 10.0, y_e2 + 3.6, y_r2,
                          "BernRoofSlate", UV_STONE, cap_top=True)
    _add_box_axis_aligned(scene, x2b - 25.0, x2b - 14.0, z2b - 21.0, z2b - 10.0, y_e2 + 3.6, y_r2,
                          "BernRoofSlate", UV_STONE, cap_top=True)

    # East facade facing Bahnhofplatz & Glass Baldachin (x = x2b): grand SBB glass + red station band
    for i in range(8):
        zf = z2a + 6.0 + i * 9.2
        _add_baroque_window(scene, x2b + 0.06, zf, yg2 + 8.4, yg2 + 16.2, 2.9, 0.0, pediment=False)
        if i % 2 == 0:
            _add_oriented_box(scene, x2b + 0.24, zf, yg2 + 6.8, yg2 + 10.6, 4.6, 0.28, math.pi * 0.5,
                              "BernGlassModern", UV_GLASS, cap_top=False)
    # Iconic BernmobilRed horizontal station fascia band along East & South facades
    _add_box_axis_aligned(scene, x2b - 0.05, x2b + 0.38, z2a + 8.0, z2b - 8.0, yg2 + 5.4, yg2 + 6.6,
                          "BernmobilRed", UV_TRIM, cap_top=True)
    _add_box_axis_aligned(scene, x2a + 8.0, x2b - 8.0, z2b - 0.05, z2b + 0.38, yg2 + 5.4, yg2 + 6.6,
                          "BernmobilRed", UV_TRIM, cap_top=True)
    # West & North/South rhythm windows
    for i in range(7):
        xf = x2a + 8.0 + i * 9.6
        _add_baroque_window(scene, xf, z2b + 0.06, yg2 + 8.4, yg2 + 16.2, 2.6, math.pi * 0.5, pediment=False)
        _add_baroque_window(scene, xf, z2a - 0.06, yg2 + 8.4, yg2 + 16.2, 2.6, -math.pi * 0.5, pediment=False)
    # Station entrance glass vestibules facing Baldachin
    for zv in (477418.0, 477450.0):
        _add_box_axis_aligned(scene, x2b, x2b + 2.4, zv - 4.2, zv + 4.2, yg2 + 0.1, yg2 + 5.6,
                              "BernGlassModern", UV_GLASS, cap_top=True)
        _add_box_axis_aligned(scene, x2b, x2b + 2.6, zv - 4.3, zv + 4.3, yg2 + 5.6, yg2 + 6.1,
                              "BernmobilGrey", UV_METAL, cap_top=True)
    _register_clipped_mask(scene, x2a - 0.8, z2a - 0.8, x2b + 2.6, z2b + 0.8)


# ---------------------------------------------------------------------------
# 4. Loeb Department Store (Spitalgasse 47, id 2245882 & Bubenbergplatz 11, id 2242428)
# ---------------------------------------------------------------------------
def _build_loeb_store(scene) -> None:
    """Bespoke Loeb Department Store on Spitalgasse 47 and Bubenbergplatz 11."""
    # A. Spitalgasse 47 / 49 / 51 / 57 (id 2245882)
    # GT bbox [-146658.35, 477456.50, -146594.63, 477503.19], cx=-146607.53, cz=477478.55, eave 26.41, ridge 27.94
    yaw = math.radians(-12.0)
    cx, cz = -146625.5, 477479.0
    length, width = 52.0, 21.0
    yg = scene.ground_y(cx, cz)
    y_sk = min(scene.ground_y(-146652.0, 477470.0), scene.ground_y(-146600.0, 477495.0), yg) - 1.8
    y_arc = yg + 4.6
    y_eave = yg + 24.8
    y_ridge = yg + 27.94

    # Buried foundation & ground-floor sandstone arcades podium
    _add_oriented_box(scene, cx, cz, y_sk, yg + 1.2, length + 0.4, width + 0.4, yaw, "BernSandstoneDark", UV_STONE)
    _add_oriented_box(scene, cx, cz, yg + 1.2, y_arc, length, width, yaw, "bern_sandstone_warm", UV_STONE)

    # Recessed arcade piers + glass department-store showcase vitrines along Spitalgasse front
    c, s = math.cos(yaw), math.sin(yaw)
    n_bays = 10
    bay_len = (length - 4.0) / n_bays
    for i in range(n_bays + 1):
        lx = -0.5 * (length - 4.0) + i * bay_len
        for side in (-1.0, 1.0):
            lz = side * (width * 0.5 + 0.12)
            px = cx + c * lx - s * lz
            pz = cz + s * lx + c * lz
            _add_oriented_box(scene, px, pz, yg + 0.6, y_arc, 1.15, 0.65, yaw, "BernSandstoneTrim", UV_TRIM)
        if i < n_bays:
            # Glass showcase vitrine between arcade piers
            for side in (-1.0, 1.0):
                lx_m = lx + 0.5 * bay_len
                lz = side * (width * 0.5 + 0.02)
                px = cx + c * lx_m - s * lz
                pz = cz + s * lx_m + c * lz
                _add_oriented_box(scene, px, pz, yg + 1.1, y_arc - 0.5, bay_len - 1.6, 0.24, yaw,
                                  "BernGlassModern", UV_GLASS, cap_top=False)

    # Upper commercial stone facade stories (y_arc -> y_eave) with continuous glazing & stone lintels
    _add_oriented_box(scene, cx, cz, y_arc, y_eave, length - 0.3, width - 0.3, yaw, "BernSandstoneTrim", UV_STONE)
    # Corner stone quoins & ribbon-window commercial bands
    for frac in (-0.42, -0.28, -0.14, 0.0, 0.14, 0.28, 0.42):
        lx = frac * length
        for y0, y1 in [(yg + 6.2, yg + 10.4), (yg + 12.4, yg + 16.4), (yg + 18.2, yg + 21.8)]:
            for side in (-1.0, 1.0):
                lz = side * (width * 0.5 - 0.02)
                px = cx + c * lx - s * lz
                pz = cz + s * lx + c * lz
                _add_oriented_box(scene, px, pz, y0, y1, 4.8, 0.24, yaw, "BernGlassModern", UV_GLASS, cap_top=False)
    # Loeb red signage fascia band above street arcade
    _add_oriented_box(scene, cx, cz, y_arc - 0.15, y_arc + 0.62, length + 0.55, width + 0.55, yaw,
                      "BernmobilRed", UV_TRIM, cap_top=True)
    # Steep hipped clay roof (ridge 27.94m)
    _add_stepped_pyramid_roof(scene, cx, cz, length * 0.5 - 0.2, width * 0.5 - 0.2, y_eave, y_ridge, yaw,
                              "bern_roof_clay", uv_scale=2.8, overhang=0.55)
    _register_clipped_mask(scene, -146658.5, 477456.0, -146594.5, 477503.5)

    # B. Bubenbergplatz 11 (Loeb Bubenbergplatz corner wing, id 2242428)
    # GT bbox [-146779.47, 477515.67, -146746.09, 477554.97], cx=-146764.12, cz=477534.21,
    # eave 25.18m, ridge 30.05m
    cx2, cz2 = -146764.0, 477534.5
    len2, wid2 = 31.0, 34.0
    yg2 = scene.ground_y(cx2, cz2)
    y_sk2 = min(scene.ground_y(-146774.0, 477522.0), scene.ground_y(-146754.0, 477548.0), yg2) - 1.8
    y_e2 = yg2 + 25.18
    y_r2 = yg2 + 30.05

    _add_oriented_box(scene, cx2, cz2, y_sk2, yg2 + 1.2, len2 + 0.4, wid2 + 0.4, 0.0, "BernSandstoneDark", UV_STONE)
    _add_oriented_box(scene, cx2, cz2, yg2 + 1.2, yg2 + 4.5, len2, wid2, 0.0, "bern_sandstone_warm", UV_STONE)
    _add_oriented_box(scene, cx2, cz2, yg2 + 4.5, y_e2, len2 - 0.3, wid2 - 0.3, 0.0, "BernSandstoneTrim", UV_STONE)
    # Bubenbergplatz West & South facades (facing the tram square)
    for i in range(6):
        zf = cz2 - wid2 * 0.5 + 3.2 + i * 5.5
        _add_baroque_window(scene, cx2 - len2 * 0.5 - 0.05, zf, yg2 + 6.8, yg2 + 12.2, 2.4, math.pi, pediment=False)
        _add_baroque_window(scene, cx2 - len2 * 0.5 - 0.05, zf, yg2 + 14.6, yg2 + 20.6, 2.4, math.pi, pediment=False)
    for i in range(5):
        xf = cx2 - len2 * 0.5 + 3.5 + i * 5.8
        _add_baroque_window(scene, xf, cz2 + wid2 * 0.5 + 0.05, yg2 + 6.8, yg2 + 12.2, 2.4, math.pi * 0.5,
                            pediment=False)
        _add_baroque_window(scene, xf, cz2 + wid2 * 0.5 + 0.05, yg2 + 14.6, yg2 + 20.6, 2.4, math.pi * 0.5,
                            pediment=False)
    # Modern Loeb red accent canopy band facing Bubenbergplatz
    _add_oriented_box(scene, cx2 - len2 * 0.5 - 0.2, cz2, yg2 + 4.5, yg2 + 5.35, 0.75, wid2 + 0.5, 0.0,
                      "BernmobilRed", UV_TRIM, cap_top=True)
    _add_stepped_pyramid_roof(scene, cx2, cz2, len2 * 0.5 - 0.2, wid2 * 0.5 - 0.2, y_e2, y_r2, 0.0,
                              "bern_roof_clay", uv_scale=2.8, overhang=0.55)
    _register_clipped_mask(scene, cx2 - len2 * 0.5 - 0.5, cz2 - wid2 * 0.5 - 0.5,
                           cx2 + len2 * 0.5 + 0.5, cz2 + wid2 * 0.5 + 0.5)


def build_bn003_hero(max_trees: int = 140) -> dict:
    """Build and export `bn003_hero` GLB, then assemble the rest of Sector BN-003."""
    import build_bern_sector_generic as gen

    sec_meta = json.loads((BASE / "metadata" / "bern_sectors.json").read_text(encoding="utf-8"))
    sec = next(s for s in sec_meta["sectors"] if s["id"] == SECTOR_ID)
    bbox = [float(v) for v in sec["bbox"]]
    anchor_xz = (float(sec["anchor_xz"][0]), float(sec["anchor_xz"][1]))

    tiles = bern_kit.tiles_for_bbox(bbox, pad=140.0)
    if not tiles:
        raise RuntimeError(f"No ch-bern FSB tiles found for {SECTOR_ID} bbox={bbox}")

    sec_cx, sec_cz = anchor_xz
    shared_fsb = bern_kit.fsb_utils.FSBSurfaceSampler(
        tiles,
        sec_cx,
        sec_cz,
        roi=(bbox[0] - 140.0, bbox[2] + 140.0, bbox[1] - 140.0, bbox[3] + 140.0),
        cell_size=4.0,
    )

    from mapkit.core import MapScene, MaterialBank, MeshAccumulator

    scene = MapScene.__new__(MapScene)
    scene.name = BLOCK_ID
    scene.tiles = list(tiles)
    scene.anchor_x = float(anchor_xz[0])
    scene.anchor_z = float(anchor_xz[1])
    scene.radius = 700.0
    scene.mask_bounds = None
    scene.cell_size = 4.0
    scene.fsb = shared_fsb
    scene.anchor_y = float(shared_fsb.hgt_at(scene.anchor_x, scene.anchor_z))
    scene.mat_bank = MaterialBank()
    scene.mesh = MeshAccumulator(uv_meters=2.0)
    scene.collision_boxes = []
    scene.masks = []
    scene.tree_instances = []
    scene.lamp_positions = []
    scene.curb_profiles = []
    scene.prop_anchors = []
    scene.parking_surfaces = []
    scene.roundabouts = []
    scene.building_records = []

    bern_kit.register_bern_materials(scene)

    # Assemble all bespoke BN-003 hero landmarks
    _build_heiliggeistkirche(scene)
    _build_bahnhofplatz_baldachin(scene)
    _build_hauptbahnhof_facade(scene)
    _build_loeb_store(scene)

    show_name = "Bahnhofplatz Baldachin, Heiliggeistkirche 59m, Bern Hauptbahnhof & Loeb"
    hero_entry = bern_kit.export_bern_scene_glb(
        scene,
        block_id=BLOCK_ID,
        sector_id=SECTOR_ID,
        display_name=show_name,
        sector_bbox=bbox,
        max_mib=3.45,
        radius=700.0,
    )

    # Build remaining sub-blocks, furniture, and native trees for BN-003
    return gen.build_sector(
        SECTOR_ID,
        exclude_building_ids=HERO_IDS,
        extra_entries=[hero_entry],
        with_windows=True,
        max_trees=max_trees,
        register=True,
    )


def main() -> None:
    parser = argparse.ArgumentParser(description="Build bespoke hero GLB and full sector BN-003")
    parser.add_argument("--max-trees", type=int, default=140, help="Maximum native DriveSim trees to instantiate")
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    args = parser.parse_args(argv)
    build_bn003_hero(max_trees=args.max_trees)


if __name__ == "__main__":
    main()
