#!/usr/bin/env python3
"""Bern 1:1 procedural 3D architecture & scene-building kit for DriveSim 3.3.6.

Wraps the proven Baunatal/Kassel `mapkit` engine on top of live `ch-bern` `.fsb`
terrain & road tiles, adding authentic Bernese architecture:
  - True multi-vertex LoD2.2 polygon extrusions from StadtBern_Gebaeude_2023
  - Berner Sandstein (green-grey & warm-ochre Molasse sandstone) PBR textures
  - Medieval Lauben (vaulted sandstone arcades + shopfronts + Kellerklappen)
  - Recessed windows (THA7WindowAtlasDE night-shader contract) + 3D louvered shutters
  - Authentic Bernese roofs (Satteldach, Walmdach, Mansarddach, Flachdach, copper domes)
  - Strict DriveSim 3.3.6 hard gates (<= 3.45 MiB, baseline SOF0 JPEG/PNG, 0 Draco/WebP/Cyrillic)
"""

from __future__ import annotations

import fcntl
import hashlib
import json
import math
import os
import random
import sys
from pathlib import Path

BASE = Path("/home/user/.gemini/antigravity/scratch/drivesim-bern-1to1")
META = BASE / "metadata"
MAP_FSB_DIR = BASE / "map_ch_bern" / "tiles_fsb"
QA_ASSETS_DIR = BASE / "qa_data_root" / "game_assets"
QA_LM_DIR = QA_ASSETS_DIR / "landmarks"
BERN_LM_JSON = META / "landmarks_bern.json"
QA_LM_JSON = QA_ASSETS_DIR / "landmarks.json"
TEX_CACHE = BASE / "geodata_cache" / "bern_tex_cache"
TEX_CACHE.mkdir(parents=True, exist_ok=True)

# Ensure mapkit and baunatal_core_fsb_utils are importable cleanly (both inside Blender and system Python)
for _p in (
    "/home/user/.local/lib/python3.13/site-packages",
    "/usr/lib/python3/dist-packages",
    "/home/user/Documents/driving-simulator.blend/models/baunatal_redzone_v300",
    "/home/user/Documents/driving-simulator.blend/models/baunatal_v300",
    str(BASE / "scripts"),
):
    if os.path.isdir(_p) and _p not in sys.path:
        sys.path.insert(0, _p)

import numpy as np  # noqa: E402
from PIL import Image, ImageDraw  # noqa: E402

import baunatal_core_fsb_utils as fsb_utils  # noqa: E402

# Point FSBSurfaceSampler to live Bern ch-bern .fsb tiles BEFORE instantiating MapScene!
fsb_utils.FSB_CACHE = str(MAP_FSB_DIR)

from mapkit import MapScene, w2b, b2w  # noqa: E402

ROAD_MATS = {0, 1, 10, 13}


def _save_sof0(im: Image.Image, path: Path, quality: int = 86) -> str:
    """Save strictly baseline SOF0 JPEG with zero SOF2 (0xFFC2) markers."""
    path.parent.mkdir(parents=True, exist_ok=True)
    rgb = im.convert("RGB") if im.mode != "RGB" else im
    rgb.save(str(path), format="JPEG", quality=quality, optimize=True, progressive=False, subsampling=0)
    raw = path.read_bytes()
    assert b"\xff\xc2" not in raw, f"SOF2 marker detected in {path}"
    return str(path)


def _gen_sandstone_tex(name: str, base_rgb: tuple[int, int, int], mortar_rgb: tuple[int, int, int], seed: int = 1) -> str:
    """Generate crisp 256x256 baseline SOF0 Berner Sandstein ashlar masonry texture."""
    out = TEX_CACHE / f"{name}.jpg"
    if out.exists():
        return str(out)
    rng = random.Random(seed)
    w, h = 256, 256
    arr = np.zeros((h, w, 3), dtype=np.float32)
    arr[:, :, 0] = base_rgb[0]
    arr[:, :, 1] = base_rgb[1]
    arr[:, :, 2] = base_rgb[2]
    # Subtle grain
    noise = np.random.default_rng(seed).normal(0.0, 5.5, (h, w, 1))
    arr = np.clip(arr + noise, 0, 255)
    im = Image.fromarray(arr.astype(np.uint8), "RGB")
    dr = ImageDraw.Draw(im)
    row_h = 32
    for row in range(0, h, row_h):
        # Slight per-course tonal variation
        off = 0 if (row // row_h) % 2 == 0 else 32
        for col in range(-32, w + 32, 64):
            dv = rng.randint(-10, 10)
            c = tuple(max(0, min(255, base_rgb[k] + dv)) for k in range(3))
            dr.rectangle([col + off + 1, row + 1, col + off + 62, row + row_h - 2], fill=c)
        dr.line([(0, row), (w, row)], fill=mortar_rgb, width=2)
        for col in range(off, w, 64):
            dr.line([(col, row), (col, row + row_h)], fill=mortar_rgb, width=2)
    # Re-apply subtle grain over blocks
    a2 = np.asarray(im, dtype=np.float32) + np.random.default_rng(seed + 7).normal(0.0, 4.2, (h, w, 1))
    im2 = Image.fromarray(np.clip(a2, 0, 255).astype(np.uint8), "RGB")
    return _save_sof0(im2, out, quality=85)


def _gen_cobble_tex(name: str = "bern_cobble_bsetzistei") -> str:
    """Generate 256x256 Bern Altstadt Bsetzistei granite cobblestone texture."""
    out = TEX_CACHE / f"{name}.jpg"
    if out.exists():
        return str(out)
    rng = random.Random(42)
    w, h = 256, 256
    im = Image.new("RGB", (w, h), (78, 76, 74))
    dr = ImageDraw.Draw(im)
    for row in range(0, h, 16):
        off = (row // 16 % 2) * 12
        for col in range(-16, w + 16, 24):
            v = rng.randint(108, 146)
            tint = rng.randint(-6, 6)
            dr.rectangle([col + off + 1, row + 1, col + off + 21, row + 14], fill=(v + tint, v, v - tint))
    a = np.asarray(im, dtype=np.float32) + np.random.default_rng(99).normal(0.0, 5.0, (h, w, 1))
    return _save_sof0(Image.fromarray(np.clip(a, 0, 255).astype(np.uint8), "RGB"), out, quality=85)


def _gen_clay_roof_tex(name: str = "bern_roof_clay_red") -> str:
    """Generate 256x256 Bernese steep red-brown Biberschwanz clay tile roof texture."""
    out = TEX_CACHE / f"{name}.jpg"
    if out.exists():
        return str(out)
    rng = random.Random(108)
    w, h = 256, 256
    im = Image.new("RGB", (w, h), (118, 48, 34))
    dr = ImageDraw.Draw(im)
    for row in range(0, h, 16):
        off = (row // 16 % 2) * 8
        for col in range(-16, w + 16, 16):
            r = rng.randint(122, 158)
            g = rng.randint(52, 74)
            b = rng.randint(36, 52)
            dr.rectangle([col + off + 1, row + 1, col + off + 14, row + 14], fill=(r, g, b))
        dr.line([(0, row + 15), (w, row + 15)], fill=(72, 28, 20), width=2)
    a = np.asarray(im, dtype=np.float32) + np.random.default_rng(109).normal(0.0, 4.0, (h, w, 1))
    return _save_sof0(Image.fromarray(np.clip(a, 0, 255).astype(np.uint8), "RGB"), out, quality=85)


def register_bern_materials(scene: MapScene) -> None:
    """Register authentic Bernese sandstone, plaster, roof, shutter, and Swiss road-marking materials."""
    mb = scene.mat_bank

    # Textured Bernese PBR materials (baseline SOF0 JPEG via custom MaterialBank hook)
    sand_grey = _gen_sandstone_tex("bern_sandstone_grey", (152, 150, 138), (104, 102, 92), seed=11)
    sand_warm = _gen_sandstone_tex("bern_sandstone_warm", (184, 168, 138), (126, 114, 92), seed=22)
    cobble_alt = _gen_cobble_tex("bern_cobble_bsetzistei")
    roof_clay = _gen_clay_roof_tex("bern_roof_clay_red")

    bern_tex_specs = {
        "bern_sandstone_grey": (sand_grey, 0.86, 0.0, 0.20),
        "bern_sandstone_warm": (sand_warm, 0.84, 0.0, 0.20),
        "bern_cobble_altstadt": (cobble_alt, 0.88, 0.0, 0.18),
        "bern_cobble_bsetzistei": (cobble_alt, 0.88, 0.0, 0.18),
        "bern_roof_clay": (roof_clay, 0.82, 0.0, 0.22),
        "bern_roof_clay_red": (roof_clay, 0.82, 0.0, 0.22),
    }
    if not getattr(mb, "_bern_hooked", False):
        orig_get = mb.get

        def _bern_get(name):
            if name in bern_tex_specs:
                import bpy

                if name in bpy.data.materials:
                    mb._blender_mats[name] = name
                    return bpy.data.materials[name]
                tex_path, rough, met, sp = bern_tex_specs[name]
                mat = bpy.data.materials.new(name=name)
                mat.use_nodes = True
                mat.use_backface_culling = False
                nt = mat.node_tree
                nt.nodes.clear()
                out = nt.nodes.new("ShaderNodeOutputMaterial")
                bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
                bsdf.inputs["Roughness"].default_value = float(rough)
                bsdf.inputs["Metallic"].default_value = float(met)
                if "Specular IOR Level" in bsdf.inputs:
                    bsdf.inputs["Specular IOR Level"].default_value = float(sp)
                if "Emission Strength" in bsdf.inputs:
                    bsdf.inputs["Emission Strength"].default_value = 0.0
                tex = nt.nodes.new("ShaderNodeTexImage")
                tex.image = bpy.data.images.load(tex_path, check_existing=True)
                tex.image.colorspace_settings.name = "sRGB"
                nt.links.new(tex.outputs["Color"], bsdf.inputs["Base Color"])
                nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])
                mb._blender_mats[name] = name
                return mat
            return orig_get(name)

        mb.get = _bern_get
        mb._bern_hooked = True

    # Authentic linear RGB solid materials for Bern architecture & Swiss streetscape
    solids = {
        "BernSandstoneDark": ((0.38, 0.36, 0.32), 0.86, 0.0, 0.20),
        "BernArcadeVault": ((0.22, 0.21, 0.19), 0.88, 0.0, 0.18),
        "BernSandstoneTrim": ((0.46, 0.45, 0.40), 0.82, 0.0, 0.22),
        "BernPlasterCream": ((0.76, 0.71, 0.60), 0.86, 0.0, 0.20),
        "BernPlasterOchre": ((0.68, 0.56, 0.34), 0.85, 0.0, 0.20),
        "BernPlasterTerracotta": ((0.58, 0.35, 0.24), 0.86, 0.0, 0.20),
        "BernPlasterSage": ((0.48, 0.54, 0.47), 0.86, 0.0, 0.20),
        "BernPlasterGrey": ((0.58, 0.58, 0.56), 0.86, 0.0, 0.20),
        "BernPlasterRose": ((0.68, 0.51, 0.47), 0.86, 0.0, 0.20),
        "BernPlasterWhite": ((0.84, 0.82, 0.78), 0.84, 0.0, 0.22),
        "BernRoofSlate": ((0.20, 0.21, 0.24), 0.74, 0.05, 0.25),
        "BernRoofFlatGravel": ((0.46, 0.45, 0.43), 0.88, 0.0, 0.16),
        "BernCopperPatina": ((0.20, 0.46, 0.39), 0.52, 0.35, 0.42),
        "BernShutterGreen": ((0.06, 0.20, 0.11), 0.68, 0.0, 0.26),
        "BernShutterGrey": ((0.42, 0.44, 0.46), 0.70, 0.0, 0.26),
        "BernShutterRed": ((0.38, 0.07, 0.07), 0.68, 0.0, 0.26),
        "BernWoodDark": ((0.12, 0.07, 0.04), 0.78, 0.0, 0.22),
        "BernIronBlack": ((0.05, 0.055, 0.06), 0.40, 0.78, 0.42),
        "BernSteelBridge": ((0.18, 0.21, 0.23), 0.48, 0.68, 0.40),
        "BernGoldAccent": ((0.82, 0.62, 0.14), 0.26, 0.88, 0.60),
        "BernGlassModern": ((0.09, 0.14, 0.18), 0.14, 0.15, 0.65),
        "BernRetainingConcrete": ((0.34, 0.34, 0.32), 0.90, 0.0, 0.16),
        "BernGraniteCurb": ((0.48, 0.48, 0.47), 0.82, 0.0, 0.22),
        "BernWaterAare": ((0.06, 0.34, 0.31), 0.12, 0.05, 0.60),
        "BernmobilRed": ((0.58, 0.04, 0.06), 0.42, 0.12, 0.45),
        "BernmobilGrey": ((0.24, 0.25, 0.27), 0.46, 0.35, 0.38),
        "BernTramRailSteel": ((0.32, 0.33, 0.35), 0.32, 0.85, 0.50),
        "SwissSignBlue": ((0.02, 0.16, 0.46), 0.45, 0.05, 0.35),
        "SwissSignRed": ((0.64, 0.03, 0.05), 0.45, 0.05, 0.35),
        "SwissSignWhite": ((0.88, 0.88, 0.87), 0.48, 0.0, 0.32),
        "SwissPostYellow": ((0.88, 0.68, 0.02), 0.38, 0.10, 0.45),
        "BernBannerRed": ((0.62, 0.04, 0.06), 0.78, 0.0, 0.20),
        "BernBannerGold": ((0.82, 0.62, 0.05), 0.78, 0.0, 0.20),
        # RM_ prefix gives automatic DriveSim C++ polygonOffset(-2, -4) for flush road markings!
        "RM_SwissYellowZebra": ((0.86, 0.64, 0.04), 0.82, 0.0, 0.20),
        "RM_SwissYellowBike": ((0.86, 0.64, 0.04), 0.82, 0.0, 0.20),
        "RM_SwissWhiteLine": ((0.86, 0.86, 0.85), 0.84, 0.0, 0.20),
        # DriveSim night-shader safe non-emissive architectural trim
        "SpandrelPanelDE": ((0.08, 0.09, 0.11), 0.45, 0.25, 0.30),
        "GarageDoorSteelDE": ((0.22, 0.23, 0.25), 0.48, 0.55, 0.35),
    }
    for k, (rgb, rough, met, spec) in solids.items():
        mb.register_solid_mat(k, rgb, roughness=rough, metallic=met, spec=spec)


def _signed_area_xz(pts: list[tuple[float, float]]) -> float:
    a = 0.0
    n = len(pts)
    for i in range(n):
        x0, z0 = pts[i]
        x1, z1 = pts[(i + 1) % n]
        a += x0 * z1 - x1 * z0
    return 0.5 * a


def simplify_polygon(pts: list[tuple[float, float]], min_edge_m: float = 0.45, colinear_tol: float = 0.06) -> list[tuple[float, float]]:
    """Clean redundant/micro vertices from Stadt Bern LoD2.2 rings while keeping exact architectural corners."""
    if len(pts) < 3:
        return pts
    cleaned = [pts[0]]
    for p in pts[1:]:
        if math.hypot(p[0] - cleaned[-1][0], p[1] - cleaned[-1][1]) >= min_edge_m:
            cleaned.append(p)
    if len(cleaned) > 1 and math.hypot(cleaned[0][0] - cleaned[-1][0], cleaned[0][1] - cleaned[-1][1]) < min_edge_m:
        cleaned.pop()
    if len(cleaned) < 3:
        return pts[:3]
    # Remove near-collinear intermediate vertices
    out = []
    n = len(cleaned)
    for i in range(n):
        p_prev = cleaned[(i - 1) % n]
        p_cur = cleaned[i]
        p_next = cleaned[(i + 1) % n]
        vx1, vz1 = p_cur[0] - p_prev[0], p_cur[1] - p_prev[1]
        vx2, vz2 = p_next[0] - p_cur[0], p_next[1] - p_cur[1]
        l1 = math.hypot(vx1, vz1)
        l2 = math.hypot(vx2, vz2)
        if l1 < 1e-4 or l2 < 1e-4:
            continue
        cross = abs(vx1 * vz2 - vz1 * vx2) / (l1 * l2)
        if cross > colinear_tol or len(cleaned) <= 4:
            out.append(p_cur)
    return out if len(out) >= 3 else cleaned


def shrink_polygon_off_asphalt(scene: MapScene, poly_xz: list[tuple[float, float]], max_shrink_m: float = 0.85) -> list[tuple[float, float]]:
    """Nudge any polygon vertex that touches live FSB road asphalt inward toward polygon centroid."""
    cx = sum(p[0] for p in poly_xz) / len(poly_xz)
    cz = sum(p[1] for p in poly_xz) / len(poly_xz)
    out = []
    for x, z in poly_xz:
        nx, nz = x, z
        for step in (0.0, 0.25, 0.5, max_shrink_m):
            tx = x + (cx - x) * min(0.35, step / max(1.0, math.hypot(cx - x, cz - z)))
            tz = z + (cz - z) * min(0.35, step / max(1.0, math.hypot(cx - x, cz - z)))
            if not scene.is_asphalt(tx, tz):
                nx, nz = tx, tz
                break
        out.append((nx, nz))
    return out


def pick_bern_facade_style(bld: dict, is_altstadt: bool, idx: int) -> dict:
    """Pick authentic Bernese wall/roof/shutter materials based on address, roof type, height & location."""
    h_seed = int(hashlib.md5(f"{bld.get('id')}_{bld.get('address')}_{idx}".encode()).hexdigest()[:8], 16)
    rng = random.Random(h_seed)
    rtype = (bld.get("roof_type") or "").lower()
    eave_h = float(bld.get("eave_h") or 8.0)
    ridge_h = float(bld.get("ridge_h") or eave_h + 2.5)
    addr = (bld.get("address") or "").lower()

    if is_altstadt:
        wall = rng.choice([
            "bern_sandstone_grey",
            "bern_sandstone_grey",
            "bern_sandstone_warm",
            "bern_sandstone_warm",
            "BernPlasterCream",
            "BernPlasterOchre",
            "BernPlasterTerracotta",
        ])
        shutter = rng.choice(["BernShutterGreen", "BernShutterGrey", "BernShutterGreen"])
        roof = "bern_roof_clay" if "flach" not in rtype else "BernRoofFlatGravel"
    else:
        if eave_h > 18.0 or "flach" in rtype:
            wall = rng.choice(["BernPlasterCream", "BernPlasterGrey", "BernPlasterWhite", "BernPlasterOchre"])
            roof = "BernRoofFlatGravel" if "flach" in rtype else "BernRoofSlate"
            shutter = rng.choice(["BernShutterGrey", None, "BernShutterGreen"])
        else:
            wall = rng.choice([
                "BernPlasterCream",
                "BernPlasterOchre",
                "BernPlasterWhite",
                "BernPlasterSage",
                "BernPlasterRose",
                "bern_sandstone_warm",
            ])
            roof = "bern_roof_clay"
            shutter = rng.choice(["BernShutterGreen", "BernShutterGrey", "BernShutterRed"])

    has_arcade = is_altstadt and any(
        st in addr
        for st in (
            "kramgasse",
            "marktgasse",
            "spitalgasse",
            "gerechtigkeitsgasse",
            "junkerngasse",
            "zeughausgasse",
            "aarbergergasse",
            "neuengasse",
            "baerenplatz",
            "bärenplatz",
            "kornhausplatz",
            "rathausgasse",
            "postgasse",
            "brunngasse",
            "münstergasse",
            "muenstergasse",
        )
    )
    return {
        "wall_mat": wall,
        "plinth_mat": "bern_sandstone_grey" if is_altstadt else "BernSandstoneDark",
        "roof_mat": roof,
        "shutter_mat": shutter,
        "has_arcade": has_arcade,
        "eave_h": max(3.2, eave_h),
        "ridge_h": max(eave_h, ridge_h),
        "roof_type": rtype,
    }


def add_bern_polygon_building(
    scene: MapScene,
    bld: dict,
    sector_bbox: list[float],
    is_altstadt: bool = False,
    idx: int = 0,
    with_windows: bool = True,
    force_arcade: bool = False,
    style_override: dict | None = None,
) -> bool:
    """Build a true multi-vertex LoD2.2 Bern building with buried skirt, plinth, recessed windows,
    3D shutters, optional medieval Lauben arcade, and pitched/hipped/flat roof matching Stadt Bern data."""
    raw_poly = [(float(p[0]), float(p[1])) for p in bld.get("poly_w", [])]
    if len(raw_poly) < 3:
        return False
    poly = simplify_polygon(raw_poly, min_edge_m=0.50, colinear_tol=0.05)
    if len(poly) < 3:
        return False
    # Ensure consistent winding: in world (wx East, wz South), positive signed area is CW in top-down (E, N=-z)
    # We want outward normals! Compute outward normal per edge directly from winding.
    area_signed = _signed_area_xz(poly)
    if abs(area_signed) < 8.0:
        return False
    # Make area_signed > 0 in (x, z) so edge (x0,z0)->(x1,z1) has outward normal (dz, -dx)/L? Let's verify:
    # Square (0,0)->(0,1)->(1,1)->(1,0): edge0 (0,0)->(0,1) dx=0,dz=1; interior is x>0; outward is (-1,0)=(-dz, dx)!
    # Let's check area_signed of (0,0)->(0,1)->(1,1)->(1,0): (0*1-0)+(0*1-1)+(1*0-1)+(0-0) = -2 < 0!
    # So when area_signed < 0, outward normal of (dx, dz) is (-dz, dx). Flip if area_signed > 0!
    if area_signed > 0:
        poly = list(reversed(poly))

    poly = shrink_polygon_off_asphalt(scene, poly)
    cx = sum(p[0] for p in poly) / len(poly)
    cz = sum(p[1] for p in poly) / len(poly)

    # Sample ground heights under all vertices + center; build buried foundation skirt -1.8 m below lowest corner!
    ys = [scene.ground_y(x, z) for x, z in poly] + [scene.ground_y(cx, cz)]
    y_min = min(ys)
    y_base = sum(ys) / len(ys)
    y_skirt = y_min - 1.80

    st = pick_bern_facade_style(bld, is_altstadt=is_altstadt, idx=idx)
    if style_override:
        st.update(style_override)
    if force_arcade:
        st["has_arcade"] = True

    eave_h = st["eave_h"]
    ridge_h = st["ridge_h"]
    y_eave = y_base + eave_h
    y_ridge = y_base + max(eave_h + (0.45 if "flach" in st["roof_type"] else 2.2), ridge_h)
    plinth_h = min(1.1, max(0.55, eave_h * 0.08))
    y_plinth = y_base + plinth_h

    wall_mat = st["wall_mat"]
    plinth_mat = st["plinth_mat"]
    roof_mat = st["roof_mat"]
    shutter_mat = st["shutter_mat"]
    has_arcade = bool(st["has_arcade"] and eave_h >= 7.5)

    n = len(poly)
    m = scene.mesh

    # Helper to convert world point to Blender local
    def loc(wx: float, wy: float, wz: float):
        return scene.to_local(wx, wy, wz)

    # 1. Extrude plinth + facade walls + recessed windows & shutters along every exterior edge
    floors = max(1, min(9, int(round((eave_h - (3.8 if has_arcade else 0.6)) / 3.05))))
    for i in range(n):
        x0, z0 = poly[i]
        x1, z1 = poly[(i + 1) % n]
        dx, dz = x1 - x0, z1 - z0
        edge_len = math.hypot(dx, dz)
        if edge_len < 0.25:
            continue
        # Outward unit normal in world XZ (verified: area_signed < 0 -> (-dz, dx)/L)
        nx, nz = -dz / edge_len, dx / edge_len
        ux, uz = dx / edge_len, dz / edge_len

        # Plinth / ground skirt quad (outward facing)
        p0 = loc(x0, y_skirt, z0)
        p1 = loc(x1, y_skirt, z1)
        p2 = loc(x1, y_plinth, z1)
        p3 = loc(x0, y_plinth, z0)
        m.add_quad_auto_uv(p0, p1, p2, p3, plinth_mat, uv_scale=2.0)

        # Main facade wall quad
        q0 = loc(x0, y_plinth, z0)
        q1 = loc(x1, y_plinth, z1)
        q2 = loc(x1, y_eave, z1)
        q3 = loc(x0, y_eave, z0)
        m.add_quad_auto_uv(q0, q1, q2, q3, wall_mat, uv_scale=2.6)

        # Cornice / eaves trim band
        ext = 0.22
        c0 = loc(x0 + nx * ext, y_eave - 0.24, z0 + nz * ext)
        c1 = loc(x1 + nx * ext, y_eave - 0.24, z1 + nz * ext)
        c2 = loc(x1 + nx * ext, y_eave + 0.06, z1 + nz * ext)
        c3 = loc(x0 + nx * ext, y_eave + 0.06, z0 + nz * ext)
        m.add_quad_auto_uv(c0, c1, c2, c3, "BernSandstoneTrim", uv_scale=1.5)

        # Medieval Bern Lauben arcade piers & dark vaulted openings on wide street-facing ground floors
        if has_arcade and edge_len >= 5.5:
            arch_h = 3.65
            y_arch_top = y_base + arch_h
            n_arches = max(1, min(6, int(edge_len // 3.8)))
            bay_w = edge_len / n_arches
            for bi in range(n_arches):
                u_a = bi * bay_w + 0.42
                u_b = (bi + 1) * bay_w - 0.42
                if u_b - u_a < 1.2:
                    continue
                # Recessed warm shadowed sandstone Lauben arcade opening + illuminated Swiss shopfront glazing
                ox0, oz0 = x0 + ux * u_a + nx * 0.05, z0 + uz * u_a + nz * 0.05
                ox1, oz1 = x0 + ux * u_b + nx * 0.05, z0 + uz * u_b + nz * 0.05
                m.add_quad_auto_uv(
                    loc(ox0, y_base + 0.05, oz0),
                    loc(ox1, y_base + 0.05, oz1),
                    loc(ox1, y_arch_top - 0.35, oz1),
                    loc(ox0, y_arch_top - 0.35, oz0),
                    "BernArcadeVault",
                    uv_scale=2.0,
                )
                # Shopfront vitrine window inside the arcade bay (glows warmly at night via THA7WindowAtlasDE)
                su0, su1 = u_a + 0.22, u_b - 0.22
                if su1 > su0 + 0.6:
                    sx0, sz0 = x0 + ux * su0 + nx * 0.08, z0 + uz * su0 + nz * 0.08
                    sx1, sz1 = x0 + ux * su1 + nx * 0.08, z0 + uz * su1 + nz * 0.08
                    m.add_quad_auto_uv(
                        loc(sx0, y_base + 0.55, sz0),
                        loc(sx1, y_base + 0.55, sz1),
                        loc(sx1, y_arch_top - 0.72, sz1),
                        loc(sx0, y_arch_top - 0.72, sz0),
                        "THA7WindowAtlasDE",
                        uv_scale=2.2,
                    )
                # Rusticated sandstone pier pilaster flanking the arch
                pier_u0 = bi * bay_w
                pier_u1 = bi * bay_w + 0.48
                px0, pz0 = x0 + ux * pier_u0 + nx * 0.24, z0 + uz * pier_u0 + nz * 0.24
                px1, pz1 = x0 + ux * pier_u1 + nx * 0.24, z0 + uz * pier_u1 + nz * 0.24
                m.add_quad_auto_uv(
                    loc(px0, y_skirt, pz0),
                    loc(px1, y_skirt, pz1),
                    loc(px1, y_arch_top + 0.15, pz1),
                    loc(px0, y_arch_top + 0.15, pz0),
                    "bern_sandstone_grey",
                    uv_scale=2.0,
                )
                # Arch lintel / voussoir band
                lx0, lz0 = x0 + ux * (u_a - 0.12) + nx * 0.18, z0 + uz * (u_a - 0.12) + nz * 0.18
                lx1, lz1 = x0 + ux * (u_b + 0.12) + nx * 0.18, z0 + uz * (u_b + 0.12) + nz * 0.18
                m.add_quad_auto_uv(
                    loc(lx0, y_arch_top - 0.35, lz0),
                    loc(lx1, y_arch_top - 0.35, lz1),
                    loc(lx1, y_arch_top + 0.12, lz1),
                    loc(lx0, y_arch_top + 0.12, lz0),
                    "BernSandstoneTrim",
                    uv_scale=1.5,
                )

        # Windows + stone sills + optional 3D wooden louvered shutters on faces >= 3.8 m
        if with_windows and edge_len >= 3.8 and eave_h >= 4.2:
            bays = max(1, min(6, int(round((edge_len - 1.2) / 3.25))))
            win_w = min(1.22, (edge_len - 0.9) / max(1, bays) * 0.50)
            win_h = 1.55
            start_y = y_base + (4.35 if has_arcade else 1.45)
            usable_h = max(0.0, y_eave - 0.75 - start_y)
            n_win_floors = max(1, min(6, floors, int(usable_h / 2.95) + 1)) if usable_h >= 1.2 else 0
            floor_step = usable_h / max(1, n_win_floors) if n_win_floors > 1 else 3.0

            for fl in range(n_win_floors):
                wy0 = start_y + fl * min(3.30, max(2.75, floor_step))
                wy1 = wy0 + win_h
                if wy1 > y_eave - 0.45:
                    break
                for bi in range(bays):
                    u_center = edge_len * (bi + 0.5) / bays
                    ua = u_center - win_w * 0.5
                    ub = u_center + win_w * 0.5
                    # Outer white frame (+0.035m)
                    fx0, fz0 = x0 + ux * (ua - 0.07) + nx * 0.035, z0 + uz * (ua - 0.07) + nz * 0.035
                    fx1, fz1 = x0 + ux * (ub + 0.07) + nx * 0.035, z0 + uz * (ub + 0.07) + nz * 0.035
                    m.add_quad_auto_uv(
                        loc(fx0, wy0 - 0.07, fz0),
                        loc(fx1, wy0 - 0.07, fz1),
                        loc(fx1, wy1 + 0.07, fz1),
                        loc(fx0, wy1 + 0.07, fz0),
                        "WhiteFrameDE",
                        uv_scale=1.0,
                    )
                    # Night-shader compliant window glass plane (+0.055m)
                    gx0, gz0 = x0 + ux * ua + nx * 0.055, z0 + uz * ua + nz * 0.055
                    gx1, gz1 = x0 + ux * ub + nx * 0.055, z0 + uz * ub + nz * 0.055
                    m.add_quad_auto_uv(
                        loc(gx0, wy0, gz0),
                        loc(gx1, wy0, gz1),
                        loc(gx1, wy1, gz1),
                        loc(gx0, wy1, gz0),
                        "THA7WindowAtlasDE",
                        uv_scale=2.2,
                    )
                    # Iconic Bernese wooden louvered shutters flanking window on major street facades
                    if shutter_mat and edge_len >= 6.0 and (edge_len / bays) >= win_w * 2.05:
                        sh_w = win_w * 0.40
                        for su0, su1 in ((ua - 0.09 - sh_w, ua - 0.09), (ub + 0.09, ub + 0.09 + sh_w)):
                            if su0 < 0.14 or su1 > edge_len - 0.14:
                                continue
                            hx0, hz0 = x0 + ux * su0 + nx * 0.075, z0 + uz * su0 + nz * 0.075
                            hx1, hz1 = x0 + ux * su1 + nx * 0.075, z0 + uz * su1 + nz * 0.075
                            m.add_quad_auto_uv(
                                loc(hx0, wy0 - 0.02, hz0),
                                loc(hx1, wy0 - 0.02, hz1),
                                loc(hx1, wy1 + 0.02, hz1),
                                loc(hx0, wy1 + 0.02, hz0),
                                shutter_mat,
                                uv_scale=1.0,
                            )

    # 2. Roof geometry matching Stadt Bern `dachtyp` + overhanging Bernese eaves!
    # Always pass real planar meter-scaled UVs (never uvs=None -> (0,0) dark tile border!)
    is_flat = "flach" in st["roof_type"] or (y_ridge - y_eave) < 0.85
    if is_flat:
        # Flat roof cap (strictly +Z upward normal + real planar UVs + Swiss gravel roof!) + parapet rim
        parapet_h = 0.55
        flat_mat = "BernRoofFlatGravel"
        pts_top = [loc(x, y_eave + 0.06, z) for x, z in poly]
        uvs_top = [((x - cx) * 0.35, (z - cz) * 0.35) for x, z in poly]
        m.add_poly_world(pts_top, flat_mat, uvs=uvs_top)
        for i in range(n):
            x0, z0 = poly[i]
            x1, z1 = poly[(i + 1) % n]
            m.add_quad_auto_uv(
                loc(x0, y_eave, z0),
                loc(x1, y_eave, z1),
                loc(x1, y_eave + parapet_h, z1),
                loc(x0, y_eave + parapet_h, z0),
                "BernSandstoneTrim",
                uv_scale=1.5,
            )
    else:
        # True pitched / hipped / mansard roof: compute principal axis (longest dimension) for realistic ridge line!
        eave_poly = []
        for x, z in poly:
            vx, vz = x - cx, z - cz
            vl = max(1.0, math.hypot(vx, vz))
            eave_poly.append((x + vx / vl * 0.42, z + vz / vl * 0.42))

        if n > 6:
            # Complex L/U/courtyard footprint: crisp inset-mansard/hipped apron + raised ridge cap (zero bowtie facets!)
            pts_in = []
            for x, z in poly:
                vx, vz = cx - x, cz - z
                vl = max(1.0, math.hypot(vx, vz))
                step = min(2.4, vl * 0.35)
                pts_in.append((x + vx / vl * step, z + vz / vl * step))
            y_cap = min(y_ridge, y_eave + 2.6)
            for i in range(n):
                x0, z0 = eave_poly[i]
                x1, z1 = eave_poly[(i + 1) % n]
                ix0, iz0 = pts_in[i]
                ix1, iz1 = pts_in[(i + 1) % n]
                m.add_quad_auto_uv(
                    loc(x0, y_eave, z0),
                    loc(x1, y_eave, z1),
                    loc(ix1, y_cap, iz1),
                    loc(ix0, y_cap, iz0),
                    roof_mat,
                    uv_scale=0.45,
                    force_up=True,
                )
            pts_top = [loc(x, y_cap, z) for x, z in pts_in]
            uvs_top = [((x - cx) * 0.45, (z - cz) * 0.45) for x, z in pts_in]
            m.add_poly_world(pts_top, roof_mat, uvs=uvs_top)
        else:
            # PCA principal axis of footprint for clean hipped/gabled Bernese roof
            pts_arr = np.array(eave_poly, dtype=np.float64)
            centered = pts_arr - pts_arr.mean(axis=0)
            cov = np.cov(centered.T) if len(eave_poly) >= 3 else np.eye(2)
            evals, evecs = np.linalg.eigh(cov)
            axis = evecs[:, 1]
            proj = centered @ axis
            p_min, p_max = float(proj.min()), float(proj.max())
            span_major = p_max - p_min
            perp = evecs[:, 0]
            span_minor = float((centered @ perp).max() - (centered @ perp).min())

            inset = min(span_major * 0.35, span_minor * 0.38)
            r_len = max(0.2, (span_major * 0.5) - inset)
            r0 = (cx - axis[0] * r_len, cz - axis[1] * r_len)
            r1 = (cx + axis[0] * r_len, cz + axis[1] * r_len)

            def _ensure_up_with_uv(pts3, uvs3):
                ax_, ay_ = pts3[1][0] - pts3[0][0], pts3[1][1] - pts3[0][1]
                bx_, by_ = pts3[2][0] - pts3[0][0], pts3[2][1] - pts3[0][1]
                if ax_ * by_ - ay_ * bx_ < 0.0:
                    return list(reversed(pts3)), list(reversed(uvs3))
                return pts3, uvs3

            for i in range(n):
                x0, z0 = eave_poly[i]
                x1, z1 = eave_poly[(i + 1) % n]
                t0 = (x0 - cx) * axis[0] + (z0 - cz) * axis[1]
                t1 = (x1 - cx) * axis[0] + (z1 - cz) * axis[1]
                rp0 = r0 if t0 < 0 else r1
                rp1 = r0 if t1 < 0 else r1
                if rp0 == rp1:
                    tri_p = [loc(x0, y_eave, z0), loc(x1, y_eave, z1), loc(rp0[0], y_ridge, rp0[1])]
                    tri_uv = [((x0 - cx) * 0.45, (z0 - cz) * 0.45), ((x1 - cx) * 0.45, (z1 - cz) * 0.45), ((rp0[0] - cx) * 0.45, (rp0[1] - cz) * 0.45)]
                    tri_p, tri_uv = _ensure_up_with_uv(tri_p, tri_uv)
                    m.add_poly_world(tri_p, roof_mat, uvs=tri_uv)
                else:
                    m.add_quad_auto_uv(
                        loc(x0, y_eave, z0),
                        loc(x1, y_eave, z1),
                        loc(rp1[0], y_ridge, rp1[1]),
                        loc(rp0[0], y_ridge, rp0[1]),
                        roof_mat,
                        uv_scale=0.45,
                        force_up=True,
                    )

    # 3. Register tight surgical mask (clipped strictly inside sector_bbox!) + collisionBox
    xs = [p[0] for p in poly]
    zs = [p[1] for p in poly]
    sx0, sz0, sx1, sz1 = sector_bbox
    mx0 = max(sx0 + 0.1, min(xs) - 0.35)
    mx1 = min(sx1 - 0.1, max(xs) + 0.35)
    mz0 = max(sz0 + 0.1, min(zs) - 0.35)
    mz1 = min(sz1 - 0.1, max(zs) + 0.35)
    if mx1 > mx0 + 0.5 and mz1 > mz0 + 0.5:
        scene.masks.append({
            "minX": round(mx0, 2),
            "maxX": round(mx1, 2),
            "minZ": round(mz0, 2),
            "maxZ": round(mz1, 2),
        })

    # Compact OBB collision box (only if centroid is off asphalt)
    if not scene.is_asphalt(cx, cz):
        w_box = max(2.0, max(xs) - min(xs) - 0.4)
        l_box = max(2.0, max(zs) - min(zs) - 0.4)
        scene.collision_boxes.append({
            "cx": round(cx, 2),
            "cz": round(cz, 2),
            "length": round(l_box, 2),
            "width": round(w_box, 2),
            "yawDeg": 0.0,
            "minX": round(min(xs) + 0.2, 2),
            "maxX": round(max(xs) - 0.2, 2),
            "minZ": round(min(zs) + 0.2, 2),
            "maxZ": round(max(zs) - 0.2, 2),
            "minY": round(y_base - 0.5, 2),
            "maxY": round(y_eave, 2),
            "relativeY": False,
        })
    return True


def make_disjoint_masks(masks: list[dict], sector_bbox: list[float], avoid_masks: list[dict] | None = None) -> list[dict]:
    """Merge overlapping masks within one GLB and clip strictly inside sector_bbox so mask_overlaps == 0,
    never merging across or intruding into any `avoid_masks` (e.g. bespoke hero landmark masks)."""
    sx0, sz0, sx1, sz1 = sector_bbox
    def _norm_box(m) -> tuple[float, float, float, float]:
        if isinstance(m, (list, tuple)) and len(m) >= 4:
            return float(m[0]), float(m[2]), float(m[1]), float(m[3])
        x0 = float(m["minX"] if "minX" in m else m["x0"])
        x1 = float(m["maxX"] if "maxX" in m else m["x1"])
        z0 = float(m["minZ"] if "minZ" in m else m["z0"])
        z1 = float(m["maxZ"] if "maxZ" in m else m["z1"])
        return min(x0, x1), max(x0, x1), min(z0, z1), max(z0, z1)

    avoid = []
    for hm in (avoid_masks or []):
        ax0, ax1, az0, az1 = _norm_box(hm)
        avoid.append({"minX": ax0, "maxX": ax1, "minZ": az0, "maxZ": az1})

    def _hits_avoid(box: dict) -> bool:
        for hm in avoid:
            if min(box["maxX"], hm["maxX"]) > max(box["minX"], hm["minX"]) + 0.02 and min(box["maxZ"], hm["maxZ"]) > max(box["minZ"], hm["minZ"]) + 0.02:
                return True
        return False

    clipped = []
    for m in masks:
        mx0, mx1, mz0, mz1 = _norm_box(m)
        x0 = max(sx0 + 0.05, mx0)
        x1 = min(sx1 - 0.05, mx1)
        z0 = max(sz0 + 0.05, mz0)
        z1 = min(sz1 - 0.05, mz1)
        if x1 > x0 + 0.3 and z1 > z0 + 0.3:
            cand = {"minX": round(x0, 2), "maxX": round(x1, 2), "minZ": round(z0, 2), "maxZ": round(z1, 2)}
            if not _hits_avoid(cand):
                clipped.append(cand)

    # Iteratively union any overlapping boxes inside this single entry (skipping merges that would hit avoid_masks!)
    merged = True
    while merged:
        merged = False
        out = []
        used = [False] * len(clipped)
        for i in range(len(clipped)):
            if used[i]:
                continue
            a = dict(clipped[i])
            used[i] = True
            for j in range(i + 1, len(clipped)):
                if used[j]:
                    continue
                b = clipped[j]
                if min(a["maxX"], b["maxX"]) > max(a["minX"], b["minX"]) + 0.02 and min(a["maxZ"], b["maxZ"]) > max(a["minZ"], b["minZ"]) + 0.02:
                    u = {
                        "minX": round(min(a["minX"], b["minX"]), 2),
                        "maxX": round(max(a["maxX"], b["maxX"]), 2),
                        "minZ": round(min(a["minZ"], b["minZ"]), 2),
                        "maxZ": round(max(a["maxZ"], b["maxZ"]), 2),
                    }
                    if not _hits_avoid(u):
                        a = u
                        used[j] = True
                        merged = True
                    else:
                        # Drop the smaller overlapping box rather than spanning across a hero monument
                        used[j] = True
            out.append(a)
        clipped = out
    return [c for c in clipped if not _hits_avoid(c)]


def register_bern_sector_entries(sector_id: str, entries: list[dict]) -> None:
    """Atomically register all GLB + native tree entries for a Bern sector into metadata/landmarks_bern.json
    and qa_data_root/game_assets/landmarks.json under flock, replacing previous entries for this sector_id."""
    lock_path = Path("/tmp/drivesim_bern_landmarks.lock")
    with open(lock_path, "a+") as lf:
        fcntl.flock(lf.fileno(), fcntl.LOCK_EX)
        try:
            for target_path in (BERN_LM_JSON, QA_LM_JSON):
                if target_path.exists():
                    doc = json.loads(target_path.read_text(encoding="utf-8"))
                else:
                    doc = {"version": 1, "region": "ch-bern", "buildings": [], "decals": []}
                kept = [b for b in doc.get("buildings", []) if b.get("sectorId") != sector_id]
                kept.extend(entries)
                doc["buildings"] = kept
                tmp = target_path.with_suffix(".tmp")
                tmp.write_text(json.dumps(doc, indent=2), encoding="utf-8")
                tmp.replace(target_path)
        finally:
            fcntl.flock(lf.fileno(), fcntl.LOCK_UN)
    print(f"[bern_kit] Registered {len(entries)} entries for {sector_id} into landmarks_bern.json & QA root", flush=True)


def tiles_for_bbox(bbox: list[float], pad: float = 120.0) -> list[tuple[int, int]]:
    """Return sorted list of live ch-bern 500m FSB tile (ix, iz) coordinates covering bbox."""
    x0, z0, x1, z1 = [float(v) for v in bbox]
    ix0 = int(math.floor((x0 - pad + 200000.0) / 500.0))
    ix1 = int(math.floor((x1 + pad + 200000.0) / 500.0))
    iz0 = int(math.floor((z0 - pad + 200000.0) / 500.0))
    iz1 = int(math.floor((z1 + pad + 200000.0) / 500.0))
    out = []
    for ix in range(ix0, ix1 + 1):
        for iz in range(iz0, iz1 + 1):
            if (MAP_FSB_DIR / f"{ix}_{iz}.fsb").exists():
                out.append((ix, iz))
    return out


def export_bern_scene_glb(
    scene: MapScene,
    block_id: str,
    sector_id: str,
    display_name: str,
    sector_bbox: list[float],
    max_mib: float = 3.45,
    radius: float = 480.0,
    avoid_masks: list[dict] | None = None,
) -> dict:
    """Export a MapScene directly to `qa_data_root/game_assets/landmarks/<block_id>.glb`,
    compact & validate baseline SOF0/PNG/0-Draco/size limits, and return a clean DriveSim
    `landmarks.json` entry dict with strictly disjoint masks clipped to `sector_bbox`."""
    import bpy

    QA_LM_DIR.mkdir(parents=True, exist_ok=True)
    out_glb = QA_LM_DIR / f"{block_id}.glb"
    raw_glb = QA_LM_DIR / f"{block_id}.raw.glb"

    # Reset Blender scene cleanly before exporting this block
    bpy.ops.wm.read_factory_settings(use_empty=True)
    obj = scene.mesh.to_blender_object(block_id, scene.mat_bank)
    if obj.name not in bpy.context.scene.collection.objects:
        bpy.context.scene.collection.objects.link(obj)
    bpy.ops.object.select_all(action="DESELECT")
    obj.select_set(True)
    bpy.context.view_layer.objects.active = obj

    try:
        bpy.ops.export_scene.gltf(
            filepath=str(raw_glb),
            export_format="GLB",
            use_selection=True,
            export_materials="EXPORT",
            export_texcoords=True,
            export_normals=True,
            export_draco_mesh_compression_enable=False,
            export_yup=True,
        )
        raw_sz, cmp_sz = fsb_utils.compact_and_validate_glb(
            str(raw_glb),
            str(out_glb),
            max_mb=max_mib,
            max_opaque_side=512,
            max_alpha_side=512,
            jpeg_quality=84,
        )
    finally:
        if raw_glb.exists():
            raw_glb.unlink()

    disjoint_masks = make_disjoint_masks(scene.masks, sector_bbox, avoid_masks=avoid_masks)
    norm_cboxes = []
    for cb in (scene.collision_boxes or []):
        if not isinstance(cb, dict):
            continue
        if "cx" in cb and "cz" in cb:
            nc = dict(cb)
        else:
            x0 = float(cb.get("minX", cb.get("x0", 0.0)))
            x1 = float(cb.get("maxX", cb.get("x1", x0)))
            z0 = float(cb.get("minZ", cb.get("z0", 0.0)))
            z1 = float(cb.get("maxZ", cb.get("z1", z0)))
            nc = {
                "cx": round(0.5 * (x0 + x1), 2),
                "cz": round(0.5 * (z0 + z1), 2),
                "hx": round(max(0.25, 0.5 * abs(x1 - x0)), 2),
                "hz": round(max(0.25, 0.5 * abs(z1 - z0)), 2),
            }
            if "minY" in cb or "y0" in cb:
                nc["minY"] = round(float(cb.get("minY", cb.get("y0", 0.0))), 2)
            if "maxY" in cb or "y1" in cb:
                nc["maxY"] = round(float(cb.get("maxY", cb.get("y1", 10.0))), 2)
        if hasattr(scene, "is_asphalt") and scene.is_asphalt(float(nc["cx"]), float(nc["cz"])):
            continue
        norm_cboxes.append(nc)

    entry = {
        "id": block_id,
        "sectorId": sector_id,
        "region": "ch-bern",
        "name": display_name,
        "glb": f"landmarks/{out_glb.name}",
        "x": round(scene.anchor_x, 2),
        "z": round(scene.anchor_z, 2),
        "yOffset": 0.0,
        "groundAnchor": [round(scene.anchor_x, 2), round(scene.anchor_z, 2)],
        "yawDeg": 0.0,
        "scale": 1.0,
        "radius": float(radius),
        "masks": disjoint_masks,
        "collisionBoxes": norm_cboxes,
    }
    print(
        f"[bern_kit] Exported {out_glb.name}: {cmp_sz/1048576:.2f} MiB "
        f"(raw {raw_sz/1048576:.2f} MiB) | tris={scene.mesh.triangle_count()} "
        f"| masks={len(disjoint_masks)} | cboxes={len(norm_cboxes)}",
        flush=True,
    )
    return entry
