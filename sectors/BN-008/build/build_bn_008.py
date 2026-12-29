#!/usr/bin/env python3
"""Bespoke 1:1 hero architectural builder for Sector BN-008 (Mattequartier South,
Thunplatz Roundabout Fountain Obelisk, Matteschwelle Aare Stone Weir & Mattelift).

Produces `qa_data_root/game_assets/landmarks/bn008_hero.glb` (<= 3.45 MiB, buried
skirts -1.8 m, 0 baked trees, 0 Cyrillic, tight disjoint masks strictly inside
BN-008 bbox) and delegates remaining urban fabric, fountains, tram corridors,
Swiss furniture, and native municipal trees (<= 150) via
`build_bern_sector_generic.build_sector`.
"""

from __future__ import annotations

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
#   1230083 -> Wasserwerkgasse 33 (Aare riverfront historic mill-house at 500 m)
#   1236541 -> Kollerweg 32 (cliff-top parcel at 538 m hosting the Mattelift tower)
#   2243935 -> Kollerweg 11 (cliff-slope parcel at 535 m near Mattelift landing)
HERO_IDS: set[str] = {
    "1230083",
    "1236541",
    "2243935",
}

SECTOR_ID = "BN-008"
SECTOR_BBOX = [-145600.0, 477700.0, -144900.0, 478300.0]
ANCHOR_XZ = (-145250.0, 478000.0)

# Thunplatz iconic roundabout island center (verified 18 m building clearance)
THUNPLATZ_CX = -145452.0
THUNPLATZ_CZ = 477886.0
ISLAND_RADIUS = 4.6

# Matteschwelle weir & Mattelift corridor along the Aare cliff (Wasserwerkgasse)
WEIR_X_EAST = -145590.0
WEIR_X_WEST = -145574.0
MATTELIFT_CX = -145563.0
MATTELIFT_CZ = 477922.0
MILL_HOUSE_CX = -145590.0
MILL_HOUSE_CZ = 477770.0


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
    """Vertical wall quad along world p0->p1; outward normal lies to the left of traversal."""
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
    """Oriented rectangular prism in world XZ with verified outward normals."""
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
    cap_bottom: bool = False,
) -> None:
    """Vertical N-sided frustum with outward-facing ring walls."""
    m = scene.mesh
    loc = scene.to_local
    ring0 = []
    ring1 = []
    for i in range(sides):
        ang = -2.0 * math.pi * i / sides
        c, s = math.cos(ang), math.sin(ang)
        ring0.append((cx + c * r0, cz + s * r0))
        ring1.append((cx + c * r1, cz + s * r1))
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
        m.add_poly_world([loc(x, y1, z) for x, z in reversed(ring1)], mat)
    if cap_bottom and r0 > 0.03:
        m.add_poly_world([loc(x, y0, z) for x, z in ring0], mat)


def _add_ring_basin(
    scene: MapScene,
    cx: float,
    cz: float,
    y0: float,
    y_rim: float,
    r_outer: float,
    r_inner: float,
    y_water: float,
    sides: int,
    mat_rim: str,
    mat_inner: str,
    mat_water: str,
    uv_scale: float = 1.8,
) -> None:
    """Hollow circular basin with outer wall, inner wall, top stone rim, and water disc."""
    m = scene.mesh
    loc = scene.to_local
    outer, inner = [], []
    for i in range(sides):
        ang = -2.0 * math.pi * i / sides
        c, s = math.cos(ang), math.sin(ang)
        outer.append((cx + c * r_outer, cz + s * r_outer))
        inner.append((cx + c * r_inner, cz + s * r_inner))
    for i in range(sides):
        j = (i + 1) % sides
        # Outer wall (outward)
        m.add_quad_auto_uv(
            loc(outer[i][0], y0, outer[i][1]),
            loc(outer[j][0], y0, outer[j][1]),
            loc(outer[j][0], y_rim, outer[j][1]),
            loc(outer[i][0], y_rim, outer[i][1]),
            mat_rim,
            uv_scale=uv_scale,
        )
        # Inner basin wall (inward-facing normal towards center)
        m.add_quad_auto_uv(
            loc(inner[j][0], y_water, inner[j][1]),
            loc(inner[i][0], y_water, inner[i][1]),
            loc(inner[i][0], y_rim, inner[i][1]),
            loc(inner[j][0], y_rim, inner[j][1]),
            mat_inner,
            uv_scale=uv_scale,
        )
        # Top annular rim segment
        m.add_quad_auto_uv(
            loc(outer[i][0], y_rim, outer[i][1]),
            loc(outer[j][0], y_rim, outer[j][1]),
            loc(inner[j][0], y_rim, inner[j][1]),
            loc(inner[i][0], y_rim, inner[i][1]),
            mat_rim,
            uv_scale=uv_scale,
            force_up=True,
        )
    # Water surface disc
    m.add_poly_world([loc(x, y_water, z) for x, z in inner], mat_water)


def _add_faceted_prism(
    scene: MapScene,
    cx: float,
    cz: float,
    y0: float,
    y1: float,
    r0: float,
    r1: float,
    sides: int,
    yaw_rad: float,
    mat: str,
    uv_scale: float = 2.0,
    cap_top: bool = True,
) -> None:
    """Faceted vertical tapered shaft (for sandstone obelisk and octagonal spire)."""
    m = scene.mesh
    loc = scene.to_local
    ring0, ring1 = [], []
    for i in range(sides):
        ang = yaw_rad - 2.0 * math.pi * i / sides
        c, s = math.cos(ang), math.sin(ang)
        ring0.append((cx + c * r0, cz + s * r0))
        ring1.append((cx + c * r1, cz + s * r1))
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
    if cap_top and r1 > 0.02:
        m.add_poly_world([loc(x, y1, z) for x, z in reversed(ring1)], mat)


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
    arch_mat: str = "BernSandstoneTrim",
    with_arch: bool = False,
) -> None:
    """Exterior recessed window with frame, glass pane, sill, and optional stone lintel."""
    ux, uz = math.cos(yaw_rad), math.sin(yaw_rad)
    px, pz = -uz, ux
    hw = width * 0.5
    wh = y1 - y0
    ym = 0.5 * (y0 + y1)
    # Glass pane slightly inset
    _add_wall_quad(
        scene,
        (cx - ux * hw, cz - uz * hw),
        (cx + ux * hw, cz + uz * hw),
        y0,
        y1,
        glass_mat,
        uv_scale=1.4,
    )
    # Left/right/top/bottom frame bars proud of wall by 0.08 m
    ox, oz = -px * 0.08, -pz * 0.08
    _add_oriented_box(scene, cx + ox, cz + oz, y0, y0 + 0.14, width + 0.16, 0.10, yaw_rad, frame_mat, uv_scale=1.4)
    _add_oriented_box(scene, cx + ox, cz + oz, y1 - 0.12, y1, width + 0.16, 0.10, yaw_rad, frame_mat, uv_scale=1.4)
    for side in (-1.0, 1.0):
        sx = cx + ux * (hw * side) + ox
        sz = cz + uz * (hw * side) + oz
        _add_oriented_box(scene, sx, sz, y0, y1, 0.12, 0.10, yaw_rad, frame_mat, uv_scale=1.4)
    # Vertical center mullion
    _add_oriented_box(scene, cx + ox * 1.1, cz + oz * 1.1, y0, y1, 0.07, 0.08, yaw_rad, frame_mat, uv_scale=1.4)
    # Stone sill and optional arch lintel
    _add_oriented_box(scene, cx + ox, cz + oz, y0 - 0.12, y0, width + 0.28, 0.22, yaw_rad, arch_mat, uv_scale=1.6)
    if with_arch:
        _add_oriented_box(
            scene,
            cx + ox,
            cz + oz,
            y1,
            y1 + max(0.28, wh * 0.14),
            width + 0.36,
            0.26,
            yaw_rad,
            arch_mat,
            uv_scale=1.6,
        )
    _ = ym


def _register_clipped_mask(
    scene: MapScene,
    x0: float,
    z0: float,
    x1: float,
    z1: float,
    sector_bbox: list[float],
) -> None:
    """Register a tight axis-aligned footprint mask clipped strictly inside sector_bbox."""
    sx0, sz0, sx1, sz1 = sector_bbox
    mx0 = max(sx0 + 0.1, min(x0, x1))
    mx1 = min(sx1 - 0.1, max(x0, x1))
    mz0 = max(sz0 + 0.1, min(z0, z1))
    mz1 = min(sz1 - 0.1, max(z0, z1))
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
    x0: float,
    x1: float,
    z0: float,
    z1: float,
    y0: float,
    y1: float,
) -> None:
    """Add solid collision box only when the footprint does not encroach on road asphalt."""
    if scene.is_asphalt(cx, cz):
        return
    add_cb = getattr(scene, "add_collision_box", None)
    if callable(add_cb):
        add_cb(x0, z0, x1, z1, y0, y1)


# ---------------------------------------------------------------------------
# 1. Thunplatz Iconic Roundabout Fountain Obelisk
# ---------------------------------------------------------------------------

def add_thunplatz_fountain(scene: MapScene, sector_bbox: list[float]) -> None:
    """Multi-tier turquoise granite basin with central sandstone obelisk on Thunplatz island.

    Strictly centered inside the open roundabout island clearing with zero road
    asphalt encroachment and a buried -1.8 m foundation skirt.
    """
    cx, cz = THUNPLATZ_CX, THUNPLATZ_CZ
    gy = scene.ground_y(cx, cz)
    skirt_bot = gy - 1.80

    # Circular granite island plinth + beveled curb (radius 4.6 m, well inside 18 m clearance)
    _add_cylinder(scene, cx, cz, skirt_bot, gy + 0.18, ISLAND_RADIUS, ISLAND_RADIUS, 24, "BernGraniteCurb", uv_scale=2.0)
    _add_cylinder(scene, cx, cz, gy + 0.18, gy + 0.36, ISLAND_RADIUS - 0.15, ISLAND_RADIUS - 0.30, 24, "BernSandstoneTrim", uv_scale=1.8)

    # Step 1: Lower wide circular turquoise granite basin (r_out 3.3 m, r_in 2.85 m)
    _add_ring_basin(
        scene, cx, cz, gy + 0.36, gy + 1.05, 3.30, 2.85, gy + 0.88, 24,
        "BernGraniteCurb", "bern_sandstone_grey", "BernWaterAare", uv_scale=1.8,
    )
    # Central sandstone pedestal supporting upper tier
    _add_cylinder(scene, cx, cz, gy + 0.50, gy + 1.65, 0.72, 0.56, 12, "BernSandstoneTrim", uv_scale=1.8)

    # Step 2: Upper circular turquoise basin (r_out 1.70 m, r_in 1.35 m)
    _add_ring_basin(
        scene, cx, cz, gy + 1.45, gy + 2.12, 1.70, 1.35, gy + 1.96, 16,
        "BernSandstoneTrim", "bern_sandstone_warm", "BernWaterAare", uv_scale=1.6,
    )

    # Small turquoise overflow spouts descending from upper rim to lower basin
    for k in range(8):
        ang = 2.0 * math.pi * k / 8.0 + math.pi / 8.0
        sx = cx + math.cos(ang) * 1.92
        sz = cz + math.sin(ang) * 1.92
        _add_oriented_box(
            scene, sx, sz, gy + 1.05, gy + 1.52, 0.18, 0.18, ang, "BernSandstoneTrim", uv_scale=1.5
        )

    # Step 3: Sandstone obelisk strictly centered in the basin (total monument ~9.6 m tall)
    y_pl = gy + 2.12
    # Classical pedestal plinth & cornice
    _add_faceted_prism(scene, cx, cz, y_pl - 0.10, y_pl + 0.55, 1.18, 1.08, 4, math.pi / 4.0, "BernSandstoneTrim", uv_scale=1.8)
    _add_faceted_prism(scene, cx, cz, y_pl + 0.55, y_pl + 0.85, 0.94, 0.84, 4, math.pi / 4.0, "bern_sandstone_warm", uv_scale=1.8)
    # Bronze dedication plaque band with gilded accent strip on west/east pedestal faces
    _add_faceted_prism(scene, cx, cz, y_pl + 0.85, y_pl + 1.45, 0.76, 0.70, 4, math.pi / 4.0, "BernSandstoneDark", uv_scale=1.8)
    _add_oriented_box(scene, cx, cz, y_pl + 1.08, y_pl + 1.32, 0.74, 0.74, 0.0, "BernGoldAccent", uv_scale=1.5)

    # Main tapered sandstone obelisk shaft (4-sided, tapering from 0.62 m to 0.22 m over 6.0 m)
    y_shaft = y_pl + 1.45
    _add_faceted_prism(
        scene, cx, cz, y_shaft, y_shaft + 5.40, 0.62, 0.24, 4, math.pi / 4.0, "bern_sandstone_warm", uv_scale=2.0, cap_top=False
    )
    # Gilded stepped capital and pyramidion finial
    _add_faceted_prism(
        scene, cx, cz, y_shaft + 5.40, y_shaft + 5.64, 0.30, 0.28, 4, math.pi / 4.0, "BernGoldAccent", uv_scale=1.6, cap_top=False
    )
    _add_faceted_prism(
        scene, cx, cz, y_shaft + 5.64, y_shaft + 6.45, 0.27, 0.02, 4, math.pi / 4.0, "BernGoldAccent", uv_scale=1.6, cap_top=True
    )

    # Ornamental wrought-iron basin lamps on four diagonal points inside island
    for k in range(4):
        ang = math.pi * 0.25 + k * math.pi * 0.5
        lx = cx + math.cos(ang) * 3.85
        lz = cz + math.sin(ang) * 3.85
        lg = scene.ground_y(lx, lz)
        _add_cylinder(scene, lx, lz, lg - 0.25, lg + 0.30, 0.22, 0.18, 8, "BernIronBlack")
        _add_cylinder(scene, lx, lz, lg + 0.30, lg + 3.10, 0.075, 0.055, 8, "BernIronBlack", cap_top=False)
        _add_cylinder(scene, lx, lz, lg + 3.10, lg + 3.52, 0.18, 0.14, 8, "BernGlassModern")
        _add_cylinder(scene, lx, lz, lg + 3.52, lg + 3.70, 0.24, 0.04, 8, "BernIronBlack")

    # Tight disjoint mask strictly around circular island (not encompassing road lanes)
    _register_clipped_mask(scene, cx - 4.8, cz - 4.8, cx + 4.8, cz + 4.8, sector_bbox)
    _register_safe_collision_box(scene, cx, cz, cx - 4.5, cx + 4.5, cz - 4.5, cz + 4.5, gy - 1.5, gy + 9.6)


# ---------------------------------------------------------------------------
# 2. Matteschwelle Aare Stone Weir & Timber Mill-House Arches
# ---------------------------------------------------------------------------

def add_matteschwelle_weir_and_mill(scene: MapScene, sector_bbox: list[float]) -> None:
    """Aare river weir masonry piers, wooden footbridge walkways, and mill-house arches."""
    # --- A. Matteschwelle Aare stone weir piers & timber sluice gates ---
    # Runs along the east Aare channel bank strictly inside BN-008 bbox (x ~ -145590..-145574)
    weir_z_pts = [477708.0, 477742.0, 477776.0, 477810.0, 477844.0, 477878.0]
    water_y = 497.8
    for idx, wz in enumerate(weir_z_pts):
        gx_e = scene.ground_y(WEIR_X_EAST, wz)
        gx_w = scene.ground_y(WEIR_X_WEST, wz)
        base_bot = min(gx_e, gx_w, water_y) - 2.5
        pier_top = max(502.4, min(gx_e + 0.8, 505.5))
        # Massive tapered stone weir pier (with cutwater nose on river side)
        _add_oriented_box(
            scene,
            0.5 * (WEIR_X_EAST + WEIR_X_WEST),
            wz,
            base_bot,
            pier_top,
            3.6,
            2.4,
            0.0,
            "bern_sandstone_grey",
            uv_scale=2.4,
            cap_top=True,
        )
        _add_oriented_box(
            scene,
            WEIR_X_WEST - 1.0,
            wz,
            base_bot + 1.5,
            pier_top + 0.35,
            2.2,
            1.5,
            0.0,
            "BernSandstoneTrim",
            uv_scale=2.0,
            cap_top=True,
        )
        # Horizontal weir sill beam & timber sluice crest between consecutive piers
        if idx < len(weir_z_pts) - 1:
            nz = weir_z_pts[idx + 1]
            zm = 0.5 * (wz + nz)
            span = nz - wz - 2.4
            # Stone weir crest sill
            _add_oriented_box(
                scene,
                0.5 * (WEIR_X_EAST + WEIR_X_WEST),
                zm,
                water_y - 2.2,
                water_y + 1.05,
                3.2,
                span,
                0.0,
                "BernSandstoneDark",
                uv_scale=2.4,
                cap_top=True,
            )
            # Painted dark timber weir crest flashboards & steel hoist rail
            _add_oriented_box(
                scene,
                WEIR_X_WEST - 0.5,
                zm,
                water_y + 1.05,
                water_y + 1.55,
                0.28,
                span,
                0.0,
                "BernWoodDark",
                uv_scale=2.0,
                cap_top=True,
            )
            # Timber & iron footbridge deck connecting piers at weir top
            _add_oriented_box(
                scene,
                0.5 * (WEIR_X_EAST + WEIR_X_WEST),
                zm,
                pier_top - 0.25,
                pier_top,
                2.8,
                span + 0.2,
                0.0,
                "BernWoodDark",
                uv_scale=2.0,
                cap_top=True,
            )
            # Bridge guardrails
            for rx in (WEIR_X_EAST - 0.25, WEIR_X_WEST + 0.25):
                _add_oriented_box(
                    scene, rx, zm, pier_top, pier_top + 1.05, 0.14, span + 0.2, 0.0, "BernIronBlack", uv_scale=1.8, cap_top=True
                )

    # --- B. Historic Matte sandstone river retaining wall along Aare bank ---
    wall_pts = [
        (-145596.5, 477720.0),
        (-145594.0, 477775.0),
        (-145590.0, 477835.0),
        (-145585.0, 477895.0),
        (-145579.0, 477952.0),
    ]
    for i in range(len(wall_pts) - 1):
        ax, az = wall_pts[i]
        bx, bz = wall_pts[i + 1]
        dx, dz = bx - ax, bz - az
        seg_len = math.hypot(dx, dz)
        yaw = math.atan2(dz, dx)
        mx, mz = 0.5 * (ax + bx), 0.5 * (az + bz)
        gy_t = scene.ground_y(mx, mz)
        wall_top = min(gy_t + 0.45, 504.5)
        _add_oriented_box(
            scene, mx - 1.2, mz, water_y - 2.4, wall_top, seg_len + 1.5, 2.4, yaw, "bern_sandstone_grey", uv_scale=2.8, cap_top=True
        )
        # Stone coping cap & iron pedestrian parapet posts
        _add_oriented_box(
            scene, mx - 1.2, mz, wall_top, wall_top + 0.42, seg_len + 1.5, 2.7, yaw, "BernSandstoneTrim", uv_scale=2.2, cap_top=True
        )
        _add_oriented_box(
            scene, mx - 2.45, mz, wall_top + 0.42, wall_top + 1.50, seg_len, 0.14, yaw, "BernIronBlack", uv_scale=1.8, cap_top=True
        )

    # --- C. Wasserwerkgasse historic timber-and-sandstone mill-house arcade ---
    # Replaces LoD2.2 ID 1230083 at (-145596.1, 477703.2); strictly inside bbox z >= 477705
    mcx, mcz = MILL_HOUSE_CX, MILL_HOUSE_CZ
    mgy = scene.ground_y(mcx, mcz)
    m_skirt = min(mgy, water_y) - 1.80
    myaw = 0.0
    m_len = 44.0
    m_wid = 11.0

    # Ground-level sandstone rusticated masonry plinth with 5 open timber mill arches
    y_arch_top = max(mgy + 5.2, 505.6)
    _add_oriented_box(scene, mcx, mcz, m_skirt, y_arch_top, m_len, m_wid, myaw, "bern_sandstone_warm", uv_scale=2.6)
    # Stone deck slab / quayside walkway
    _add_oriented_box(scene, mcx, mcz, y_arch_top, y_arch_top + 0.45, m_len + 0.8, m_wid + 1.2, myaw, "BernSandstoneTrim", uv_scale=2.2)
    # Upper timber-framed mill gallery (2 stories, dark Bern wood & warm plaster infill)
    y_up0 = y_arch_top + 0.45
    y_eave = y_up0 + 5.4
    _add_oriented_box(scene, mcx, mcz, y_up0, y_eave, m_len - 1.2, m_wid - 0.8, myaw, "BernWoodDark", uv_scale=2.4)
    # Horizontal plaster infill panels on upper story
    _add_oriented_box(scene, mcx, mcz, y_up0 + 0.9, y_eave - 0.9, m_len - 1.0, m_wid - 0.6, myaw, "BernPlasterOchre", uv_scale=2.6)

    # Pitched clay-tile mill roof (ridge along Z, slopes toward east/river and west/cliff)
    r_w = m_wid + 1.6
    r_l = m_len + 1.2
    y_ridge = y_eave + 3.4
    # Build hipped/gabled roof as thick prism boxes along Z
    nx, nz = 10.0, 22.0
    # East and West roof slopes
    for sgn in (-1.0, 1.0):
        x_eave = mcx + sgn * (r_w * 0.5)
        x_ridge = mcx
        g_p0 = (x_eave, mcz - r_l * 0.5)
        g_p1 = (x_eave, mcz + r_l * 0.5)
        r_p1 = (x_ridge, mcz + r_l * 0.5)
        r_p0 = (x_ridge, mcz - r_l * 0.5)
        if sgn > 0:
            scene.mesh.add_quad_auto_uv(
                _loc(scene, g_p0[0], y_eave, g_p0[1]),
                _loc(scene, r_p0[0], y_ridge, r_p0[1]),
                _loc(scene, r_p1[0], y_ridge, r_p1[1]),
                _loc(scene, g_p1[0], y_eave, g_p1[1]),
                "bern_roof_clay", uv_scale=2.4, force_up=True,
            )
        else:
            scene.mesh.add_quad_auto_uv(
                _loc(scene, r_p0[0], y_ridge, r_p0[1]),
                _loc(scene, g_p0[0], y_eave, g_p0[1]),
                _loc(scene, g_p1[0], y_eave, g_p1[1]),
                _loc(scene, r_p1[0], y_ridge, r_p1[1]),
                "bern_roof_clay", uv_scale=2.4, force_up=True,
            )
    # Gable end walls (north & south)
    for g_z in (mcz - r_l * 0.5, mcz + r_l * 0.5):
        gx_w = mcx - (m_wid - 0.8) * 0.5
        gx_e = mcx + (m_wid - 0.8) * 0.5
        tri = [_loc(scene, gx_w, y_eave, g_z), _loc(scene, gx_e, y_eave, g_z), _loc(scene, mcx, y_ridge, g_z)]
        if g_z > mcz:
            tri.reverse()
        scene.mesh.add_poly_world(tri, "BernWoodDark")
    # Ridge timber cap
    _add_oriented_box(scene, mcx, mcz, y_ridge - 0.15, y_ridge + 0.35, 0.55, r_l + 0.5, myaw, "BernWoodDark", uv_scale=2.0)

    # Timber mill-house exterior colonnade & arched water-gate bays along east river side
    for k in range(5):
        bz = mcz - 16.0 + k * 8.0
        bx = mcx + m_wid * 0.5
        # Recessed arch spandrel & timber piers
        _add_oriented_box(scene, bx + 0.35, bz - 3.0, y_up0, y_eave, 0.45, 0.55, myaw, "BernWoodDark", uv_scale=2.0)
        _add_oriented_box(scene, bx + 0.35, bz + 3.0, y_up0, y_eave, 0.45, 0.55, myaw, "BernWoodDark", uv_scale=2.0)
        # Dark timber spoked waterwheel mounted at bay k=1 and k=3 on the river side
        if k in (1, 3):
            wx = bx + 1.45
            _add_cylinder(scene, wx, bz, water_y + 0.3, water_y + 4.8, 0.32, 0.32, 10, "BernWoodDark")
            _add_cylinder(scene, wx, bz - 0.18, water_y + 1.4, water_y + 3.4, 2.05, 2.05, 12, "BernWoodDark", cap_top=True)
            _add_cylinder(scene, wx, bz + 0.18, water_y + 1.4, water_y + 3.4, 2.05, 2.05, 12, "BernWoodDark", cap_top=True)
        # Upper gallery windows facing east (river)
        _add_recessed_window(scene, bx + 0.35, bz, y_up0 + 1.2, y_up0 + 3.4, 1.55, 0.0, with_arch=False)

    # --- D. Cliffside timber terraced houses along Wasserwerkgasse north toward Badgasse ---
    # Stepped residential mill-houses hugging the sandstone cliff (x ~ -145594..-145580, z 477885..477985)
    terrace_specs = [
        (-145592.0, 477900.0, 504.0, 509.5, "BernPlasterOchre", 11.0, 8.5),
        (-145591.0, 477920.0, 504.8, 510.6, "bern_sandstone_warm", 11.0, 8.5),
        (-145589.0, 477942.0, 505.8, 511.8, "BernPlasterCream", 10.5, 8.5),
        (-145586.0, 477964.0, 507.0, 513.2, "BernPlasterRose", 10.5, 8.0),
    ]
    for tx, tz, ty0, ty1, tmat, tlen, twid in terrace_specs:
        _add_oriented_box(scene, tx, tz, ty0 - 1.80, ty1, tlen, twid, 0.0, tmat, uv_scale=2.4)
        # Pitched clay roof
        _add_oriented_box(scene, tx, tz, ty1, ty1 + 2.4, tlen + 0.8, twid - 1.4, 0.0, "bern_roof_clay", uv_scale=2.2)
        # Dark timber shutters & river-facing windows
        for wz_w in (tz - 2.6, tz + 2.6):
            _add_recessed_window(scene, tx + twid * 0.5 + 0.08, wz_w, ty1 - 3.2, ty1 - 1.2, 1.35, 0.0, with_arch=True)

    _register_clipped_mask(scene, -145598.0, 477705.0, -145570.0, 477808.0, sector_bbox)
    _register_clipped_mask(scene, -145598.0, 477885.0, -145578.0, 477978.0, sector_bbox)
    _register_clipped_mask(scene, -145596.0, 477706.0, -145572.0, 477884.0, sector_bbox)


# ---------------------------------------------------------------------------
# 3. Mattelift (Senftoepfchen Elevator) Vertical Glass-and-Steel Cliff Tower
# ---------------------------------------------------------------------------

def add_mattelift_tower(scene: MapScene, sector_bbox: list[float]) -> None:
    """Vertical glass-and-steel Mattelift elevator tower rising from Matte up the cliff."""
    cx, cz = MATTELIFT_CX, MATTELIFT_CZ
    gy_top = scene.ground_y(cx, cz)
    gy_matte = scene.ground_y(cx - 16.0, cz)
    y_bot = min(gy_matte, 501.0) - 1.80
    y_base_found = y_bot
    y_top = max(gy_top + 14.5, 558.5)
    y_roof = y_top + 3.6

    # Concrete & sandstone stepped cliff foundation plinth anchored into Matte slope
    _add_oriented_box(scene, cx, cz, y_base_found, gy_matte + 4.2, 7.6, 7.6, 0.0, "BernRetainingConcrete", uv_scale=2.4)
    # Main armored vertical elevator shaft (24 m+ tall vertical glass facade)
    shaft_w = 4.8
    y_shaft_base = gy_matte + 4.2
    _add_oriented_box(scene, cx, cz, y_shaft_base, y_top, shaft_w, shaft_w, 0.0, "BernGlassModern", uv_scale=2.2)
    # Interior guide rail steel core visible through glazing
    _add_oriented_box(scene, cx, cz, y_shaft_base, y_top, 1.2, 1.2, 0.0, "BernIronBlack", uv_scale=2.0)

    # Four vertical steel corner mullions & rhythmic horizontal floor transoms
    hw = shaft_w * 0.5 + 0.14
    for sx in (-hw, hw):
        for sz in (-hw, hw):
            _add_oriented_box(scene, cx + sx, cz + sz, y_shaft_base - 0.3, y_roof, 0.42, 0.42, 0.0, "BernSteelBridge", uv_scale=1.8)
    n_floors = 7
    for fi in range(n_floors + 1):
        fy = y_shaft_base + (y_top - y_shaft_base) * fi / n_floors
        _add_oriented_box(scene, cx, cz, fy - 0.16, fy + 0.16, shaft_w + 0.45, shaft_w + 0.45, 0.0, "BernSteelBridge", uv_scale=1.8)

    # Cantilevered cliff-top steel viewing & docking platform (overhangs toward Matte / west)
    deck_y = gy_top + 0.15
    _add_oriented_box(scene, cx - 2.2, cz, deck_y - 0.35, deck_y, 11.2, 6.4, 0.0, "BernSteelBridge", uv_scale=2.0)
    # Dark timber decking top plate
    _add_oriented_box(scene, cx - 2.2, cz, deck_y, deck_y + 0.10, 10.8, 6.0, 0.0, "BernWoodDark", uv_scale=2.0)
    # Glass parapet railing around cliff-top cantilever deck
    for rz in (cz - 3.0, cz + 3.0):
        _add_oriented_box(scene, cx - 3.6, rz, deck_y + 0.10, deck_y + 1.15, 8.6, 0.12, 0.0, "BernGlassModern", uv_scale=1.8)
        _add_oriented_box(scene, cx - 3.6, rz, deck_y + 1.15, deck_y + 1.24, 8.6, 0.16, 0.0, "BernSteelBridge", uv_scale=1.8)
    _add_oriented_box(scene, cx - 7.85, cz, deck_y + 0.10, deck_y + 1.15, 0.12, 6.0, 0.0, "BernGlassModern", uv_scale=1.8)
    _add_oriented_box(scene, cx - 7.85, cz, deck_y + 1.15, deck_y + 1.24, 0.16, 6.0, 0.0, "BernSteelBridge", uv_scale=1.8)
    # Diagonal steel support struts rooting cantilever into cliff wall
    for sz in (-2.2, 2.2):
        _add_oriented_box(scene, cx - 4.5, cz + sz, deck_y - 4.6, deck_y - 4.15, 6.2, 0.32, 0.64, "BernSteelBridge", uv_scale=2.0)

    # Historical-style Swiss Bern sandstone landing archway at cliff top (Kollerweg entry)
    _add_oriented_box(scene, cx + 3.2, cz, gy_top - 0.5, gy_top + 4.2, 2.4, 5.8, 0.0, "bern_sandstone_warm", uv_scale=2.2)
    # Roof crown cap: steel truss + patinated copper pavilion crown (iconic Senftoepfchen silhouette)
    _add_oriented_box(scene, cx, cz, y_top, y_roof, shaft_w + 0.8, shaft_w + 0.8, 0.0, "BernSteelBridge", uv_scale=2.0)
    _add_faceted_prism(scene, cx, cz, y_roof, y_roof + 3.8, 3.2, 1.4, 8, math.pi / 8.0, "BernCopperPatina", uv_scale=2.0)
    _add_faceted_prism(scene, cx, cz, y_roof + 3.8, y_roof + 5.2, 1.4, 0.15, 8, math.pi / 8.0, "BernCopperPatina", uv_scale=2.0)

    # Lower Matte footbridge walkway linking Mattelift base to Wasserwerkgasse mill-houses
    _add_oriented_box(scene, cx - 11.5, cz - 18.0, gy_matte + 3.2, gy_matte + 3.65, 16.5, 2.6, 1.12, "BernWoodDark", uv_scale=2.0)
    _add_oriented_box(scene, cx - 11.5, cz - 18.0, gy_matte + 4.65, gy_matte + 4.80, 16.5, 0.14, 1.12, "BernIronBlack", uv_scale=1.8)

    # Tight disjoint masks strictly inside BN-008 bbox
    _register_clipped_mask(scene, cx - 8.5, cz - 5.0, cx + 5.5, cz + 5.0, sector_bbox)
    _register_safe_collision_box(scene, cx, cz, cx - 3.2, cx + 3.2, cz - 3.2, cz + 3.2, y_base_found, y_roof)


# ---------------------------------------------------------------------------
# Main builder entry point
# ---------------------------------------------------------------------------

def build_bn008() -> None:
    """Build and export `bn008_hero` plus full BN-008 sector fabric."""
    tiles = bern_kit.tiles_for_bbox(SECTOR_BBOX, pad=140.0)
    if not tiles:
        raise RuntimeError(f"No ch-bern FSB tiles found for {SECTOR_ID}")

    scene = MapScene(
        name="bn008_hero",
        tiles=tiles,
        anchor_xz=ANCHOR_XZ,
        radius=650.0,
    )
    bern_kit.register_bern_materials(scene)

    add_thunplatz_fountain(scene, SECTOR_BBOX)
    add_matteschwelle_weir_and_mill(scene, SECTOR_BBOX)
    add_mattelift_tower(scene, SECTOR_BBOX)

    hero_entry = bern_kit.export_bern_scene_glb(
        scene,
        block_id="bn008_hero",
        sector_id=SECTOR_ID,
        display_name="BN-008 Hero: Thunplatz Fountain Obelisk, Matteschwelle Weir & Mattelift",
        sector_bbox=SECTOR_BBOX,
        max_mib=3.45,
        radius=650.0,
    )

    generic.build_sector(
        SECTOR_ID,
        exclude_building_ids=HERO_IDS,
        extra_entries=[hero_entry],
        max_trees=150,
        register=True,
    )


if __name__ == "__main__":
    build_bn008()
