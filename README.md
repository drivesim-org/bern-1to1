# DriveSim Bern 1:1 — Multi-Agent Procedural 3D City Reconstruction

Full-city 1:1 procedural 3D reconstruction of **Bern, Switzerland** for the **`ch-bern`** region of [`drivesim-org/driving-simulator.cpp`](https://github.com/drivesim-org/driving-simulator.cpp) (DriveSim 3.3.6 engine), built by coordinated multi-agent sector architects and verified through multi-round headless C++ EGL visual QA against real GPS-aligned Bern street videos.

## Final Verified Metrics (All 32 Sectors — `audit_bern_sector.py --all --strict`)

| Metric | Value | Status |
| :--- | :--- | :--- |
| Disjoint Bern Sectors (`BN-001`..`BN-032`) | **32 / 32** (12 bespoke Tier-1 Hero + 20 Tier-2/3) | **PASS** |
| Verified DriveSim 3.3.6 GLB Files | **576 GLBs** (`594.68 MiB` total) | **PASS** |
| Total Triangles | **8,604,092 tris** | **PASS** |
| Total Registered `ch-bern` Landmark Entries | **4,394** (576 building/hero GLBs + 3,818 native Baumkataster trees) | **PASS** |
| Stadt Bern LoD2.2 Buildings Modeled | **15,855** (from 20,130 municipal catalog) | **PASS** |
| Official Municipal Trees Mapped | **19,495** assigned (`Baumkataster`), 3,818 native `tree_*_lod1.glb` placed | **PASS** |
| Global Mask Overlaps (`overlaps`) | **0** | **PASS** |
| Road Asphalt Collisions (`road_hits`) | **0** | **PASS** |
| Out-of-Sector Masks (`oob`) | **0** | **PASS** |
| Failed GLBs (size/Draco/WebP/SOF2/Cyrillic/night shader) | **0** | **PASS** |
| Local C++ Compilations | **0** (`bern_qa_snapshot` compiled in GitHub Actions CI run `52455869382`) | **PASS** |

## Bespoke Tier-1 Hero Sectors (`BN-001`..`BN-012`)

Every Tier-1 sector was authored with dedicated 1:1 multi-part hero architecture, calibrated street palettes, buried `-1.8 m` foundation skirts, `THA7WindowAtlasDE` night-shader compliance, and visually verified in the real DriveSim C++ EGL renderer (`bern_qa_snapshot`):

- **`BN-001` (UNESCO Altstadt Core)**: Berner Muenster (100.6 m Gothic cathedral & spire), Zytglogge Clock Tower (open vaulted gateway & astronomical dial), Rathaus Bern, Kornhaus, Einstein Haus, Muensterplattform retaining terrace.
- **`BN-002` (Federal Quarter & Marktgasse)**: Bundeshaus (66.5 m Swiss Federal Parliament copper dome, hexastyle portico & twin side domes), Bundesplatz 26-canton water-jet plaza, Kaefigturm (44 m gate tower with open tram pass-through archway).
- **`BN-003` (Bahnhofplatz & Spitalgasse)**: Sweeping curved Bahnhofplatz Glass Baldachin wave canopy (with base OSM roof slab masked out in Round 3), Bern Hauptbahnhof SBB facade, Heiliggeistkirche (59 m Baroque tower & Corinthian pediment fixed in Round 2), Loeb department store.
- **`BN-004` (Nydegg & BaerenPark)**: Nydeggbruecke (46 m cut-stone arch bridge), Untertorbruecke (1461 medieval 3-arch stone bridge), Nydeggkirche (52 m spire), BaerenPark & historic twin sandstone Baerengraben pits.
- **`BN-005` (Bundesterrasse & Marzili)**: Bundesterrasse sandstone retaining arcade hugging live slope elevation (relocated off Marzili lawn in Round 2), Marzilibahn funicular & red/cream cabin, Freibad Marzili historic bath hall & 50 m turquoise lap pool, Kleine Schanze pavilion.
- **`BN-006` (Kirchenfeld & Museums)**: Kirchenfeldbruecke (twin parabolic steel arches aligned to 536.5 m viaduct in Round 2), Bernisches Historisches Museum (52 m castle chateau with 8 turrets), Kunsthalle Bern, Weltpostdenkmal, Dalmazibruecke (solid low river slab fixed in Round 2).
- **`BN-007` (Hirschengraben & Welle 7)**: Gruenderzeit corner palaces (`Effingerstrasse 1/3`, `Taubenstrasse 6`, `Monbijoustrasse 11`) and Welle 7 modern glass hub.
- **`BN-008` (Mattequartier & Thunplatz)**: Thunplatz roundabout fountain obelisk, Matteschwelle Aare weir & hydro powerhouse, Mattelift cliff tower.
- **`BN-009` (Kornhausbruecke & Kursaal)**: 1898 Kornhausbruecke (114 m parabolic dark-steel deck-arch aligned to 545 m viaduct in Round 2), Kursaal Bern circular glass & copper rotunda, Viktoriastrasse 71 towers, Altenbergsteg suspension footbridge.
- **`BN-010` (Lorrainebruecke & Kunstmuseum)**: 1930 Lorrainebruecke twin-rib parabolic concrete arch over the Aare, Kunstmuseum Bern, Reitschule cultural complex.
- **`BN-011` (University of Bern & Grosse Schanze)**: Neo-Baroque Hauptgebaeude with octagonal copper cupola (34.2 m), Grosse Schanze retaining terrace & glass Bahnhof lift tower.
- **`BN-012` (Rosengarten & Viktoria)**: Rosengarten terraced rose gardens, pergola & panoramic overlook, Aargauerstalden retaining walls, Viktoria Hospital Neo-Baroque wing.

## Data Sources & Reference Video Archive

- **Google Drive Video Archive (`Bern_1to1_DriveSim`)**: Archived max-quality 1080p `walked.be` street videos (`walk_106`, `walk_011`, `walk_016` — `3.10 GiB`, `95.6 min`, `1,085` GPS-aligned keyframes matched across 15 Bern sectors) plus full catalogs of all 107 `walked.be` walks (68.99 hours) and 28 supplemental 4K60/8K/360/tram videos. Further anonymous YouTube downloads halted cleanly upon encountering YouTube anti-bot verification (`archive_bern_videos.py` supports `--cookies` for authenticated resumption).
- **Open 3D Geodata**: Stadt Bern 2023 LoD2.2 buildings (`StadtBern_Gebaeude_2023`), 967 covered arcades (`StadtBern_Unterstaende_2023`), 162 fountains, 24,135 municipal trees (`Baumkataster`), and 10 cm `SWISSIMAGE` orthophotos on live `ch-bern` `.fsb` tiles (`drivesim/map-assets`).

## Cloud Links & Artifacts

- **GitHub Repository (Builders, Pipeline, Calibrated Palettes, CI)**: https://github.com/drivesim-org/bern-1to1
- **HuggingFace Dataset (All 576 Bern GLBs, Manifest, Audit Reports, QA Sheets)**: https://huggingface.co/datasets/drivesim/bern-1to1
- **Live DriveSim Landmarks Feed (Merged `ch-bern` + Preserved DE Entries)**: https://huggingface.co/datasets/drivesim/landmarks
- **Live DriveSim Web App**: https://drivesim-org.github.io/driving-simulator.cpp/
- **Google Drive Archive (`Bern_1to1_DriveSim`)**: https://drive.google.com/drive/folders/1O5_7gxLuYX8SHJmDB8lBdTuKT4wkBDtb
