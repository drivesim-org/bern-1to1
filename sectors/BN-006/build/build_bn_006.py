#!/usr/bin/env python3
"""Bespoke 1:1 hero architecture builder for Bern Sector BN-006 (Kirchenfeldbruecke,
Bernisches Historisches Museum 52m Swiss castle, Kunsthalle Bern, Weltpostdenkmal /
UPU Monument, and Dalmazibruecke stone arch bridge)."""

from __future__ import annotations

import argparse
import math
import sys
from pathlib import Path

BASE = Path("/home/user/.gemini/antigravity/scratch/drivesim-bern-1to1")
SECTORS_DIR = BASE / "sectors"

if str(BASE / "scripts") not in sys.path:
    sys.path.insert(0, str(BASE / "scripts"))

import bern_kit  # noqa: E402
import bern_furniture_ch as furn  # noqa: E402
import build_bern_sector_generic as generic  # noqa: E402
from mapkit import MapScene  # noqa: E402

# Replaced Stadt Bern LoD2.2 building IDs for bespoke 1:1 hero landmarks:
#   2243518   -> Bernisches Historisches Museum / Einstein Museum (Helvetiaplatz 5, 52m castle)
#   504012256 -> Kunsthalle Bern pavilion (Helvetiastrasse 1 / 6, 31m ridge)
HERO_IDS: set[str] = {
    "2243518",
    "504012256",
}

SECTOR_ID = "BN-006"
SECTOR_BBOX = [-146250.0, 477700.0, -145600.0, 478300.0]
ANCHOR_XZ = (-145925.0, 478000.0)


# ---------------------------------------------------------------------------
# Low-level geometric helpers (verified outward normals, buried skirts)
# ---------------------------------------------------------------------------

def _loc(scene: MapScene, wx: float, wy: float, wz: float):
    return scene.to_local(wx, wy, wz)


def _clipped_mask(
    scene: MapScene,
    x0: float,
    z0: float,
    x1: float,
    z1: float,
    sector_bbox: list[float],
    margin: float = 2.0,
) -> None:
    """Register a tight XZ bounding mask strictly inside sector_bbox."""
    bx0, bz0, bx1, bz1 = sector_bbox
    mx0 = max(bx0 + margin, min(x0, x1))
    mz0 = max(bz0 + margin, min(z0, z1))
    mx1 = min(bx1 - margin, max(x0, x1))
    mz1 = min(bz1 - margin, max(z0, z1))
    if mx1 - mx0 < 0.5 or mz1 - mz0 < 0.5:
        return
    scene.masks.append({
        "minX": round(mx0, 2),
        "maxX": round(mx1, 2),
        "minZ": round(mz0, 2),
        "maxZ": round(mz1, 2),
    })


def _add_wall_quad(
    scene: MapScene,
    p0: tuple[float, float],
    p1: tuple[float, float],
    y0: float,
    y1: float,
    mat: str,
    uv_scale: float = 2.2,
) -> None:
    """Vertical wall quad along p0->p1 whose outward normal is (-dz, -dx)/L in world XZ."""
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
    yaw_rad: float,
    mat: str,
    uv_scale: float = 2.2,
    cap_top: bool = True,
    cap_bottom: bool = False,
) -> None:
    """Oriented rectangular prism in world XZ with verified outward normals.
    u = (cos yaw, sin yaw) along `length`; p = (-sin yaw, cos yaw) along `width`."""
    if length <= 0.02 or width <= 0.02 or abs(y1 - y0) < 0.01:
        return
    ux, uz = math.cos(yaw_rad), math.sin(yaw_rad)
    px, pz = -uz, ux
    hl, hw = 0.5 * length, 0.5 * width

    def pt(s: float, n: float) -> tuple[float, float]:
        return (cx + ux * s + px * n, cz + uz * s + pz * n)

    # Verified outward wall winding for local (x, -z, y) Blender coordinates:
    c00 = pt(-hl, -hw)
    c01 = pt(-hl, +hw)
    c11 = pt(+hl, +hw)
    c10 = pt(+hl, -hw)
    m = scene.mesh
    loc = scene.to_local
    for p0, p1 in ((c00, c01), (c01, c11), (c11, c10), (c10, c00)):
        m.add_quad_auto_uv(
            loc(p0[0], y0, p0[1]),
            loc(p1[0], y0, p1[1]),
            loc(p1[0], y1, p1[1]),
            loc(p0[0], y1, p0[1]),
            mat,
            uv_scale=uv_scale,
        )
    if cap_top:
        m.add_quad_auto_uv(
            loc(c00[0], y1, c00[1]),
            loc(c01[0], y1, c01[1]),
            loc(c11[0], y1, c11[1]),
            loc(c10[0], y1, c10[1]),
            mat,
            uv_scale=uv_scale,
            force_up=True,
        )
    if cap_bottom:
        m.add_quad_auto_uv(
            loc(c10[0], y0, c10[1]),
            loc(c11[0], y0, c11[1]),
            loc(c01[0], y0, c01[1]),
            loc(c00[0], y0, c00[1]),
            mat,
            uv_scale=uv_scale,
        )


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
    cap_bottom: bool = False,
) -> None:
    """Vertical tapered cylinder/frustum prism with outward normals."""
    if y1 <= y0:
        return
    m = scene.mesh
    loc = scene.to_local
    for i in range(sides):
        a0 = 2.0 * math.pi * i / sides
        a1 = 2.0 * math.pi * (i + 1) / sides
        # Counter-clockwise in (x,z) from a0->a1 has outward normal (cos, sin) for 2D (x,z)?
        # Check: a0=0 (1,0), a1=pi/2 (0,1): dx=-1, dz=+1 -> (-dz, -dx) = (-1, +1) inward.
        # So traverse clockwise in (x,z): a0->a1 with a1 < a0 gives (dz, dx) outward.
        ca0, sa0 = math.cos(-a0), math.sin(-a0)
        ca1, sa1 = math.cos(-a1), math.sin(-a1)
        x0b, z0b = cx + r0 * ca0, cz + r0 * sa0
        x1b, z1b = cx + r0 * ca1, cz + r0 * sa1
        x0t, z0t = cx + r1 * ca0, cz + r1 * sa0
        x1t, z1t = cx + r1 * ca1, cz + r1 * sa1
        m.add_quad_auto_uv(
            loc(x0b, y0, z0b),
            loc(x1b, y0, z1b),
            loc(x1t, y1, z1t),
            loc(x0t, y1, z0t),
            mat,
            uv_scale=uv_scale,
        )
    if cap_top and r1 > 0.02:
        for i in range(sides):
            a0 = -2.0 * math.pi * i / sides
            a1 = -2.0 * math.pi * (i + 1) / sides
            m.add_quad_auto_uv(
                loc(cx, y1, cz),
                loc(cx + r1 * math.cos(a0), y1, cz + r1 * math.sin(a0)),
                loc(cx + r1 * math.cos(a1), y1, cz + r1 * math.sin(a1)),
                loc(cx, y1, cz),
                mat,
                uv_scale=uv_scale,
                force_up=True,
            )
    if cap_bottom and r0 > 0.02:
        for i in range(sides):
            a0 = 2.0 * math.pi * i / sides
            a1 = 2.0 * math.pi * (i + 1) / sides
            m.add_quad_auto_uv(
                loc(cx, y0, cz),
                loc(cx + r0 * math.cos(a1), y0, cz + r0 * math.sin(a1)),
                loc(cx + r0 * math.cos(a0), y0, cz + r0 * math.sin(a0)),
                loc(cx, y0, cz),
                mat,
                uv_scale=uv_scale,
            )


def _add_stepped_gable(
    scene: MapScene,
    cx: float,
    cz: float,
    y_base: float,
    span: float,
    depth: float,
    yaw_rad: float,
    steps: int,
    step_h: float,
    mat: str,
) -> None:
    """Add stepped Swiss/Flemish gable crenellations along the two ends of a wing."""
    ux, uz = math.cos(yaw_rad), math.sin(yaw_rad)
    px, pz = -uz, ux
    hd = 0.42
    for end_s in (-0.5 * span + hd * 0.5, +0.5 * span - hd * 0.5):
        for si in range(steps):
            frac = (si + 1) / steps
            w_seg = depth * (1.0 - 0.78 * frac)
            h_seg = step_h * (si + 1)
            cx_g = cx + ux * end_s
            cz_g = cz + uz * end_s
            _add_oriented_box(
                scene,
                cx_g,
                cz_g,
                y_base + h_seg - step_h - 0.05,
                y_base + h_seg,
                hd,
                w_seg,
                yaw_rad,
                mat,
                uv_scale=2.2,
                cap_top=True,
            )


def _add_gabled_roof(
    scene: MapScene,
    cx: float,
    cz: float,
    y_eave: float,
    ridge_h: float,
    length: float,
    width: float,
    yaw_rad: float,
    roof_mat: str,
    trim_mat: str = "BernSandstoneTrim",
) -> None:
    """Pitched gable roof along `length` (ridge parallel to u) with triangular gable ends."""
    ux, uz = math.cos(yaw_rad), math.sin(yaw_rad)
    px, pz = -uz, ux
    hl, hw = 0.5 * length, 0.5 * width
    y_ridge = y_eave + ridge_h
    m = scene.mesh
    loc = scene.to_local

    def pt(s: float, n: float, y: float):
        return loc(cx + ux * s + px * n, y, cz + uz * s + pz * n)

    # Slopes: south (+n) and north (-n) planes
    # Slope +n: eave (+hl,+hw) -> (-hl,+hw) -> (-hl,0) -> (+hl,0)
    m.add_quad_auto_uv(
        pt(+hl, +hw, y_eave),
        pt(-hl, +hw, y_eave),
        pt(-hl, 0.0, y_ridge),
        pt(+hl, 0.0, y_ridge),
        roof_mat,
        uv_scale=2.4,
    )
    # Slope -n: eave (-hl,-hw) -> (+hl,-hw) -> (+hl,0) -> (-hl,0)
    m.add_quad_auto_uv(
        pt(-hl, -hw, y_eave),
        pt(+hl, -hw, y_eave),
        pt(+hl, 0.0, y_ridge),
        pt(-hl, 0.0, y_ridge),
        roof_mat,
        uv_scale=2.4,
    )
    # Gable ends at s = +hl (normal +u) and s = -hl (normal -u)
    # End -hl outward is -u
    m.add_quad_auto_uv(
        pt(-hl, +hw, y_eave),
        pt(-hl, -hw, y_eave),
        pt(-hl, 0.0, y_ridge),
        pt(-hl, 0.0, y_ridge),
        trim_mat,
        uv_scale=2.0,
    )
    # End +hl outward is +u
    m.add_quad_auto_uv(
        pt(+hl, -hw, y_eave),
        pt(+hl, +hw, y_eave),
        pt(+hl, 0.0, y_ridge),
        pt(+hl, 0.0, y_ridge),
        trim_mat,
        uv_scale=2.0,
    )


# ---------------------------------------------------------------------------
# 1. Kirchenfeldbruecke (1883, high steel twin-arch bridge over the Aare)
# ---------------------------------------------------------------------------

def add_kirchenfeldbruecke(scene: MapScene, sector_bbox: list[float]) -> None:
    """Build iconic 1883 high steel twin parabolic arch bridge spanning the Aare between
    Casinoplatz and Helvetiaplatz (229m span, clipped strictly inside BN-006 bbox north half),
    with massive sandstone central/abutment piers, vertical spandrel columns, and iron
    parapets flanking the live roadway (zero obstruction on road surface)."""
    # Center & axis aligned across the Aare in BN-006 north half:
    # South abutment near Helvetiaplatz (-146056, 477898), crossing Aare north to (-146072, 477706)
    cx, cz = -146064.0, 477802.0
    yaw = math.radians(-94.0)  # u points nearly North (-z) with slight NNW tilt
    ux, uz = math.cos(yaw), math.sin(yaw)
    px, pz = -uz, ux

    def pt(s: float, n: float) -> tuple[float, float]:
        return (cx + ux * s + px * n, cz + uz * s + pz * n)

    # Full 229m theoretical span; clip geometry to BN-006 north/south bounds
    total_len = 212.0  # s in [-106, +106] -> z in [477696..477908]; clamp endpoints inside bbox
    s_min, s_max = -98.0, 98.0  # strictly z in [477704, 477900]

    # Real 1883 Kirchenfeldbruecke sits ~36 m above the Aare (~536.5 m) right beneath the live .fsb viaduct deck!
    y_south = 537.0
    y_north = 536.2

    def deck_y(s: float) -> float:
        t = max(0.0, min(1.0, (s - s_min) / (s_max - s_min)))
        return y_north + (y_south - y_north) * t

    # Parabolic twin steel arch geometry springing from river piers up to underside of 536.5 m viaduct
    s_spring = 76.0
    y_spring = 511.0   # sits on massive sandstone masonry pier bases above Aare water (501.2m)
    arch_rise = 23.2   # crown top at y ~ 535.8 m, kissing underside of live deck cleanly!
    arch_t = 1.55      # vertical depth of steel arch box-truss member
    n_rib = 4.75       # half-spacing of twin steel arch ribs (total track/road clear width ~9.5m)

    def arch_base_y(s: float) -> float:
        u = min(1.0, abs(s) / s_spring)
        return y_spring + arch_rise * (1.0 - u * u)

    def arch_top_y(s: float) -> float:
        return arch_base_y(s) + arch_t

    # A. Massive sandstone masonry piers & abutments (buried to -1.8m below river/ground)
    pier_mat = "bern_sandstone_grey"
    trim_mat = "BernSandstoneTrim"
    # Central Aare river piers at crown-of-arch transition (s = +-48m) + abutment springings (s = +-76m)
    for s_pier, p_len, p_wid, is_abut in (
        (-76.0, 9.5, 14.5, True),
        (+76.0, 9.5, 14.5, True),
        (-44.0, 4.6, 13.2, False),
        (+44.0, 4.6, 13.2, False),
    ):
        px_p, pz_p = pt(s_pier, 0.0)
        y_gr = min(504.0, scene.ground_y(px_p, pz_p))
        y_foot = y_gr - 1.8
        if is_abut:
            y_cap = arch_base_y(s_pier) + 1.8
            # Main abutment block
            _add_oriented_box(
                scene, px_p, pz_p, y_foot, y_cap, p_len, p_wid,
                yaw, pier_mat, uv_scale=3.0, cap_top=True,
            )
            # Stepped sandstone cornice cap
            _add_oriented_box(
                scene, px_p, pz_p, y_cap, y_cap + 0.65, p_len + 0.9, p_wid + 0.9,
                yaw, trim_mat, uv_scale=2.4, cap_top=True,
            )
            # Flanking pointed cutwater buttresses
            for n_sign in (-1.0, 1.0):
                bx_p, bz_p = pt(s_pier, n_sign * (0.5 * p_wid - 0.6))
                _add_oriented_box(
                    scene, bx_p, bz_p, y_foot, y_cap + 1.4, 3.2, 2.2,
                    yaw, pier_mat, uv_scale=2.6, cap_top=True,
                )
        else:
            # Central Aare river pier extending to buried river bed
            y_cap = arch_base_y(s_pier) - 0.8
            _add_oriented_box(
                scene, px_p, pz_p, 498.0, y_cap, p_len, p_wid,
                yaw, pier_mat, uv_scale=3.0, cap_top=True,
            )
            _add_oriented_box(
                scene, px_p, pz_p, y_cap, y_cap + 0.55, p_len + 0.7, p_wid + 0.7,
                yaw, trim_mat, uv_scale=2.4, cap_top=True,
            )

    # B. Twin parabolic steel arches (two vertical ribs at n = -n_rib, +n_rib, twin-box depth)
    n_arch_segs = 28
    for rib_side in (-n_rib, +n_rib):
        for k in range(n_arch_segs):
            t0 = k / n_arch_segs
            t1 = (k + 1) / n_arch_segs
            s0 = -s_spring + 2.0 * s_spring * t0
            s1 = -s_spring + 2.0 * s_spring * t1
            sm = 0.5 * (s0 + s1)
            seg_len = math.hypot((s1 - s0) * ux, (s1 - s0) * uz) + 0.14
            y_t0 = arch_top_y(s0)
            y_t1 = arch_top_y(s1)
            y_bm = 0.5 * (arch_base_y(s0) + arch_base_y(s1))
            y_tm = 0.5 * (y_t0 + y_t1)
            # Sloped segment aligned with local arch tangent
            slope = math.atan2(y_t1 - y_t0, (s1 - s0))
            seg_yaw = yaw + slope
            ax_m, az_m = pt(sm, rib_side)
            # Outer + inner chord flanges (box girder depth arch_t)
            for y_lo, y_hi, w_box in (
                (y_tm - arch_t, y_tm - arch_t + 0.55, 1.05),
                (y_tm - 0.52, y_tm, 1.15),
            ):
                # Keep box aligned robustly along chord midpoint
                _add_oriented_box(
                    scene, ax_m, az_m, y_lo, y_hi, seg_len, w_box,
                    seg_yaw, "BernSteelBridge", uv_scale=2.0, cap_top=True,
                )
            # Web diagonal / vertical battens every 2 segments
            if k % 2 == 0:
                _add_oriented_box(
                    scene, ax_m, az_m, y_bm, y_tm, 0.32, 0.62,
                    yaw, "BernSteelBridge", uv_scale=1.4, cap_top=True,
                )

    # Cross-bracing lattice between twin steel arch ribs (every 4 segments)
    for k in range(2, n_arch_segs - 1, 4):
        s_b = -s_spring + 2.0 * s_spring * (k / n_arch_segs)
        bx, bz = pt(s_b, 0.0)
        yb_top = arch_top_y(s_b) - 0.15
        yb_bot = arch_base_y(s_b) + 0.4
        _add_oriented_box(
            scene, bx, bz, yb_top - 0.55, yb_top, 0.72, n_rib * 2.0 + 0.8,
            yaw, "BernSteelBridge", uv_scale=2.0, cap_top=True,
        )
        _add_oriented_box(
            scene, bx, bz, yb_bot, yb_bot + 0.45, 0.55, n_rib * 2.0 + 0.8,
            yaw, "BernSteelBridge", uv_scale=2.0, cap_top=True,
        )

    # C. Vertical spandrel columns between parabolic arch ribs and deck soffit
    n_cols = 19
    for ci in range(n_cols):
        s_c = -s_spring + 0.5 + (2.0 * (s_spring - 0.5) * ci) / (n_cols - 1)
        y_arch = arch_top_y(s_c)
        y_soff = deck_y(s_c) - 0.88
        col_h = y_soff - y_arch
        if col_h < 0.65:
            continue
        for rib_side in (-n_rib, +n_rib):
            cx_c, cz_c = pt(s_c, rib_side)
            _add_oriented_box(
                scene, cx_c, cz_c, y_arch - 0.12, y_soff + 0.08,
                0.62, 0.68, yaw, "BernSteelBridge", uv_scale=1.8, cap_top=False,
            )
            # Ornate cast-iron capital & pier bracket under deck
            _add_oriented_box(
                scene, cx_c, cz_c, y_soff - 0.38, y_soff + 0.08,
                0.95, 1.02, yaw, "BernIronBlack", uv_scale=1.6, cap_top=False,
            )
        # Transverse portal beam across twin ribs
        tx_c, tz_c = pt(s_c, 0.0)
        _add_oriented_box(
            scene, tx_c, tz_c, y_arch - 0.18, y_arch + 0.45,
            0.58, n_rib * 2.0 + 0.75, yaw, "BernSteelBridge", uv_scale=1.8, cap_top=True,
        )

    # D. Bridge deck slab & steel girders strictly BELOW roadway surface (ZERO blocking on road!)
    deck_thick = 0.78
    n_deck = 20
    deck_span = s_max - s_min
    for i in range(n_deck):
        s0 = s_min + (deck_span * i) / n_deck
        s1 = s_min + (deck_span * (i + 1)) / n_deck
        sm = 0.5 * (s0 + s1)
        dx_m, dz_m = pt(sm, 0.0)
        y_d = deck_y(sm)
        # Roadway slab: bottom girder at y_d - 1.15, top flush below live FSB deck at y_d - 0.06
        _add_oriented_box(
            scene, dx_m, dz_m, y_d - deck_thick - 0.35, y_d - 0.06,
            abs(s1 - s0) + 0.14, 10.6, yaw, "BernSteelBridge",
            uv_scale=2.4, cap_top=False, cap_bottom=True,
        )
        # Side steel deck-edge girder flanges outside roadway (n = +-5.2m)
        for side_sign in (-1.0, 1.0):
            gx_m, gz_m = pt(sm, side_sign * 5.15)
            _add_oriented_box(
                scene, gx_m, gz_m, y_d - 1.25, y_d - 0.18,
                abs(s1 - s0) + 0.10, 0.38, yaw, "BernSteelBridge",
                uv_scale=1.8, cap_top=False, cap_bottom=True,
            )

    # E. Historic ornate iron bridge parapets & stone curb plinths flanking roadway (n = +-5.75m)
    n_parapet = 5.75
    seg_len_p = 5.6
    n_segs = int(deck_span / seg_len_p)
    for side_sign in (-1.0, 1.0):
        n_pos = side_sign * n_parapet
        for i in range(n_segs):
            s_mid = s_min + (i + 0.5) * (deck_span / n_segs)
            par_x, par_z = pt(s_mid, n_pos)
            yb = deck_y(s_mid)
            # Stone curb plinth outside carriageway
            _add_oriented_box(
                scene, par_x, par_z, yb - 0.45, yb + 0.72,
                seg_len_p + 0.06, 0.44, yaw, pier_mat, uv_scale=2.0, cap_top=True,
            )
            _add_oriented_box(
                scene, par_x, par_z, yb + 0.72, yb + 0.86,
                seg_len_p + 0.08, 0.58, yaw, trim_mat, uv_scale=1.6, cap_top=True,
            )
        # Double horizontal iron handrail + decorative panel rails
        for rail_h in (0.40, 0.82, 1.16):
            for i in range(n_segs):
                s_mid = s_min + (i + 0.5) * (deck_span / n_segs)
                rx, rz = pt(s_mid, n_pos)
                yb = deck_y(s_mid) + 0.86
                _add_oriented_box(
                    scene, rx, rz, yb + rail_h - 0.035, yb + rail_h + 0.035,
                    seg_len_p + 0.05, 0.065, yaw, "BernSteelBridge",
                    uv_scale=1.0, cap_top=True,
                )
        # Cast-iron lamp & iron baluster posts every 2 segments
        for i in range(0, n_segs + 1, 2):
            s_post = s_min + i * (deck_span / n_segs)
            rx, rz = pt(s_post, n_pos)
            yb = deck_y(s_post) + 0.84
            _add_cylinder(
                scene, rx, rz, yb, yb + 1.25, 0.055, 0.045, 6,
                "BernIronBlack", uv_scale=1.0, cap_top=True,
            )
            # Victorian iron bridge lantern finial every 4 segments
            if i % 4 == 0:
                _add_cylinder(
                    scene, rx, rz, yb + 1.25, yb + 2.25, 0.12, 0.16, 6,
                    "BernGoldAccent", uv_scale=1.0, cap_top=True,
                )

    # F. Portal sandstone pylons at north/south rail corridor edges (outside live roadway)
    for s_end in (s_min + 6.0, s_max - 6.0):
        for side_sign in (-1.0, 1.0):
            px_e, pz_e = pt(s_end, side_sign * 6.15)
            yb_e = deck_y(s_end)
            _add_oriented_box(
                scene, px_e, pz_e, yb_e - 2.2, yb_e + 2.85,
                2.2, 1.15, yaw, pier_mat, uv_scale=2.2, cap_top=True,
            )
            _add_oriented_box(
                scene, px_e, pz_e, yb_e + 2.85, yb_e + 3.20,
                2.5, 1.35, yaw, trim_mat, uv_scale=1.6, cap_top=True,
            )

    # Tight mask strictly inside BN-006 bbox covering bridge footprint
    _clipped_mask(scene, -146090.0, 477702.0, -146036.0, 477904.0, sector_bbox)


# ---------------------------------------------------------------------------
# 2. Bernisches Historisches Museum (Helvetiaplatz 5, 52m fairy-tale castle)
# ---------------------------------------------------------------------------

def add_historisches_museum(scene: MapScene, sector_bbox: list[float]) -> None:
    """Build the 1894 Bernisches Historisches Museum (Einstein Museum) at Helvetiaplatz 5:
    fairytale Swiss chateau with warm sandstone wings, stepped gables, conical corner turrets
    (slate & copper patina), and soaring 52m central castle keep tower."""
    cx, cz = -146017.7, 478001.4
    yaw = math.radians(8.0)  # aligned with Helvetiastrasse along east wing
    ux, uz = math.cos(yaw), math.sin(yaw)
    px, pz = -uz, ux

    def pt(s: float, n: float) -> tuple[float, float]:
        return (cx + ux * s + px * n, cz + uz * s + pz * n)

    # Sample terrain across footprint for grounded base & buried skirt (-1.8m)
    corners = [pt(s, n) for s in (-32.0, 0.0, 32.0) for n in (-21.0, 0.0, 21.0)]
    ys = [scene.ground_y(x, z) for x, z in corners]
    y_min = min(ys)
    y_base = sum(ys) / len(ys)
    y_skirt = y_min - 1.80

    wall_mat = "bern_sandstone_warm"
    dark_mat = "BernSandstoneDark"
    trim_mat = "BernSandstoneTrim"
    slate_mat = "BernRoofSlate"
    copper_mat = "BernCopperPatina"
    clay_mat = "bern_roof_clay"

    # A. Main central castle palace keep (approx 30m x 24m footprint, eave 32m)
    main_w, main_d = 30.0, 24.0
    main_cx, main_cz = pt(-2.0, 2.0)
    _add_oriented_box(
        scene, main_cx, main_cz, y_skirt, y_base + 1.3,
        main_w + 1.2, main_d + 1.2, yaw, dark_mat, uv_scale=3.0, cap_top=False,
    )
    _add_oriented_box(
        scene, main_cx, main_cz, y_base + 1.3, y_base + 27.5,
        main_w, main_d, yaw, wall_mat, uv_scale=3.2, cap_top=False,
    )
    # Projecting stone corbel frieze & machicolation gallery at 27.5m
    _add_oriented_box(
        scene, main_cx, main_cz, y_base + 27.5, y_base + 29.2,
        main_w + 1.6, main_d + 1.6, yaw, trim_mat, uv_scale=2.2, cap_top=True,
    )
    # Steep hipped slate roof on main palace keep (32 -> 41.5m)
    _add_gabled_roof(
        scene, main_cx, main_cz, y_base + 29.2, 12.2,
        main_w - 0.8, main_d + 0.6, yaw, slate_mat, trim_mat,
    )

    # B. Soaring 52m Central Castle Keep Tower (world-famous landmark height = 52.19m)
    # Rises from main keep center to y_base + 52.2m (52.2m above Helvetiaplatz ground!)
    tw_cx, tw_cz = pt(-2.0, 2.0)
    _add_oriented_box(
        scene, tw_cx, tw_cz, y_base + 26.0, y_base + 42.2,
        12.6, 12.6, yaw, wall_mat, uv_scale=3.2, cap_top=True,
    )
    # Corner sandstone pilasters on tower shaft
    for su in (-1.0, 1.0):
        for sn in (-1.0, 1.0):
            px_c, pz_c = pt(-2.0 + su * 6.1, 2.0 + sn * 6.1)
            _add_oriented_box(
                scene, px_c, pz_c, y_base + 26.0, y_base + 42.6,
                1.5, 1.5, yaw, trim_mat, uv_scale=2.0, cap_top=True,
            )
    # High Gothic clock/balcony gallery cornice at 42.2m
    _add_oriented_box(
        scene, tw_cx, tw_cz, y_base + 42.2, y_base + 43.8,
        14.4, 14.4, yaw, trim_mat, uv_scale=2.0, cap_top=True,
    )
    # Belfry lantern octagon/turret (43.8 -> 46.5m)
    _add_oriented_box(
        scene, tw_cx, tw_cz, y_base + 43.8, y_base + 46.5,
        9.4, 9.4, yaw, wall_mat, uv_scale=2.4, cap_top=True,
    )
    # Tall conical copper-patina spire reaching exact 52.2m height
    _add_cylinder(
        scene, tw_cx, tw_cz, y_base + 46.5, y_base + 51.4, 5.6, 1.4, 8,
        copper_mat, uv_scale=2.0, cap_top=True,
    )
    # Finial needle to 52.3m
    _add_cylinder(
        scene, tw_cx, tw_cz, y_base + 51.4, y_base + 52.3, 0.45, 0.06, 6,
        "BernGoldAccent", uv_scale=1.0, cap_top=True,
    )

    # C. West & East Swiss chateau wings with stepped gables (warm sandstone + dark slate/clay roofs)
    for w_side, w_len, w_dep, w_eave, w_ridge, r_mat, w_mat in (
        (-1.0, 25.0, 21.0, 20.5, 9.5, slate_mat, wall_mat),
        (+1.0, 22.0, 19.5, 19.2, 8.5, copper_mat, wall_mat),
    ):
        wcx, wcz = pt(w_side * 23.0, 4.0)
        _add_oriented_box(
            scene, wcx, wcz, y_skirt, y_base + 1.2,
            w_dep + 1.0, w_len + 1.0, yaw + math.pi * 0.5, dark_mat, uv_scale=3.0, cap_top=False,
        )
        _add_oriented_box(
            scene, wcx, wcz, y_base + 1.2, y_base + w_eave,
            w_dep, w_len, yaw + math.pi * 0.5, w_mat, uv_scale=3.0, cap_top=False,
        )
        # Eaves cornice
        _add_oriented_box(
            scene, wcx, wcz, y_base + w_eave, y_base + w_eave + 0.65,
            w_dep + 1.1, w_len + 1.1, yaw + math.pi * 0.5, trim_mat, uv_scale=2.0, cap_top=True,
        )
        _add_gabled_roof(
            scene, wcx, wcz, y_base + w_eave + 0.65, w_ridge,
            w_len - 0.6, w_dep + 0.8, yaw + math.pi * 0.5, r_mat, trim_mat,
        )
        # Iconic stepped gables on wing ends
        _add_stepped_gable(
            scene, wcx, wcz, y_base + w_eave + w_ridge - 1.6,
            w_len - 1.2, w_dep * 0.72, yaw + math.pi * 0.5,
            steps=6, step_h=1.15, mat=w_mat,
        )

    # D. North & South projecting Renaissance-style entrance wings & arcades
    for n_side, n_dep, n_len, n_eave in ((-1.0, 19.0, 22.0, 17.5), (+1.0, 18.0, 21.0, 16.8)):
        ncx, ncz = pt(-2.0, n_side * 18.5)
        _add_oriented_box(
            scene, ncx, ncz, y_skirt, y_base + 1.1,
            n_len + 0.8, n_dep + 0.8, yaw, dark_mat, uv_scale=3.0, cap_top=False,
        )
        _add_oriented_box(
            scene, ncx, ncz, y_base + 1.1, y_base + n_eave,
            n_len, n_dep, yaw, wall_mat, uv_scale=3.0, cap_top=False,
        )
        _add_oriented_box(
            scene, ncx, ncz, y_base + n_eave, y_base + n_eave + 0.65,
            n_len + 1.0, n_dep + 1.0, yaw, trim_mat, uv_scale=2.0, cap_top=True,
        )
        _add_gabled_roof(
            scene, ncx, ncz, y_base + n_eave + 0.65, 8.2,
            n_len - 0.5, n_dep + 0.8, yaw, clay_mat if n_side < 0 else slate_mat, trim_mat,
        )
        _add_stepped_gable(
            scene, ncx, ncz, y_base + n_eave + 8.2 - 1.2,
            n_len - 0.8, n_dep * 0.72, yaw,
            steps=5, step_h=1.1, mat=trim_mat,
        )

    # E. Conical fairy-tale corner turrets with slate & copper-patina roofs
    turret_specs = [
        (-14.5, -9.0, 5.4, 24.5, 31.8, 11.2, slate_mat),
        (+14.5, -9.0, 5.4, 24.5, 31.8, 11.2, copper_mat),
        (-14.5, +12.5, 5.2, 23.0, 30.0, 10.6, copper_mat),
        (+14.5, +12.5, 5.2, 23.0, 30.0, 10.6, slate_mat),
        (-31.0, -5.5, 4.4, 19.5, 26.2, 8.8, slate_mat),
        (+31.0, -5.5, 4.4, 19.5, 26.2, 8.8, copper_mat),
        (-31.0, +12.5, 4.2, 18.8, 25.2, 8.4, copper_mat),
        (+31.0, +12.5, 4.2, 18.8, 25.2, 8.4, slate_mat),
    ]
    for ts, tn, rad, y_bot, y_eave, cone_h, c_mat in turret_specs:
        tcx, tcz = pt(ts, tn)
        _add_cylinder(
            scene, tcx, tcz, y_skirt, y_base + 2.8, rad * 1.08, rad * 1.02, 10,
            dark_mat, uv_scale=2.4, cap_top=True,
        )
        _add_cylinder(
            scene, tcx, tcz, y_base + 2.8, y_base + y_eave, rad, rad, 10,
            wall_mat, uv_scale=2.6, cap_top=True,
        )
        # Overhanging corbel ring
        _add_cylinder(
            scene, tcx, tcz, y_base + y_eave, y_base + y_eave + 0.65, rad + 0.45, rad + 0.45, 10,
            trim_mat, uv_scale=1.8, cap_top=True,
        )
        # Steep conical turret spire
        _add_cylinder(
            scene, tcx, tcz, y_base + y_eave + 0.65, y_base + y_eave + cone_h, rad + 0.25, 0.15, 10,
            c_mat, uv_scale=2.2, cap_top=True,
        )
        # Gold finial spike
        _add_cylinder(
            scene, tcx, tcz, y_base + y_eave + cone_h, y_base + y_eave + cone_h + 1.4, 0.14, 0.03, 6,
            "BernGoldAccent", uv_scale=1.0, cap_top=True,
        )

    # F. Grand arched portal entrance on north facade (facing Weltpostdenkmal / Helvetiaplatz)
    p_nx, p_nz = pt(-2.0, -28.2)
    _add_oriented_box(
        scene, p_nx, p_nz, y_base - 0.2, y_base + 11.2,
        10.4, 1.8, yaw, trim_mat, uv_scale=2.2, cap_top=True,
    )
    _add_oriented_box(
        scene, p_nx, p_nz, y_base, y_base + 6.8,
        4.6, 2.15, yaw, "BernWoodDark", uv_scale=2.0, cap_top=True,
    )
    # Recessed mullioned window bands along facade (visual articulation)
    for wy in (6.8, 13.2, 19.6):
        _add_oriented_box(
            scene, p_nx, p_nz - 0.05, y_base + wy, y_base + wy + 3.1,
            7.8, 1.86, yaw, "BernGlassModern", uv_scale=2.0, cap_top=False,
        )

    # G. Clearance collision footprint & tight mask strictly inside BN-006 bbox
    bx0, bz0, bx1, bz1 = [float(v) for v in (-146073.0, 477968.0, -145974.0, 478044.0)]
    scene.collision_boxes.append({
        "minX": bx0, "maxX": bx1, "minZ": bz0, "maxZ": bz1,
        "minY": round(y_min - 1.8, 2), "maxY": round(y_base + 52.4, 2),
    })
    _clipped_mask(scene, bx0, bz0, bx1, bz1, sector_bbox)


# ---------------------------------------------------------------------------
# 3. Kunsthalle Bern (Helvetiastrasse 1 / 6, 1879 red-brick Neo-Renaissance art hall)
# ---------------------------------------------------------------------------

def add_kunsthalle_bern(scene: MapScene, sector_bbox: list[float]) -> None:
    """Build Kunsthalle Bern pavilion (Helvetiastrasse 6, replacing LoD ID 504012256):
    dark terracotta brick & sandstone trim art hall with pitched copper/slate roof,
    central pediment, tall arched gallery windows, and modern annex wing."""
    cx, cz = -145969.2, 478027.9
    yaw = math.radians(-12.0)
    gy = scene.ground_y(cx, cz)
    y_skirt = gy - 1.80

    # Main exhibition hall (26m x 18m, eave 14.2m, ridge 24.5m -> matches 31m datum on slope)
    _add_oriented_box(
        scene, cx, cz, y_skirt, gy + 1.4, 27.4, 19.4, yaw,
        "bern_sandstone_grey", uv_scale=2.8, cap_top=False,
    )
    _add_oriented_box(
        scene, cx, cz, gy + 1.4, gy + 14.2, 26.0, 18.0, yaw,
        "BernPlasterTerracotta", uv_scale=2.8, cap_top=False,
    )
    _add_oriented_box(
        scene, cx, cz, gy + 14.2, gy + 14.85, 27.0, 19.0, yaw,
        "BernSandstoneTrim", uv_scale=2.0, cap_top=True,
    )
    _add_gabled_roof(
        scene, cx, cz, gy + 14.85, 8.8, 25.6, 18.4, yaw,
        "BernCopperPatina", "BernSandstoneTrim",
    )
    # North entrance portico with sandstone columns facing Helvetiastrasse
    ux, uz = math.cos(yaw), math.sin(yaw)
    px, pz = -uz, ux
    ex, ez = cx - px * 10.2, cz - pz * 10.2
    _add_oriented_box(
        scene, ex, ez, gy - 0.2, gy + 7.6, 10.2, 2.8, yaw,
        "bern_sandstone_warm", uv_scale=2.2, cap_top=True,
    )
    for off in (-4.1, -1.4, 1.4, 4.1):
        col_x, col_z = ex + ux * off - px * 1.65, ez + uz * off - pz * 1.65
        _add_cylinder(
            scene, col_x, col_z, gy, gy + 7.4, 0.36, 0.32, 8,
            "BernSandstoneTrim", uv_scale=1.8, cap_top=True,
        )
    _add_oriented_box(
        scene, ex, ez, gy + 7.6, gy + 8.2, 10.8, 3.4, yaw,
        "BernSandstoneTrim", uv_scale=1.8, cap_top=True,
    )
    # Dark glazed gallery entrance doors
    _add_oriented_box(
        scene, ex, ez, gy + 0.2, gy + 4.6, 4.2, 2.9, yaw,
        "BernGlassModern", uv_scale=2.0, cap_top=False,
    )

    bx0, bz0, bx1, bz1 = -145988.0, 478014.0, -145950.0, 478042.0
    scene.collision_boxes.append({
        "minX": bx0, "maxX": bx1, "minZ": bz0, "maxZ": bz1,
        "minY": round(y_skirt, 2), "maxY": round(gy + 24.2, 2),
    })
    _clipped_mask(scene, bx0, bz0, bx1, bz1, sector_bbox)


# ---------------------------------------------------------------------------
# 4. Weltpostdenkmal / UPU Monument at Helvetiaplatz
# ---------------------------------------------------------------------------

def add_weltpostdenkmal(scene: MapScene, sector_bbox: list[float]) -> None:
    """Build the famous 1900 Weltpostdenkmal (Universal Postal Union Monument) at Helvetiaplatz:
    stepped octagonal granite/sandstone plinth, sculpted bronze globe pedestal with orbiting
    postal horn & ring, and three soaring gilded bronze allegorical figures holding the globe."""
    cx, cz = -146004.0, 477972.0
    gy = scene.ground_y(cx, cz)

    # 1. Stepped circular/octagonal sandstone & granite plaza plinth
    _add_cylinder(scene, cx, cz, gy - 0.4, gy + 0.45, 5.8, 5.6, 8, "BernGraniteCurb", cap_top=True)
    _add_cylinder(scene, cx, cz, gy + 0.45, gy + 0.95, 4.6, 4.4, 8, "bern_sandstone_grey", cap_top=True)
    _add_cylinder(scene, cx, cz, gy + 0.95, gy + 2.35, 3.1, 2.65, 8, "BernSandstoneTrim", cap_top=True)

    # 2. Central bronze pedestal pillar
    _add_cylinder(scene, cx, cz, gy + 2.35, gy + 6.8, 1.45, 1.10, 8, "BernSteelBridge", cap_top=True)

    # 3. Monumental bronze postal globe held high at 11.5m
    globe_cy = gy + 10.6
    _add_cylinder(scene, cx, cz, globe_cy - 2.4, globe_cy + 2.4, 2.35, 2.35, 12, "BernGoldAccent", cap_top=True, cap_bottom=True)
    # Orbiting bronze postal ring & postal horn sweeping around the globe
    _add_oriented_box(
        scene, cx, cz, globe_cy - 0.22, globe_cy + 0.22,
        8.6, 0.42, math.radians(34.0), "BernSteelBridge", cap_top=True,
    )
    _add_oriented_box(
        scene, cx, cz, globe_cy - 0.20, globe_cy + 0.20,
        8.6, 0.42, math.radians(-56.0), "BernSteelBridge", cap_top=True,
    )
    # Diagonal postal horn trumpet cone
    _add_oriented_box(
        scene, cx + 1.4, cz - 1.0, globe_cy + 1.5, globe_cy + 2.3,
        3.4, 0.65, math.radians(38.0), "BernGoldAccent", cap_top=True,
    )

    # 4. Three soaring bronze allegorical figures encircling globe at 120-degree spacing
    for idx, deg in enumerate((20.0, 140.0, 260.0)):
        ang = math.radians(deg)
        fx = cx + 3.7 * math.cos(ang)
        fz = cz + 3.7 * math.sin(ang)
        # Pedestal pillar + draped figure body + outspread wing/torch
        _add_oriented_box(
            scene, fx, fz, gy + 0.95, gy + 4.4, 1.15, 1.15, ang, "BernSandstoneTrim", cap_top=True,
        )
        _add_oriented_box(
            scene, fx, fz, gy + 4.4, gy + 9.6, 1.25, 1.05, ang,
            "BernCopperPatina" if idx == 1 else "BernSteelBridge", cap_top=True,
        )
        # Outstretched arm / drapery wing pointing inward toward globe
        wx = cx + 2.35 * math.cos(ang)
        wz = cz + 2.35 * math.sin(ang)
        _add_oriented_box(
            scene, wx, wz, gy + 8.2, gy + 9.1, 2.1, 0.42, ang, "BernGoldAccent", cap_top=True,
        )

    # 5. Four granite bollard posts around outer plaza edge
    for deg in (45.0, 135.0, 225.0, 315.0):
        ang = math.radians(deg)
        bx = cx + 6.3 * math.cos(ang)
        bz = cz + 6.3 * math.sin(ang)
        _add_cylinder(scene, bx, bz, gy - 0.3, gy + 1.2, 0.26, 0.22, 8, "BernIronBlack", cap_top=True)

    # Tight mask around monument plaza (strictly inside BN-006 bbox)
    _clipped_mask(scene, cx - 7.0, cz - 7.0, cx + 7.0, cz + 7.0, sector_bbox)


# ---------------------------------------------------------------------------
# 5. Dalmazibruecke (lower sandstone stone-arch bridge across the Aare)
# ---------------------------------------------------------------------------

def add_dalmazibruecke(scene: MapScene, sector_bbox: list[float]) -> None:
    """Build Dalmazibruecke lower masonry twin-arch bridge crossing the Aare on the western
    edge of BN-006 (strictly inside bbox [-146250, 477700, -145600, 478300])."""
    # Span crosses the Aare bend around x = -146204, z = 477778 (roughly E-W / NNE-SSW)
    cx, cz = -146204.0, 477778.0
    yaw = math.radians(18.0)  # crosses Aare bank-to-bank E-W with slight NNE tilt
    ux, uz = math.cos(yaw), math.sin(yaw)
    px, pz = -uz, ux

    def pt(s: float, n: float) -> tuple[float, float]:
        return (cx + ux * s + px * n, cz + uz * s + pz * n)

    # Keep bridge ends strictly within bbox x >= -146246; hug actual low river road elevation (~504.2m)!
    total_len = 74.0  # s in [-37, +37]
    half_l = total_len * 0.5
    gy_w = scene.ground_y(*pt(-32.0, 0.0))
    gy_e = scene.ground_y(*pt(32.0, 0.0))
    deck_y = min(506.2, max(503.8, 0.5 * (gy_w + gy_e))) - 0.18
    deck_thick = 1.15

    # A. Three river masonry piers (buried deep to river bed 498.5m)
    for s_pier in (-25.0, 0.0, 25.0):
        px_p, pz_p = pt(s_pier, 0.0)
        _add_oriented_box(
            scene, px_p, pz_p, 498.5, deck_y - 0.15, 3.6, 10.2, yaw,
            "bern_sandstone_grey", uv_scale=2.8, cap_top=True,
        )
        # Pointed cutwaters on upstream & downstream faces
        for n_sign in (-1.0, 1.0):
            wx, wz = pt(s_pier, n_sign * 5.3)
            _add_oriented_box(
                scene, wx, wz, 498.5, deck_y - 0.35, 2.0, 1.5, yaw,
                "bern_sandstone_grey", uv_scale=2.4, cap_top=True,
            )

    # B. Clean continuous sandstone bridge slab & twin low arch spandrels (cap_top=True, zero hollow partitions!)
    _add_oriented_box(
        scene, cx, cz, deck_y - deck_thick, deck_y - 0.06, total_len, 8.8, yaw,
        "bern_sandstone_grey", uv_scale=2.8, cap_top=True, cap_bottom=True,
    )

    # C. Solid abutment blocks at both ends
    for s_ab in (-half_l + 3.2, half_l - 3.2):
        ax_a, az_a = pt(s_ab, 0.0)
        _add_oriented_box(
            scene, ax_a, az_a, 498.5, deck_y - 0.08, 6.4, 9.2, yaw,
            "bern_sandstone_grey", uv_scale=2.8, cap_top=True, cap_bottom=True,
        )

    # D. Sandstone masonry parapet walls along both edges (strictly outside roadway)
    n_par = 4.65
    for side_sign in (-1.0, 1.0):
        px_par, pz_par = pt(0.0, side_sign * n_par)
        _add_oriented_box(
            scene, px_par, pz_par, deck_y - 0.45, deck_y + 0.92,
            total_len, 0.48, yaw, "bern_sandstone_grey", uv_scale=2.2, cap_top=True,
        )
        _add_oriented_box(
            scene, px_par, pz_par, deck_y + 0.92, deck_y + 1.08,
            total_len + 0.10, 0.60, yaw, "BernSandstoneTrim", uv_scale=1.6, cap_top=True,
        )

    # Tight mask strictly inside BN-006 bbox
    _clipped_mask(scene, -146246.0, 477736.0, -146160.0, 477822.0, sector_bbox)


# ---------------------------------------------------------------------------
# Scene assembly & export
# ---------------------------------------------------------------------------

def build_hero_scene() -> MapScene:
    """Create the BN-006 hero MapScene and assemble all bespoke 3D landmarks."""
    tiles = bern_kit.tiles_for_bbox(SECTOR_BBOX, pad=140.0)
    if not tiles:
        raise RuntimeError(f"No ch-bern FSB tiles found for {SECTOR_ID} bbox={SECTOR_BBOX}")

    sx0, sz0, sx1, sz1 = SECTOR_BBOX
    ax, az = ANCHOR_XZ
    shared_fsb = bern_kit.fsb_utils.FSBSurfaceSampler(
        tiles,
        ax,
        az,
        roi=(sx0 - 140.0, sx1 + 140.0, sz0 - 140.0, sz1 + 140.0),
        cell_size=4.0,
    )

    scene = MapScene.__new__(MapScene)
    scene.name = "bn006_hero"
    scene.tiles = list(tiles)
    scene.anchor_x = float(ax)
    scene.anchor_z = float(az)
    scene.radius = 750.0
    scene.mask_bounds = None
    scene.cell_size = 4.0
    scene.fsb = shared_fsb
    scene.anchor_y = float(shared_fsb.hgt_at(scene.anchor_x, scene.anchor_z))
    from mapkit.core import MaterialBank, MeshAccumulator  # noqa: E402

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

    add_kirchenfeldbruecke(scene, SECTOR_BBOX)
    add_historisches_museum(scene, SECTOR_BBOX)
    add_kunsthalle_bern(scene, SECTOR_BBOX)
    add_weltpostdenkmal(scene, SECTOR_BBOX)
    add_dalmazibruecke(scene, SECTOR_BBOX)
    return scene


def main() -> None:
    argv = sys.argv[sys.argv.index("--") + 1 :] if "--" in sys.argv else sys.argv[1:]
    ap = argparse.ArgumentParser(description="Build BN-006 hero GLB and full Bern 1:1 sector.")
    ap.add_argument("--max-trees", type=int, default=150, help="Max native trees for BN-006")
    ap.add_argument("--hero-only", action="store_true", help="Export hero GLB without building generic blocks")
    args = ap.parse_args(argv)

    hero_sc = build_hero_scene()
    hero_entry = bern_kit.export_bern_scene_glb(
        hero_sc,
        block_id="bn006_hero",
        sector_id=SECTOR_ID,
        display_name="Kirchenfeldbruecke, Historisches Museum & Helvetiaplatz",
        sector_bbox=SECTOR_BBOX,
        max_mib=3.45,
        radius=750.0,
    )
    if args.hero_only:
        return

    generic.build_sector(
        SECTOR_ID,
        exclude_building_ids=HERO_IDS,
        extra_entries=[hero_entry],
        max_trees=args.max_trees,
        register=True,
    )


if __name__ == "__main__":
    main()
