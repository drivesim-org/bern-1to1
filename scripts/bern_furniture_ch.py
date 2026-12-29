#!/usr/bin/env python3
"""Authentic Swiss & Bernese streetscape furniture, transit, fountains, and road markings
for DriveSim 3.3.6 `ch-bern` 1:1 procedural modeling.

Every helper writes strictly into a `mapkit.MapScene` (conforming to live `.fsb` ground
heights, zero asphalt collision on solid props, `RM_` prefix on flush road markings,
and zero baked 3D trees inside GLBs).
"""

from __future__ import annotations

import hashlib
import math
from typing import Iterable

from mapkit import MapScene


def _box_rotated(
    scene: MapScene,
    cx: float,
    cz: float,
    y0: float,
    y1: float,
    length: float,
    width: float,
    yaw_rad: float,
    mat: str,
    uv_scale: float = 2.0,
) -> None:
    """Add an oriented rectangular prism directly into scene.mesh with outward normals."""
    hl = length * 0.5
    hw = width * 0.5
    c = math.cos(yaw_rad)
    s = math.sin(yaw_rad)
    # Local (+l, +w) -> world (wx, wz)
    corners = [
        (cx + (-hl) * c - (-hw) * s, cz + (-hl) * s + (-hw) * c),
        (cx + (hl) * c - (-hw) * s, cz + (hl) * s + (-hw) * c),
        (cx + (hl) * c - (hw) * s, cz + (hl) * s + (hw) * c),
        (cx + (-hl) * c - (hw) * s, cz + (-hl) * s + (hw) * c),
    ]
    # Ensure outward winding (negative signed area in XZ -> outward (-dz, dx))
    area = 0.0
    for i in range(4):
        x0, z0 = corners[i]
        x1, z1 = corners[(i + 1) % 4]
        area += x0 * z1 - x1 * z0
    if area > 0:
        corners = list(reversed(corners))

    m = scene.mesh
    loc = scene.to_local
    for i in range(4):
        x0, z0 = corners[i]
        x1, z1 = corners[(i + 1) % 4]
        m.add_quad_auto_uv(
            loc(x0, y0, z0),
            loc(x1, y0, z1),
            loc(x1, y1, z1),
            loc(x0, y1, z0),
            mat,
            uv_scale=uv_scale,
        )
    # Top cap (corners has area < 0 in XZ -> CCW in Blender XY -> strictly upward +Z normal + planar UVs!)
    top_uvs = [((x - cx) * 0.45, (z - cz) * 0.45) for x, z in corners]
    m.add_poly_world([loc(x, y1, z) for x, z in corners], mat, uvs=top_uvs)


def _cylinder_prism(
    scene: MapScene,
    cx: float,
    cz: float,
    y0: float,
    y1: float,
    r_bot: float,
    r_top: float,
    sides: int,
    mat: str,
    cap_top: bool = True,
    uv_scale: float = 1.8,
) -> None:
    """Add an N-sided column/cylinder/cone frustum with outward normals."""
    m = scene.mesh
    loc = scene.to_local
    # Stepping angle clockwise in XZ ensures area < 0 -> outward facing quads
    ring_b = []
    ring_t = []
    for i in range(sides):
        ang = -2.0 * math.pi * i / sides
        ring_b.append((cx + math.cos(ang) * r_bot, cz + math.sin(ang) * r_bot))
        ring_t.append((cx + math.cos(ang) * r_top, cz + math.sin(ang) * r_top))
    for i in range(sides):
        j = (i + 1) % sides
        m.add_quad_auto_uv(
            loc(ring_b[i][0], y0, ring_b[i][1]),
            loc(ring_b[j][0], y0, ring_b[j][1]),
            loc(ring_t[j][0], y1, ring_t[j][1]),
            loc(ring_t[i][0], y1, ring_t[i][1]),
            mat,
            uv_scale=uv_scale,
        )
    if cap_top and r_top > 0.02:
        top_uvs = [((x - cx) * 0.45, (z - cz) * 0.45) for x, z in ring_t]
        m.add_poly_world([loc(x, y1, z) for x, z in ring_t], mat, uvs=top_uvs)


def add_bern_fountain(
    scene: MapScene,
    wx: float,
    wz: float,
    historic_figure: bool = True,
    scale: float = 1.0,
) -> bool:
    """Build an iconic Bernese sandstone fountain (Brunnen): octagonal trough, water pool,
    column shaft, heraldic banner figure (for Altstadt Figurenbrunnen), and buried plinth."""
    if scene.is_asphalt(wx, wz):
        return False
    y0 = scene.ground_y(wx, wz)
    r_basin = 1.75 * scale
    h_basin = 0.92 * scale
    # Buried sandstone step plinth
    _cylinder_prism(scene, wx, wz, y0 - 0.8, y0 + 0.14 * scale, r_basin + 0.25 * scale, r_basin + 0.20 * scale, 8, "BernSandstoneDark")
    # Octagonal sandstone basin outer wall
    _cylinder_prism(scene, wx, wz, y0 + 0.14 * scale, y0 + h_basin, r_basin, r_basin, 8, "bern_sandstone_grey")
    # Rim cap + water surface slightly below top
    _cylinder_prism(scene, wx, wz, y0 + h_basin - 0.08 * scale, y0 + h_basin + 0.03 * scale, r_basin * 0.88, r_basin * 0.88, 8, "BernWaterAare")

    if historic_figure:
        # Fluted central column + sculpted capital + gilded/heraldic figure + red-gold banner
        col_h = 3.15 * scale
        _cylinder_prism(scene, wx, wz, y0 + 0.2, y0 + h_basin + 0.55 * scale, 0.36 * scale, 0.28 * scale, 8, "bern_sandstone_warm")
        _cylinder_prism(scene, wx, wz, y0 + h_basin + 0.55 * scale, y0 + h_basin + col_h, 0.23 * scale, 0.20 * scale, 8, "bern_sandstone_warm")
        # Ornate capital
        _cylinder_prism(scene, wx, wz, y0 + h_basin + col_h, y0 + h_basin + col_h + 0.38 * scale, 0.22 * scale, 0.42 * scale, 8, "BernSandstoneTrim")
        # Stylized Renaissance figure statue (Bernese banner-bearer / bear / allegory)
        y_fig = y0 + h_basin + col_h + 0.38 * scale
        _cylinder_prism(scene, wx, wz, y_fig, y_fig + 1.05 * scale, 0.26 * scale, 0.19 * scale, 8, "BernBannerRed")
        _cylinder_prism(scene, wx, wz, y_fig + 1.05 * scale, y_fig + 1.48 * scale, 0.18 * scale, 0.15 * scale, 8, "BernGoldAccent")
        # Tall gilded lance + heraldic Bern banner
        _cylinder_prism(scene, wx + 0.22 * scale, wz, y_fig + 0.2, y_fig + 2.35 * scale, 0.035 * scale, 0.03 * scale, 6, "BernGoldAccent")
        _box_rotated(scene, wx + 0.52 * scale, wz, y_fig + 1.65 * scale, y_fig + 2.20 * scale, 0.58 * scale, 0.05 * scale, 0.0, "BernBannerRed")
    else:
        # Classic Bern neighbourhood spout pillar fountain
        _cylinder_prism(scene, wx, wz, y0 + 0.2, y0 + h_basin + 1.45 * scale, 0.24 * scale, 0.19 * scale, 8, "bern_sandstone_grey")
        _cylinder_prism(scene, wx, wz, y0 + h_basin + 1.45 * scale, y0 + h_basin + 1.75 * scale, 0.22 * scale, 0.06 * scale, 8, "BernGoldAccent")

    # Compact collision box so cars cannot drive through historic fountains
    scene.collision_boxes.append({
        "cx": round(wx, 2),
        "cz": round(wz, 2),
        "length": round(r_basin * 2.0, 2),
        "width": round(r_basin * 2.0, 2),
        "yawDeg": 0.0,
        "minX": round(wx - r_basin, 2),
        "maxX": round(wx + r_basin, 2),
        "minZ": round(wz - r_basin, 2),
        "maxZ": round(wz + r_basin, 2),
        "minY": round(y0 - 0.3, 2),
        "maxY": round(y0 + 3.0 * scale, 2),
        "relativeY": False,
    })
    return True


def add_swiss_zebra_crosswalk(
    scene: MapScene,
    cx: float,
    cz: float,
    yaw_rad: float,
    road_width: float = 7.2,
    stripe_len: float = 3.2,
) -> None:
    """Place authentic Swiss yellow zebra crosswalk (`RM_SwissYellowZebra`) flush on FSB road surface.
    `yaw_rad` is the direction ACROSS the road (stripes are parallel to traffic, spaced along yaw_rad)."""
    ux, uz = math.cos(yaw_rad), math.sin(yaw_rad)
    px, pz = -uz, ux  # along traffic direction
    stripe_w = 0.50
    pitch = 1.00
    n_stripes = max(3, min(14, int(road_width / pitch)))
    start = -0.5 * (n_stripes - 1) * pitch
    m = scene.mesh
    loc = scene.to_local
    hl = stripe_len * 0.5
    hw = stripe_w * 0.5
    for i in range(n_stripes):
        off = start + i * pitch
        scx = cx + ux * off
        scz = cz + uz * off
        # Sample exact 4 corner heights from live ch-bern FSB terrain (+0.025m flush lift + RM_ polygonOffset)
        c0 = (scx - px * hl - ux * hw, scz - pz * hl - uz * hw)
        c1 = (scx + px * hl - ux * hw, scz + pz * hl - uz * hw)
        c2 = (scx + px * hl + ux * hw, scz + pz * hl + uz * hw)
        c3 = (scx - px * hl + ux * hw, scz - pz * hl + uz * hw)
        pts = [c0, c1, c2, c3]
        # Ensure +Y normal (counter-clockwise in top-down XZ when passed to add_quad)
        y_pts = [loc(x, scene.ground_y(x, z) + 0.028, z) for x, z in pts]
        m.add_quad_auto_uv(y_pts[0], y_pts[3], y_pts[2], y_pts[1], "RM_SwissYellowZebra", uv_scale=1.0)


def add_swiss_bike_lane(
    scene: MapScene,
    pts_xz: list[tuple[float, float]],
    dash_len: float = 1.8,
    gap_len: float = 1.4,
    width: float = 0.22,
) -> None:
    """Draw authentic Swiss dashed yellow bicycle lane line (`RM_SwissYellowBike`) along a polyline."""
    if len(pts_xz) < 2:
        return
    m = scene.mesh
    loc = scene.to_local
    hw = width * 0.5
    for i in range(len(pts_xz) - 1):
        x0, z0 = pts_xz[i]
        x1, z1 = pts_xz[i + 1]
        dx, dz = x1 - x0, z1 - z0
        seg_len = math.hypot(dx, dz)
        if seg_len < 0.8:
            continue
        ux, uz = dx / seg_len, dz / seg_len
        px, pz = -uz, ux
        d = 0.0
        while d + 0.4 < seg_len:
            d_end = min(seg_len, d + dash_len)
            ax, az = x0 + ux * d, z0 + uz * d
            bx, bz = x0 + ux * d_end, z0 + uz * d_end
            c0 = (ax - px * hw, az - pz * hw)
            c1 = (bx - px * hw, bz - pz * hw)
            c2 = (bx + px * hw, bz + pz * hw)
            c3 = (ax + px * hw, az + pz * hw)
            y_pts = [loc(x, scene.ground_y(x, z) + 0.028, z) for x, z in (c0, c1, c2, c3)]
            m.add_quad_auto_uv(y_pts[0], y_pts[3], y_pts[2], y_pts[1], "RM_SwissYellowBike", uv_scale=1.0)
            d += dash_len + gap_len


def add_bern_tram_corridor(
    scene: MapScene,
    pts_xz: list[tuple[float, float]],
    double_track: bool = True,
    with_catenary: bool = True,
    mast_spacing_m: float = 34.0,
) -> None:
    """Add Bernmobil 1000 mm meter-gauge tram rails hugging FSB terrain + overhead catenary wire & poles."""
    if len(pts_xz) < 2:
        return
    m = scene.mesh
    loc = scene.to_local
    # Meter gauge = 1.00 m between rails; double track centers at -1.55 m and +1.55 m
    track_offsets = (-1.55, 1.55) if double_track else (0.0,)
    rail_hw = 0.06
    accum_mast = mast_spacing_m * 0.45

    for i in range(len(pts_xz) - 1):
        x0, z0 = pts_xz[i]
        x1, z1 = pts_xz[i + 1]
        dx, dz = x1 - x0, z1 - z0
        seg_len = math.hypot(dx, dz)
        if seg_len < 1.0:
            continue
        ux, uz = dx / seg_len, dz / seg_len
        px, pz = -uz, ux
        steps = max(1, int(math.ceil(seg_len / 8.0)))
        for s_idx in range(steps):
            t0 = s_idx / steps
            t1 = (s_idx + 1) / steps
            ax, az = x0 + dx * t0, z0 + dz * t0
            bx, bz = x0 + dx * t1, z0 + dz * t1
            ya = scene.ground_y(ax, az)
            yb = scene.ground_y(bx, bz)

            for toff in track_offsets:
                for roff in (-0.50, 0.50):
                    off = toff + roff
                    rx0, rz0 = ax + px * off, az + pz * off
                    rx1, rz1 = bx + px * off, bz + pz * off
                    p0 = loc(rx0 - px * rail_hw, ya + 0.032, rz0 - pz * rail_hw)
                    p1 = loc(rx1 - px * rail_hw, yb + 0.032, rz1 - pz * rail_hw)
                    p2 = loc(rx1 + px * rail_hw, yb + 0.032, rz1 + pz * rail_hw)
                    p3 = loc(rx0 + px * rail_hw, ya + 0.032, rz0 + pz * rail_hw)
                    m.add_quad_auto_uv(p0, p3, p2, p1, "BernTramRailSteel", uv_scale=1.0)

                if with_catenary:
                    # Overhead contact wire at +5.65 m ASL
                    cx0, cz0 = ax + px * toff, az + pz * toff
                    cx1, cz1 = bx + px * toff, bz + pz * toff
                    wh = 0.03
                    m.add_quad_auto_uv(
                        loc(cx0, ya + 5.65 - wh, cz0),
                        loc(cx1, yb + 5.65 - wh, cz1),
                        loc(cx1, yb + 5.65 + wh, cz1),
                        loc(cx0, ya + 5.65 + wh, cz0),
                        "BernIronBlack",
                        uv_scale=1.0,
                    )

        # Place dark iron catenary masts strictly OFF road asphalt
        if with_catenary:
            d = accum_mast
            while d < seg_len:
                mx = x0 + ux * d
                mz = z0 + uz * d
                ym = scene.ground_y(mx, mz)
                for side in (-1.0, 1.0):
                    for dist in (4.8, 5.8, 6.8):
                        px_m = mx + px * side * dist
                        pz_m = mz + pz * side * dist
                        if not scene.is_asphalt(px_m, pz_m):
                            yp = scene.ground_y(px_m, pz_m)
                            _cylinder_prism(scene, px_m, pz_m, yp - 0.5, yp + 6.4, 0.11, 0.08, 6, "BernIronBlack")
                            # Span wire across to track centerline
                            m.add_quad_auto_uv(
                                loc(px_m, yp + 5.85, pz_m),
                                loc(mx, ym + 5.85, mz),
                                loc(mx, ym + 5.91, mz),
                                loc(px_m, yp + 5.91, pz_m),
                                "BernIronBlack",
                                uv_scale=1.0,
                            )
                            break
                d += mast_spacing_m
            accum_mast = d - seg_len


def add_bern_tram_shelter(
    scene: MapScene,
    wx: float,
    wz: float,
    yaw_rad: float,
    length: float = 5.4,
) -> bool:
    """Build an authentic Bernmobil glass-and-anthracite tram/bus stop shelter with red Bernmobil totem."""
    if scene.is_asphalt(wx, wz):
        return False
    y0 = scene.ground_y(wx, wz)
    ux, uz = math.cos(yaw_rad), math.sin(yaw_rad)
    px, pz = -uz, ux
    # Canopy roof slab
    _box_rotated(scene, wx, wz, y0 + 2.55, y0 + 2.72, length, 1.85, yaw_rad, "BernmobilGrey")
    # Back glass panel
    bx, bz = wx - px * 0.72, wz - pz * 0.72
    _box_rotated(scene, bx, bz, y0 + 0.18, y0 + 2.55, length - 0.3, 0.08, yaw_rad, "BernGlassModern")
    # 3 dark steel posts
    for off in (-length * 0.44, 0.0, length * 0.44):
        sx, sz = bx + ux * off, bz + uz * off
        _cylinder_prism(scene, sx, sz, y0 - 0.4, y0 + 2.65, 0.07, 0.07, 6, "BernIronBlack")
    # Bench
    _box_rotated(scene, wx - px * 0.38, wz - pz * 0.38, y0 + 0.42, y0 + 0.50, length * 0.55, 0.42, yaw_rad, "BernWoodDark")
    # Iconic Bernmobil dark-grey + red departure totem beside shelter
    tx, tz = wx + ux * (length * 0.5 + 0.75), wz + uz * (length * 0.5 + 0.75)
    if not scene.is_asphalt(tx, tz):
        yt = scene.ground_y(tx, tz)
        _box_rotated(scene, tx, tz, yt - 0.3, yt + 2.65, 0.55, 0.16, yaw_rad, "BernmobilGrey")
        _box_rotated(scene, tx, tz, yt + 2.15, yt + 2.55, 0.57, 0.18, yaw_rad, "BernmobilRed")
    return True


def add_swiss_postbox(scene: MapScene, wx: float, wz: float, yaw_rad: float = 0.0) -> bool:
    """Add iconic bright yellow Swiss Post mailbox (Die Post / La Poste)."""
    if scene.is_asphalt(wx, wz):
        return False
    y0 = scene.ground_y(wx, wz)
    _cylinder_prism(scene, wx, wz, y0 - 0.3, y0 + 0.92, 0.05, 0.05, 6, "BernIronBlack")
    _box_rotated(scene, wx, wz, y0 + 0.90, y0 + 1.42, 0.44, 0.34, yaw_rad, "SwissPostYellow")
    return True


def add_swiss_signpost(
    scene: MapScene,
    wx: float,
    wz: float,
    yaw_rad: float = 0.0,
    style: str = "blue_pedestrian",
) -> bool:
    """Add authentic Swiss traffic signpost (blue pedestrian/parking, red-white no-entry, white street sign)."""
    if scene.is_asphalt(wx, wz):
        return False
    y0 = scene.ground_y(wx, wz)
    _cylinder_prism(scene, wx, wz, y0 - 0.35, y0 + 2.65, 0.04, 0.04, 6, "BernmobilGrey")
    if style == "blue_pedestrian":
        _box_rotated(scene, wx, wz, y0 + 2.10, y0 + 2.68, 0.58, 0.05, yaw_rad, "SwissSignBlue")
        _box_rotated(scene, wx, wz, y0 + 2.24, y0 + 2.54, 0.32, 0.065, yaw_rad, "SwissSignWhite")
    elif style == "stop_red":
        _box_rotated(scene, wx, wz, y0 + 2.10, y0 + 2.68, 0.60, 0.05, yaw_rad, "SwissSignRed")
        _box_rotated(scene, wx, wz, y0 + 2.34, y0 + 2.44, 0.44, 0.065, yaw_rad, "SwissSignWhite")
    else:
        _box_rotated(scene, wx, wz, y0 + 2.25, y0 + 2.52, 0.78, 0.05, yaw_rad, "SwissSignWhite")
        _box_rotated(scene, wx, wz, y0 + 2.50, y0 + 2.56, 0.78, 0.06, yaw_rad, "SwissSignRed")
    return True


def add_bern_retaining_wall(
    scene: MapScene,
    pts_xz: list[tuple[float, float]],
    height: float = 2.6,
    thickness: float = 0.65,
    mat: str = "bern_sandstone_grey",
    with_railing: bool = True,
) -> None:
    """Add a terraced Bernese sandstone/concrete retaining wall (Aare slopes, Münsterplattform, BärenPark)
    with coping stone and optional black wrought-iron balustrade."""
    if len(pts_xz) < 2:
        return
    for i in range(len(pts_xz) - 1):
        x0, z0 = pts_xz[i]
        x1, z1 = pts_xz[i + 1]
        dx, dz = x1 - x0, z1 - z0
        seg_len = math.hypot(dx, dz)
        if seg_len < 0.8:
            continue
        yaw = math.atan2(dz, dx)
        cx, cz = 0.5 * (x0 + x1), 0.5 * (z0 + z1)
        y_min = min(scene.ground_y(x0, z0), scene.ground_y(x1, z1), scene.ground_y(cx, cz))
        y_top = max(scene.ground_y(x0, z0), scene.ground_y(x1, z1)) + height
        _box_rotated(scene, cx, cz, y_min - 2.0, y_top, seg_len + 0.1, thickness, yaw, mat)
        _box_rotated(scene, cx, cz, y_top, y_top + 0.16, seg_len + 0.15, thickness + 0.14, yaw, "BernSandstoneTrim")
        if with_railing:
            _box_rotated(scene, cx, cz, y_top + 0.98, y_top + 1.06, seg_len, 0.07, yaw, "BernIronBlack")
            n_posts = max(2, int(seg_len / 2.2) + 1)
            for p_i in range(n_posts):
                t = p_i / max(1, n_posts - 1)
                px_p = x0 + dx * t
                pz_p = z0 + dz * t
                _cylinder_prism(scene, px_p, pz_p, y_top + 0.12, y_top + 1.04, 0.04, 0.04, 6, "BernIronBlack")


def add_bern_cantonal_banner(
    scene: MapScene,
    wx: float,
    wz: float,
    y_mount: float,
    out_nx: float,
    out_nz: float,
) -> None:
    """Hang iconic red-and-gold Bernese heraldic banner projecting from an Altstadt sandstone facade."""
    yaw = math.atan2(out_nz, out_nx)
    pole_len = 1.45
    cx = wx + out_nx * (pole_len * 0.5)
    cz = wz + out_nz * (pole_len * 0.5)
    _box_rotated(scene, cx, cz, y_mount, y_mount + 0.06, pole_len, 0.06, yaw, "BernIronBlack")
    fx = wx + out_nx * (pole_len * 0.65)
    fz = wz + out_nz * (pole_len * 0.65)
    _box_rotated(scene, fx, fz, y_mount - 1.35, y_mount - 0.05, 0.78, 0.04, yaw, "BernBannerRed")
    _box_rotated(scene, fx, fz, y_mount - 0.92, y_mount - 0.48, 0.80, 0.05, yaw, "BernBannerGold")


def build_sector_tree_entries(
    scene: MapScene,
    sector_id: str,
    trees: Iterable[dict],
    building_boxes: list[tuple[float, float, float, float]],
    max_trees: int = 180,
) -> list[dict]:
    """Convert official Stadt Bern Baumkataster trees into DriveSim native `landmarks.json` entries.
    Strict DriveSim 3.3.6 contract:
      - NEVER bake 3D trees into GLBs
      - Reference native `tree_*_lod1.glb`
      - NEVER attach `masks` (prevents unintended procedural erasure!)
      - Filter strictly off live FSB road asphalt and clear of building footprints.
    """
    entries: list[dict] = []
    # Deduplicate trees closer than 4.2 m to keep rendering crisp & avoid canopy clipping
    placed: list[tuple[float, float]] = []
    for idx, t in enumerate(trees):
        if len(entries) >= max_trees:
            break
        wx = float(t["wx"])
        wz = float(t["wz"])
        # Check asphalt at tree trunk and 1.2 m buffer ring
        if scene.is_asphalt(wx, wz):
            continue
        if any(scene.is_asphalt(wx + dx, wz + dz) for dx, dz in ((1.1, 0), (-1.1, 0), (0, 1.1), (0, -1.1))):
            continue
        # Keep clear of buildings
        inside_bld = False
        for bx0, bz0, bx1, bz1 in building_boxes:
            if (bx0 - 1.4) <= wx <= (bx1 + 1.4) and (bz0 - 1.4) <= wz <= (bz1 + 1.4):
                inside_bld = True
                break
        if inside_bld:
            continue
        if any(math.hypot(wx - px, wz - pz) < 4.2 for px, pz in placed):
            continue
        placed.append((wx, wz))
        wy = scene.ground_y(wx, wz) - 0.12
        h_yaw = int(hashlib.md5(f"{sector_id}_{t.get('id', idx)}".encode()).hexdigest()[:6], 16) % 360
        entries.append({
            "id": f"{sector_id.lower()}_tree_{idx:04d}",
            "sectorId": sector_id,
            "region": "ch-bern",
            "name": f"Bern Tree ({t.get('genus') or 'Broadleaf'})",
            "glb": t.get("model", "tree_broadleaf_lod1.glb"),
            "x": round(wx, 2),
            "z": round(wz, 2),
            "yOffset": -0.08,
            "groundAnchor": [round(wx, 2), round(wz, 2)],
            "yawDeg": float(h_yaw),
            "scale": float(t.get("scale", 0.92)),
            "radius": 280.0,
        })
    return entries
