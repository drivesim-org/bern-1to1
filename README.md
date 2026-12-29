# DriveSim Bern 1:1 — Multi-Agent Procedural 3D Reconstruction

1:1 street-level 3D city reconstruction of **Bern, Switzerland** (`ch-bern` region in [`drivesim-org/driving-simulator.cpp`](https://github.com/drivesim-org/driving-simulator.cpp)), built from:

- **107 `walked.be` full-city street videos** (68.99 hours, 896 streets, ~419 km GPS-aligned tracks archived in max quality to Google Drive + ~10 m GPS-indexed keyframes)
- **28 supplemental 4K60 / 8K / tram cab-view / 360° Bern videos**
- **Stadt Bern 2023 Open 3D Geodata**: 20,130 LoD2.2 buildings (`StadtBern_Gebaeude_2023`), 967 medieval covered arcades / *Lauben* (`StadtBern_Unterstaende_2023`), 162 fountains (`TSB_Nutzungsmanagement_Brunnen_VV`), 7 bridges, and `StadtBern_Vegetationsmodell_2023_v2`
- **swisstopo Open Data**: `SWISSIMAGE` 10 cm orthophotos + `swissALTI3D` terrain baked into `ch-bern` `.fsb` tiles (`drivesim/map-assets` `291.tar`)
- **DriveSim 3.3.6 Engine Compliance**:
  - `mapkit` declarative Blender BMesh + Poly Haven / Bernese PBR shaders
  - Strict hard gates: `<= 3.45 MiB` (Tier-1 hero) / `<= 2.20 MiB` (Tier-2/3), baseline SOF0 JPEG / PNG only, `0` SOF2/WebP/Draco/Cyrillic, `0` baked 3D trees (native `tree_*_lod1.glb`), `0` `road_hits`, `0` `mask_overlaps`, `max_levitation <= 0.05 m`
  - **100% Cloud CI Compilation & Headless EGL QA Rendering**: `bern_qa_snapshot` compiled and executed in GitHub Actions against live `ch-bern` `.fsb` tiles, paired with side-by-side comparison sheets against real `walked.be` street video frames at identical GPS/heading poses.

## Cloud Storage & Artifacts

- **GitHub (Code, Sector Builders, Metadata, CI)**: `https://github.com/drivesim-org/bern-1to1`
- **HuggingFace Dataset (GLBs, Landmarks Manifest, Keyframes, QA Renders)**: `https://huggingface.co/datasets/drivesim/bern-1to1`
- **Live DriveSim Landmarks Feed**: merged into `https://huggingface.co/datasets/drivesim/landmarks`
- **Google Drive Archive (Max-Quality Raw Videos & Keyframes)**: `Bern_1to1_DriveSim`
