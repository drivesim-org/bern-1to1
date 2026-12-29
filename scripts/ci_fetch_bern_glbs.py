#!/usr/bin/env python3
"""Fetch Bern GLBs referenced in landmarks.json + native tree LOD1 GLBs from HuggingFace for CI QA rendering."""

from __future__ import annotations

import json
import sys
import urllib.request
from pathlib import Path

HF_BERN = "https://huggingface.co/datasets/drivesim/bern-1to1/resolve/main"
HF_LM = "https://huggingface.co/datasets/drivesim/landmarks/resolve/main"
TREES = [
    "tree_birch_lod1.glb",
    "tree_broadleaf_lod1.glb",
    "tree_conifer_lod1.glb",
    "tree_linden_lod1.glb",
    "tree_oak_lod1.glb",
]


def download(url: str, dst: Path) -> bool:
    if dst.exists() and dst.stat().st_size > 100:
        return True
    dst.parent.mkdir(parents=True, exist_ok=True)
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "DriveSim-Bern-CI/1.0"})
        with urllib.request.urlopen(req, timeout=60) as resp:
            dst.write_bytes(resp.read())
        return True
    except Exception as e:
        print(f"[warn] fetch {url} failed: {e}", flush=True)
        return False


def main() -> None:
    assets_dir = Path(sys.argv[1])
    lm_dir = assets_dir / "landmarks"
    lm_dir.mkdir(parents=True, exist_ok=True)

    for t in TREES:
        ok = download(f"{HF_LM}/{t}", assets_dir / t)
        if ok and not (lm_dir / t).exists():
            (lm_dir / t).write_bytes((assets_dir / t).read_bytes())

    lj_path = assets_dir / "landmarks.json"
    if not lj_path.exists():
        print("[info] No landmarks.json found")
        return
    data = json.loads(lj_path.read_text(encoding="utf-8"))
    glbs = sorted({b.get("glb", "") for b in data.get("buildings", []) if b.get("glb")})
    fetched = 0
    for rel in glbs:
        bn = Path(rel).name
        if bn.startswith("tree_"):
            continue
        dst = assets_dir / rel
        if download(f"{HF_BERN}/{rel}", dst):
            fetched += 1
    print(f"[ci_fetch] Downloaded {fetched}/{len(glbs)} Bern landmark GLBs")


if __name__ == "__main__":
    main()
