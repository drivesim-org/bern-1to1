#!/usr/bin/env python3
"""Bespoke 1:1 hero architectural builder for Sector BN-009 (Kornhausbruecke
382m Steel Arch Bridge, Kursaal Bern, Viktoriaplatz, Viktoriastrasse 71 &
Altenbergsteg Suspension Footbridge).

Produces `qa_data_root/game_assets/landmarks/bn009_hero.glb` (<= 3.45 MiB, buried skirts
-1.8 m, 0 baked trees, 0 Cyrillic, tight disjoint masks strictly inside BN-009 bbox) and
delegates the remaining urban fabric, fountains, tram corridors, Swiss furniture, and
native municipal trees to `build_bern_sector_generic.build_sector`.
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
import build_bern_sector_generic as generic  # noqa: E402
from mapkit import MapScene  # noqa: E402

# Replaced Stadt Bern LoD2.2 building IDs for bespoke 1:1 hero landmarks:
#   1239255 -> Kursaal Bern (Kornhausstrasse 3, Schaenzlistrasse 71, 34.5 m eave / 584.8 m top)
#   1239340 -> Viktoriastrasse 71 (41.13 m eave / 598.04 m top, hillside terraced complex)
HERO_IDS: set[str] = {
    "1239255",
    "1239340",
}

SECTOR_ID = "BN-009"
SECTOR_BBOX = [-146250.0, 476700.0, -145600.0, 477250.0]
ANCHOR_XZ = (-145925.0, 476975.0)

# Aare gorge water/floor reference elevation inside BN-009
Y_RIVER_FLOOR = 493.5


# ---------------------------------------------------------------------------
# Low-level geometric helpers (outward normals, buried skirts, SOF0-safe)
# ---------------------------------------------------------------------------

def _lf(values: list[float], lo: float, hi: float) -> list[float]:
    """Linearly interpolate or clamp value inside [lo, hi]."""
    return [max(lo, min(hi, float(v))) for v in values]


def _clip_rect_to_bbox(
    min_x: float,
    min_z: float,
    max_x: float,
    max_z: float,
    bbox: list[float],
) -> tuple[float, float, float, float] | None:
    x0 = max(float(bbox[0]) + 0.25, min(min_x, max_x))
    z0 = max(float(bbox[1]) + 0.25, min(min_z, max_z))
    x1 = min(float(bbox[2]) - 0.25, max(min_x, max_x))
    z1 = min(float(bbox[3]) - 0.25, max(min_z, max_z))
    if x1 - x0 < 0.5 or z1 - z0 < 0.5:
        return None
    return (x0, z0, x1, z1)


def _add_mask_rect(
    scene: MapScene,
    min_x: float,
    min_z: float,
    max_x: float,
    max_z: float,
    bbox: list[float],
) -> None:
    clipped = _clip_rect_to_bbox(min_x, min_z, max_x, max_z, bbox)
    if clipped is None:
        return
    x0, z0, x1, z1 = clipped
    scene.masks.append({"minX": x0, "minZ": z0, "maxX": x1, "maxZ": z1})


def _add_quad(
    scene: MapScene,
    p0: tuple[float, float, float],
    p1: tuple[float, float, float],
    p2: tuple[float, float, float],
    p3: tuple[float, float, float],
    mat: str,
    uv_scale: float = 2.2,
) -> None:
    """Add a world-space quad with outward facing winding."""
    loc = scene.to_local
    scene.mesh.add_quad_auto_uv(
        loc(*p0),
        loc(*p1),
        loc(*p2),
        loc(*p3),
        mat,
        uv_scale=uv_scale,
    )


def _add_wall_quad(
    scene: MapScene,
    p0: tuple[float, float],
    p1: tuple[float, float],
    y0: float,
    y1: float,
    mat: str,
    uv_scale: float = 2.0,
) -> None:
    """Vertical wall quad along XZ segment p0->p1 with outward normal to traversal left."""
    x0, z0 = p0
    x1, z1 = p1
    if math.hypot(x1 - x0, z1 - z0) < 0.05 or abs(y1 - y0) < 0.02:
        return
    _add_quad(
        scene,
        (x0, y0, z0),
        (x1, y0, z1),
        (x1, y1, z1),
        (x0, y1, z0),
        mat,
        uv_scale=uv_scale,
    )


def _add_top_quad(
    scene: MapScene,
    x0: float,
    z0: float,
    x1: float,
    z1: float,
    y: float,
    mat: str,
    uv_scale: float = 2.0,
) -> None:
    """Horizontal upward-facing quad (CCW on X-right/Z-down so local normal is +Y)."""
    _add_quad(
        scene,
        (x0, y, z1),
        (x0, y, z0),
        (x1, y, z0),
        (x1, y, z1),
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
    """Axis-aligned box with outward normals (North edge W->E, E N->S, S E->W, W S->N)."""
    xa, xb = (x0, x1) if x0 <= x1 else (x1, x0)
    za, zb = (z0, z1) if z0 <= z1 else (z1, z0)
    if xb - xa < 0.04 or zb - za < 0.04 or abs(y1 - y0) < 0.04:
        return
    _add_wall_quad(scene, (xa, za), (xb, za), y0, y1, mat, uv_scale)
    _add_wall_quad(scene, (xb, za), (xb, zb), y0, y1, mat, uv_scale)
    _add_wall_quad(scene, (xb, zb), (xa, zb), y0, y1, mat, uv_scale)
    _add_wall_quad(scene, (xa, zb), (xa, za), y0, y1, mat, uv_scale)
    if cap_top:
        _add_top_quad(scene, xa, za, xb, zb, y1, mat, uv_scale)
    if cap_bottom:
        _add_quad(
            scene,
            (xa, y0, za),
            (xb, y0, za),
            (xb, y0, zb),
            (xa, y0, zb),
            mat,
            uv_scale=uv_scale,
        )


def _add_oriented_box(
    scene: MapScene,
    cx: float,
    cz: float,
    yaw: float,
    length: float,
    width: float,
    y0: float,
    y1: float,
    mat: str,
    uv_scale: float = 2.0,
    cap_top: bool = True,
    cap_bottom: bool = False,
) -> None:
    """Oriented rectangular prism centered at (cx, cz), rotated by yaw around +Y.

    Local +u axis points along (cos yaw, sin yaw) in (X, Z); +v axis is (-sin yaw, cos yaw).
    Perimeter traversal keeps interior on the right / outward normal on the left.
    """
    if length < 0.04 or width < 0.04 or abs(y1 - y0) < 0.04:
        return
    ux, uz = math.cos(yaw), math.sin(yaw)
    vx, vz = -math.sin(yaw), math.cos(yaw)
    hl, hw = 0.5 * length, 0.5 * width

    def pt(su: float, sv: float) -> tuple[float, float]:
        return (cx + ux * su + vx * sv, cz + uz * su + vz * sv)

    # Corners ordered so edges go: +v -> -v -> -u -> +u in a way that outward is left.
    # Check: along +v edge at +u (east side): forward v=(vx,vz), left of v is (-vz, vx) = (ux, uz)? Wait:
    # v = (-sin, cos) = (-s, c). Left-of-traversal in screen (X right, Z down) is (-dz, dx) = (-c, -s) = -u!
    # So going +v->-v? No: going -v (s, -c), left is (c, s) = +u (outward at +u face)!
    # Therefore:
    #   +u face (east):  (+u,-v) -> (+u,+v)  (direction +v; wait left of +v is -u = inward! Wrong)
    #   +u face:         (+u,+v) -> (+u,-v)  (direction -v = (s,-c), left = (c,s) = +u outward!)
    #   -u face (west):  (-u,-v) -> (-u,+v)
    #   +v face (south): (+u,+v) -> (-u,+v)
    #   -v face (north): (-u,-v) -> (+u,-v)
    c_pp = pt(hl, hw)
    c_pm = pt(hl, -hw)
    c_mm = pt(-hl, -hw)
    c_mp = pt(-hl, hw)

    _add_wall_quad(scene, c_pp, c_pm, y0, y1, mat, uv_scale)
    _add_wall_quad(scene, c_mm, c_mp, y0, y1, mat, uv_scale)
    _add_wall_quad(scene, c_pp, c_mp, y0, y1, mat, uv_scale)
    _add_wall_quad(scene, c_mm, c_pm, y0, y1, mat, uv_scale)

    if cap_top:
        # CCW from top in local frame: c_mp -> c_mm -> c_pm -> c_pp
        _add_quad(
            scene,
            (c_mp[0], y1, c_mp[1]),
            (c_mm[0], y1, c_mm[1]),
            (c_pm[0], y1, c_pm[1]),
            (c_pp[0], y1, c_pp[1]),
            mat,
            uv_scale=uv_scale,
        )
    if cap_bottom:
        _add_quad(
            scene,
            (c_mp[0], y0, c_mp[1]),
            (c_pp[0], y0, c_pp[1]),
            (c_pm[0], y0, c_pm[1]),
            (c_mm[0], y0, c_mm[1]),
            mat,
            uv_scale=uv_scale,
        )


def _add_cyl_frustum(
    scene: MapScene,
    cx: float,
    cz: float,
    r_bottom: float,
    r_top: float,
    y0: float,
    y1: float,
    sides: int,
    mat: str,
    uv_scale: float = 2.0,
    cap_top: bool = True,
) -> None:
    """Vertical tapered cylinder/frustum with outward-facing side quads and top cap."""
    if sides < 3 or abs(y1 - y0) < 0.04:
        return
    for i in range(sides):
        a0 = 2.0 * math.pi * i / sides
        a1 = 2.0 * math.pi * (i + 1) / sides
        # In screen X-right/Z-down, angle increasing goes clockwise (E -> S -> W -> N).
        # To keep interior on right / outward on left, traverse from a1 -> a0.
        x0b = cx + r_bottom * math.cos(a1)
        z0b = cz + r_bottom * math.sin(a1)
        x1b = cx + r_bottom * math.cos(a0)
        z1b = cz + r_bottom * math.sin(a0)
        x0t = cx + r_top * math.cos(a1)
        z0t = cz + r_top * math.sin(a1)
        x1t = cx + r_top * math.cos(a0)
        z1t = cz + r_top * math.sin(a0)
        _add_quad(
            scene,
            (x0b, y0, z0b),
            (x1b, y0, z1b),
            (x1t, y1, z1t),
            (x0t, y1, z0t),
            mat,
            uv_scale=uv_scale,
        )
        if cap_top and i == 0 and r_top > 0.35:
            # Top cap from center + angular triangle fan (CCW from above -> increasing angle reversed)
            _add_quad(
                scene,
                (cx, y1, cz),
                (x0t, y1, z0t),
                (x1t, y1, z1t),
                ((x0t + x1t) * 0.5, y1, (z0t + z1t) * 0.5),
                mat,
                uv_scale=uv_scale,
            )
    if cap_top and r_top > 0.35:
        # Emit full polygonal top cap cleanly
        for i in range(sides):
            a0 = 2.0 * math.pi * i / sides
            a1 = 2.0 * math.pi * (i + 1) / sides
            x0 = cx + r_top * math.cos(a0)
            z0 = cz + r_top * math.sin(a0)
            x1 = cx + r_top * math.cos(a1)
            z1 = cz + r_top * math.sin(a1)
            # Outward-up normal: (c, a0, a1) reversed -> (c, a1, a0)
            _add_quad(
                scene,
                (cx, y1, cz),
                (x1, y1, z1),
                (x0, y1, z0),
                (cx, y1, cz),
                mat,
                uv_scale=uv_scale,
            )


def _add_beam(
    scene: MapScene,
    p0: tuple[float, float, float],
    p1: tuple[float, float, float],
    w_side: float,
    h_vert: float,
    mat: str,
    uv_scale: float = 2.0,
) -> None:
    """3D rectangular beam connecting p0 to p1 (works for horizontal, vertical & sloped members)."""
    ax, ay, az = p0
    bx, by, bz = p1
    dx, dy, dz = bx - ax, by - ay, bz - az
    length = math.sqrt(dx * dx + dy * dy + dz * dz)
    if length < 0.05:
        return
    fx, fy, fz = dx / length, dy / length, dz / length
    # Prefer horizontal right vector; fall back to (1,0,0) for vertical beams
    if abs(fz) + abs(fx) > 1e-4:
        rx, ry, rz = fz, 0.0, -fx
        rn = math.hypot(rx, rz)
        rx, ry, rz = rx / rn, 0.0, rz / rn
    else:
        rx, ry, rz = 1.0, 0.0, 0.0
    # Up vector = R x F in world (X East, Y Up, Z South) -> (-rz*dy, ...), compute explicitly:
    ux = ry * fz - rz * fy
    uy = rz * fx - rx * fz
    uz = rx * fy - ry * fx
    un = math.sqrt(ux * ux + uy * uy + uz * uz) or 1.0
    ux, uy, uz = ux / un, uy / un, uz / un

    hw = 0.5 * w_side
    hh = 0.5 * h_vert

    def corner(bx0: float, by0: float, bz0: float, sr: float, su: float) -> tuple[float, float, float]:
        return (
            bx0 + rx * hw * sr + ux * hh * su,
            by0 + ry * hw * sr + uy * hh * su,
            bz0 + rz * hw * sr + uz * hh * su,
        )

    # 4 side faces along length
    a_pp = corner(ax, ay, az, 1, 1)
    a_pm = corner(ax, ay, az, 1, -1)
    a_mm = corner(ax, ay, az, -1, -1)
    a_mp = corner(ax, ay, az, -1, 1)
    b_pp = corner(bx, by, bz, 1, 1)
    b_pm = corner(bx, by, bz, 1, -1)
    b_mm = corner(bx, by, bz, -1, -1)
    b_mp = corner(bx, by, bz, -1, 1)

    _add_quad(scene, a_mp, b_mp, b_pp, a_pp, mat, uv_scale)
    _add_quad(scene, a_pm, b_pm, b_mm, a_mm, mat, uv_scale)
    _add_quad(scene, a_pp, b_pp, b_pm, a_pm, mat, uv_scale)
    _add_quad(scene, a_mm, b_mm, b_mp, a_mp, mat, uv_scale)


# ---------------------------------------------------------------------------
# 1. Kornhausbruecke (1898 382m High-Level Steel Arch Bridge over the Aare Gorge)
# ---------------------------------------------------------------------------

def _bridge_centerline(s: float, total_len: float = 430.0) -> tuple[float, float, float]:
    """Return world (x, y, z) along Kornhausbruecke centerline.

    Runs from Viktoriaplatz roundabout north abutment (-145992, 476822, y=550.0)
    south-southwest across the bluff and Aare gorge to Altenbergstrasse (-146082, 477238, y=512.5).
    """
    t = max(0.0, min(1.0, s / total_len))
    # Real Kornhausbruecke is a level high-level steel viaduct (~546 m -> 544 m) spanning
    # straight from Viktoriaplatz across the 48 m deep Aare gorge into Kornhausplatz!
    # Keep deck fascia strictly below the live .fsb road surface (y_deck - 0.6 m).
    x0, z0, y0 = -145990.0, 476822.0, 545.8
    x1, z1, y1 = -146082.0, 477238.0, 543.8
    bow = -3.0 * math.sin(math.pi * t) * (1.0 - t)
    x = x0 + (x1 - x0) * t + bow
    z = z0 + (z1 - z0) * t
    y = y0 + (y1 - y0) * t
    return (x, y, z)


def _bridge_frame(s: float, total_len: float = 430.0) -> tuple[float, float, float, float, float]:
    """Return (x, y, z, ux_per_m, uz_per_m) moving south along bridge."""
    x, y, z = _bridge_centerline(s, total_len)
    xa, _, za = _bridge_centerline(max(0.0, s - 0.8), total_len)
    xb, _, zb = _bridge_centerline(min(total_len, s + 0.8), total_len)
    dx, dz = xb - xa, zb - za
    d = math.hypot(dx, dz) or 1.0
    return (x, y, z, dx / d, dz / d)


def add_kornhausbruecke(scene: MapScene, sector_bbox: list[float]) -> None:
    """Build 1898 Kornhausbruecke: 114m parabolic dark-steel main arch, flanking
    approach steel arches, lattice spandrel columns, massive tapering sandstone piers
    descending to Aare floor, and railings strictly flanking live 9.6m road deck.
    """
    total_len = 430.0
    deck_half_w = 4.8         # 9.6m live carriageway + curb slab
    rail_offset = 4.55        # railings sit on outer edge, zero road intrusion
    arch_offset = 4.75        # twin outer ribbed steel arches flank the deck

    # 1. Live road deck ribbon (smooth piecewise segments + buried stone abutments)
    n_seg = 34
    ds = total_len / n_seg
    for i in range(n_seg):
        s0 = i * ds
        s1 = (i + 1) * ds
        x0, y0, z0, ux0, uz0 = _bridge_frame(s0, total_len)
        x1, y1, z1, ux1, uz1 = _bridge_frame(s1, total_len)
        # Right-hand lateral vector (east of south-bound travel)
        r0x, r0z = -uz0, ux0
        r1x, r1z = -uz1, ux1

        # Live deck top surface & underside slab
        w0 = deck_half_w - 0.35
        lx0, lz0 = x0 - r0x * w0, z0 - r0z * w0
        rx0, rz0 = x0 + r0x * w0, z0 + r0z * w0
        lx1, lz1 = x1 - r1x * w0, z1 - r1z * w0
        rx1, rz1 = x1 + r1x * w0, z1 + r1z * w0
        # Deck underside soffit (strictly below live .fsb viaduct road deck so zero road Z-fighting)
        _add_quad(
            scene,
            (lx0, y0 - 0.65, lz0),
            (lx1, y1 - 0.65, lz1),
            (rx1, y1 - 0.65, rz1),
            (rx0, y0 - 0.65, rz0),
            "BernSteelBridge",
            uv_scale=1.6,
        )
        # Deck fascia girder outer skirts
        _add_wall_quad(scene, (lx0, lz0), (lx1, lz1), y0 - 1.15, y0, "BernSteelBridge", 2.0)
        _add_wall_quad(scene, (rx1, rz1), (rx0, rz0), y1 - 1.15, y1, "BernSteelBridge", 2.0)

        # Flanking steel guardrail & sandstone balustrade parapet strictly outside live deck
        for side in (-1.0, 1.0):
            ox0 = x0 + r0x * rail_offset * side
            oz0 = z0 + r0z * rail_offset * side
            ox1 = x1 + r1x * rail_offset * side
            oz1 = z1 + r1z * rail_offset * side
            # Solid curb plinth (0.35m tall)
            _add_beam(
                scene,
                (ox0, y0 + 0.18, oz0),
                (ox1, y1 + 0.18, oz1),
                0.34,
                0.36,
                "BernSandstoneTrim" if i < 6 else "BernSteelBridge",
                uv_scale=2.0,
            )
            # Top steel handrail bar
            _add_beam(
                scene,
                (ox0, y0 + 1.18, oz0),
                (ox1, y1 + 1.18, oz1),
                0.12,
                0.14,
                "BernIronBlack",
                uv_scale=1.8,
            )
            # Vertical railing posts every segment + mid horizontal railings
            _add_beam(
                scene,
                (ox0, y0 + 0.78, oz0),
                (ox1, y1 + 0.78, oz1),
                0.07,
                0.08,
                "BernSteelBridge",
                uv_scale=1.8,
            )
            _add_beam(
                scene,
                (ox0, y0 + 0.50, oz0),
                (ox1, y1 + 0.50, oz1),
                0.06,
                0.07,
                "BernSteelBridge",
                uv_scale=1.8,
            )
            _add_beam(
                scene,
                (ox0, y0 + 0.20, oz0),
                (ox0, y0 + 1.22, oz0),
                0.11,
                0.11,
                "BernIronBlack",
                uv_scale=1.5,
            )

    # 2. Monumental 114m Parabolic Dark-Steel Main Arch across the Aare Gorge (s = 274..388 m)
    def add_steel_arch(
        s_start: float,
        span_len: float,
        rise: float,
        rib_h: float,
        rib_w: float,
        n_pts: int,
        spandrel_stride: int,
        add_cross_bracing: bool,
    ) -> float:
        base_y = _bridge_centerline(s_start, total_len)[1]
        # True 1898 Kornhausbruecke deck-arch: springs from deep sandstone gorge piers below
        # and rises gracefully to kiss the underside of the high-level viaduct deck!
        spring_y = base_y - rise - 1.4
        # Sample parabolic arch points
        arch_pts: list[tuple[float, float, float, float, float]] = []
        for k in range(n_pts + 1):
            frac = k / n_pts
            s = s_start + frac * span_len
            x, y_deck, z, ux, uz = _bridge_frame(s, total_len)
            rx, rz = -uz, ux
            arch_y = (y_deck - rise - 1.4) + rise * 4.0 * frac * (1.0 - frac)
            arch_pts.append((x, arch_y, z, rx, rz))

        # Twin parallel ribbed steel arch chords (east & west sides)
        for side in (-1.0, 1.0):
            for k in range(n_pts):
                x0, y0, z0, r0x, r0z = arch_pts[k]
                x1, y1, z1, r1x, r1z = arch_pts[k + 1]
                ox0, oz0 = x0 + r0x * arch_offset * side, z0 + r0z * arch_offset * side
                ox1, oz1 = x1 + r1x * arch_offset * side, z1 + r1z * arch_offset * side
                # Main arch rib box chord
                _add_beam(
                    scene,
                    (ox0, y0, oz0),
                    (ox1, y1, oz1),
                    rib_w,
                    rib_h,
                    "BernSteelBridge",
                    uv_scale=2.2,
                )
                # Second slender companion steel rib for classic 1898 built-up truss profile
                _add_beam(
                    scene,
                    (ox0, y0 + 0.42, oz0),
                    (ox1, y1 + 0.42, oz1),
                    rib_w * 0.55,
                    rib_h * 0.42,
                    "BernIronBlack",
                    uv_scale=2.0,
                )

        # Riveted spandrel lattice columns & X-bracing between arch rib and deck
        idx = 0
        while idx <= n_pts:
            x, arch_y, z, rx, rz = arch_pts[idx]
            _, y_deck, _, _, _ = _bridge_frame(s_start + (idx / n_pts) * span_len, total_len)
            # Spandrel column whenever arch sits below deck (or short crown strut where above)
            if y_deck - arch_y > 0.65:
                for side in (-1.0, 1.0):
                    px, pz = x + rx * arch_offset * side, z + rz * arch_offset * side
                    _add_beam(
                        scene,
                        (px, arch_y, pz),
                        (px, y_deck - 0.85, pz),
                        0.42,
                        0.42,
                        "BernSteelBridge",
                        uv_scale=2.0,
                    )
                    # Diagonal lattice strut toward crown/springing
                    if idx > 0 and (idx % max(1, spandrel_stride) == 0):
                        prev_x, prev_y, prev_z, prev_rx, prev_rz = arch_pts[idx - 1]
                        ppx, ppz = prev_x + prev_rx * arch_offset * side, prev_z + prev_rz * arch_offset * side
                        _add_beam(
                            scene,
                            (ppx, prev_y, ppz),
                            (px, y_deck - 0.85, pz),
                            0.22,
                            0.22,
                            "BernIronBlack",
                            uv_scale=2.0,
                        )
                # Transverse overhead cross floor-beam under deck
                lx, lz = x + rx * arch_offset, z + rz * arch_offset
                lx2, lz2 = x - rx * arch_offset, z - rz * arch_offset
                mid_y = max(arch_y + 0.5, y_deck - 1.25)
                _add_beam(
                    scene,
                    (lx, mid_y, lz),
                    (lx2, mid_y, lz2),
                    0.36,
                    0.46,
                    "BernSteelBridge",
                    uv_scale=2.0,
                )

            # Overhead steel cross-bracing & crown portal struts
            if add_cross_bracing and (idx % 2 == 0):
                lx, lz = x + rx * (arch_offset + 0.1), z + rz * (arch_offset + 0.1)
                rx_p, rz_p = x - rx * (arch_offset + 0.1), z - rz * (arch_offset + 0.1)
                _add_beam(
                    scene,
                    (lx, arch_y + 0.2, lz),
                    (rx_p, arch_y + 0.2, rz_p),
                    0.32,
                    0.38,
                    "BernSteelBridge",
                    uv_scale=2.0,
                )
                if idx + 2 <= n_pts:
                    nx, ny, nz, nrx, nrz = arch_pts[idx + 2]
                    nlx, nlz = nx + nrx * (arch_offset + 0.1), nz + nrz * (arch_offset + 0.1)
                    nrx_p, nrz_p = nx - nrx * (arch_offset + 0.1), nz - nrz * (arch_offset + 0.1)
                    _add_beam(
                        scene,
                        (lx, arch_y + 0.2, lz),
                        (nrx_p, ny + 0.2, nrz_p),
                        0.18,
                        0.18,
                        "BernIronBlack",
                        uv_scale=2.0,
                    )
                    _add_beam(
                        scene,
                        (rx_p, arch_y + 0.2, rz_p),
                        (nlx, ny + 0.2, nlz),
                        0.18,
                        0.18,
                        "BernIronBlack",
                        uv_scale=2.0,
                    )
            idx += spandrel_stride
        return spring_y

    # Main 114m parabolic ribbed dark-steel arch spanning the Aare gorge
    main_spring_y = add_steel_arch(
        s_start=274.0,
        span_len=114.0,
        rise=19.2,
        rib_h=1.85,
        rib_w=1.35,
        n_pts=14,
        spandrel_stride=2,
        add_cross_bracing=True,
    )

    # Flanking steel approach arches north of main arch (descending high bluff arches)
    add_steel_arch(
        s_start=184.0,
        span_len=86.0,
        rise=13.5,
        rib_h=1.35,
        rib_w=1.05,
        n_pts=10,
        spandrel_stride=2,
        add_cross_bracing=True,
    )
    add_steel_arch(
        s_start=94.0,
        span_len=86.0,
        rise=11.0,
        rib_h=1.25,
        rib_w=1.00,
        n_pts=10,
        spandrel_stride=2,
        add_cross_bracing=False,
    )

    # 3. Massive Tapering Cut-Stone Sandstone Piers descending to the Aare Floor
    #    Pier stations: s = 90 (Viktoriaplatz), 182, 272 (north main arch springing),
    #    388 (south main arch springing / Aare bank pier)
    pier_specs = [
        (12.0, 544.0, 9.5, 6.2, 3.8, 4.6),
        (86.0, 536.0, 12.5, 7.4, 4.2, 5.2),
        (180.0, 528.0, 18.0, 8.6, 4.6, 5.6),
        (271.0, 518.5, 26.5, 10.2, 5.2, 6.4),
        (388.0, 511.2, 18.5, 11.4, 5.6, 7.2),
    ]
    for s_p, y_top, y_foot, thick, w_bot, w_top in pier_specs:
        px, py_deck, pz, pux, puz = _bridge_frame(s_p, total_len)
        y0_pier = min(y_foot, Y_RIVER_FLOOR - 2.5)  # buried -2.5m below river floor / terrain
        y1_pier = min(y_top, py_deck - 0.9)
        # Tapered masonry pier represented as two stacked tapered courses (lower plinth + upper shaft)
        mid_y = 0.5 * (y0_pier + y1_pier)
        w_mid = 0.5 * (w_bot + w_top)
        t_mid = 0.5 * (thick + 0.55 * thick)
        # Outward 4-sided tapered shaft via custom quad quads
        hw0, ht0 = 0.5 * w_bot, 0.5 * thick
        hw1, ht1 = 0.5 * w_mid, 0.5 * t_mid
        hw2, ht2 = 0.5 * w_top, 0.5 * thick
        for (ya, yb, hwa, hta, hwb, htb) in (
            (y0_pier, mid_y, hw0, ht0, hw1, ht1),
            (mid_y, y1_pier, hw1, ht1, hw2, ht2),
        ):
            # 4 corners at ya and yb in bridge local frame (u=along bridge, v=across bridge)
            def _cp(hw: float, ht: float, y: float, su: float, sv: float) -> tuple[float, float, float]:
                return (
                    px + pux * hw * su - puz * ht * sv,
                    y,
                    pz + puz * hw * su + pux * ht * sv,
                )
            a_pp = _cp(hwa, hta, ya, 1, 1)
            a_pm = _cp(hwa, hta, ya, 1, -1)
            a_mm = _cp(hwa, hta, ya, -1, -1)
            a_mp = _cp(hwa, hta, ya, -1, 1)
            b_pp = _cp(hwb, htb, yb, 1, 1)
            b_pm = _cp(hwb, htb, yb, 1, -1)
            b_mm = _cp(hwb, htb, yb, -1, -1)
            b_mp = _cp(hwb, htb, yb, -1, 1)
            _add_quad(scene, a_pp, b_pp, b_pm, a_pm, "bern_sandstone_grey", uv_scale=2.6)
            _add_quad(scene, a_mm, b_mm, b_mp, a_mp, "bern_sandstone_grey", uv_scale=2.6)
            _add_quad(scene, a_mp, b_mp, b_pp, a_pp, "BernSandstoneDark", uv_scale=2.6)
            _add_quad(scene, a_pm, b_pm, b_mm, a_mm, "BernSandstoneDark", uv_scale=2.6)

        # Cut-stone ashlar impost capital & steel-bearing saddle at top of pier
        _add_oriented_box(
            scene,
            px,
            pz,
            math.atan2(puz, pux),
            w_top + 1.4,
            thick + 1.1,
            y1_pier - 1.2,
            y1_pier + 0.5,
            "BernSandstoneTrim",
            uv_scale=2.0,
            cap_top=True,
            cap_bottom=False,
        )
        # Stone plinth collar at water/bank level
        _add_oriented_box(
            scene,
            px,
            pz,
            math.atan2(puz, pux),
            w_bot + 1.8,
            thick + 1.6,
            Y_RIVER_FLOOR - 3.0,
            Y_RIVER_FLOOR + 2.4,
            "BernSandstoneDark",
            uv_scale=2.6,
            cap_top=True,
            cap_bottom=False,
        )

    # 4. Northern Viktoriaplatz masonry abutment wing walls & bridge portal pylons
    for s_ab, mat_ab in ((4.0, "bern_sandstone_grey"), (428.5, "BernSandstoneDark")):
        ax, ay, az, aux, auz = _bridge_frame(s_ab, total_len)
        yaw_ab = math.atan2(auz, aux)
        _add_oriented_box(
            scene,
            ax - aux * 2.0,
            az - auz * 2.0,
            yaw_ab,
            12.0,
            12.6,
            ay - 14.0,
            ay - 0.8,
            mat_ab,
            uv_scale=2.6,
            cap_top=True,
            cap_bottom=False,
        )
        # 1898 sandstone-granite portal obelisk pylons at bridge entry
        for side in (-1.0, 1.0):
            rx, rz = -auz, aux
            px_p = ax + aux * 2.5 + rx * 5.5 * side
            pz_p = az + auz * 2.5 + rz * 5.5 * side
            _add_box_axis(
                scene,
                px_p - 0.9,
                pz_p - 0.9,
                px_p + 0.9,
                pz_p + 0.9,
                ay - 3.0,
                ay + 4.2,
                "BernSandstoneTrim",
                uv_scale=2.0,
                cap_top=True,
            )

    # Tight masks for the two gorge piers strictly inside BN-009 bbox
    for s_m, hw_m, hl_m in ((271.0, 6.2, 7.0), (388.0, 6.6, 7.5)):
        mx, _, mz, mux, muz = _bridge_frame(s_m, total_len)
        _add_mask_rect(
            scene,
            mx - hl_m,
            mz - hw_m,
            mx + hl_m,
            mz + hw_m,
            sector_bbox,
        )


# ---------------------------------------------------------------------------
# 2. Kursaal Bern (Kornhausstrasse 3 / Schaenzlistrasse 71, ID 1239255)
# ---------------------------------------------------------------------------

def add_kursaal_bern(scene: MapScene, sector_bbox: list[float]) -> None:
    """Grand Belle-Epoque + glazed modernist congress hotel on northern bluff.

    Ground truth ID 1239255: cx=-146070.33, cz=476847.58, area=11021.9 m2,
    terrainmin=550.3 m, eave=34.5 m, ridge=35.95 m, dachmax=584.8 m.
    """
    y_base = 548.5    # buried -1.8m below terrainmin 550.3
    y_plinth = 551.6
    y_eave = 583.8
    y_ridge = 585.4

    # A. Iconic Circular Domed Kursaal Rotunda Pavilion (SW panoramic bluff)
    rx, rz = -146116.0, 476856.0
    r_rot = 20.5
    # Buried stone plinth drum (-1.8m skirt)
    _add_cyl_frustum(scene, rx, rz, r_rot + 1.2, r_rot + 0.8, y_base, y_plinth, 20, "BernSandstoneDark", 2.4)
    # Classical colonnaded main drum (2 stories)
    _add_cyl_frustum(scene, rx, rz, r_rot, r_rot, y_plinth, y_plinth + 13.5, 20, "BernPlasterCream", 2.4)
    # Panoramic glazed Belvedere gallery ring around rotunda
    _add_cyl_frustum(scene, rx, rz, r_rot + 0.35, r_rot + 0.35, y_plinth + 13.5, y_plinth + 22.0, 20, "BernGlassModern", 2.2)
    # Vertical sandstone pilasters around the glazed drum
    for i in range(10):
        ang = 2.0 * math.pi * i / 10.0
        px = rx + (r_rot + 0.65) * math.cos(ang)
        pz = rz + (r_rot + 0.65) * math.sin(ang)
        _add_box_axis(
            scene,
            px - 0.55,
            pz - 0.55,
            px + 0.55,
            pz + 0.55,
            y_plinth,
            y_plinth + 23.0,
            "BernSandstoneTrim",
            uv_scale=2.0,
            cap_top=False,
        )
    # Cornice ring + classical shallow white/copper dome
    _add_cyl_frustum(scene, rx, rz, r_rot + 1.3, r_rot + 1.1, y_plinth + 22.8, y_plinth + 24.4, 20, "BernSandstoneTrim", 2.0, cap_top=False)
    _add_cyl_frustum(scene, rx, rz, r_rot - 0.3, r_rot - 2.8, y_plinth + 24.4, y_plinth + 30.2, 20, "BernPlasterWhite", 2.0, cap_top=True)
    _add_cyl_frustum(scene, rx, rz, r_rot - 2.8, 3.2, y_plinth + 30.2, y_plinth + 32.4, 16, "BernCopperPatina", 2.0, cap_top=True)
    # Cupola lantern finial reaching ~585m (matching ground truth dachmax 584.8m)
    _add_cyl_frustum(scene, rx, rz, 2.2, 1.8, y_plinth + 32.4, y_plinth + 33.6, 10, "BernPlasterWhite", 2.0, cap_top=True)

    # B. Curved Panoramic Terrace wrapping the south/southwest rotunda overlooking Kornhausbruecke
    for k in range(12):
        a0 = math.radians(35.0 + k * 15.0)
        a1 = math.radians(35.0 + (k + 1) * 15.0)
        r_ter = r_rot + 6.8
        p0 = (rx + r_ter * math.cos(a0), rz + r_ter * math.sin(a0))
        p1 = (rx + r_ter * math.cos(a1), rz + r_ter * math.sin(a1))
        # Terrace slab + draped sandstone balustrade
        _add_wall_quad(scene, p1, p0, y_base, y_plinth, "BernSandstoneDark", 2.4)
        _add_wall_quad(scene, p1, p0, y_plinth + 0.95, y_plinth + 1.12, "BernSandstoneTrim", 1.8)
        # Top terrace deck sector (upward facing)
        p0_in = (rx + (r_rot + 0.2) * math.cos(a0), rz + (r_rot + 0.2) * math.sin(a0))
        p1_in = (rx + (r_rot + 0.2) * math.cos(a1), rz + (r_rot + 0.2) * math.sin(a1))
        _add_quad(
            scene,
            (p1_in[0], y_plinth, p1_in[1]),
            (p1[0], y_plinth, p1[1]),
            (p0[0], y_plinth, p0[1]),
            (p0_in[0], y_plinth, p0_in[1]),
            "BernSandstoneTrim",
            uv_scale=2.2,
        )

    # C. Grand Belle-Epoque Congress Hotel Main Wing along Kornhausstrasse / Schaenzlistrasse
    #    Base elevation preserved along footprint bbox [-146159..-145984, 476799..476905]
    #    Northern & eastern hotel body around (-146050, 476832) oriented ~+32 deg
    wing_cx, wing_cz = -146050.0, 476834.0
    wing_yaw = math.radians(28.0)
    # Main 6-story Belle-Epoque hotel block (34.5m eave)
    _add_oriented_box(
        scene, wing_cx, wing_cz, wing_yaw, 78.0, 34.0, y_base, y_plinth, "BernSandstoneDark", 2.6, cap_top=False
    )
    _add_oriented_box(
        scene, wing_cx, wing_cz, wing_yaw, 75.5, 31.5, y_plinth, y_eave, "BernPlasterCream", 2.4, cap_top=True
    )
    # Classical stone belt cornices & floor ledges
    for y_band in (y_plinth + 10.5, y_plinth + 21.5, y_eave - 0.8):
        _add_oriented_box(
            scene, wing_cx, wing_cz, wing_yaw, 77.2, 33.0, y_band, y_band + 0.65, "BernSandstoneTrim", 2.0, cap_top=True
        )
    # Hipped slate & copper corner pavilions on the main hotel block
    wux, wuz = math.cos(wing_yaw), math.sin(wing_yaw)
    wvx, wvz = -math.sin(wing_yaw), math.cos(wing_yaw)
    for su in (-24.0, 24.0):
        for sv in (-10.5, 10.5):
            px = wing_cx + wux * su + wvx * sv
            pz = wing_cz + wuz * su + wvz * sv
            _add_oriented_box(
                scene, px, pz, wing_yaw, 20.5, 15.5, y_eave, y_eave + 3.2, "BernPlasterCream", 2.4, cap_top=False
            )
            # Stepped hipped roof pyramid layers
            _add_cyl_frustum(scene, px, pz, 0.1, 0.1, y_eave, y_eave, 4, "BernRoofSlate")  # placeholder no-op
            _add_oriented_box(
                scene, px, pz, wing_yaw, 18.5, 13.5, y_eave + 3.2, y_eave + 5.8, "BernRoofSlate", 2.2, cap_top=True
            )
            _add_oriented_box(
                scene, px, pz, wing_yaw, 12.0, 7.8, y_eave + 5.8, y_eave + 8.0, "BernRoofSlate", 2.2, cap_top=True
            )

    # D. Glazed Modernist Congress Atrium bridging Rotunda & Hotel Wing
    atr_cx, atr_cz = -146080.0, 476828.0
    atr_yaw = math.radians(35.0)
    _add_oriented_box(
        scene, atr_cx, atr_cz, atr_yaw, 34.0, 22.0, y_base, y_plinth + 0.4, "BernSandstoneDark", 2.6, cap_top=False
    )
    _add_oriented_box(
        scene, atr_cx, atr_cz, atr_yaw, 32.5, 20.5, y_plinth + 0.4, y_eave - 2.4, "BernGlassModern", 2.0, cap_top=False
    )
    # Steel structural curtain-wall mullions wrapping the glazed atrium
    for iu in range(-3, 4):
        su = iu * 4.6
        for sv in (-10.3, 10.3):
            px = atr_cx + math.cos(atr_yaw) * su - math.sin(atr_yaw) * sv
            pz = atr_cz + math.sin(atr_yaw) * su + math.cos(atr_yaw) * sv
            _add_box_axis(
                scene, px - 0.24, pz - 0.24, px + 0.24, pz + 0.24,
                y_plinth + 0.4, y_eave - 2.4, "BernSteelBridge", 1.8, cap_top=False
            )
    # Atrium copper-patina roof overhang
    _add_oriented_box(
        scene, atr_cx, atr_cz, atr_yaw, 35.0, 23.0, y_eave - 2.4, y_eave + 1.4, "BernCopperPatina", 2.2, cap_top=True
    )

    # E. South-Eastern Viktoriaplatz Arcade Wing & Entrance Loggia (curving toward roundabout)
    east_cx, east_cz = -146008.0, 476868.0
    east_yaw = math.radians(72.0)
    _add_oriented_box(
        scene, east_cx, east_cz, east_yaw, 42.0, 22.0, y_base, y_plinth, "BernSandstoneDark", 2.6, cap_top=False
    )
    _add_oriented_box(
        scene, east_cx, east_cz, east_yaw, 40.0, 20.0, y_plinth, y_plinth + 26.5, "BernPlasterCream", 2.4, cap_top=True
    )
    # Recessed glazed arcade bays + sandstone piers facing Viktoriaplatz
    for iu in range(-4, 5):
        su = iu * 4.2
        px = east_cx + math.cos(east_yaw) * su - math.sin(east_yaw) * 11.0
        pz = east_cz + math.sin(east_yaw) * su + math.cos(east_yaw) * 11.0
        _add_box_axis(
            scene, px - 0.45, pz - 0.45, px + 0.45, pz + 0.45,
            y_plinth, y_plinth + 6.2, "BernSandstoneTrim", 2.0, cap_top=False
        )
        px2 = east_cx + math.cos(east_yaw) * su - math.sin(east_yaw) * 9.9
        pz2 = east_cz + math.sin(east_yaw) * su + math.cos(east_yaw) * 9.9
        _add_box_axis(
            scene, px2 - 1.6, pz2 - 0.25, px2 + 1.6, pz2 + 0.25,
            y_plinth + 1.2, y_plinth + 5.4, "BernGlassModern", 2.0, cap_top=False
        )
    # Hipped slate roof pavilion on east wing
    _add_oriented_box(
        scene, east_cx, east_cz, east_yaw, 38.5, 18.0, y_plinth + 26.5, y_plinth + 29.5, "BernRoofSlate", 2.2, cap_top=True
    )
    _add_oriented_box(
        scene, east_cx, east_cz, east_yaw, 26.0, 10.5, y_plinth + 29.5, y_plinth + 32.2, "BernRoofSlate", 2.2, cap_top=True
    )

    # F. Panoramic Window Ribbons on Kursaal main west/south facades
    for iu in range(-5, 6):
        su = iu * 6.2
        for sv in (-15.9, 15.9):
            px = wing_cx + wux * su + wvx * sv
            pz = wing_cz + wuz * su + wvz * sv
            _add_oriented_box(
                scene, px, pz, wing_yaw, 4.6, 0.35, y_plinth + 2.2, y_eave - 2.5, "BernGlassModern", 2.0, cap_top=False
            )

    # Tight mask clipped strictly inside Kursaal footprint (avoiding Viktoriaplatz carriageway)
    _add_mask_rect(scene, -146158.0, 476802.0, -145988.0, 476902.0, sector_bbox)


# ---------------------------------------------------------------------------
# 3. Viktoriastrasse 71 (ID 1239340)
# ---------------------------------------------------------------------------

def add_viktoriastrasse_71(scene: MapScene, sector_bbox: list[float]) -> None:
    """Modern terraced hillside institutional/institutional tower complex.

    Ground truth ID 1239340: cx=-145792.85, cz=476792.03, area=3253.4 m2,
    terrainmin=556.91 m, eave=41.13 m, ridge=42.32 m, dachmax=598.04 m.
    """
    cx, cz = -145792.85, 476792.03
    y_base = 555.0          # buried -1.91m below terrainmin 556.91
    y_podium = 563.5
    y_eave = 596.5
    y_roof = 597.8
    yaw = math.radians(24.0)

    # Stepped cut-stone retaining podium grounding into steep hillside
    _add_oriented_box(scene, cx, cz, yaw, 76.0, 74.0, y_base, y_podium, "BernSandstoneDark", 2.8, cap_top=True)
    _add_oriented_box(scene, cx, cz, yaw, 74.5, 66.0, y_podium, y_podium + 0.7, "bern_sandstone_grey", 2.6, cap_top=False)

    # Two offset stepped towers (west/south terrace & east/north main slab)
    ux, uz = math.cos(yaw), math.sin(yaw)
    vx, vz = -math.sin(yaw), math.cos(yaw)

    # South-west stepped terrace slab (reaches full 41m height)
    t1_x = cx - ux * 12.0 - vx * 4.0
    t1_z = cz - uz * 12.0 - vz * 4.0
    _add_oriented_box(scene, t1_x, t1_z, yaw, 44.0, 26.0, y_podium + 0.7, y_eave, "BernPlasterCream", 2.4, cap_top=False)
    _add_oriented_box(scene, t1_x, t1_z, yaw, 45.2, 27.2, y_eave, y_eave + 0.8, "BernSandstoneTrim", 2.0, cap_top=False)
    _add_oriented_box(scene, t1_x, t1_z, yaw, 42.5, 24.5, y_eave + 0.8, y_roof, "BernRoofFlatGravel", 2.2, cap_top=True)

    # North-east companion wing (stepped 6m lower)
    t2_x = cx + ux * 14.0 + vx * 6.0
    t2_z = cz + uz * 14.0 + vz * 6.0
    _add_oriented_box(scene, t2_x, t2_z, yaw, 38.0, 26.0, y_podium + 0.7, y_eave - 6.0, "BernPlasterWhite", 2.4, cap_top=False)
    _add_oriented_box(scene, t2_x, t2_z, yaw, 39.2, 27.2, y_eave - 6.0, y_eave - 5.2, "BernSandstoneTrim", 2.0, cap_top=False)
    _add_oriented_box(scene, t2_x, t2_z, yaw, 36.5, 24.5, y_eave - 5.2, y_eave - 4.0, "BernRoofFlatGravel", 2.2, cap_top=True)

    # Vertical glazed stair/core bay & recessed balcony bands
    _add_oriented_box(scene, cx, cz, yaw, 12.0, 18.0, y_podium + 0.7, y_eave + 0.5, "BernGlassModern", 2.0, cap_top=False)
    # Horizontal floor spandrel ribbons on both towers
    n_floors = 11
    for fl in range(n_floors):
        yf = y_podium + 2.8 + fl * 3.55
        if yf < y_eave:
            _add_oriented_box(scene, t1_x, t1_z, yaw, 44.5, 26.6, yf, yf + 1.35, "BernGlassModern", 2.0, cap_top=False)
        if yf < y_eave - 6.5:
            _add_oriented_box(scene, t2_x, t2_z, yaw, 38.5, 26.6, yf, yf + 1.35, "BernGlassModern", 2.0, cap_top=False)

    # Rooftop mechanical penthouse & elevator overrun (reaching 598.1m matching dachmax)
    _add_box_axis(
        scene,
        t1_x - 6.5,
        t1_z - 5.0,
        t1_x + 6.5,
        t1_z + 5.0,
        y_roof,
        y_roof + 1.6,
        "BernPlasterGrey",
        uv_scale=2.0,
        cap_top=True,
    )

    # Tight mask strictly inside Viktoriastrasse 71 footprint
    _add_mask_rect(scene, -145850.0, 476748.0, -145765.0, 476839.0, sector_bbox)


# ---------------------------------------------------------------------------
# 4. Altenbergsteg Suspension Footbridge across the Aare
# ---------------------------------------------------------------------------

def add_altenbergsteg(scene: MapScene, sector_bbox: list[float]) -> None:
    """Slender suspension footbridge across the Aare east of Kornhausbruecke.

    Spans the river gorge near the southern bank from Altenbergstrasse bank
    (-145946, 477198) across the Aare (-145912, 477246), deck at Y=502.5m,
    A-frame steel/plaster pylons rising to Y=521.5m with catenary suspension cables.
    """
    x0, z0 = -145946.0, 477192.0
    x1, z1 = -145908.0, 477248.0
    dx, dz = x1 - x0, z1 - z0
    span = math.hypot(dx, dz)
    ux, uz = dx / span, dz / span
    rx, rz = -uz, ux

    y_deck0 = 506.0
    y_deck1 = 500.5
    y_tower_top = 520.5
    y_foot = Y_RIVER_FLOOR - 2.2

    # Deck & suspension geometry
    n_seg = 10
    deck_half_w = 1.75
    tower_pts: list[tuple[float, float, float]] = []

    for i in range(n_seg + 1):
        t = i / n_seg
        px = x0 + dx * t
        pz = z0 + dz * t
        yd = y_deck0 + (y_deck1 - y_deck0) * t - 1.2 * math.sin(math.pi * t)
        tower_pts.append((px, yd, pz))

    # Footbridge walkway deck + underside steel box girder
    for i in range(n_seg):
        xa, ya, za = tower_pts[i]
        xb, yb, zb = tower_pts[i + 1]
        lxa, lza = xa - rx * deck_half_w, za - rz * deck_half_w
        rxa, rza = xa + rx * deck_half_w, za + rz * deck_half_w
        lxb, lzb = xb - rx * deck_half_w, zb - rz * deck_half_w
        rxb, rzb = xb + rx * deck_half_w, zb + rz * deck_half_w
        # Walkway deck top + bottom
        _add_quad(scene, (lxa, ya, lza), (lxb, yb, lzb), (rxb, yb, rzb), (rxa, ya, rza), "BernWoodDark", 2.0)
        _add_quad(scene, (lxa, ya - 0.45, lza), (rxa, ya - 0.45, rza), (rxb, yb - 0.45, rzb), (lxb, yb - 0.45, lzb), "BernSteelBridge", 2.0)
        # Side steel girder stringers & handrail cables
        _add_wall_quad(scene, (lxa, lza), (lxb, lzb), ya - 0.45, ya, "BernSteelBridge", 2.0)
        _add_wall_quad(scene, (rxb, rzb), (rxa, rza), yb - 0.45, yb, "BernSteelBridge", 2.0)
        for side in (-1.0, 1.0):
            oxa, oza = xa + rx * (deck_half_w + 0.08) * side, za + rz * (deck_half_w + 0.08) * side
            oxb, ozb = xb + rx * (deck_half_w + 0.08) * side, zb + rz * (deck_half_w + 0.08) * side
            _add_beam(scene, (oxa, ya + 1.05, oza), (oxb, yb + 1.05, ozb), 0.07, 0.08, "BernSteelBridge", 1.8)
            _add_beam(scene, (oxa, ya + 0.55, oza), (oxb, yb + 0.55, ozb), 0.05, 0.05, "BernIronBlack", 1.8)

    # Two slender A-frame suspension pylons + river abutment piers descending to Aare floor
    for idx_p, x_deck_bias in ((2, 2.0), (8, 2.0)):
        bx, by, bz = tower_pts[idx_p]
        tx = bx - ux * 0.6
        tz = bz - uz * 0.6
        # Concrete/stone pier footing descending deep below river floor
        _add_oriented_box(
            scene, tx, tz, math.atan2(uz, ux), 4.2, 4.4, y_foot, by - 0.3, "BernSandstoneDark", 2.6, cap_top=True
        )
        # Twin inclined steel/white pylons forming A-frame over deck
        for side in (-1.0, 1.0):
            foot_x = tx + rx * 2.3 * side
            foot_z = tz + rz * 2.3 * side
            top_x = tx + rx * 0.65 * side
            top_z = tz + rz * 0.65 * side
            _add_beam(
                scene,
                (foot_x, by - 0.5, foot_z),
                (top_x, y_tower_top, top_z),
                0.55,
                0.55,
                "BernSteelBridge",
                uv_scale=2.0,
            )
            # Main parabolic/catenary suspension cable from pylon top to banks & midspan
            cable_pts: list[tuple[float, float, float]] = []
            for k in range(n_seg + 1):
                cx_k, cy_k, cz_k = tower_pts[k]
                dist_t = abs(k - idx_p) / n_seg
                sag = 2.6 * (1.0 - (k / n_seg - idx_p / n_seg) ** 2 * 12.0)
                cy_cab = min(y_tower_top - 0.3, cy_k + 1.4 + max(0.0, sag) * 0.6 + 5.0 * abs(k - idx_p) * 0.5)
                cx_k += rx * (deck_half_w + 0.15) * side
                cz_k += rz * (deck_half_w + 0.15) * side
                cable_pts.append((cx_k, cy_cab, cz_k))
            for k in range(n_seg):
                p0 = cable_pts[k]
                p1 = cable_pts[k + 1]
                _add_beam(scene, p0, p1, 0.14, 0.16, "BernIronBlack", 1.8)
                # Vertical hangers
                dxk, dyk, dzk = tower_pts[k]
                hx = dxk + rx * (deck_half_w + 0.12) * side
                hz = dzk + rz * (deck_half_w + 0.12) * side
                _add_beam(scene, (hx, dyk + 0.05, hz), p0, 0.06, 0.06, "BernIronBlack", 1.8)

    _add_mask_rect(scene, -145948.0, 477182.0, -145904.0, 477249.0, sector_bbox)


# ---------------------------------------------------------------------------
# 5. Viktoriaplatz Roundabout Island & Walk_011 Cut-Stone Retaining Walls
# ---------------------------------------------------------------------------

def add_viktoriaplatz_and_walls(scene: MapScene, sector_bbox: list[float]) -> None:
    """Viktoriaplatz central stone fountain island + steep cut-stone sandstone
    retaining walls along Kornhausstrasse / Schaenzlihalde matching walk_011.
    """
    # Central Viktoriaplatz roundabout island (outside live carriageway ring)
    rx, rz = -146038.0, 476826.0
    _add_cyl_frustum(scene, rx, rz, 6.4, 6.0, 547.0, 551.0, 16, "BernSandstoneTrim", 2.2, cap_top=True)
    _add_cyl_frustum(scene, rx, rz, 3.2, 2.8, 551.0, 552.1, 12, "BernSandstoneDark", 2.0, cap_top=True)
    # Ornamental fountain pedestal & basin
    _add_cyl_frustum(scene, rx, rz, 1.2, 0.75, 552.1, 554.8, 10, "BernPlasterCream", 2.0, cap_top=True)

    # Walk_011 towering cut-stone sandstone retaining walls (6-8.5m tall, mossy ashlar)
    wall_runs = [
        # (pts, height, thickness, mat)
        (
            [(-146120.0, 476912.0), (-146148.0, 476944.0), (-146178.0, 476972.0)],
            7.6,
            1.15,
            "bern_sandstone_grey",
        ),
        (
            [(-146064.0, 477038.0), (-146074.0, 477072.0), (-146088.0, 477108.0)],
            8.4,
            1.2,
            "BernSandstoneDark",
        ),
        (
            [(-145946.0, 477078.0), (-145968.0, 477110.0), (-145988.0, 477140.0)],
            6.8,
            1.05,
            "bern_sandstone_grey",
        ),
        (
            [(-146158.0, 477128.0), (-146132.0, 477158.0), (-146110.0, 477186.0)],
            5.6,
            0.95,
            "bern_sandstone_grey",
        ),
    ]
    for pts, h_wall, thick, mat in wall_runs:
        for i in range(len(pts) - 1):
            p0, p1 = pts[i], pts[i + 1]
            dx, dz = p1[0] - p0[0], p1[1] - p0[1]
            seg_len = math.hypot(dx, dz)
            yaw = math.atan2(dz, dx)
            mx, mz = 0.5 * (p0[0] + p1[0]), 0.5 * (p0[1] + p1[1])
            # Base ground reference interpolated from local bluff elevation
            y_ground = 532.0 + (mx + 146080.0) * 0.08
            y_bot = y_ground - 2.0
            y_top = y_ground + h_wall
            _add_oriented_box(
                scene, mx, mz, yaw, seg_len + 0.3, thick, y_bot, y_top, mat, uv_scale=2.8, cap_top=True
            )
            # Thick cut-stone coping cap & thin steel handrail along wall crest
            _add_oriented_box(
                scene, mx, mz, yaw, seg_len + 0.4, thick + 0.28, y_top, y_top + 0.24, "BernSandstoneTrim", uv_scale=2.0, cap_top=True
            )
            _add_beam(
                scene,
                (p0[0], y_top + 1.05, p0[1]),
                (p1[0], y_top + 1.05, p1[1]),
                0.08,
                0.09,
                "BernIronBlack",
                uv_scale=1.8,
            )
            _add_beam(
                scene,
                (p0[0], y_top + 0.24, p0[1]),
                (p0[0], y_top + 1.08, p0[1]),
                0.09,
                0.09,
                "BernIronBlack",
                uv_scale=1.8,
            )


# ---------------------------------------------------------------------------
# Main builder entry point
# ---------------------------------------------------------------------------

def build_bn009(max_trees: int = 150) -> None:
    tiles = bern_kit.tiles_for_bbox(SECTOR_BBOX, pad=140.0)
    if not tiles:
        raise RuntimeError(f"No ch-bern FSB tiles found for {SECTOR_ID}")

    scene = MapScene(
        name="bn009_hero",
        tiles=tiles,
        anchor_xz=ANCHOR_XZ,
        radius=750.0,
    )
    bern_kit.register_bern_materials(scene)

    # 1. Bespoke 1:1 hero architectural landmarks
    add_kornhausbruecke(scene, SECTOR_BBOX)
    add_kursaal_bern(scene, SECTOR_BBOX)
    add_viktoriastrasse_71(scene, SECTOR_BBOX)
    add_altenbergsteg(scene, SECTOR_BBOX)
    add_viktoriaplatz_and_walls(scene, SECTOR_BBOX)

    # Ensure masks remain pairwise disjoint and strictly inside BN-009 bbox
    scene.masks = bern_kit.make_disjoint_masks(scene.masks, SECTOR_BBOX)

    # 2. Export hero GLB (<= 3.45 MiB, tight clipped disjoint masks, buried -1.8m skirts)
    hero_entry = bern_kit.export_bern_scene_glb(
        scene,
        block_id="bn009_hero",
        sector_id=SECTOR_ID,
        display_name="BN-009 Hero: Kornhausbruecke, Kursaal Bern, Viktoriastrasse 71 & Altenbergsteg",
        sector_bbox=SECTOR_BBOX,
        max_mib=3.45,
        radius=750.0,
    )

    # 3. Delegate remaining BN-009 urban fabric, fountains, trams, Swiss furniture & native trees
    generic.build_sector(
        SECTOR_ID,
        exclude_building_ids=HERO_IDS,
        extra_entries=[hero_entry],
        max_trees=max_trees,
        register=True,
    )


def _parse_max_trees() -> int:
    parser = argparse.ArgumentParser(description="Build BN-009 hero sector GLB and register entries.")
    parser.add_argument("--max-trees", type=int, default=150, help="Maximum municipal trees to register")
    args, _ = parser.parse_known_args()
    return max(0, int(args.max_trees))


if __name__ == "__main__":
    build_bn009(max_trees=_parse_max_trees())
