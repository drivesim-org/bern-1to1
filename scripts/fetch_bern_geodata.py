#!/usr/bin/env python3
"""Fetch Bern 1:1 ground truth from Stadt Bern open ArcGIS REST API, swisstopo SWISSIMAGE WMS,
and swisstopo swissBUILDINGS3D 3.0 CityGML, then partition Bern into structured modeling sectors.

Keeps disk footprint small: downloads CityGML archives one at a time into a temporary buffer,
extracts compact world-space 3D surfaces inside our Bern walked.be extent, and deletes raw ZIPs immediately.
"""

from __future__ import annotations

import json
import math
import os
import sys
import urllib.parse
import urllib.request
from pathlib import Path

BASE = Path("/home/user/.gemini/antigravity/scratch/drivesim-bern-1to1")
META = BASE / "metadata"
GEO = BASE / "geodata_cache"
GEO.mkdir(parents=True, exist_ok=True)

sys.path.insert(0, str(BASE / "scripts"))
from build_bern_walk_index import wgs84_to_world  # noqa: E402


def http_get_json(url: str, timeout: int = 60) -> dict:
    req = urllib.request.Request(url, headers={"User-Agent": "DriveSim-Bern-1to1/1.0"})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8"))


def fetch_arcgis_paginated(
    base_url: str,
    out_fields: str,
    out_sr: int = 4326,
    page_size: int = 2000,
    where: str = "1=1",
    return_z: bool = False,
) -> list[dict]:
    """Paginate an ArcGIS FeatureServer/MapServer query endpoint cleanly."""
    features: list[dict] = []
    offset = 0
    while True:
        params = {
            "where": where,
            "outFields": out_fields,
            "returnGeometry": "true",
            "outSR": str(out_sr),
            "resultOffset": str(offset),
            "resultRecordCount": str(page_size),
            "f": "json",
        }
        if return_z:
            params["returnZ"] = "true"
        url = f"{base_url}/query?{urllib.parse.urlencode(params)}"
        data = http_get_json(url, timeout=90)
        batch = data.get("features") or []
        features.extend(batch)
        print(f"  [arcgis] {base_url.split('/')[-3]}: offset={offset} got={len(batch)} total={len(features)}", flush=True)
        if len(batch) < page_size and not data.get("exceededTransferLimit"):
            break
        if not batch:
            break
        offset += len(batch)
    return features


def convert_ring_to_world(ring: list) -> list[list[float]]:
    out = []
    for pt in ring:
        lon, lat = float(pt[0]), float(pt[1])
        wx, wz = wgs84_to_world(lat, lon)
        out.append([round(wx, 2), round(wz, 2)])
    return out


def fetch_stadt_bern_buildings() -> Path:
    out_path = GEO / "stadtbern_buildings_2023.json"
    if out_path.exists() and out_path.stat().st_size > 100000:
        print(f"[skip] {out_path.name} already exists ({out_path.stat().st_size/1e6:.1f} MB)")
        return out_path
    print("[fetch] StadtBern_Gebaeude_2023 (all ~20,130 LoD2.2 buildings)...", flush=True)
    feats = fetch_arcgis_paginated(
        "https://gisapp.bern.ch/server/rest/services/StadtBern_Gebaeude_2023/FeatureServer/0",
        out_fields="U_EGID,ADRESSE,Measured_H,gebhdach,dachmax,dachtyp,terrainmin,gebhkompl,Wall_S",
        out_sr=4326,
        page_size=2000,
    )
    buildings = []
    for i, f in enumerate(feats):
        attr = f.get("attributes") or {}
        geom = f.get("geometry") or {}
        rings = geom.get("rings") or []
        if not rings or len(rings[0]) < 3:
            continue
        poly_w = convert_ring_to_world(rings[0])
        if len(poly_w) > 1 and poly_w[0] == poly_w[-1]:
            poly_w = poly_w[:-1]
        if len(poly_w) < 3:
            continue
        xs = [p[0] for p in poly_w]
        zs = [p[1] for p in poly_w]
        cx = sum(xs) / len(xs)
        cz = sum(zs) / len(zs)
        # Signed shoelace area
        area = 0.0
        for j in range(len(poly_w)):
            x0, z0 = poly_w[j]
            x1, z1 = poly_w[(j + 1) % len(poly_w)]
            area += x0 * z1 - x1 * z0
        area = abs(area) * 0.5
        buildings.append({
            "id": attr.get("U_EGID") or f"sb_{i}",
            "address": (attr.get("ADRESSE") or "").strip(),
            "eave_h": round(float(attr.get("gebhdach") or 0.0), 2),
            "ridge_h": round(float(attr.get("Measured_H") or attr.get("gebhkompl") or attr.get("gebhdach") or 0.0), 2),
            "dachmax": round(float(attr.get("dachmax") or 0.0), 2),
            "terrainmin": round(float(attr.get("terrainmin") or 0.0), 2),
            "roof_type": (attr.get("dachtyp") or "").strip(),
            "cx": round(cx, 2),
            "cz": round(cz, 2),
            "bbox": [round(min(xs), 2), round(min(zs), 2), round(max(xs), 2), round(max(zs), 2)],
            "area_m2": round(area, 1),
            "poly_w": poly_w,
        })
    out_path.write_text(json.dumps({"count": len(buildings), "buildings": buildings}), encoding="utf-8")
    print(f"[saved] {out_path} ({len(buildings)} buildings, {out_path.stat().st_size/1e6:.2f} MB)", flush=True)
    return out_path


def fetch_stadt_bern_arcades() -> Path:
    out_path = GEO / "stadtbern_arcades_2023.json"
    if out_path.exists() and out_path.stat().st_size > 10000:
        print(f"[skip] {out_path.name} already exists")
        return out_path
    print("[fetch] StadtBern_Unterstaende_2023 (967 Lauben/arcades)...", flush=True)
    feats = fetch_arcgis_paginated(
        "https://gisapp.bern.ch/server/rest/services/StadtBern_Unterstaende_2023/FeatureServer/0",
        out_fields="OBJECTID,Objekt_ID",
        out_sr=4326,
        page_size=2000,
    )
    arcades = []
    for f in feats:
        attr = f.get("attributes") or {}
        rings = (f.get("geometry") or {}).get("rings") or []
        if not rings or len(rings[0]) < 3:
            continue
        poly_w = convert_ring_to_world(rings[0])
        xs = [p[0] for p in poly_w]
        zs = [p[1] for p in poly_w]
        arcades.append({
            "id": str(attr.get("Objekt_ID") or attr.get("OBJECTID")),
            "cx": round(sum(xs) / len(xs), 2),
            "cz": round(sum(zs) / len(zs), 2),
            "bbox": [round(min(xs), 2), round(min(zs), 2), round(max(xs), 2), round(max(zs), 2)],
            "poly_w": poly_w,
        })
    out_path.write_text(json.dumps({"count": len(arcades), "arcades": arcades}), encoding="utf-8")
    print(f"[saved] {out_path} ({len(arcades)} arcades)", flush=True)
    return out_path


def fetch_stadt_bern_fountains() -> Path:
    out_path = GEO / "stadtbern_fountains.json"
    if out_path.exists() and out_path.stat().st_size > 5000:
        print(f"[skip] {out_path.name} already exists")
        return out_path
    print("[fetch] TSB_Nutzungsmanagement_Brunnen_VV (162 Bern fountains)...", flush=True)
    feats = fetch_arcgis_paginated(
        "https://gisapp.bern.ch/server/rest/services/TSB_Nutzungsmanagement_Brunnen_VV/MapServer/0",
        out_fields="OBJECTID,BEZEICHNUNG,ADRESSE,BAUJAHR,OBJEKTKATEGORIE",
        out_sr=4326,
        page_size=1000,
    )
    fountains = []
    for f in feats:
        attr = f.get("attributes") or {}
        geom = f.get("geometry") or {}
        if "x" not in geom or "y" not in geom:
            continue
        wx, wz = wgs84_to_world(float(geom["y"]), float(geom["x"]))
        fountains.append({
            "id": str(attr.get("OBJECTID")),
            "name": (attr.get("BEZEICHNUNG") or "").strip(),
            "address": (attr.get("ADRESSE") or "").strip(),
            "year": attr.get("BAUJAHR"),
            "category": (attr.get("OBJEKTKATEGORIE") or "").strip(),
            "wx": round(wx, 2),
            "wz": round(wz, 2),
            "lat": round(float(geom["y"]), 6),
            "lon": round(float(geom["x"]), 6),
        })
    out_path.write_text(json.dumps({"count": len(fountains), "fountains": fountains}, indent=2), encoding="utf-8")
    print(f"[saved] {out_path} ({len(fountains)} fountains)", flush=True)
    return out_path


def fetch_stadt_bern_bridges_and_pois() -> Path:
    out_path = GEO / "stadtbern_bridges_pois.json"
    if out_path.exists() and out_path.stat().st_size > 2000:
        print(f"[skip] {out_path.name} already exists")
        return out_path
    print("[fetch] StadtBern bridges & landmarks POIs...", flush=True)
    bridges = fetch_arcgis_paginated(
        "https://gisapp.bern.ch/server/rest/services/StadtBern_POI_Bruecke_3D_referenziert/FeatureServer/0",
        out_fields="*",
        out_sr=4326,
        page_size=500,
    )
    pois = fetch_arcgis_paginated(
        "https://gisapp.bern.ch/server/rest/services/StadtBern_POI_Sehenswuerdigkeit/FeatureServer/0",
        out_fields="*",
        out_sr=4326,
        page_size=500,
    )
    poi_out = []
    for f in pois:
        attr = f.get("attributes") or {}
        g = f.get("geometry") or {}
        if "x" in g and "y" in g:
            wx, wz = wgs84_to_world(float(g["y"]), float(g["x"]))
            poi_out.append({
                "attrs": attr,
                "wx": round(wx, 2),
                "wz": round(wz, 2),
                "lat": round(float(g["y"]), 6),
                "lon": round(float(g["x"]), 6),
            })
    br_out = []
    for f in bridges:
        attr = f.get("attributes") or {}
        g = f.get("geometry") or {}
        rings = g.get("rings") or []
        poly_w = convert_ring_to_world(rings[0]) if rings else []
        br_out.append({"attrs": attr, "poly_w": poly_w})
    out_path.write_text(json.dumps({"bridges": br_out, "pois": poi_out}, indent=2), encoding="utf-8")
    print(f"[saved] {out_path} ({len(br_out)} bridges, {len(poi_out)} POIs)", flush=True)
    return out_path


def main() -> None:
    fetch_stadt_bern_buildings()
    fetch_stadt_bern_arcades()
    fetch_stadt_bern_fountains()
    fetch_stadt_bern_bridges_and_pois()
    print("[all done] Stadt Bern 3D open geodata cached cleanly.")


if __name__ == "__main__":
    main()
