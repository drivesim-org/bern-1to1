#!/usr/bin/env python3
"""Bespoke 1:1 hero architectural builder for Sector BN-010 (Lorrainebruecke,
Kunstmuseum Bern, Reitschule/Schuetzenmatte & railway viaduct stone arches).

Produces `qa_data_root/game_assets/landmarks/bn010_hero.glb` (<= 3.45 MiB, buried skirts
-1.8 m, 0 baked trees, 0 Cyrillic, tight disjoint masks strictly inside BN-010 bbox) and
delegates the remaining urban fabric, fountains, tram corridors, Swiss furniture, and
native municipal trees to `build_bern_sector_generic.build_sector`.
"""

from __future__ import annotations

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
#   191681594 -> Kunstmuseum Bern (Hodlerstrasse 12, 33 m)
#   1230759   -> Kunstmuseum glazed modernist sculpture gallery wing (Hodlerstrasse 12a)
#   2244211   -> Reitschule / Reithalle 1897 vaulted riding hall (Lorrainestrasse 3e)
#   504011822 -> Reitschule annex / Schuetzenmatte courtyard wing (Lorrainestrasse 3n)
HERO_IDS: set[str] = {
    "191681594",
    "1230759",
    "2244211",
    "504011822",
}

SECTOR_ID = "BN-010"
SECTOR_BBOX = [-146550.0, 476700.0, -146250.0, 477250.0]
ANCHOR_XZ = (-146400.0, 476975.0)


# ---------------------------------------------------------------------------
# Low-level geometric helpers (strictly outward normals, buried skirts, SOF0-safe)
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
    """Add a vertical wall quad along world segment p0->p1 with outward normal to the left of traversal."""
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
    """Axis-aligned box in world XZ with outward normals and optional top/bottom caps."""
    xa, xb = (x0, x1) if x0 <= x1 else (x1, x0)
    za, zb = (z0, z1) if z0 <= z1 else (z1, z0)
    m = scene.mesh
    loc = scene.to_local
    # Outward vertical walls. In world (X East, Z South), top-down XZ has Y-up if Z points South,
    # so a polygon with x increasing then z decreasing (or z increasing) has normal:
    # For vertical quad (a, b, c, d) in local Blender (X East, Y North=-Z_South, Z Up=-Y_world):
    # Outward normals:
    #   North face (za):  (xa,zb)->(xb,zb)? Wait: za is North (-Z), so outward is -Z_world (+Y_local).
    #   In world (wx, wy, wz), edge (wx0, wz0)->(wx1, wz1) has local (lx0, ly0, lz0)->(lx1, ly1, lz1)
    #   where lx = wx, ly = -wz, lz = wy.
    #   Cross((lx1-lx0, ly1-ly0, 0), (0, 0, +dy)) = (ly1-ly0, -(lx1-lx0), 0) = (-(wz1-wz0), -(wx1-wx0), 0).
    #   In world (wx, wz) that is (-dz, -dx). So outward normal (-dz, -dx) occurs when traversing CCW in (wx, -wz)
    #   i.e., North face (za, replacing wz with zb>za): dx=+1, dz=0 -> normal (0, -1) = North! Correct!
    #   East face (xb): dx=0, dz=+1 -> normal (-1, 0) = West if going +z; so go zb->za (dz=-1 -> +1 East)!
    #   South face (zb): dx=-1, dz=0 -> normal (0, +1) = South!
    #   West face (xa): dx=0, dz=-1 -> normal (+1, 0) = East if going za->zb? Wait: (-dz, -dx) = (+1, 0)=East, so reverse zb->za for West (-1,0)!
    # Let's verify all 4:
    #   1. North wall (wz=za): (xa, za) -> (xb, za): dx=+(xb-xa), dz=0 => normal (0, -dx) = North. OK!
    #   2. East wall  (wx=xb): (xb, zb) -> (xb, za): dx=0, dz=-(zb-za) => normal (+(zb-za), 0) = East. OK!
    #   3. South wall (wz=zb): (xb, zb) -> (xa, zb): dx=-(xb-xa), dz=0 => normal (0, +(xb-xa)) = South. OK!
    #   4. West wall  (wx=xa): (xa, za) -> (xa, zb): dx=0, dz=+(zb-za) => normal (-(zb-za), 0) = West. OK!
    walls = [
        ((xa, za), (xb, za)),
        ((xb, zb), (xb, za)),
        ((xb, zb), (xa, zb)),
        ((xa, za), (xa, zb)),
    ]
    for p0, p1 in walls:
        _add_wall_quad(scene, p0, p1, y0, y1, mat, uv_scale=uv_scale)
    if cap_top and y1 > y0:
        # Top cap: +Z local = +Y world. Use force_up=True with consistent loop.
        m.add_quad_auto_uv(
            loc(xa, y1, za),
            loc(xb, y1, za),
            loc(xb, y1, zb),
            loc(xa, y1, zb),
            mat,
            uv_scale=uv_scale,
            force_up=True,
        )
    if cap_bottom and y1 > y0:
        m.add_quad_auto_uv(
            loc(xa, y0, zb),
            loc(xb, y0, zb),
            loc(xb, y0, za),
            loc(xa, y0, za),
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
    """Oriented rectangular prism in world XZ (length along ux=cos(yaw), uz=sin(yaw))."""
    hl = length * 0.5
    hw = width * 0.5
    c = math.cos(yaw_rad)
    s = math.sin(yaw_rad)
    # Local (u along length, v along perp (-s, c))
    px, pz = -s, c
    corners = [
        (cx - c * hl - px * hw, cz - s * hl - pz * hw),
        (cx + c * hl - px * hw, cz + s * hl - pz * hw),
        (cx + c * hl + px * hw, cz + s * hl + pz * hw),
        (cx - c * hl + px * hw, cz - s * hl + pz * hw),
    ]
    # Adjust winding so edges follow the verified outward convention:
    # North->East->South->West CCW in (wx, -wz) means signed area in (wx, wz) < 0.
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
    if cap_top:
        m.add_quad_auto_uv(
            loc(corners[0][0], y1, corners[0][1]),
            loc(corners[1][0], y1, corners[1][1]),
            loc(corners[2][0], y1, corners[2][1]),
            loc(corners[3][0], y1, corners[3][1]),
            mat,
            uv_scale=uv_scale,
            force_up=True,
        )
    if cap_bottom:
        m.add_quad_auto_uv(
            loc(corners[3][0], y0, corners[3][1]),
            loc(corners[2][0], y0, corners[2][1]),
            loc(corners[1][0], y0, corners[1][1]),
            loc(corners[0][0], y0, corners[0][1]),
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
    uv_scale: float = 1.8,
    cap_top: bool = True,
) -> None:
    """Vertical N-sided prism/column frustum with outward normals."""
    m = scene.mesh
    loc = scene.to_local
    # Clockwise in XZ (angle decreasing) -> outward normals matching verified convention
    ring0 = []
    ring1 = []
    for i in range(sides):
        ang = -2.0 * math.pi * i / sides
        ring0.append((cx + math.cos(ang) * r0, cz + math.sin(ang) * r0))
        ring1.append((cx + math.cos(ang) * r1, cz + math.sin(ang) * r1))
    for i in range(sides):
        j = (i + 1) % sides
        m.add_quad_auto_uv(
            loc(ring0[i][0], y0, ring0[i][1]),
            loc(ring0[j][0], y0, ring0[j][1]),
            loc(ring1[j][0], y1, ring1[j][1]),
            loc(ring1[i][0], y1, ring1[i][1]),
            mat,
            uv_scale=uv_scale,
        )
    if cap_top and r1 > 0.03:
        pts = [_loc(scene, x, y1, z) for x, z in reversed(ring1)]
        m.add_poly_world(pts, mat)


def _add_recessed_window(
    scene: MapScene,
    cx: float,
    cz: float,
    y0: float,
    y1: float,
    width: float,
    yaw_rad: float,
    frame_mat: str = "WhiteFrameDE",
    glass_mat: str = "THA7WindowAtlasDE",
    arched: bool = False,
    arch_mat: str = "BernSandstoneTrim",
) -> None:
    """Place an exterior recessed window with crisp frame, glass, sill, and optional stone arch lintel."""
    ux, uz = math.cos(yaw_rad), math.sin(yaw_rad)
    px, pz = -uz, ux
    hw = width * 0.5
    m = scene.mesh
    loc = scene.to_local

    def quad_plane(p_a, p_b, p_c, p_d, mat, off, uv_scale=1.0):
        pa = _loc(scene, p_a[0] + px * off, p_a[1], p_a[2] + pz * off)
        # Wait: use explicit helper below for clean normal orientation
        return

    # Explicit outward normal along (px, pz) = (-uz, ux).
    # For edge traversal p0->p1 along (ux, uz), outward normal is (-uz, ux) = (px, pz).
    # So if local quad p_left->p_right along (ux, uz) is traversed left-to-right, normal is (px, pz).
    def place_quad(off: float, u0: float, u1: float, v0: float, v1: float, mat: str, uv_scale: float = 1.0):
        x0, z0 = cx + ux * u0 + px * off, cz + uz * u0 + pz * off
        x1, z1 = cx + ux * u1 + px * off, cz + uz * u1 + pz * off
        m.add_quad_auto_uv(
            loc(x0, v0, z0),
            loc(x1, v0, z1),
            loc(x1, v1, z1),
            loc(x0, v1, z0),
            mat,
            uv_scale=uv_scale,
        )

    # Outer stone trim / frame (+0.05m proud)
    place_quad(0.05, -hw - 0.14, hw + 0.14, y0 - 0.14, y1 + 0.14, frame_mat, uv_scale=1.0)
    # Window glass (+0.085m proud, THA7 night-shader safe)
    place_quad(0.085, -hw, hw, y0, y1, glass_mat, uv_scale=2.2)
    # Stone sill slab (+0.18m)
    place_quad(0.12, -hw - 0.20, hw + 0.20, y0 - 0.18, y0 - 0.02, arch_mat, uv_scale=1.4)
    # Vertical mullion bar
    place_quad(0.105, -0.05, 0.05, y0, y1, frame_mat, uv_scale=1.0)
    if arched:
        # Stone lintel arch header (+0.14m)
        place_quad(0.11, -hw - 0.18, hw + 0.18, y1 + 0.04, y1 + 0.42, arch_mat, uv_scale=1.4)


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
# 1. Lorrainebruecke (1930 monumental reinforced-concrete open-spandrel arch bridge)
# ---------------------------------------------------------------------------

def add_lorrainebruecke(scene: MapScene, sector_bbox: list[float]) -> None:
    """Build the 1930 Lorrainebruecke: 82 m span open-spandrel parabolic concrete main arch
    across the Aare gorge (~38 m above river), rhythmic vertical spandrel columns, flanking
    viaduct arches, and concrete/stone parapets flanking the live FSB roadway (zero road obstruction)."""
    # Exact axis fitted to live FSB road across the Aare gorge (SW -> NE)
    sw_x, sw_z = -146520.4, 476953.5
    ne_x, ne_z = -146379.8, 476828.5
    dx, dz = ne_x - sw_x, ne_z - sw_z
    total_len = math.hypot(dx, dz)
    ux, uz = dx / total_len, dz / total_len
    yaw = math.atan2(uz, ux)
    # Perpendicular vector pointing NW / upstream (-uz, ux)
    px, pz = -uz, ux

    mid_x = 0.5 * (sw_x + ne_x)
    mid_z = 0.5 * (sw_z + ne_z)

    def pt(s: float, n: float) -> tuple[float, float]:
        """World (x, z) at longitudinal offset s along bridge axis and lateral offset n."""
        return (mid_x + ux * s + px * n, mid_z + uz * s + pz * n)

    # Deck elevation reference along the bridge (smoothly interpolates SW 533.0 -> NE 534.4)
    def deck_y(s: float) -> float:
        t = max(0.0, min(1.0, (s + total_len * 0.5) / total_len))
        return 533.0 + 1.4 * t

    # River bed / bottom reference
    river_y = 495.4
    skirt_bot = 493.4  # buried >= 2 m into riverbed / abutments

    # Bridge clear deck half-width (live FSB roadway is ~10.6 m wide; inner parapet lip at +-5.45 m leaves ZERO obstacle)
    # Deck concrete slab extends n in [-6.1, +6.1], bottom thickness 0.72 m
    n_slab = 6.15
    deck_thick = 0.72
    n_rib = 2.65  # dual arch ribs at n = -2.65 m and +2.65 m (1930 Lorrainebruecke twin-leg arch!)
    rib_w = 1.15
    rib_h = 1.25

    # --- A. Main 82 m parabolic concrete arch (open-spandrel twin ribs) ---
    arch_span = 82.0
    arch_half = arch_span * 0.5  # 41.0 m
    # Crown underside at y = 529.6 (deck underside ~ 533.0 - 0.78 = 532.2 -> ~2.6 m spandrel depth at crown)
    # Springing at y = 497.2 (just above river floor, deep abutment piers down to 493.4)
    crown_y = 529.4
    spring_y = 497.0
    arch_rise = crown_y - spring_y  # 32.4 m rise over 82 m span

    def arch_bottom_y(s: float) -> float:
        # Parabolic arch: y(s) = crown_y - arch_rise * (s / arch_half)^2
        t = max(-1.0, min(1.0, s / arch_half))
        return crown_y - arch_rise * (t * t)

    def arch_top_y(s: float) -> float:
        return arch_bottom_y(s) + rib_h

    n_seg = 24
    for rib_side in (-n_rib, n_rib):
        n_a = rib_side - rib_w * 0.5
        n_b = rib_side + rib_w * 0.5
        for i in range(n_seg):
            s0 = -arch_half + (arch_span * i) / n_seg
            s1 = -arch_half + (arch_span * (i + 1)) / n_seg
            # Bottom face (soffit, facing down)
            a0 = pt(s0, n_a)
            a1 = pt(s1, n_a)
            b0 = pt(s0, n_b)
            b1 = pt(s1, n_b)
            yb0, yb1 = arch_bottom_y(s0), arch_bottom_y(s1)
            yt0, yt1 = arch_top_y(s0), arch_top_y(s1)
            loc = scene.to_local
            # Soffit underside (facing -Y_world = -Z_local)
            scene.mesh.add_quad_auto_uv(
                loc(b0[0], yb0, b0[1]),
                loc(b1[0], yb1, b1[1]),
                loc(a1[0], yb1, a1[1]),
                loc(a0[0], yb0, a0[1]),
                "BernRetainingConcrete",
                uv_scale=2.8,
            )
            # Upper face of rib
            scene.mesh.add_quad_auto_uv(
                loc(a0[0], yt0, a0[1]),
                loc(a1[0], yt1, a1[1]),
                loc(b1[0], yt1, b1[1]),
                loc(b0[0], yt0, b0[1]),
                "BernRetainingConcrete",
                uv_scale=2.8,
                force_up=True,
            )
            # Outer/inner side faces of each rib
            _add_wall_quad(scene, a0, a1, yb0, yt0, "BernRetainingConcrete", uv_scale=2.6)
            _add_wall_quad(scene, b0, b1, yb0, yt0, "BernRetainingConcrete", uv_scale=2.6)

    # Solid transverse cross-walls connecting the twin arch ribs every ~10 m along the arch
    n_cross = 7
    for ci in range(n_cross):
        t_c = -0.82 + (1.64 * ci) / (n_cross - 1)
        sc = t_c * arch_half
        y_cb = arch_bottom_y(sc)
        y_ct = y_cb + rib_h * 0.85
        cx_c, cz_c = pt(sc, 0.0)
        _add_oriented_box(
            scene,
            cx_c,
            cz_c,
            y_cb,
            y_ct,
            1.05,
            n_rib * 2.0 - rib_w,
            yaw,
            "BernRetainingConcrete",
            uv_scale=2.4,
            cap_top=True,
        )

    # --- B. Monumental abutment piers & springing haunches (buried -1.8m+ into gorge banks) ---
    for side_sign in (-1.0, 1.0):
        s_abut = side_sign * arch_half
        ax, az = pt(s_abut, 0.0)
        # Massive twin abutment piers down to riverbed
        _add_oriented_box(
            scene,
            ax,
            az,
            skirt_bot,
            spring_y + 1.2,
            6.2,
            13.4,
            yaw,
            "BernRetainingConcrete",
            uv_scale=2.8,
            cap_top=False,
        )
        # Corner pilasters at springing
        for rib_side in (-n_rib, n_rib):
            tx, tz = pt(s_abut - side_sign * 2.4, rib_side)
            _add_oriented_box(
                scene,
                tx,
                tz,
                skirt_bot,
                arch_bottom_y(s_abut) + 0.8,
                2.6,
                2.0,
                yaw,
                "BernRetainingConcrete",
                uv_scale=2.4,
                cap_top=False,
            )

    # --- C. Rhythmic vertical open-spandrel concrete columns between arch ribs and deck ---
    # 13 pairs of slender spandrel columns following the parabolic profile on both twin ribs
    n_cols = 15
    for ci in range(n_cols):
        # Skip immediate abutment springing where piers sit
        s_c = -39.0 + (78.0 * ci) / (n_cols - 1)
        y_arch_top = arch_top_y(s_c)
        y_deck_bot = deck_y(s_c) - deck_thick
        col_h = y_deck_bot - y_arch_top
        if col_h < 0.85:
            continue
        for rib_side in (-n_rib, n_rib):
            cx_c, cz_c = pt(s_c, rib_side)
            # Main column shaft
            _add_oriented_box(
                scene,
                cx_c,
                cz_c,
                y_arch_top - 0.08,
                y_deck_bot + 0.05,
                0.95,
                1.05,
                yaw,
                "BernRetainingConcrete",
                uv_scale=2.2,
                cap_top=False,
            )
            # Flared capital collar under deck
            _add_oriented_box(
                scene,
                cx_c,
                cz_c,
                y_deck_bot - 0.45,
                y_deck_bot + 0.05,
                1.45,
                1.55,
                yaw,
                "BernConcreteLight" if "BernConcreteLight" in ("BernRetainingConcrete",) else "BernSandstoneTrim",
                uv_scale=1.8,
                cap_top=False,
            )
        # Transverse spandrel tie-beam connecting the twin ribs at each column pair
        tx_c, tz_c = pt(s_c, 0.0)
        _add_oriented_box(
            scene,
            tx_c,
            tz_c,
            y_arch_top - 0.18,
            y_arch_top + 0.42,
            0.72,
            n_rib * 2.0,
            yaw,
            "BernRetainingConcrete",
            uv_scale=2.2,
            cap_top=True,
        )

    # --- D. Flanking approach viaduct arches (SW & NE flanks beyond main arch) ---
    # Extend from |s| = 41..82 m on each side with rhythmic flanking concrete arches & piers
    for flank_start, flank_end in ((41.5, 79.0), (-79.0, -41.5)):
        n_flanks = 4
        step = (flank_end - flank_start) / n_flanks
        for fi in range(n_flanks):
            sa = flank_start + fi * step
            sb = sa + step
            # Vertical pier at flank joint (buried beside slope)
            px_p, pz_p = pt(sa, 0.0)
            y_ground_p = scene.ground_y(px_p, pz_p)
            y_top_p = deck_y(sa) - deck_thick - 0.15
            # Only build exposed piers above slope
            if y_top_p - min(y_ground_p, 533.5) > 0.6:
                _add_oriented_box(
                    scene,
                    px_p,
                    pz_p,
                    min(y_ground_p, 533.0) - 1.8,
                    y_top_p,
                    1.7,
                    11.6,
                    yaw,
                    "BernRetainingConcrete",
                    uv_scale=2.5,
                    cap_top=False,
                )
            # Arch soffit / spandrel beam between flanking piers
            sc_mid = 0.5 * (sa + sb)
            mx_f, mz_f = pt(sc_mid, 0.0)
            _add_oriented_box(
                scene,
                mx_f,
                mz_f,
                deck_y(sc_mid) - deck_thick - 0.95,
                deck_y(sc_mid) - deck_thick + 0.12,
                abs(step) - 0.6,
                11.8,
                yaw,
                "BernRetainingConcrete",
                uv_scale=2.4,
                cap_top=False,
            )

    # --- E. Continuous concrete deck slab & soffit under live road (does NOT obstruct road surface) ---
    n_deck_seg = 16
    span_total = total_len + 18.0  # extends cleanly onto SW/NE abutments
    s_min, s_max = -span_total * 0.5, span_total * 0.5
    for i in range(n_deck_seg):
        s0 = s_min + (span_total * i) / n_deck_seg
        s1 = s_min + (span_total * (i + 1)) / n_deck_seg
        sc_m = 0.5 * (s0 + s1)
        dx_m, dz_m = pt(sc_m, 0.0)
        y0_d = deck_y(sc_m) - deck_thick
        y1_d = deck_y(sc_m) - 0.04
        _add_oriented_box(
            scene,
            dx_m,
            dz_m,
            y0_d,
            y1_d,
            abs(s1 - s0) + 0.12,
            n_slab * 2.0,
            yaw,
            "BernRetainingConcrete",
            uv_scale=2.8,
            cap_top=False,
            cap_bottom=True,
        )

    # --- F. Stone/concrete bridge parapets & pedestrian railings flanking the live FSB roadway ---
    # Placed strictly OUTSIDE live roadway (n = +-5.85 m) so FSB driving surface is 100% clear!
    n_parapet = 5.85
    seg_len_p = 5.5
    n_parapet_segs = int(total_len / seg_len_p)
    for side_sign in (-1.0, 1.0):
        n_pos = side_sign * n_parapet
        for i in range(n_parapet_segs):
            s0 = -total_len * 0.5 + i * seg_len_p
            s_mid = s0 + seg_len_p * 0.5
            par_x, par_z = pt(s_mid, n_pos)
            y_base_p = deck_y(s_mid)
            # Solid concrete/stone parapet base wall (0.42m thick, 1.05m tall)
            _add_oriented_box(
                scene,
                par_x,
                par_z,
                y_base_p - 0.35,
                y_base_p + 1.02,
                seg_len_p + 0.06,
                0.42,
                yaw,
                "BernRetainingConcrete",
                uv_scale=2.2,
                cap_top=True,
            )
            # Stone/trim coping cap
            _add_oriented_box(
                scene,
                par_x,
                par_z,
                y_base_p + 1.02,
                y_base_p + 1.16,
                seg_len_p + 0.08,
                0.54,
                yaw,
                "BernSandstoneTrim",
                uv_scale=1.6,
                cap_top=True,
            )
        # Continuous dark steel pedestrian rail along parapet top
        for rail_h in (0.42, 0.84):
            for i in range(n_parapet_segs):
                s_mid = -total_len * 0.5 + (i + 0.5) * seg_len_p
                rx, rz = pt(s_mid, n_pos)
                yb = deck_y(s_mid) + 1.16
                _add_oriented_box(
                    scene,
                    rx,
                    rz,
                    yb + rail_h - 0.035,
                    yb + rail_h + 0.035,
                    seg_len_p + 0.05,
                    0.06,
                    yaw,
                    "BernSteelBridge",
                    uv_scale=1.0,
                    cap_top=True,
                )
            # Rail posts every 2 segments
            for i in range(0, n_parapet_segs + 1, 2):
                s_post = -total_len * 0.5 + i * seg_len_p
                rx, rz = pt(s_post, n_pos)
                yb = deck_y(s_post) + 1.14
                _add_cylinder(scene, rx, rz, yb, yb + 0.90, 0.045, 0.045, 6, "BernSteelBridge", cap_top=True)

    # --- G. Heroic 1930 concrete bridge portal pylons at SW & NE approaches ---
    for s_end in (-total_len * 0.49, total_len * 0.49):
        for side_sign in (-1.0, 1.0):
            px_end, pz_end = pt(s_end, side_sign * (n_slab + 0.45))
            yb_end = deck_y(s_end)
            _add_oriented_box(
                scene,
                px_end,
                pz_end,
                yb_end - 2.4,
                yb_end + 3.4,
                2.4,
                1.15,
                yaw,
                "BernRetainingConcrete",
                uv_scale=2.0,
                cap_top=True,
            )
            _add_oriented_box(
                scene,
                px_end,
                pz_end,
                yb_end + 3.4,
                yb_end + 3.75,
                2.65,
                1.35,
                yaw,
                "BernSandstoneTrim",
                uv_scale=1.6,
                cap_top=True,
            )

    # Tight masks strictly covering bridge corridor & abutments (clipped inside BN-010 bbox)
    _register_clipped_mask(scene, -146535.0, 476815.0, -146365.0, 476965.0, sector_bbox)


# ---------------------------------------------------------------------------
# 2. Kunstmuseum Bern (Hodlerstrasse 12, 33 m) + Glazed Sculpture Gallery Wing
# ---------------------------------------------------------------------------

def add_kunstmuseum_bern(scene: MapScene, sector_bbox: list[float]) -> None:
    """Build Kunstmuseum Bern (Hodlerstrasse 12, 33 m): dignified Neo-Renaissance + modernist
    sandstone/limestone museum with columned central portico, grand stone entrance steps,
    mansard/copper-accented roof, and connected glazed modernist sculpture gallery wing."""
    # Main museum footprint from Stadt Bern ground truth building ID 191681594:
    # centered near (-146468.8, 477084.5), rotated ~43 deg along Hodlerstrasse / Waisenhausplatz axis.
    cx, cz = -146468.8, 477084.5
    gy = scene.ground_y(cx, cz)
    y_base = gy
    y_skirt = min(
        gy,
        scene.ground_y(cx - 18.0, cz - 18.0),
        scene.ground_y(cx + 18.0, cz + 18.0),
    ) - 1.80

    # Museum main block orientation aligned with Hodlerstrasse (parallel to Lorrainebruecke corridor ~ -41.6 deg)
    yaw = math.radians(-42.0)
    ux, uz = math.cos(yaw), math.sin(yaw)       # long frontage axis along Hodlerstrasse
    px, pz = -uz, ux                            # facade outward normal toward Hodlerstrasse (NE-ish)

    # Main Neo-Renaissance sandstone/limestone museum block: 38 m frontage x 32 m depth, eave 25.5 m, ridge 32.8 m (~33 m total)
    main_len = 38.0
    main_dep = 31.0
    eave_h = 25.2
    ridge_h = 32.8  # 33 m monumental height from ground (y_base + 32.8)

    # Clear existing collision box area (building is off asphalt per ground truth)
    # 1. Buried foundation skirt & rusticated sandstone plinth
    _add_oriented_box(
        scene,
        cx,
        cz,
        y_skirt,
        y_base + 2.8,
        main_len + 0.5,
        main_dep + 0.5,
        yaw,
        "BernSandstoneDark",
        uv_scale=2.4,
        cap_top=False,
    )
    # 2. Main Neo-Renaissance limestone/sandstone body
    _add_oriented_box(
        scene,
        cx,
        cz,
        y_base + 2.8,
        y_base + eave_h,
        main_len,
        main_dep,
        yaw,
        "bern_sandstone_warm",
        uv_scale=2.6,
        cap_top=False,
    )
    # 3. Dignified horizontal cornice bands (plinth belt + mid cornice + grand upper cornice)
    for y_band, h_band, outp, mat in (
        (y_base + 3.0, 0.55, 0.42, "BernSandstoneTrim"),
        (y_base + 11.8, 0.35, 0.28, "BernSandstoneTrim"),
        (y_base + 20.6, 0.40, 0.32, "BernSandstoneTrim"),
        (y_base + eave_h - 0.55, 0.85, 0.65, "BernSandstoneTrim"),
    ):
        _add_oriented_box(
            scene,
            cx,
            cz,
            y_band,
            y_band + h_band,
            main_len + 2.0 * outp,
            main_dep + 2.0 * outp,
            yaw,
            mat,
            uv_scale=1.8,
            cap_top=False,
        )

    # 4. Corner rusticated sandstone quoins / pilasters on all 4 corners
    for su in (-1.0, 1.0):
        for sv in (-1.0, 1.0):
            qx = cx + ux * (su * (main_len * 0.5 - 0.6)) + px * (sv * (main_dep * 0.5 - 0.6))
            qz = cz + uz * (su * (main_len * 0.5 - 0.6)) + pz * (sv * (main_dep * 0.5 - 0.6))
            _add_oriented_box(
                scene,
                qx,
                qz,
                y_base + 2.5,
                y_base + eave_h,
                1.9,
                1.9,
                yaw,
                "bern_sandstone_grey",
                uv_scale=2.0,
                cap_top=False,
            )

    # 5. Steep Neo-Renaissance slate hip/mansard roof up to 32.8 m (~33 m) + copper ridge cresting
    h_node = 9.0  # half-base for hip roof
    # Bottom eave ring corners in local (u, v)
    eaves = [
        (-main_len * 0.5 - 0.5, -main_dep * 0.5 - 0.5),
        (main_len * 0.5 + 0.5, -main_dep * 0.5 - 0.5),
        (main_len * 0.5 + 0.5, main_dep * 0.5 + 0.5),
        (-main_len * 0.5 - 0.5, main_dep * 0.5 + 0.5),
    ]
    ridge_half = main_len * 0.5 - main_dep * 0.42  # ~25.0 m? Let's make crisp hipped rectangular ridge
    ridge_half = 8.5
    ridges = [
        (-ridge_half, 0.0),
        (ridge_half, 0.0),
        (ridge_half, 0.0),
        (-ridge_half, 0.0),
    ]
    # Actually: 4 roof slopes: two long trapezoids (slopes facing +-v) and two triangular hip ends (+-u)
    def wpt(u: float, v: float, y: float):
        return _loc(scene, cx + ux * u + px * v, y, cz + uz * u + pz * v)

    y_eave = y_base + eave_h + 0.30
    y_ridge = y_base + ridge_h
    # Long front/back roof slopes (trapezoids)
    for sv in (-1.0, 1.0):
        e0 = (cx + ux * (-main_len * 0.5 - 0.5) + px * sv * (main_dep * 0.5 + 0.5),
              cz + uz * (-main_len * 0.5 - 0.5) + pz * sv * (main_dep * 0.5 + 0.5))
        e1 = (cx + ux * (main_len * 0.5 + 0.5) + px * sv * (main_dep * 0.5 + 0.5),
              cz + uz * (main_len * 0.5 + 0.5) + pz * sv * (main_dep * 0.5 + 0.5))
        r0 = (cx + ux * (-ridge_half), cz + uz * (-ridge_half))
        r1 = (cx + ux * (ridge_half), cz + uz * (ridge_half))
        if sv > 0:
            scene.mesh.add_quad_auto_uv(
                _loc(scene, e0[0], y_eave, e0[1]),
                _loc(scene, e1[0], y_eave, e1[1]),
                _loc(scene, r1[0], y_ridge, r1[1]),
                _loc(scene, r0[0], y_ridge, r0[1]),
                "BernRoofSlate",
                uv_scale=2.4,
                force_up=True,
            )
        else:
            scene.mesh.add_quad_auto_uv(
                _loc(scene, e1[0], y_eave, e1[1]),
                _loc(scene, e0[0], y_eave, e0[1]),
                _loc(scene, r0[0], y_ridge, r0[1]),
                _loc(scene, r1[0], y_ridge, r1[1]),
                "BernRoofSlate",
                uv_scale=2.4,
                force_up=True,
            )
    # Triangular hip ends (+-u)
    for su in (-1.0, 1.0):
        ea = (cx + ux * su * (main_len * 0.5 + 0.5) + px * (main_dep * 0.5 + 0.5),
              cz + uz * su * (main_len * 0.5 + 0.5) + pz * (main_dep * 0.5 + 0.5))
        eb = (cx + ux * su * (main_len * 0.5 + 0.5) - px * (main_dep * 0.5 + 0.5),
              cz + uz * su * (main_len * 0.5 + 0.5) - pz * (main_dep * 0.5 + 0.5))
        rp = (cx + ux * su * ridge_half, cz + uz * su * ridge_half)
        pts = [_loc(scene, ea[0], y_eave, ea[1]), _loc(scene, eb[0], y_eave, eb[1]), _loc(scene, rp[0], y_ridge, rp[1])]
        if su < 0:
            pts = [pts[1], pts[0], pts[2]]
        scene.mesh.add_poly_world(pts, "BernRoofSlate")
    # Copper patina ridge cresting & ornamental lantern cupola at ridge center
    _add_oriented_box(scene, cx, cz, y_ridge - 0.25, y_ridge + 0.35, ridge_half * 2.0 + 0.6, 0.55, yaw, "BernCopperPatina", uv_scale=1.8)
    _add_cylinder(scene, cx, cz, y_ridge + 0.2, y_ridge + 1.25, 1.15, 1.05, 8, "BernCopperPatina")
    _add_cylinder(scene, cx, cz, y_ridge + 1.25, y_ridge + 1.65, 1.25, 0.15, 8, "BernCopperPatina")

    # 6. Grand facade portico: columned central portico + pediment + grand stone entrance steps
    # Front facade faces +px, +pz side (toward Hodlerstrasse / Museum forecourt)
    v_front = main_dep * 0.5
    portico_w = 16.5
    portico_proj = 5.4
    p_cx = cx + px * (v_front + portico_proj * 0.5)
    p_cz = cz + pz * (v_front + portico_proj * 0.5)
    # Portico high podium & steps descending toward street (+px, +pz)
    _add_oriented_box(scene, p_cx, p_cz, y_base - 0.5, y_base + 2.8, portico_w, portico_proj, yaw, "BernSandstoneTrim", uv_scale=2.0)
    # 5 broad grand stone entrance steps descending from portico podium (z = +1.0 down to y_base)
    for step_i in range(5):
        st_v = v_front + portico_proj + 0.55 + step_i * 0.72
        st_y_top = y_base + 2.8 - (step_i + 1) * 0.52
        sx_s = cx + px * st_v
        sz_s = cz + pz * st_v
        _add_oriented_box(
            scene,
            sx_s,
            sz_s,
            y_base - 0.6,
            st_y_top,
            portico_w + 2.4 - step_i * 0.35,
            0.78,
            yaw,
            "bern_sandstone_grey",
            uv_scale=1.8,
            cap_top=True,
        )
    # 6 monumental Neo-Renaissance sandstone columns across the portico front
    col_v = v_front + portico_proj - 0.85
    col_h = 15.6
    col_y0 = y_base + 2.8
    col_y1 = col_y0 + col_h
    for ci in range(6):
        cu = -portico_w * 0.42 + (portico_w * 0.84 * ci) / 5.0
        ccx = cx + ux * cu + px * col_v
        ccz = cz + uz * cu + pz * col_v
        # Pedestal base
        _add_oriented_box(scene, ccx, ccz, col_y0, col_y0 + 1.1, 1.25, 1.25, yaw, "BernSandstoneTrim", uv_scale=1.6)
        # Fluted shaft
        _add_cylinder(scene, ccx, ccz, col_y0 + 1.1, col_y1 - 0.85, 0.52, 0.45, 8, "bern_sandstone_warm", uv_scale=1.8)
        # Ornate capital
        _add_cylinder(scene, ccx, ccz, col_y1 - 0.85, col_y1, 0.46, 0.78, 8, "BernSandstoneTrim", uv_scale=1.6)
    # Portico entablature beam & classical triangular pediment
    ent_cx = cx + px * (v_front + portico_proj * 0.5)
    ent_cz = cz + pz * (v_front + portico_proj * 0.5)
    _add_oriented_box(scene, ent_cx, ent_cz, col_y1, col_y1 + 2.4, portico_w + 0.8, portico_proj + 0.6, yaw, "bern_sandstone_grey", uv_scale=2.2)
    _add_oriented_box(scene, ent_cx, ent_cz, col_y1 + 2.4, col_y1 + 2.85, portico_w + 1.5, portico_proj + 1.2, yaw, "BernSandstoneTrim", uv_scale=1.8)
    # Triangular pediment prism on top of entablature
    ped_y0 = col_y1 + 2.85
    ped_y1 = ped_y0 + 4.4
    hw_p = (portico_w + 1.4) * 0.5
    vf = v_front + portico_proj + 0.55
    vb = v_front - 0.1
    # Front triangle + back triangle + 2 sloping roof quads
    f_l = (cx - ux * hw_p + px * vf, cz - uz * hw_p + pz * vf)
    f_r = (cx + ux * hw_p + px * vf, cz + uz * hw_p + pz * vf)
    f_t = (cx + px * vf, cz + pz * vf)
    b_l = (cx - ux * hw_p + px * vb, cz - uz * hw_p + pz * vb)
    b_r = (cx + ux * hw_p + px * vb, cz + uz * hw_p + pz * vb)
    b_t = (cx + px * vb, cz + pz * vb)
    scene.mesh.add_poly_world(
        [_loc(scene, f_l[0], ped_y0, f_l[1]), _loc(scene, f_r[0], ped_y0, f_r[1]), _loc(scene, f_t[0], ped_y1, f_t[1])],
        "bern_sandstone_warm",
    )
    scene.mesh.add_poly_world(
        [_loc(scene, b_r[0], ped_y0, b_r[1]), _loc(scene, b_l[0], ped_y0, b_l[1]), _loc(scene, b_t[0], ped_y1, b_t[1])],
        "bern_sandstone_warm",
    )
    scene.mesh.add_quad_auto_uv(
        _loc(scene, f_l[0], ped_y0, f_l[1]),
        _loc(scene, b_l[0], ped_y0, b_l[1]),
        _loc(scene, b_t[0], ped_y1, b_t[1]),
        _loc(scene, f_t[0], ped_y1, f_t[1]),
        "BernRoofSlate",
        uv_scale=2.2,
        force_up=True,
    )
    scene.mesh.add_quad_auto_uv(
        _loc(scene, b_r[0], ped_y0, b_r[1]),
        _loc(scene, f_r[0], ped_y0, f_r[1]),
        _loc(scene, f_t[0], ped_y1, f_t[1]),
        _loc(scene, b_t[0], ped_y1, b_t[1]),
        "BernRoofSlate",
        uv_scale=2.2,
        force_up=True,
    )

    # 7. Recessed tall gallery windows across all 4 facades of Kunstmuseum Bern
    floor_ys = (5.4, 11.6, 18.2)
    for fl_y in floor_ys:
        # Front facade windows flanking portico + matching rear/side facades
        n_bays = 7
        for bi in range(n_bays):
            u_pos = -main_len * 0.40 + (main_len * 0.80 * bi) / (n_bays - 1)
            if abs(u_pos) > portico_w * 0.52 or fl_y > 14.0:
                wx_f = cx + ux * u_pos + px * (v_front + 0.06)
                wz_f = cz + uz * u_pos + pz * (v_front + 0.06)
                _add_recessed_window(scene, wx_f, wz_f, y_base + fl_y, y_base + fl_y + 3.6, 1.45, yaw, arched=(fl_y < 8.0))
            # Rear facade
            wx_b = cx + ux * u_pos - px * (v_front + 0.06)
            wz_b = cz + uz * u_pos - pz * (v_front + 0.06)
            _add_recessed_window(scene, wx_b, wz_b, y_base + fl_y, y_base + fl_y + 3.6, 1.45, yaw + math.pi, arched=(fl_y < 8.0))
        # Side facades (6 bays each)
        for si_u in (-1.0, 1.0):
            for bi in range(5):
                v_pos = -main_dep * 0.36 + (main_dep * 0.72 * bi) / 4.0
                wx_s = cx + ux * si_u * (main_len * 0.5 + 0.06) + px * v_pos
                wz_s = cz + uz * si_u * (main_len * 0.5 + 0.06) + pz * v_pos
                wyaw = yaw + (math.pi * 0.5 if si_u < 0 else -math.pi * 0.5)
                _add_recessed_window(scene, wx_s, wz_s, y_base + fl_y, y_base + fl_y + 3.6, 1.35, wyaw, arched=(fl_y < 8.0))

    # 8. Connected modernist glazed sculpture gallery wing (Hodlerstrasse 12a, ID 1230759)
    # Sits adjacent to main museum at (-146447.6, 477073.7) extending toward Hodlerstrasse
    wg_cx, wg_cz = -146447.6, 477073.7
    wg_gy = scene.ground_y(wg_cx, wg_cz)
    wg_y0 = wg_gy
    wg_skirt = min(wg_gy, scene.ground_y(wg_cx + 8.0, wg_cz + 8.0)) - 1.80
    wg_len, wg_dep = 23.0, 17.5
    wg_yaw = yaw + math.pi * 0.5  # angled cleanly to meet Hodlerstrasse frontage
    # Buried plinth + limestone podium
    _add_oriented_box(scene, wg_cx, wg_cz, wg_skirt, wg_y0 + 1.1, wg_len + 0.4, wg_dep + 0.4, wg_yaw, "BernSandstoneDark", uv_scale=2.2, cap_top=False)
    _add_oriented_box(scene, wg_cx, wg_cz, wg_y0 + 1.1, wg_y0 + 2.4, wg_len, wg_dep, wg_yaw, "BernPlasterWhite", uv_scale=2.2, cap_top=False)
    # Glazed curtain-wall sculpture gallery body (modernist light pavilion, roof eave ~11.4 m, ridge skylight ~12.8 m)
    _add_oriented_box(scene, wg_cx, wg_cz, wg_y0 + 2.4, wg_y0 + 10.6, wg_len - 0.5, wg_dep - 0.5, wg_yaw, "BernGlassModern", uv_scale=2.6, cap_top=False)
    # Crisp vertical steel curtain-wall mullions around gallery perimeter
    w_ux, w_uz = math.cos(wg_yaw), math.sin(wg_yaw)
    w_px, w_pz = -w_uz, w_ux
    for side_s in (-1.0, 1.0):
        for mi in range(7):
            u_m = -wg_len * 0.44 + (wg_len * 0.88 * mi) / 6.0
            mx = wg_cx + w_ux * u_m + w_px * side_s * (wg_dep * 0.5 - 0.15)
            mz = wg_cz + w_uz * u_m + w_pz * side_s * (wg_dep * 0.5 - 0.15)
            _add_oriented_box(scene, mx, mz, wg_y0 + 2.4, wg_y0 + 10.6, 0.24, 0.32, wg_yaw, "BernSteelBridge", uv_scale=1.2, cap_top=False)
    # White sculptural roof canopy with overhanging eaves & clerestory skylight
    _add_oriented_box(scene, wg_cx, wg_cz, wg_y0 + 10.6, wg_y0 + 11.35, wg_len + 1.4, wg_dep + 1.4, wg_yaw, "BernPlasterWhite", uv_scale=2.0, cap_top=True, cap_bottom=True)
    _add_oriented_box(scene, wg_cx, wg_cz, wg_y0 + 11.35, wg_y0 + 12.65, wg_len * 0.62, wg_dep * 0.52, wg_yaw, "BernGlassModern", uv_scale=2.0, cap_top=True)
    _add_oriented_box(scene, wg_cx, wg_cz, wg_y0 + 12.65, wg_y0 + 13.15, wg_len * 0.68, wg_dep * 0.58, wg_yaw, "BernPlasterWhite", uv_scale=1.8, cap_top=True)

    # Register tight disjoint masks & off-asphalt collision boxes
    _register_clipped_mask(scene, cx - 25.0, cz - 25.0, cx + 25.0, cz + 25.0, sector_bbox)
    _register_clipped_mask(scene, wg_cx - 16.0, wg_cz - 16.0, wg_cx + 16.0, wg_cz + 16.0, sector_bbox)
    _register_safe_collision_box(scene, cx, cz, cx - 21.0, cx + 21.0, cz - 21.0, cz + 21.0, y_base - 0.5, y_base + eave_h)
    _register_safe_collision_box(scene, wg_cx, wg_cz, wg_cx - 13.0, wg_cx + 13.0, wg_cz - 13.0, wg_cz + 13.0, wg_y0 - 0.5, wg_y0 + 11.2)


# ---------------------------------------------------------------------------
# 3. Reitschule (Reithalle 1897) & Schuetzenmatte + Railway Viaduct Stone Arches
# ---------------------------------------------------------------------------

def add_reitschule_and_viaduct(scene: MapScene, sector_bbox: list[float]) -> None:
    """Build historic 1897 Reitschule (Reithalle): long vaulted riding hall with dark timber
    and terracotta roof gables, brick/sandstone arched windows, buttress piers, courtyard canopy,
    and nearby railway viaduct stone arches along the west-bank rail corridor."""
    # Reithalle main hall aligned to Stadt Bern ground truth ID 2244211 (Lorrainestrasse 3e)
    # centered near (-146450.9, 476728.4), footprint ~54 m long x 22 m wide
    cx, cz = -146458.0, 476734.0
    gy = scene.ground_y(cx, cz)
    y_base = gy
    y_skirt = min(
        gy,
        scene.ground_y(cx - 20.0, cz - 16.0),
        scene.ground_y(cx + 20.0, cz + 16.0),
    ) - 1.80

    # Long axis runs NW-SE parallel to the Aare riverbank / Lorrainebruecke approach (~ +42 deg)
    yaw = math.radians(40.0)
    ux, uz = math.cos(yaw), math.sin(yaw)
    px, pz = -uz, ux

    hall_len = 52.0
    hall_wid = 21.0
    eave_h = 11.4
    ridge_h = 15.2

    # 1. Buried brick/sandstone plinth + historic riding-hall walls
    _add_oriented_box(scene, cx, cz, y_skirt, y_base + 2.2, hall_len + 0.4, hall_wid + 0.4, yaw, "BernSandstoneDark", uv_scale=2.4, cap_top=False)
    _add_oriented_box(scene, cx, cz, y_base + 2.2, y_base + eave_h, hall_len, hall_wid, yaw, "bern_sandstone_grey", uv_scale=2.6, cap_top=False)

    # 2. Exterior brick/sandstone buttress piers along the long flanks (9 bays)
    n_bays = 9
    for side_v in (-1.0, 1.0):
        for bi in range(n_bays + 1):
            u_b = -hall_len * 0.5 + (hall_len * bi) / n_bays
            bx = cx + ux * u_b + px * side_v * (hall_wid * 0.5 + 0.32)
            bz = cz + uz * u_b + pz * side_v * (hall_wid * 0.5 + 0.32)
            _add_oriented_box(scene, bx, bz, y_base, y_base + eave_h - 0.4, 0.95, 0.72, yaw, "BernSandstoneTrim", uv_scale=2.0, cap_top=True)

    # 3. Tall arched riding-hall windows between buttresses on both long flanks + gable ends
    for side_v in (-1.0, 1.0):
        for bi in range(n_bays):
            u_c = -hall_len * 0.5 + (bi + 0.5) * (hall_len / n_bays)
            wx = cx + ux * u_c + px * side_v * (hall_wid * 0.5 + 0.08)
            wz = cz + uz * u_c + pz * side_v * (hall_wid * 0.5 + 0.08)
            wyaw = yaw + (math.pi * 0.5 if side_v < 0 else -math.pi * 0.5)
            # Wait: check facade outward normal convention:
            # For side_v > 0, outward normal is +(px, pz) = (-uz, ux), which matches yaw = atan2(uz, ux)!
            wyaw = yaw if side_v > 0 else (yaw + math.pi)
            _add_recessed_window(scene, wx, wz, y_base + 3.2, y_base + 8.6, 2.8, wyaw, arched=True, arch_mat="BernPlasterTerracotta")

    # Gable end arched doors / tall windows
    for side_u in (-1.0, 1.0):
        gx = cx + ux * side_u * (hall_len * 0.5 + 0.08)
        gz = cz + uz * side_u * (hall_len * 0.5 + 0.08)
        gyaw = yaw + (0.0 if side_u > 0 else math.pi)
        for off_v in (-5.4, 0.0, 5.4):
            wx_g = gx + px * off_v
            wz_g = gz + pz * off_v
            _add_recessed_window(scene, wx_g, wz_g, y_base + 3.0, y_base + 8.4, 2.4, gyaw, arched=True, arch_mat="BernPlasterTerracotta")

    # 4. Dark timber/terracotta vaulted riding hall roof gables (steep Satteldach with 3 gable dormers!)
    eave_over = 0.75
    y_eave = y_base + eave_h
    y_ridge = y_base + ridge_h
    e_fl = (cx - ux * (hall_len * 0.5 + eave_over) - px * (hall_wid * 0.5 + eave_over),
            cz - uz * (hall_len * 0.5 + eave_over) - pz * (hall_wid * 0.5 + eave_over))
    e_fr = (cx + ux * (hall_len * 0.5 + eave_over) - px * (hall_wid * 0.5 + eave_over),
            cz + uz * (hall_len * 0.5 + eave_over) - pz * (hall_wid * 0.5 + eave_over))
    e_bl = (cx - ux * (hall_len * 0.5 + eave_over) + px * (hall_wid * 0.5 + eave_over),
            cz - uz * (hall_len * 0.5 + eave_over) + pz * (hall_wid * 0.5 + eave_over))
    e_br = (cx + ux * (hall_len * 0.5 + eave_over) + px * (hall_wid * 0.5 + eave_over),
            cz + uz * (hall_len * 0.5 + eave_over) + pz * (hall_wid * 0.5 + eave_over))
    r_l = (cx - ux * (hall_len * 0.5 + 0.3), cz - uz * (hall_len * 0.5 + 0.3))
    r_r = (cx + ux * (hall_len * 0.5 + 0.3), cz + uz * (hall_len * 0.5 + 0.3))

    # Two terracotta/timber roof slopes
    scene.mesh.add_quad_auto_uv(
        _loc(scene, e_fl[0], y_eave, e_fl[1]),
        _loc(scene, e_fr[0], y_eave, e_fr[1]),
        _loc(scene, r_r[0], y_ridge, r_r[1]),
        _loc(scene, r_l[0], y_ridge, r_l[1]),
        "bern_roof_clay",
        uv_scale=2.4,
        force_up=True,
    )
    scene.mesh.add_quad_auto_uv(
        _loc(scene, e_br[0], y_eave, e_br[1]),
        _loc(scene, e_bl[0], y_eave, e_bl[1]),
        _loc(scene, r_l[0], y_ridge, r_l[1]),
        _loc(scene, r_r[0], y_ridge, r_r[1]),
        "bern_roof_clay",
        uv_scale=2.4,
        force_up=True,
    )
    # Gable triangles in dark timber cladding (BernWoodDark)
    scene.mesh.add_poly_world(
        [_loc(scene, e_fr[0], y_eave, e_fr[1]), _loc(scene, e_fl[0], y_eave, e_fl[1]), _loc(scene, r_l[0], y_ridge, r_l[1])],
        "BernWoodDark",
    )
    scene.mesh.add_poly_world(
        [_loc(scene, e_fl[0], y_eave, e_fl[1]), _loc(scene, e_fr[0], y_eave, e_fr[1]), _loc(scene, r_r[0], y_ridge, r_r[1])],
        "BernWoodDark",
    )
    # Fix proper triangular gable closures at both ends (back & front)
    # South/East gable end (+u): corners e_br -> e_fr -> ridge r_r
    scene.mesh.add_poly_world(
        [_loc(scene, e_br[0], y_eave, e_br[1]), _loc(scene, e_fr[0], y_eave, e_fr[1]), _loc(scene, r_r[0], y_ridge, r_r[1])],
        "BernWoodDark",
    )
    # NW gable end (-u): corners e_fl -> e_bl -> ridge r_l
    scene.mesh.add_poly_world(
        [_loc(scene, e_fl[0], y_eave, e_fl[1]), _loc(scene, e_bl[0], y_eave, e_bl[1]), _loc(scene, r_l[0], y_ridge, r_l[1])],
        "BernWoodDark",
    )
    # Ridge timber beam & 3 rhythmic roof-vent gable dormers along the riding hall
    _add_oriented_box(scene, cx, cz, y_ridge - 0.25, y_ridge + 0.40, hall_len + 0.8, 0.55, yaw, "BernWoodDark", uv_scale=2.0)
    for du in (-15.0, 0.0, 15.0):
        dx_d = cx + ux * du
        dz_d = cz + uz * du
        _add_oriented_box(scene, dx_d, dz_d, y_eave + 1.8, y_ridge + 0.9, 3.2, 2.6, yaw, "BernWoodDark", uv_scale=1.8)

    # 5. Schuetzenmatte courtyard canopy & entrance annex (ID 504011822, Lorrainestrasse 3n)
    ax, az = -146473.9, 476741.4
    a_gy = scene.ground_y(ax, az)
    a_skirt = min(a_gy, scene.ground_y(ax - 8.0, az)) - 1.80
    # Brick/sandstone annex hall
    _add_oriented_box(scene, ax, az, a_skirt, a_gy + 3.8, 14.0, 9.5, yaw, "BernSandstoneDark", uv_scale=2.2, cap_top=False)
    _add_oriented_box(scene, ax, az, a_gy + 3.8, a_gy + 5.4, 14.0, 9.5, yaw, "BernPlasterTerracotta", uv_scale=2.2, cap_top=False)
    _add_oriented_box(scene, ax, az, a_gy + 5.4, a_gy + 6.0, 14.8, 10.3, yaw, "BernWoodDark", uv_scale=2.0, cap_top=True)
    # Schuetzenmatte courtyard entrance canopy (steel posts + angled dark glass/steel canopy roof)
    can_cx, can_cz = -146448.0, 476702.0
    can_gy = scene.ground_y(can_cx, can_cz)
    if not scene.is_asphalt(can_cx, can_cz):
        _add_oriented_box(scene, can_cx, can_cz, can_gy - 1.5, can_gy + 3.6, 11.5, 6.2, yaw, "BernWoodDark", uv_scale=2.0, cap_top=True)
        _add_oriented_box(scene, can_cx, can_cz, can_gy + 3.6, can_gy + 4.0, 12.4, 7.0, yaw, "BernSteelBridge", uv_scale=1.8, cap_top=True)
        for pu in (-5.0, 0.0, 5.0):
            for pv in (-2.6, 2.6):
                px_c = can_cx + ux * pu + px * pv
                pz_c = can_cz + uz * pu + pz * pv
                _add_cylinder(scene, px_c, pz_c, can_gy - 0.3, can_gy + 3.65, 0.14, 0.14, 6, "BernIronBlack")

    # 6. Nearby railway viaduct stone arches (along west-bank rail curve NW of Lorrainebruecke)
    # Rail centerline points inside BN-010 from map_ch_bern/rails.json.gz:
    # (-146542.6, 476736.2) -> (-146537.3, 476744.6) -> (-146530.0, 476760.0) -> (-146522.0, 476780.0) -> (-146516.0, 476794.0)
    viaduct_pts = [
        (-146542.6, 476736.2),
        (-146534.0, 476754.0),
        (-146524.5, 476773.5),
        (-146515.5, 476793.0),
        (-146512.2, 476805.5),
    ]
    n_va = 4
    for i in range(len(viaduct_pts) - 1):
        ax_v, az_v = viaduct_pts[i]
        bx_v, bz_v = viaduct_pts[i + 1]
        vdx, vdz = bx_v - ax_v, bz_v - az_v
        vlen = math.hypot(vdx, vdz)
        if vlen < 2.0:
            continue
        vyaw = math.atan2(vdz, vdx)
        vux, vuz = vdx / vlen, vdz / vlen
        for seg_i in range(n_va):
            t0 = seg_i / n_va
            t1 = (seg_i + 1) / n_va
            sx = ax_v + vdx * 0.5 * (t0 + t1)
            sz = az_v + vdz * 0.5 * (t0 + t1)
            seg_l = vlen / n_va
            g_s = min(scene.ground_y(sx - vux * seg_l * 0.4, sz - vuz * seg_l * 0.4),
                      scene.ground_y(sx + vux * seg_l * 0.4, sz + vuz * seg_l * 0.4))
            # Stone viaduct pier at joint (buried -1.8m below slope/riverbank)
            if seg_i % 2 == 0:
                px_pier = ax_v + vdx * t0
                pz_pier = az_v + vdz * t0
                gp = scene.ground_y(px_pier, pz_pier)
                _add_oriented_box(
                    scene,
                    px_pier,
                    pz_pier,
                    min(gp, 495.0) - 1.8,
                    508.6,
                    2.4,
                    5.4,
                    vyaw,
                    "bern_sandstone_grey",
                    uv_scale=2.4,
                    cap_top=False,
                )
            # Massive stone spandrel arch barrel & parapet deck above pier (top ~510.2 m)
            _add_oriented_box(
                scene,
                sx,
                sz,
                506.4,
                509.8,
                seg_l + 0.5,
                5.6,
                vyaw,
                "bern_sandstone_grey",
                uv_scale=2.4,
                cap_top=True,
                cap_bottom=True,
            )
            # Stone parapet walls along both sides of railway viaduct
            for side_w in (-2.65, 2.65):
                _add_oriented_box(
                    scene,
                    sx - vuz * side_w,
                    sz + vux * side_w,
                    509.8,
                    510.85,
                    seg_l + 0.5,
                    0.45,
                    vyaw,
                    "BernSandstoneTrim",
                    uv_scale=2.0,
                    cap_top=True,
                )

    # Register tight disjoint masks & off-asphalt collision boxes
    _register_clipped_mask(scene, cx - 26.0, cz - 24.0, cx + 26.0, cz + 24.0, sector_bbox)
    _register_clipped_mask(scene, ax - 12.0, az - 12.0, ax + 12.0, az + 12.0, sector_bbox)
    _register_clipped_mask(scene, -146546.0, 476730.0, -146508.0, 476810.0, sector_bbox)
    _register_safe_collision_box(scene, cx, cz, cx - 24.0, cx + 24.0, cz - 12.0, cz + 12.0, y_base - 0.5, y_base + eave_h)
    _register_safe_collision_box(scene, ax, az, ax - 8.0, ax + 8.0, az - 8.0, az + 8.0, a_gy - 0.5, a_gy + 5.4)


# ---------------------------------------------------------------------------
# Main builder entry point
# ---------------------------------------------------------------------------

def build_bn010() -> None:
    tiles = bern_kit.tiles_for_bbox(SECTOR_BBOX, pad=140.0)
    if not tiles:
        raise RuntimeError(f"No ch-bern FSB tiles found for {SECTOR_ID}")

    scene = MapScene(
        name="bn010_hero",
        tiles=tiles,
        anchor_xz=ANCHOR_XZ,
        radius=480.0,
    )
    bern_kit.register_bern_materials(scene)

    # 1. Bespoke 1:1 hero landmarks
    add_lorrainebruecke(scene, SECTOR_BBOX)
    add_kunstmuseum_bern(scene, SECTOR_BBOX)
    add_reitschule_and_viaduct(scene, SECTOR_BBOX)

    # 2. Export hero GLB (<= 3.45 MiB, tight clipped disjoint masks, buried -1.8m skirts)
    hero_entry = bern_kit.export_bern_scene_glb(
        scene,
        block_id="bn010_hero",
        sector_id=SECTOR_ID,
        display_name="BN-010 Hero: Lorrainebruecke, Kunstmuseum Bern & Reitschule",
        sector_bbox=SECTOR_BBOX,
        max_mib=3.45,
        radius=520.0,
    )

    # 3. Delegate remaining BN-010 urban fabric, fountains, trams, Swiss furniture & native trees
    generic.build_sector(
        SECTOR_ID,
        exclude_building_ids=HERO_IDS,
        extra_entries=[hero_entry],
        max_trees=100,
        register=True,
    )


if __name__ == "__main__":
    build_bn010()
