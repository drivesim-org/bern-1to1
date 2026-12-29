#!/usr/bin/env python3
"""Bespoke 1:1 hero architectural builder for Sector BN-005 (Bundesterrasse,
Kleine Schanze, Marzilibahn Funicular, Freibad Marzili & Walk-106 Corridor).

Produces `qa_data_root/game_assets/landmarks/bn005_hero.glb` (<= 3.45 MiB, buried
skirts -1.8 m, tight disjoint masks strictly inside BN-005 bbox) and delegates the
remaining urban fabric, fountains, trams, Swiss street furniture, and native trees
to `build_bern_sector_generic.build_sector`.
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
#   1235520   -> Marzilistrasse 47: historic Freibad Marzili main bath pavilion
#   504011737 -> Marzilistrasse 47a: Freibad Marzili entrance & changing wing
HERO_IDS: set[str] = {
    "1235520",
    "504011737",
}

SECTOR_ID = "BN-005"
SECTOR_BBOX = [-146550.0, 477700.0, -146250.0, 478300.0]
ANCHOR_XZ = (-146400.0, 478000.0)


# ---------------------------------------------------------------------------
# Low-level geometric helpers (strictly outward normals, buried skirts)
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
    """Add a vertical wall quad along world segment p0->p1."""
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
    m = scene.mesh
    loc = scene.to_local
    for i in range(4):
        _add_wall_quad(scene, corners[i], corners[(i + 1) % 4], y0, y1, mat, uv_scale=uv_scale)
    if cap_top and y1 > y0:
        m.add_quad_auto_uv(
            loc(corners[0][0], y1, corners[0][1]),
            loc(corners[1][0], y1, corners[1][1]),
            loc(corners[2][0], y1, corners[2][1]),
            loc(corners[3][0], y1, corners[3][1]),
            mat,
            uv_scale=uv_scale,
            force_up=True,
        )
    if cap_bottom and y1 > y0:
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


def _add_gable_roof(
    scene: MapScene,
    cx: float,
    cz: float,
    y_eave: float,
    y_ridge: float,
    length: float,
    width: float,
    yaw_rad: float,
    roof_mat: str,
    gable_mat: str,
    overhang: float = 0.55,
) -> None:
    """Build a twin-slope gabled roof with proper gable triangles along the long axis."""
    ux, uz = math.cos(yaw_rad), math.sin(yaw_rad)
    px, pz = -uz, ux
    hl = length * 0.5 + overhang
    hw = width * 0.5 + overhang
    e_fl = (cx - ux * hl - px * hw, cz - uz * hl - pz * hw)
    e_fr = (cx + ux * hl - px * hw, cz + uz * hl - pz * hw)
    e_bl = (cx - ux * hl + px * hw, cz - uz * hl + pz * hw)
    e_br = (cx + ux * hl + px * hw, cz + uz * hl + pz * hw)
    rl = (cx - ux * (length * 0.5 - 0.1), cz - uz * (length * 0.5 - 0.1))
    rr = (cx + ux * (length * 0.5 - 0.1), cz + uz * (length * 0.5 - 0.1))

    scene.mesh.add_quad_auto_uv(
        _loc(scene, e_fl[0], y_eave, e_fl[1]),
        _loc(scene, e_fr[0], y_eave, e_fr[1]),
        _loc(scene, rr[0], y_ridge, rr[1]),
        _loc(scene, rl[0], y_ridge, rl[1]),
        roof_mat,
        uv_scale=2.2,
        force_up=True,
    )
    scene.mesh.add_quad_auto_uv(
        _loc(scene, e_br[0], y_eave, e_br[1]),
        _loc(scene, e_bl[0], y_eave, e_bl[1]),
        _loc(scene, rl[0], y_ridge, rl[1]),
        _loc(scene, rr[0], y_ridge, rr[1]),
        roof_mat,
        uv_scale=2.2,
        force_up=True,
    )
    # Gable end triangles
    scene.mesh.add_poly_world(
        [
            _loc(scene, e_br[0], y_eave, e_br[1]),
            _loc(scene, e_fr[0], y_eave, e_fr[1]),
            _loc(scene, rr[0], y_ridge, rr[1]),
        ],
        gable_mat,
    )
    scene.mesh.add_poly_world(
        [
            _loc(scene, e_fl[0], y_eave, e_fl[1]),
            _loc(scene, e_bl[0], y_eave, e_bl[1]),
            _loc(scene, rl[0], y_ridge, rl[1]),
        ],
        gable_mat,
    )
    # Dark timber ridge beam
    _add_oriented_box(
        scene,
        cx,
        cz,
        y_ridge - 0.18,
        y_ridge + 0.28,
        length + 0.2,
        0.42,
        yaw_rad,
        "BernWoodDark",
        uv_scale=1.8,
        cap_top=True,
    )


def _add_arch_niche(
    scene: MapScene,
    cx: float,
    cz: float,
    y0: float,
    y1: float,
    width: float,
    yaw_rad: float,
    frame_mat: str = "BernSandstoneTrim",
    recess_mat: str = "BernSandstoneDark",
) -> None:
    """Add a blind sandstone arch bay with crisp voussoir trim and recessed dark face."""
    ux, uz = math.cos(yaw_rad), math.sin(yaw_rad)
    px, pz = -uz, ux
    hw = width * 0.5
    loc = scene.to_local
    m = scene.mesh

    def place_quad(off: float, u0: float, u1: float, v0: float, v1: float, mat: str) -> None:
        x0, z0 = cx + ux * u0 + px * off, cz + uz * u0 + pz * off
        x1, z1 = cx + ux * u1 + px * off, cz + uz * u1 + pz * off
        m.add_quad_auto_uv(
            loc(x0, v0, z0),
            loc(x1, v0, z1),
            loc(x1, v1, z1),
            loc(x0, v1, z0),
            mat,
            uv_scale=2.0,
        )

    # Recessed blind arch opening (+0.04m proud of wall)
    place_quad(0.04, -hw, hw, y0, y1 - 0.45, recess_mat)
    # Stone arch surround jambs & lintel (+0.14m proud)
    place_quad(0.14, -hw - 0.28, -hw, y0, y1 - 0.35, frame_mat)
    place_quad(0.14, hw, hw + 0.28, y0, y1 - 0.35, frame_mat)
    place_quad(0.14, -hw - 0.30, hw + 0.30, y1 - 0.50, y1, frame_mat)
    # Radial voussoir lintel band (+0.18m)
    place_quad(0.18, -hw - 0.18, hw + 0.18, y1 - 0.92, y1 - 0.48, frame_mat)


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
    """Place an exterior recessed window with frame, glass, sill, and optional stone arch."""
    ux, uz = math.cos(yaw_rad), math.sin(yaw_rad)
    px, pz = -uz, ux
    hw = width * 0.5
    m = scene.mesh
    loc = scene.to_local

    def place_quad(off: float, u0: float, u1: float, v0: float, v1: float, mat: str, uv_scale: float = 1.0) -> None:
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

    place_quad(0.05, -hw - 0.14, hw + 0.14, y0 - 0.14, y1 + 0.14, frame_mat, uv_scale=1.0)
    place_quad(0.085, -hw, hw, y0, y1, glass_mat, uv_scale=2.2)
    place_quad(0.12, -hw - 0.20, hw + 0.20, y0 - 0.18, y0 - 0.02, arch_mat, uv_scale=1.4)
    place_quad(0.105, -0.05, 0.05, y0, y1, frame_mat, uv_scale=1.0)
    if arched:
        place_quad(0.11, -hw - 0.18, hw + 0.18, y1 + 0.04, y1 + 0.42, arch_mat, uv_scale=1.4)


def _register_clipped_mask(scene: MapScene, x0: float, z0: float, x1: float, z1: float, bbox: list[float]) -> None:
    sx0, sz0, sx1, sz1 = bbox
    mx0 = max(sx0 + 0.15, min(x0, x1))
    mx1 = min(sx1 - 0.15, max(x0, x1))
    mz0 = max(sz0 + 0.15, min(z0, z1))
    mz1 = min(sz1 - 0.15, max(z0, z1))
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
# 1. Bundesterrasse Grand Sandstone Retaining Wall & Belvedere Balustrade
# ---------------------------------------------------------------------------

def add_bundesterrasse_retaining_wall(scene: MapScene, sector_bbox: list[float]) -> None:
    """Build the 130 m monumental sandstone retaining arcade along the Bundesterrasse cliff edge
    overlooking Marzili (following Stadt Bern arcade 209793), with blind arched niches, buttress
    piers, terrace paving lip, and high sandstone Belvedere balustrade."""
    # True Bundesterrasse upper cliff edge inside BN-005 north border (directly below Bundeshaus!)
    # Verified from live ch-bern FSB terrain: steep drop at z=477703..477714 from ~520m down toward 503m Marzili
    pts_sw_to_ne = [
        (-146478.0, 477706.0),
        (-146448.0, 477704.5),
        (-146418.0, 477704.0),
        (-146388.0, 477705.5),
        (-146358.0, 477708.0),
        (-146332.0, 477711.5),
    ]

    n_seg = 14
    # Resample polyline into 14 equal segments so niches and piers sit rhythmically
    cum = [0.0]
    for i in range(len(pts_sw_to_ne) - 1):
        x0, z0 = pts_sw_to_ne[i]
        x1, z1 = pts_sw_to_ne[i + 1]
        cum.append(cum[-1] + math.hypot(x1 - x0, z1 - z0))
    total_len = cum[-1]

    def sample_polyline(dist: float) -> tuple[float, float]:
        d = max(0.0, min(total_len, dist))
        for i in range(len(pts_sw_to_ne) - 1):
            if cum[i + 1] >= d or i == len(pts_sw_to_ne) - 2:
                seg_l = max(1e-6, cum[i + 1] - cum[i])
                t = (d - cum[i]) / seg_l
                x0, z0 = pts_sw_to_ne[i]
                x1, z1 = pts_sw_to_ne[i + 1]
                return (x0 + (x1 - x0) * t, z0 + (z1 - z0) * t)
        return pts_sw_to_ne[-1]

    # Determine terrace high elevation & Marzili-side outward normal
    # Bundeshaus terrace side is toward (+X, +Z) / INWARD to the NE; Marzili drop is to the (-X, -Z)/(W) side.
    # Verified from ground truth: Marzilistrasse 24a (-146488, 477974, 501.7m) is West/NW of arcade 209793;
    # Bundeshaus terrace (-146395, 478025) is East/SE at ~533-534m.
    # For segment traversed SW->NE (dx > 0, dz < 0), normal toward Marzili (low side) is (+dz, -dx)? Let's compute:
    # dx = +57, dz = -101 -> (dx, dz) = (+0.49, -0.87).
    # Vector from arcade midpoint (-146411, 477962) to Marzilistrasse 24a (-146488, 477974) = (-77, +12).
    # Dot with (dz, -dx) = (-0.87, -0.49): (-77)(-0.87) + (12)(-0.49) = +67 - 5.9 = +61 > 0!
    # So outward Marzili normal for SW->NE traversal is (dz/L, -dx/L) = (-uz, ux)!
    # Wait: (-dz, dx) for SW->NE is (+0.87, +0.49) = terrace side; (+dz, -dx) = (-0.87, -0.49) = Marzili side!
    # In _add_wall_quad, edge p0->p1 has outward normal (-dz, dx) (left of traversal).
    # Therefore to make _add_wall_quad face Marzili, traverse NE->SW (reverse of pts_sw_to_ne)!

    for i in range(n_seg):
        d0 = total_len * i / n_seg
        d1 = total_len * (i + 1) / n_seg
        dm = 0.5 * (d0 + d1)
        p0 = sample_polyline(d0)
        p1 = sample_polyline(d1)
        pm = sample_polyline(dm)
        dx, dz = p1[0] - p0[0], p1[1] - p0[1]
        seg_len = max(0.5, math.hypot(dx, dz))
        ux, uz = dx / seg_len, dz / seg_len
        # For West->East traversal (dx > 0, dz ~ 0): North/Bundeshaus terrace is -Z (0, -1), Marzili slope is +Z (0, +1)
        t_nx, t_nz = uz, -ux
        m_nx, m_nz = -t_nx, -t_nz
        yaw_sw_ne = math.atan2(uz, ux)
        yaw_marzili = math.atan2(m_nz, m_nx)

        # Sample actual live terrain elevation on terrace side (north) vs Marzili side (south)
        # Strictly hug live ch-bern FSB terrain — NEVER create floating synthetic cliffs over flat lawns!
        p_terr = (pm[0] + t_nx * 4.0, pm[1] + t_nz * 4.0)
        p_low = (pm[0] + m_nx * 6.0, pm[1] + m_nz * 6.0)
        y_high = scene.ground_y(p_terr[0], p_terr[1])
        y_low = min(scene.ground_y(p_low[0], p_low[1]), y_high - 1.5)
        y_top = y_high + 0.45
        y_skirt = y_low - 2.20

        # Solid monumental sandstone wall core (2.6 m thick) stepped vertically
        _add_oriented_box(
            scene,
            pm[0],
            pm[1],
            y_skirt,
            y_top,
            seg_len + 0.16,
            2.6,
            yaw_sw_ne,
            "bern_sandstone_warm",
            uv_scale=2.8,
            cap_top=True,
        )

        # Heavy buttress pier every segment joint on the Marzili face
        pier_x = pm[0] + m_nx * 1.45
        pier_z = pm[1] + m_nz * 1.45
        _add_oriented_box(
            scene,
            pier_x,
            pier_z,
            y_skirt,
            y_top - 0.15,
            1.25,
            1.35,
            yaw_sw_ne,
            "BernSandstoneDark",
            uv_scale=2.2,
            cap_top=True,
        )
        # Stone buttress cap
        _add_oriented_box(
            scene,
            pier_x,
            pier_z,
            y_top - 0.15,
            y_top + 0.22,
            1.50,
            1.55,
            yaw_sw_ne,
            "BernSandstoneTrim",
            uv_scale=1.8,
            cap_top=True,
        )

        # Two-tier blind arched sandstone niches on Marzili-facing wall exterior
        _add_arch_niche(
            scene,
            pm[0] + m_nx * 1.34,
            pm[1] + m_nz * 1.34,
            y_high - 5.8,
            y_high - 0.8,
            min(3.8, seg_len * 0.56),
            yaw_marzili,
            frame_mat="BernSandstoneTrim",
            recess_mat="BernSandstoneDark",
        )
        _add_arch_niche(
            scene,
            pm[0] + m_nx * 1.34,
            pm[1] + m_nz * 1.34,
            y_high - 12.2,
            y_high - 6.6,
            min(3.8, seg_len * 0.56),
            yaw_marzili,
            frame_mat="BernSandstoneTrim",
            recess_mat="BernSandstoneDark",
        )

        # High terrace stone coping walkway slab & Belvedere balustrade along edge
        ter_x = pm[0] + t_nx * 1.25
        ter_z = pm[1] + t_nz * 1.25
        _add_oriented_box(
            scene,
            ter_x,
            ter_z,
            y_top - 0.25,
            y_top + 0.12,
            seg_len + 0.10,
            2.2,
            yaw_sw_ne,
            "BernSandstoneTrim",
            uv_scale=2.0,
            cap_top=True,
        )
        # Balustrade plinth & stone handrail
        bal_x = pm[0] + m_nx * 0.42
        bal_z = pm[1] + m_nz * 0.42
        _add_oriented_box(
            scene,
            bal_x,
            bal_z,
            y_top + 0.10,
            y_top + 0.46,
            seg_len + 0.06,
            0.48,
            yaw_sw_ne,
            "BernSandstoneTrim",
            uv_scale=1.6,
            cap_top=True,
        )
        _add_oriented_box(
            scene,
            bal_x,
            bal_z,
            y_top + 1.02,
            y_top + 1.24,
            seg_len + 0.08,
            0.56,
            yaw_sw_ne,
            "BernSandstoneTrim",
            uv_scale=1.6,
            cap_top=True,
        )
        # Rhythmic stone balusters / pedestals along Belvedere balustrade
        for k in range(2):
            tb = (k + 0.5) / 2.0
            bx = sample_polyline(d0 + (d1 - d0) * tb)
            px_b = bx[0] + m_nx * 0.42
            pz_b = bx[1] + m_nz * 0.42
            _add_cylinder(scene, px_b, pz_b, y_top + 0.44, y_top + 1.04, 0.14, 0.16, 6, "BernSandstoneTrim", cap_top=False)
        # Square pedestal post at segment start
        _add_oriented_box(
            scene,
            p0[0] + m_nx * 0.42,
            p0[1] + m_nz * 0.42,
            y_top + 0.08,
            y_top + 1.42,
            0.52,
            0.52,
            yaw_sw_ne,
            "BernSandstoneDark",
            uv_scale=1.5,
            cap_top=True,
        )

    _register_clipped_mask(scene, -146482.0, 477701.0, -146328.0, 477718.0, sector_bbox)


# ---------------------------------------------------------------------------
# 2. Marzilibahn Funicular (Lower Station, Inclined Double Track & Red/Cream Cabin)
# ---------------------------------------------------------------------------

def add_marzilibahn_funicular(scene: MapScene, sector_bbox: list[float]) -> None:
    """Build the iconic Marzilibahn funicular climbing the steep Marzili slope:
    lower heritage wooden/sandstone station, inclined double track bed with rails,
    timber sleepers, catenary portals, upper Bundesterrasse station, and red-and-cream cabin."""
    # Authentic Marzilibahn funicular slope climbing from Marzilistrasse (-146490, 477785, y~505m)
    # straight up the live hillside to Bundesterrasse West (-146502, 477704, y~521m)!
    p_low_xz = (-146490.0, 477785.0)
    p_hi_xz = (-146502.0, 477704.0)

    dx = p_hi_xz[0] - p_low_xz[0]
    dz = p_hi_xz[1] - p_low_xz[1]
    total_len = math.hypot(dx, dz)  # ~82 m true funicular incline
    ux, uz = dx / total_len, dz / total_len
    px, pz = -uz, ux  # perpendicular lateral axis
    yaw = math.atan2(uz, ux)

    # Sample REAL live terrain from lower station up to upper station (never invent a floating ramp!)
    y_low = scene.ground_y(p_low_xz[0], p_low_xz[1])
    y_hi = scene.ground_y(p_hi_xz[0], p_hi_xz[1])

    def track_y(s: float) -> float:
        t = max(0.0, min(1.0, s / total_len))
        xm_t = p_low_xz[0] + ux * s
        zm_t = p_low_xz[1] + uz * s
        return max(scene.ground_y(xm_t, zm_t) + 0.25, y_low + (y_hi - y_low) * t + 0.25)

    def track_pt(s: float, lateral: float) -> tuple[float, float]:
        return (
            p_low_xz[0] + ux * s + px * lateral,
            p_low_xz[1] + uz * s + pz * lateral,
        )

    # A. Inclined concrete guideway plinth + twin rail tracks + sleepers
    n_seg = 12
    seg_len = total_len / n_seg
    for i in range(n_seg):
        s0 = i * seg_len
        s1 = (i + 1) * seg_len
        sm = 0.5 * (s0 + s1)
        ym = track_y(sm)
        xm, zm = track_pt(sm, 0.0)
        gy = scene.ground_y(xm, zm)
        # Guideway concrete bed sitting cleanly on slope with buried skirt
        deck_y = max(gy + 0.15, track_y(sm) - 0.35)
        y_bot = min(gy, ym) - 1.80
        _add_oriented_box(
            scene,
            xm,
            zm,
            y_bot,
            deck_y,
            seg_len + 0.25,
            4.6,
            yaw,
            "BernRetainingConcrete",
            uv_scale=2.4,
            cap_top=True,
        )
        # Per-segment sloped rail & transverse timber sleeper detail
        y_slope = (track_y(s1) - track_y(s0)) / seg_len
        slope_yaw = yaw
        # Place 3 timber sleepers per segment across the double rack track
        for k in range(3):
            sk = s0 + (k + 0.5) * (seg_len / 3.0)
            sx, sz = track_pt(sk, 0.0)
            sy = max(scene.ground_y(sx, sz) + 0.18, track_y(sk) - 0.35)
            _add_oriented_box(
                scene,
                sx,
                sz,
                sy - 0.04,
                sy + 0.14,
                0.38,
                3.8,
                yaw,
                "BernWoodDark",
                uv_scale=1.6,
                cap_top=True,
            )
        # Twin parallel running steel rails & center rack rail (Bernmobil funicular gauge 1.0 m, track spacing 2.0 m)
        for lat in (-0.95, -0.45, 0.45, 0.95):
            rx, rz = track_pt(sm, lat)
            _add_oriented_box(
                scene,
                rx,
                rz,
                deck_y + 0.08,
                deck_y + 0.22 + abs(y_slope) * seg_len * 0.25,
                seg_len + 0.18,
                0.14,
                slope_yaw,
                "BernTramRailSteel",
                uv_scale=1.4,
                cap_top=True,
            )

    # B. Steel catenary portal gantries & overhead power wire along the incline
    y_wire_a = []
    y_wire_b = []
    for si in range(1, 5):
        s_g = total_len * si / 5.0
        gx, gz = track_pt(s_g, 0.0)
        gy_c = max(scene.ground_y(gx, gz), track_y(s_g) - 0.4)
        for lat in (-2.25, 2.25):
            mx, mz = track_pt(s_g, lat)
            _add_oriented_box(
                scene,
                mx,
                mz,
                gy_c - 1.5,
                gy_c + 5.2,
                0.28,
                0.28,
                yaw,
                "BernSteelBridge",
                uv_scale=1.4,
                cap_top=True,
            )
        # Cross-span portal beam
        _add_oriented_box(
            scene,
            gx,
            gz,
            gy_c + 4.95,
            gy_c + 5.25,
            0.32,
            4.9,
            yaw,
            "BernSteelBridge",
            uv_scale=1.4,
            cap_top=True,
        )

    # C. Lower Marzili Heritage Station (wooden/sandstone waiting hall + gabled chalet roof)
    lx_s, lz_s = p_low_xz[0] - ux * 5.5, p_low_xz[1] - uz * 5.5
    ly_s = scene.ground_y(lx_s, lz_s)
    ly_skirt = min(ly_s, scene.ground_y(lx_s - 6.0, lz_s + 6.0)) - 1.80
    # Sandstone podium & timber-framed station hall
    _add_oriented_box(scene, lx_s, lz_s, ly_skirt, ly_s + 1.5, 13.5, 8.2, yaw, "BernSandstoneDark", uv_scale=2.2, cap_top=False)
    _add_oriented_box(scene, lx_s, lz_s, ly_s + 1.5, ly_s + 4.8, 12.8, 7.6, yaw, "BernWoodDark", uv_scale=2.2, cap_top=False)
    # Cream plaster upper clerestory & station sign fascia
    _add_oriented_box(scene, lx_s, lz_s, ly_s + 3.4, ly_s + 4.5, 13.0, 7.8, yaw, "BernPlasterCream", uv_scale=1.8, cap_top=False)
    _add_oriented_box(scene, lx_s + ux * 5.5, lz_s + uz * 5.5, ly_s + 3.1, ly_s + 4.1, 0.45, 6.6, yaw, "BernmobilRed", uv_scale=1.6, cap_top=True)
    _add_gable_roof(scene, lx_s, lz_s, ly_s + 4.8, ly_s + 7.4, 13.6, 8.6, yaw, "bern_roof_clay", "BernWoodDark", overhang=0.65)
    # Lower station wooden platform canopy
    can_lx, can_lz = p_low_xz[0] + ux * 2.0, p_low_xz[1] + uz * 2.0
    _add_oriented_box(scene, can_lx, can_lz, ly_s + 3.55, ly_s + 3.95, 8.0, 5.2, yaw, "BernWoodDark", uv_scale=1.8, cap_top=True, cap_bottom=True)
    for cu in (-3.5, 0.0, 3.5):
        for cv in (-2.2, 2.2):
            cx_p = can_lx + ux * cu + px * cv
            cz_p = can_lz + uz * cu + pz * cv
            _add_cylinder(scene, cx_p, cz_p, ly_s - 0.3, ly_s + 3.6, 0.11, 0.11, 6, "BernWoodDark")

    # D. Upper Bundesterrasse Station (cream/sandstone pavilion at cliff top)
    hx_s, hz_s = p_hi_xz[0] + ux * 4.5, p_hi_xz[1] + uz * 4.5
    hy_s = scene.ground_y(hx_s, hz_s)
    hy_skirt = min(hy_s, scene.ground_y(hx_s + ux * 6.0, hz_s + uz * 6.0)) - 1.80
    _add_oriented_box(scene, hx_s, hz_s, hy_skirt, hy_s + 1.8, 11.2, 7.2, yaw, "bern_sandstone_warm", uv_scale=2.2, cap_top=False)
    _add_oriented_box(scene, hx_s, hz_s, hy_s + 1.8, hy_s + 5.6, 10.6, 6.6, yaw, "BernPlasterCream", uv_scale=2.2, cap_top=False)
    _add_oriented_box(scene, hx_s, hz_s, hy_s + 5.6, hy_s + 6.1, 11.2, 7.2, yaw, "BernSandstoneTrim", uv_scale=1.8, cap_top=True)
    # Red Bernmobil station fascia facing Bundesterrasse
    _add_oriented_box(scene, hx_s, hz_s, hy_s + 4.4, hy_s + 5.2, 10.9, 6.9, yaw, "BernmobilRed", uv_scale=1.6, cap_top=False)
    # Slate hipped roof cap + copper ridge finial
    _add_oriented_box(scene, hx_s, hz_s, hy_s + 6.1, hy_s + 7.6, 9.4, 5.6, yaw, "BernRoofSlate", uv_scale=2.0, cap_top=True)
    _add_oriented_box(scene, hx_s, hz_s, hy_s + 7.6, hy_s + 8.2, 6.2, 3.4, yaw, "BernRoofSlate", uv_scale=1.8, cap_top=True)
    _add_cylinder(scene, hx_s, hz_s, hy_s + 8.2, hy_s + 9.1, 0.45, 0.12, 6, "BernCopperPatina")
    # Station facade doors/windows on front & back
    _add_recessed_window(scene, hx_s - ux * 3.36, hz_s - uz * 3.36, hy_s + 2.1, hy_s + 4.1, 1.4, yaw + math.pi, arched=False)
    _add_recessed_window(scene, hx_s + ux * 3.36, hz_s + uz * 3.36, hy_s + 2.1, hy_s + 4.1, 1.4, yaw, arched=False)

    # E. Iconic Red-and-Cream Marzilibahn Funicular Cabin resting partway up track
    s_cab = total_len * 0.44
    cx_cab, cz_cab = track_pt(s_cab, 0.45)
    cy_cab = max(scene.ground_y(cx_cab, cz_cab) + 0.45, track_y(s_cab) - 0.25)
    # Tilting step for funicular cabin facing uphill along the incline (~19 deg)
    dy_cab = (track_y(s_cab + 4.0) - track_y(s_cab - 4.0)) / 8.0
    cab_pitch = math.atan(dy_cab)
    # Cabin undercarriage frame & steel bogie wheels
    _add_oriented_box(scene, cx_cab, cz_cab, cy_cab + 0.12, cy_cab + 0.62, 6.2, 2.15, yaw, "BernSteelBridge", uv_scale=1.8, cap_top=True)
    # Stepped red lower hull (BernmobilRed)
    y_base_cab = cy_cab + 0.62
    # Front (uphill) and rear (downhill) stepped sections for horizontal floor compensation
    _add_oriented_box(scene, cx_cab - ux * 0.2, cz_cab - uz * 0.2, y_base_cab, y_base_cab + 1.25, 6.1, 2.25, yaw, "BernmobilRed", uv_scale=2.0, cap_top=True)
    # Cream upper window band (BernPlasterCream)
    _add_oriented_box(scene, cx_cab - ux * 0.2, cz_cab - uz * 0.2, y_base_cab + 1.25, y_base_cab + 2.55, 5.95, 2.18, yaw, "BernPlasterCream", uv_scale=1.8, cap_top=True)
    # Panoramic glazed cabin windows along both long sides & end cabs (THA7WindowAtlasDE + WhiteFrameDE)
    for side_s in (-1.0, 1.0):
        for wi in range(5):
            wu = -2.15 + wi * 1.08
            wx_w = cx_cab - ux * 0.2 + ux * wu + px * side_s * 1.10
            wz_w = cz_cab - uz * 0.2 + uz * wu + pz * side_s * 1.10
            wyaw_w = yaw if side_s > 0 else (yaw + math.pi)
            _add_recessed_window(scene, wx_w, wz_w, y_base_cab + 1.38, y_base_cab + 2.36, 0.78, wyaw_w, arched=False)
    # Red arched/curved roof canopy & gold Bernmobil stripe
    _add_oriented_box(scene, cx_cab - ux * 0.2, cz_cab - uz * 0.2, y_base_cab + 2.55, y_base_cab + 2.95, 6.25, 2.38, yaw, "BernmobilRed", uv_scale=1.9, cap_top=True)
    _add_oriented_box(scene, cx_cab - ux * 0.2, cz_cab - uz * 0.2, y_base_cab + 1.18, y_base_cab + 1.30, 6.16, 2.30, yaw, "BernGoldAccent", uv_scale=1.5, cap_top=False)

    _register_clipped_mask(scene, -146512.0, 477701.0, -146480.0, 477796.0, sector_bbox)
    _register_safe_collision_box(scene, lx_s, lz_s, lx_s - 6.5, lx_s + 6.5, lz_s - 5.0, lz_s + 5.0, ly_s - 0.5, ly_s + 4.8)
    _register_safe_collision_box(scene, hx_s, hz_s, hx_s - 5.8, hx_s + 5.8, hz_s - 4.2, hz_s + 4.2, hy_s - 0.5, hy_s + 6.2)


# ---------------------------------------------------------------------------
# 3. Freibad Marzili River Pool Complex & Kleine Schanze Park Pavilion
# ---------------------------------------------------------------------------

def add_freibad_marzili_and_schanze(scene: MapScene, sector_bbox: list[float]) -> None:
    """Build Freibad Marzili river pool complex (turquoise Olympic lap pool, timber changing
    pavilions, historic bath hall) and the Kleine Schanze sandstone/copper park pavilion."""
    # --- A. Freibad Marzili Main Historic Bath Pavilion (replaces excluded ID 1235520) ---
    # Ground truth Marzilistrasse 47: cx=-146411.1, cz=478244.1, footprint ~1743.6 m2
    bx, bz = -146409.0, 478244.0
    gy = scene.ground_y(bx, bz)
    y_skirt = min(gy, scene.ground_y(bx - 16.0, bz + 12.0), scene.ground_y(bx + 16.0, bz - 12.0)) - 1.80
    yaw_hall = math.radians(18.0)
    ux, uz = math.cos(yaw_hall), math.sin(yaw_hall)
    px, pz = -uz, ux

    # Main historic changing & bath hall: 42 m x 16 m, cream plaster + dark timber verandas + clay roof
    hall_len = 42.0
    hall_dep = 15.5
    _add_oriented_box(scene, bx, bz, y_skirt, gy + 1.6, hall_len + 0.4, hall_dep + 0.4, yaw_hall, "BernSandstoneDark", uv_scale=2.4, cap_top=False)
    _add_oriented_box(scene, bx, bz, gy + 1.6, gy + 5.4, hall_len, hall_dep, yaw_hall, "BernPlasterCream", uv_scale=2.4, cap_top=False)
    # Timber changing-cabin gallery wings on both long sides (BernWoodDark)
    for sv in (-1.0, 1.0):
        vx = bx + px * sv * (hall_dep * 0.5 + 2.1)
        vz = bz + pz * sv * (hall_dep * 0.5 + 2.1)
        _add_oriented_box(scene, vx, vz, gy - 0.3, gy + 3.1, hall_len - 3.0, 4.2, yaw_hall, "BernWoodDark", uv_scale=2.2, cap_top=False)
        # Terracotta pent-roof awning over timber changing veranda
        _add_oriented_box(scene, vx, vz, gy + 3.1, gy + 3.45, hall_len - 2.2, 4.8, yaw_hall, "bern_roof_clay", uv_scale=2.0, cap_top=True, cap_bottom=True)
    # Main monumental gabled clay roof with central glazed skylight ridge
    _add_gable_roof(scene, bx, bz, gy + 5.4, gy + 9.6, hall_len + 0.8, hall_dep + 1.0, yaw_hall, "bern_roof_clay", "BernWoodDark", overhang=0.75)
    _add_oriented_box(scene, bx, bz, gy + 9.4, gy + 10.35, hall_len * 0.55, 2.8, yaw_hall, "BernGlassModern", uv_scale=1.8, cap_top=True)
    _add_oriented_box(scene, bx, bz, gy + 10.35, gy + 10.72, hall_len * 0.59, 3.4, yaw_hall, "BernWoodDark", uv_scale=1.8, cap_top=True)
    # Rhythmic tall arched windows along both facades
    for side_v in (-1.0, 1.0):
        wyaw = yaw_hall if side_v > 0 else (yaw_hall + math.pi)
        for bi in range(8):
            u_c = -hall_len * 0.42 + (hall_len * 0.84 * bi) / 7.0
            wx_w = bx + ux * u_c + px * side_v * (hall_dep * 0.5 + 0.08)
            wz_w = bz + uz * u_c + pz * side_v * (hall_dep * 0.5 + 0.08)
            _add_recessed_window(scene, wx_w, wz_w, gy + 2.1, gy + 4.7, 1.55, wyaw, arched=True, arch_mat="BernSandstoneTrim")

    # --- B. Freibad Marzili Entrance & Changing Pavilion (replaces excluded ID 504011737) ---
    ex, ez = -146437.5, 478236.0
    egy = scene.ground_y(ex, ez)
    ey_skirt = min(egy, scene.ground_y(ex - 6.0, ez + 6.0)) - 1.80
    _add_oriented_box(scene, ex, ez, ey_skirt, egy + 1.0, 16.0, 10.0, yaw_hall, "BernSandstoneDark", uv_scale=2.2, cap_top=False)
    _add_oriented_box(scene, ex, ez, egy + 1.0, egy + 3.6, 15.4, 9.4, yaw_hall, "BernWoodDark", uv_scale=2.2, cap_top=False)
    _add_gable_roof(scene, ex, ez, egy + 3.6, egy + 6.1, 16.2, 10.2, yaw_hall, "bern_roof_clay", "BernWoodDark", overhang=0.55)
    # Iconic Freibad Marzili red entrance sign portal
    _add_oriented_box(scene, ex + ux * 8.1, ez + uz * 8.1, egy + 2.6, egy + 3.6, 0.42, 5.4, yaw_hall, "BernmobilRed", uv_scale=1.6, cap_top=True)

    # --- C. 50 m Olympic Lap Pool (turquoise BernWaterAare) & Sundown Timber Sun Deck ---
    # Placed cleanly east/north-east of main hall, strictly inside BN-005 bbox (x1=-146250, z1=478300)
    pool_cx, pool_cz = -146374.0, 478252.0
    pool_yaw = math.radians(18.0)
    p_ux, p_uz = math.cos(pool_yaw), math.sin(pool_yaw)
    p_px, p_pz = -p_uz, p_ux
    pgy = scene.ground_y(pool_cx, pool_cz)
    p_skirt = min(pgy, scene.ground_y(pool_cx - 12.0, pool_cz - 12.0)) - 1.80
    pool_len = 50.0
    pool_wid = 22.0

    # Stone & sunlit timber pool deck terrace (buried -1.8m skirt, 1.0m above local basin ground)
    _add_oriented_box(scene, pool_cx, pool_cz, p_skirt, pgy + 0.35, pool_len + 10.0, pool_wid + 9.0, pool_yaw, "BernSandstoneTrim", uv_scale=2.6, cap_top=True)
    # Perimeter timber sunbathing sundeck strips flanking the pool
    for sv in (-1.0, 1.0):
        sx_d = pool_cx + p_px * sv * (pool_wid * 0.5 + 3.4)
        sz_d = pool_cz + p_pz * sv * (pool_wid * 0.5 + 3.4)
        _add_oriented_box(scene, sx_d, sz_d, pgy + 0.35, pgy + 0.52, pool_len + 8.5, 4.4, pool_yaw, "BernWoodDark", uv_scale=2.2, cap_top=True)

    # Raised rim coping around the 50 m x 25 m turquoise Olympic lap pool
    y_deck = pgy + 0.36
    y_cop = pgy + 0.62
    y_clad = pgy + 0.64
    # Outer coping ring (4 strips)
    for sv in (-1.0, 1.0):
        rx = pool_cx + p_px * sv * (pool_wid * 0.5 - 0.4)
        rz = pool_cz + p_pz * sv * (pool_wid * 0.5 - 0.4)
        _add_oriented_box(scene, rx, rz, y_deck, y_cop, pool_len + 1.6, 1.1, pool_yaw, "BernPlasterWhite", uv_scale=1.8, cap_top=True)
    for su in (-1.0, 1.0):
        rx = pool_cx + p_ux * su * (pool_len * 0.5 - 0.4)
        rz = pool_cz + p_uz * su * (pool_len * 0.5 - 0.4)
        _add_oriented_box(scene, rx, rz, y_deck, y_cop, 1.1, pool_wid + 1.6, pool_yaw, "BernPlasterWhite", uv_scale=1.8, cap_top=True)

    # Turquoise Olympic lap pool water surface (BernWaterAare)
    _add_oriented_box(scene, pool_cx, pool_cz, pgy + 0.40, y_clad, pool_len - 1.2, pool_wid - 1.2, pool_yaw, "BernWaterAare", uv_scale=2.8, cap_top=True)

    # Crisp white floating lane dividers across the 50 m Olympic lap pool (8 swimming lanes)
    for li in range(-3, 4):
        lat = li * 3.0
        lx = pool_cx + p_px * lat
        lz = pool_cz + p_pz * lat
        _add_oriented_box(scene, lx, lz, y_clad, y_clad + 0.05, pool_len - 2.6, 0.16, pool_yaw, "RM_SwissWhiteLine", uv_scale=1.2, cap_top=False)
    # Starting blocks along both 50 m pool ends
    for su in (-1.0, 1.0):
        for bi in range(-2, 4):
            lat = (bi + 0.5) * 2.2
            sbx = pool_cx + p_ux * su * (pool_len * 0.5 - 0.2) + p_px * lat
            sbz = pool_cz + p_uz * su * (pool_len * 0.5 - 0.2) + p_pz * lat
            _add_oriented_box(scene, sbx, sbz, y_cop, y_cop + 0.55, 0.65, 0.55, pool_yaw, "BernSteelBridge", uv_scale=1.2, cap_top=True)

    # --- D. Kleine Schanze Park Pavilion & Historic Fountain (elevated green park) ---
    # Kleine Schanze sits around (-146455..-146415, 477825..477885) surrounded by municipal trees
    kx, kz = -146445.0, 477846.0
    kgy = scene.ground_y(kx, kz)
    ky_skirt = min(kgy, scene.ground_y(kx - 6.0, kz + 6.0)) - 1.80
    k_yaw = math.radians(24.0)
    ku_x, ku_z = math.cos(k_yaw), math.sin(k_yaw)
    kp_x, kp_z = -ku_z, ku_x

    # Stepped circular/octagonal sandstone plinth terrace
    _add_cylinder(scene, kx, kz, ky_skirt, kgy + 0.85, 6.8, 6.5, 8, "BernSandstoneDark", uv_scale=2.2, cap_top=True)
    _add_cylinder(scene, kx, kz, kgy + 0.85, kgy + 1.15, 6.2, 5.9, 8, "BernSandstoneTrim", uv_scale=2.0, cap_top=True)
    # Central octagonal pavilion core in cream plaster
    _add_cylinder(scene, kx, kz, kgy + 1.15, kgy + 4.6, 2.65, 2.55, 8, "BernPlasterCream", uv_scale=2.2, cap_top=False)
    # 8 sandstone perimeter colonnade columns supporting curved copper-patinated roof
    for ci in range(8):
        ang = 2.0 * math.pi * ci / 8.0
        col_x = kx + math.cos(ang) * 5.1
        col_z = kz + math.sin(ang) * 5.1
        _add_cylinder(scene, col_x, col_z, kgy + 1.15, kgy + 4.25, 0.24, 0.21, 8, "BernSandstoneTrim", cap_top=False)
        # Pedestal base & capital
        _add_cylinder(scene, col_x, col_z, kgy + 1.15, kgy + 1.45, 0.32, 0.28, 8, "BernSandstoneDark", cap_top=False)
        _add_cylinder(scene, col_x, col_z, kgy + 4.05, kgy + 4.28, 0.24, 0.34, 8, "BernSandstoneTrim", cap_top=False)
    # Octagonal entablature ring & green copper patina dome cupola
    _add_cylinder(scene, kx, kz, kgy + 4.25, kgy + 4.85, 5.65, 5.55, 8, "BernSandstoneTrim", uv_scale=2.0, cap_top=True)
    _add_cylinder(scene, kx, kz, kgy + 4.85, kgy + 6.25, 5.65, 3.2, 8, "BernCopperPatina", uv_scale=2.0, cap_top=True)
    _add_cylinder(scene, kx, kz, kgy + 6.25, kgy + 7.45, 3.2, 0.35, 8, "BernCopperPatina", uv_scale=2.0, cap_top=True)
    _add_cylinder(scene, kx, kz, kgy + 7.45, kgy + 8.65, 0.14, 0.04, 6, "BernGoldAccent", cap_top=True)
    # Octagonal pavilion arched portals
    for face_i in range(4):
        ayaw = k_yaw + face_i * (math.pi * 0.5)
        wx_p = kx + math.cos(ayaw) * 2.62
        wz_p = kz + math.sin(ayaw) * 2.62
        _add_recessed_window(scene, wx_p, wz_p, kgy + 1.55, kgy + 3.85, 1.15, ayaw, arched=True, arch_mat="BernSandstoneTrim")
    # Adjacent small sandstone fountain basin beside Kleine Schanze pavilion
    fx, fz = kx - 7.8, kz - 3.2
    fgy = scene.ground_y(fx, fz)
    _add_cylinder(scene, fx, fz, fgy - 1.8, fgy + 0.55, 2.05, 2.15, 8, "BernSandstoneDark", uv_scale=1.8, cap_top=True)
    _add_cylinder(scene, fx, fz, fgy + 0.56, fgy + 0.62, 1.72, 1.72, 8, "BernWaterAare", uv_scale=1.6, cap_top=True)
    _add_cylinder(scene, fx, fz, fgy + 0.58, fgy + 2.35, 0.24, 0.14, 8, "BernSandstoneTrim", cap_top=True)

    # Tight disjoint masks & off-asphalt collision boxes strictly inside BN-005 bbox
    _register_clipped_mask(scene, -146450.0, 478200.0, -146336.0, 478284.0, sector_bbox)
    _register_clipped_mask(scene, -146468.0, 477826.0, -146422.0, 477868.0, sector_bbox)
    _register_safe_collision_box(scene, bx, bz, bx - 20.0, bx + 20.0, bz - 10.0, bz + 10.0, gy - 0.5, gy + 5.4)
    _register_safe_collision_box(scene, ex, ez, ex - 9.0, ex + 9.0, ez - 7.0, ez + 7.0, egy - 0.5, egy + 3.8)
    _register_safe_collision_box(scene, kx, kz, kx - 6.0, kx + 6.0, kz - 6.0, kz + 6.0, kgy - 0.5, kgy + 5.0)


# ---------------------------------------------------------------------------
# Main builder entry point
# ---------------------------------------------------------------------------

def build_bn005(max_trees: int = 140) -> None:
    tiles = bern_kit.tiles_for_bbox(SECTOR_BBOX, pad=140.0)
    if not tiles:
        raise RuntimeError(f"No ch-bern FSB tiles found for {SECTOR_ID}")

    scene = MapScene(
        name="bn005_hero",
        tiles=tiles,
        anchor_xz=ANCHOR_XZ,
        radius=650.0,
    )
    bern_kit.register_bern_materials(scene)

    # 1. Bespoke 1:1 hero landmarks
    add_bundesterrasse_retaining_wall(scene, SECTOR_BBOX)
    add_marzilibahn_funicular(scene, SECTOR_BBOX)
    add_freibad_marzili_and_schanze(scene, SECTOR_BBOX)

    # 2. Export hero GLB (<= 3.45 MiB, radius 650 m, tight clipped disjoint masks)
    hero_entry = bern_kit.export_bern_scene_glb(
        scene,
        block_id="bn005_hero",
        sector_id=SECTOR_ID,
        display_name="BN-005 Hero: Bundesterrasse, Marzilibahn, Freibad Marzili & Kleine Schanze",
        sector_bbox=SECTOR_BBOX,
        max_mib=3.45,
        radius=650.0,
    )

    # 3. Delegate remaining BN-005 urban fabric, fountains, trams, Swiss furniture & native trees
    generic.build_sector(
        SECTOR_ID,
        exclude_building_ids=HERO_IDS,
        extra_entries=[hero_entry],
        max_trees=max_trees,
        register=True,
    )


def main() -> None:
    argv = sys.argv[sys.argv.index("--") + 1 :] if "--" in sys.argv else sys.argv[1:]
    ap = argparse.ArgumentParser(description="Build BN-005 hero landmarks and remaining sector fabric.")
    ap.add_argument("--max-trees", type=int, default=140, help="Max native trees for BN-005")
    args = ap.parse_args(argv)
    build_bn005(max_trees=args.max_trees)


if __name__ == "__main__":
    main()
