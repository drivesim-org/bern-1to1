#!/usr/bin/env python3
"""Fetch official City of Bern municipal tree cadastre (Baumkataster, ~24,135 trees)
and assign exact DriveSim native tree species & world coordinates to all 32 Bern sectors.
"""

from __future__ import annotations

import json
import math
import time
import urllib.parse
import urllib.request
from pathlib import Path

BASE = Path("/home/user/.gemini/antigravity/scratch/drivesim-bern-1to1")
META = BASE / "metadata"
CACHE = BASE / "geodata_cache"
SECTORS_DIR = BASE / "sectors"

ENDPOINT = "https://map.bern.ch/arcgis/rest/services/Geoportal/Baumkataster/MapServer/0/query"

# DriveSim unified UTM 32N projection (same constants as build_bern_walk_index.py)
ORIGIN_E = 528000.0
ORIGIN_N = 5678000.0


def wgs84_to_utm32n(lat_deg: float, lon_deg: float) -> tuple[float, float]:
    a = 6378137.0
    f = 1.0 / 298.257223563
    e2 = f * (2.0 - f)
    ep2 = e2 / (1.0 - e2)
    k0 = 0.9996
    lat = math.radians(lat_deg)
    lon = math.radians(lon_deg)
    lon0 = math.radians(9.0)
    sin_lat = math.sin(lat)
    cos_lat = math.cos(lat)
    tan_lat = math.tan(lat)
    n_val = a / math.sqrt(1.0 - e2 * sin_lat * sin_lat)
    t_val = tan_lat * tan_lat
    c_val = ep2 * cos_lat * cos_lat
    a_val = cos_lat * (lon - lon0)
    m_val = a * (
        (1.0 - e2 / 4.0 - 3.0 * e2**2 / 64.0 - 5.0 * e2**3 / 256.0) * lat
        - (3.0 * e2 / 8.0 + 3.0 * e2**2 / 32.0 + 45.0 * e2**3 / 1024.0) * math.sin(2.0 * lat)
        + (15.0 * e2**2 / 256.0 + 45.0 * e2**3 / 1024.0) * math.sin(4.0 * lat)
        - (35.0 * e2**3 / 3072.0) * math.sin(6.0 * lat)
    )
    easting = 500000.0 + k0 * n_val * (
        a_val
        + (1.0 - t_val + c_val) * a_val**3 / 6.0
        + (5.0 - 18.0 * t_val + t_val**2 + 72.0 * c_val - 58.0 * ep2) * a_val**5 / 120.0
    )
    northing = k0 * (
        m_val
        + n_val
        * tan_lat
        * (
            a_val**2 / 2.0
            + (5.0 - t_val + 9.0 * c_val + 4.0 * c_val**2) * a_val**4 / 24.0
            + (61.0 - 58.0 * t_val + t_val**2 + 600.0 * c_val - 330.0 * ep2) * a_val**6 / 720.0
        )
    )
    return easting, northing


def wgs84_to_world(lat: float, lon: float) -> tuple[float, float]:
    e, n = wgs84_to_utm32n(lat, lon)
    return round(e - ORIGIN_E, 2), round(ORIGIN_N - n, 2)


def map_species_to_drivesim_model(genus: str) -> str:
    """Map Bern municipal tree genus to one of the 5 native DriveSim tree LOD1 models."""
    g = (genus or "").lower()
    if any(k in g for k in ("betula", "birke")):
        return "tree_birch_lod1.glb"
    if any(k in g for k in ("tilia", "linde", "platanus", "platane", "aesculus", "kastanie")):
        return "tree_linden_lod1.glb"
    if any(k in g for k in ("quercus", "eiche", "fagus", "buche", "carpinus", "hainbuche")):
        return "tree_oak_lod1.glb"
    if any(
        k in g
        for k in (
            "pinus",
            "picea",
            "abies",
            "larix",
            "taxus",
            "cedrus",
            "thuja",
            "sequoia",
            "metasequoia",
            "chamaecyparis",
            "pseudotsuga",
            "kiefer",
            "fichte",
            "tanne",
            "eibe",
            "zeder",
        )
    ):
        return "tree_conifer_lod1.glb"
    return "tree_broadleaf_lod1.glb"


def fetch_all_trees() -> list[dict]:
    out_cache = CACHE / "stadtbern_trees_baumkataster.json"
    if out_cache.exists() and out_cache.stat().st_size > 100_000:
        data = json.loads(out_cache.read_text(encoding="utf-8"))
        print(f"[trees] Loaded {len(data)} cached Bern trees from {out_cache}", flush=True)
        return data

    trees: list[dict] = []
    offset = 0
    batch = 1000
    while True:
        params = urllib.parse.urlencode({
            "where": "1=1",
            "outFields": "Objectid,Gattung,Gattung_beschrieb,Art_beschrieb,Pflanzjahr",
            "returnGeometry": "true",
            "outSR": "4326",
            "resultOffset": str(offset),
            "resultRecordCount": str(batch),
            "f": "json",
        })
        url = f"{ENDPOINT}?{params}"
        payload = None
        for attempt in range(5):
            try:
                req = urllib.request.Request(url, headers={"User-Agent": "DriveSim-Bern-1to1/1.0"})
                with urllib.request.urlopen(req, timeout=45) as resp:
                    payload = json.loads(resp.read().decode("utf-8"))
                break
            except Exception as exc:
                print(f"[trees] offset={offset} retry {attempt+1}: {exc}", flush=True)
                time.sleep(2.0 * (attempt + 1))
        if not payload:
            break
        feats = payload.get("features") or []
        if not feats:
            break
        for ft in feats:
            geom = ft.get("geometry") or {}
            x = geom.get("x")
            y = geom.get("y")
            if x is None or y is None:
                continue
            lon, lat = float(x), float(y)
            wx, wz = wgs84_to_world(lat, lon)
            attrs = ft.get("attributes") or {}
            genus = str(attrs.get("Gattung_beschrieb") or attrs.get("Gattung") or "").strip()
            species = str(attrs.get("Art_beschrieb") or "").strip()
            year = attrs.get("Pflanzjahr")
            try:
                year_i = int(year) if year is not None else 0
            except Exception:
                year_i = 0
            # Approximate natural tree height scale from planting year (realistic mature trees in Altstadt/parks)
            age = max(5, min(90, 2026 - year_i)) if 1850 <= year_i <= 2025 else 35
            scale = round(min(1.25, max(0.68, 0.65 + (age / 85.0) * 0.55)), 2)
            trees.append({
                "id": attrs.get("Objectid"),
                "lat": round(lat, 6),
                "lon": round(lon, 6),
                "wx": wx,
                "wz": wz,
                "genus": genus,
                "species": species,
                "planted": year_i,
                "model": map_species_to_drivesim_model(genus or species),
                "scale": scale,
            })
        offset += len(feats)
        if offset % 5000 == 0 or len(feats) < batch:
            print(f"[trees] Fetched {len(trees)} trees (offset={offset})...", flush=True)
        if len(feats) < batch and not payload.get("exceededTransferLimit"):
            break

    out_cache.write_text(json.dumps(trees), encoding="utf-8")
    print(f"[trees] Saved {len(trees)} Bern trees to {out_cache}", flush=True)
    return trees


def assign_trees_to_sectors(trees: list[dict]) -> None:
    sectors_doc = json.loads((META / "bern_sectors.json").read_text(encoding="utf-8"))
    sectors = sectors_doc["sectors"]
    total_assigned = 0
    for sec in sectors:
        sid = sec["id"]
        x0, z0, x1, z1 = sec["bbox"]
        matched = [t for t in trees if x0 <= t["wx"] < x1 and z0 <= t["wz"] < z1]
        ref_dir = SECTORS_DIR / sid / "refs"
        ref_dir.mkdir(parents=True, exist_ok=True)
        (ref_dir / "trees_stadtbern.json").write_text(json.dumps(matched, indent=1), encoding="utf-8")
        # Also update sector ground truth summary count
        gt_path = ref_dir / "sector_ground_truth.json"
        if gt_path.exists():
            gt = json.loads(gt_path.read_text(encoding="utf-8"))
            gt["tree_count"] = len(matched)
            gt_path.write_text(json.dumps(gt, indent=2), encoding="utf-8")
        sec["tree_count"] = len(matched)
        total_assigned += len(matched)
        print(f"  {sid} ({sec['name'][:30]:<30}): {len(matched):4d} trees", flush=True)

    (META / "bern_sectors.json").write_text(json.dumps(sectors_doc, indent=2), encoding="utf-8")
    print(f"[trees] Total assigned across {len(sectors)} sectors: {total_assigned}", flush=True)


def main() -> None:
    trees = fetch_all_trees()
    assign_trees_to_sectors(trees)


if __name__ == "__main__":
    main()
