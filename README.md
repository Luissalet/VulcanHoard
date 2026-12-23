# Vulcan's Hoard

The read-only `vulcan_link_health` tool checks the authenticated HTTP agent connection without arguments or starting studio engines.

Vulcan's Hoard is a local 3D studio: a searchable library of your printable models plus editors for relief, image-to-3D, silhouettes, measured CAD and terrain.

[Español](README.es.md)

## What it is

Vulcan indexes STL, 3MF, OBJ, GLB and glTF files on your PC, plus FBX when Blender is available. It measures meshes it can parse, renders thumbnails on the CPU when enabled, finds duplicates and keeps tags, notes and a marketplace listing per model. The same library is available through MCP for finding models, looking up their recorded dimensions and drafting listings.

The studio has seven independently activated modules: the library (Vulcan), editable figure relief and Blender projects (Gepetto), image-to-3D generation and refinement (Daedalus), silhouette composition and extrusion (Plato), measured CAD with assemblies (Heron), printable terrain and cities (Gulliver) and the [print queue](docs/PRINTING.md) (Print). All start off on first use and the studio remembers your selection. Use **Funciones** to open or stop a module. Optional automation watches library folders and rescans them on activation, or resumes queued Daedalus jobs. Listing the MCP tools starts no app or engine. Shared projects keep native object IDs and revisions and retain SHA-256 references to exported files. Retained STL, 3MF and OBJ files can be indexed and linked to the project from the enabled library.

The library stays on the machine: SQLite with FTS5 and WebP thumbnails, no account.

## What it does

**Library**

- [Articulation of inferred meshes](docs/ARTICULATION.md) through MCP, with source-linked contact marks from the viewer, comparable pose close-ups, local seam repair, material-scoped colour and surface retouching from retained artwork, configurable removal of isolated bright speckles, reversible replacement of rigged regions, separately reconstructed parts, clipped panels built from a pinned dossier and rigged game exports within a triangle budget.
- [Primitive blocking](docs/blocking.md) through MCP. Build an editable take with two simple hands and optional props, export a rigged GLB, and get matching camera passes, transparent part layers and grip contacts at each key.
- [Detailed blocking composition](docs/blocking.md#detailed-composition). Render matching colour and depth of a textured rig on the retained camera, stairs and one-hand sheet keys.
- [Sheet handoffs on detailed models](docs/blocking-pass.md) through MCP, with separate joints for both hands, measured grips, frozen poses and motion guides.
- Roots are folders you choose, with include and exclude globs, per-root thumbnail policy and a minimum file size. Incremental scans check size and modification time, then SHA-256. They use a process pool when multiple workers are configured and show progress and ETA. Enable library automation to watch roots configured for watching.
- Geometry through `trimesh`: triangles, bounding box in mm, volume, surface, watertight flag, body count and a unit guess. GLB and glTF are measured as scenes; FBX goes through Blender when it is installed.
- Pure-Python thumbnails (numpy and Pillow, no GPU or OpenGL), a three.js viewer with orbit controls and a build-plate grid.
- Where you were: a part untouched for days opens on the same sheet and from the same point of view, and a notice says what you made of it and what was open beside it (with the family Hub running).
- Search with SQLite FTS5 (accent-insensitive, prefix match) over name, tags, notes, collection and listing text, with filters by root, format, tag, collection, album, watertight, listing, duplicates, status, size, recorded size range and triangle range.
- Exact duplicates by hash, near duplicates by triangle count, volume and extents, with a review page for both.
- The gallery shows equal files once, with how many there are, and what one job left (the layers of an export, the builds of a map) once under its name. Both open to their files. Newest first, until you choose another order.
- Folder collections and manual albums. Download an album as a ZIP with its indexed source files and a manifest with model references, dimensions and missing files. Tags and notes survive rescans. With a mouse, models dragged onto “Colecciones” in the menu go into an album, with undo.
- Revision comparison of two STL, OBJ or 3MF files in physical units, with optional rigid alignment and a deviation view.
- LOD variants with maximum deviation measured over samples, multi-view renders, listing photos rendered by Blender, web GLB export, glTF validation with the Khronos validator, and slicer discovery.
- [Figures to print in colour](docs/mesh-tools.md#figures-to-print-in-colour-and-a-picture-of-any-mesh): a generated or scanned mesh at its height, closed, on a base and with its texture reduced to a few filaments, plus a picture of any mesh in its own colours.
- [Pieces for sale](docs/PRODUCTS.md): product photos rendered with Blender, a turning video, a print check with grams and hours, and a 3MF laid out to print, for one piece or a whole folder with the same look.
- [Printed labels](docs/LABELS.md) with a QR or Data Matrix code, name and a hole or adhesive recess, several on a plate, as STL and as a 3MF with its filament change.
- Spare parts linked to the thing in HomeHoard they were made for, and printing them again with the layer, walls, infill and supports of the last time, typed or read from the slicer's own files.
- [Print queue](docs/PRINTING.md): what is wanted and for when, shared out in beds by plastic, height, colours and the hours somebody is home; pieces moved by hand, sliced without opening the slicer, spools with what is left, progress and camera while it prints, what failed and the change that worked, and the cost of each piece. Klipper, OctoPrint and PrusaLink printers, or none connected.
- AI texturing by view projection (Blender and ComfyUI) and a 3D table of many models with octahedral impostors.
- Build textured rooms from a sketch or photographed plan. Adjust a horizontal or vertical partition, compare floor areas and save a new GLB with the original intact.

**Marketplace listings**
- A listing per model (title, markdown description, tags, category, price hint, language) and a "copy listing" button.
- Folder listings for products that are a whole folder: `cults3d.json` with title, English description and exactly 20 unique tags, validated against an optional `cults3d_template.json`. Listings can be missing, draft, checked or approved. Draft with Faustus's global model or use a deterministic skeleton for every folder in a root. Export to CSV, Markdown or JSON.
- Organise a collection: paste a list of groups and members and Vulcan plans, applies and undoes the folder moves. It skips collisions and can remove empty folders it created when undoing.
- Combined export of folder and model listings as JSON from **Fichas**, or through `listings_export_catalog`, for import into Mercator. A large catalogue can be read page by page (`page`, with `has_more` and `next_page`).

**Studio**
- [Parts to measure](docs/PIECES.md): brackets, lids, hooks, boxes, clips, adapters, pots, frames and 50 recipes in all from a sentence, a sketch or a photograph next to a coin. Dimensions are dragged or typed over the part. It says where the part breaks and with how many kilos, with the fix ready, and a short fit test sets the clearances of your printer and plastic (Heron).
- Text or spec to parametric CAD in millimetres: primitives, booleans, patterns, dimensioned sketches, extrusions, revolves, named parameters, design-intent reports, fitting a recipe to a measured mesh, regeneration and variants.
- Constrained sketches, named-face operations, assemblies with relations, interference and thread-clearance checks, and STEP and STL export (Heron).
- Modelling with code: run a supplied program or ask Faustus's global model to write one. A separate Blender-backed Python environment runs it, and Vulcan checks the resulting mesh against the requested dimensions. See [the engine guide](docs/code-model.md).
- Inspect models for web configurators, FDM printing or animated delivery. Preparation saves a new file with a receipt. Animation tools check rigs and clips, trim and resample clips, import and export FBX, and retarget animation to another rig.
- Image-to-3D with background removal and joint multiview reconstruction on one GPU. Single-image generation can split stages across reserved GPUs. Editable figure relief, silhouette extrusion, and terrain and cities with a 3D area preview and STL or 3MF export.
- Relief models of invented maps: coast, rivers, woods, towns, names, a journey and clouds over the unknown, split into joined tiles and separated by colour ([details](docs/WORLD-MODELS.md)).
- Model of a hike: drop a GPX, KML or GeoJSON file on **Maps** and the route frames the terrain, names it and stands raised in a colour of its own, ready to print.
- Spatial analysis: where to place service sites to cover demand within a travel time, and parcel screening by slope, access and restrictions.

The studio, the library, the figure workspace and the maps are in Spanish and English: they use English when the browser language is English and Spanish otherwise.

## Inspect and create UV atlases

For a rigid GLB without textures, choose a resolution and **Create UV variant**. The new library model has planar UV islands with the same scale across materials. Download the GLB and a transparent PNG painting guide for each material. **Measure UVs** on the saved variant reopens its guides. See [UV layout](docs/UV-LAYOUT.md) for supported geometry and limits.

Open a GLB in the library and choose **Measure UVs** below the viewer. Select a material to see its atlas. Green marks single coverage and orange marks overlap. Shared edges count once. Mirroring and tiling can be intentional, so check the marked material before moving islands or unwrapping zero-area faces.

The report counts triangles with missing UVs, zero area or coordinates outside the unit tile per mesh primitive. Coverage and overlap are estimates over the entire tile using 128 × 128 sample centres. Coverage includes overlap. Small features may be missed. The report uses raw `TEXCOORD_0` once per mesh definition, excluding texture transforms, scene instances and cross-material comparisons. It leaves the original unchanged.

Use an uncompressed GLB with embedded triangle meshes, up to 1 million triangles, 128 materials and 2,048 primitives. The same report is available through `GET /library/api/models/{id}/uv-inspection` and MCP `asset_uv_inspect` with a library `id` or absolute GLB `path`.

## Change a part

Drill a hole where you click, join or cut away a block, a cylinder or another part of the library, cut along a plane or scale. It works on any part, downloaded ones included. The viewer shows over it what goes in and what comes off, with the measures, the volume and the grams before and after. The original file does not change and every change can be taken away. Parts made from a CAD recipe have their measures in CAD parameters.

When an agent works in proposal mode its changes wait over the part: keep some, discard others and undo any of them. The tools are `piece_edit`, `piece_changes_get` and `print_weight_set`. It is all in [changes over a part](docs/PART-CHANGES.md).

## With the other apps

Vulcan gives and takes materials of the family: models, CAD parts, parts to measure, silhouettes, figures, generations, terrains and projects, each with its preview. Drag them to the tray and open them with `Ctrl K`. It also takes a picture or an SVG to cut its silhouette (`vulcan_silhouette_from_image`), a picture to generate a model (`vulcan_model_from_image`), a place or a route to raise its terrain (`vulcan_terrain_from_place`) and the relief of an invented map to print it (`vulcan_model_from_map`). What it declares is in `x-family.materials` of `faustus-plugin.json`.

## Variants of a piece

A model page shows every variant made from the same original: simplified copies, UV layouts and the coloured or remodelled versions that other apps of the family deliver. Each one has its picture, size, volume, colours and the change against the original. Compare two side by side with one camera and measure the gap between their surfaces. **Take to another app** sends the exact variant to a thermal study, a colouring project, a sculpting project, a workshop plan or a sensor record, and the answer stays linked to it. See [variants of a piece](docs/PIECE-VARIANTS.md) for the MCP tools and the HTTP routes.

## Run it

The source package declares Python 3.11 or newer and requires SQLite with FTS5. For the frontend build and the Node-based tools, use Node 22.13 or newer. The library scan and thumbnails use the CPU. Blender, ComfyUI, the code-modelling engine and the Daedalus GPU environment and weights are needed only for the operations that use them. See [studio setup](docs/STUDIO.md).

Windows:

```powershell
git clone https://github.com/Luissalet/VulcanHoard.git
cd VulcanHoard
python -m venv venv
venv\Scripts\python -m pip install -r requirements.txt
venv\Scripts\python scripts/build_studio.py   # builds the interfaces
venv\Scripts\python -m vulcan                 # http://127.0.0.1:5186
```

Linux and macOS:

```sh
git clone https://github.com/Luissalet/VulcanHoard.git
cd VulcanHoard
python3 -m venv venv
venv/bin/python -m pip install -r requirements.txt
venv/bin/python scripts/build_studio.py   # builds the interfaces
venv/bin/python -m vulcan                 # http://127.0.0.1:5186
```


Open the URL printed at startup (by default http://127.0.0.1:5186). In **Funciones**, enable and open **Biblioteca 3D**, then add a folder in **Carpetas** (**Folders**). `scripts/launch.py` looks for a free port starting at the preferred port, or uses that port when `PORT_STRICT=1`. It then starts the studio and opens the browser when the studio is ready. `scripts/dev.py` runs the library API and Vite for development. `scripts/selftest.py <folder>` scans a folder into a temporary data directory and prints a report. Run the scripts with the virtual environment's Python.

| Variable | Default | Meaning |
|---|---|---|
| `VULCAN_PORT` | 5186 | Preferred studio port. `--port` overrides it. `PORT_STRICT=1` requires the chosen port. `PORT` is a fallback for the launcher and library development server. |
| `VULCAN_DATA_DIR` | `<repo>/data` | Studio settings and projects, library database and thumbnails, application token, plans and exports. `--data-dir` overrides it for `python -m vulcan`. |
| `VULCAN_ALLOWED_HOSTS` | | Extra host names accepted behind a tunnel, comma separated |
| `VULCAN_THUMBS` | 1 | 0 skips thumbnails |
| `VULCAN_THUMB_SIZE` | 512 | Base thumbnail side in pixels. Adaptive thumbnails for meshes with few faces can use three quarters of the base size. |
| `VULCAN_MAX_FILE_MB` | 300 | Larger files are listed as skipped |
| `VULCAN_SCAN_WORKERS` | CPU count minus 2, at least 1 | Workers for hashing, parsing and thumbnail rendering. One worker runs inline. |
| `VULCAN_SKIP_SMALL_BYTES` | 0 | Default minimum file size for new roots |
| `VULCAN_WATCH` | 1 | Folder watching in the standalone library. In the studio, the library's automation switch controls this instead. |
| `VULCAN_AUTOSTART` | 1 | Rescan enabled roots at startup in the standalone library. In the studio, the library's automation switch controls this instead. |
| `VULCAN_FAUSTUS_URL` / `HOARD_FAUSTUS_URL` | Local Faustus discovery | The first sets the Vulcan copilot endpoint. The second also configures the Faustus endpoint used by global model calls. |
| `VULCAN_BLENDER` / `VULCAN_BLENDER_VERSION` | Newest detected Windows installation, then `PATH` | Set the library's Blender executable or select a detected Windows major/minor version. |
| `HOARD_COMFY_URL` | http://127.0.0.1:8188 | ComfyUI endpoint for texture generation. Overrides `comfy.url` in `backend.json` when set. |
| `VITE_PORT` | 5173 | Preferred Vite port for library development. |

The studio binds to `127.0.0.1` by default. Its HTTP guard accepts `localhost`, `127.0.0.1` and `[::1]` as host names. Use `VULCAN_ALLOWED_HOSTS` to add names, for example when connecting through a tunnel. For folder listing drafts, CAD and other text or vision tasks, Vulcan uses Faustus's configured global model. Set the Faustus address with `HOARD_FAUSTUS_URL`. The library also accepts `faustus.url` in `<DATA_DIR>/backend.json`. Vulcan can also discover the Faustus address reported by the Hub.

## Connection with Faustus and the Hoard Hub

**Family addresses.** `faustus-plugin.json` declares `x-family.open`, so the Hub's palette and search open the exact item: `hoard://vulcan/model/<id>` opens the model page (`/library/#/modelo/<id>`) and the work of each hosted module opens inside it (`hoard://daedalus/job/<id>`, `hoard://gepetto/project/<id>`, `hoard://platos/document/<id>`, `hoard://heron/build/<id>`, `hoard://gulliver/model/<id>`). The model page shows **Relacionado en la familia**: what the other Hoards hold about this model. The server builds the question from the stored name only (plus the collection where there is one), always in the personal sphere, whatever the page sends; an unknown item asks nothing. Model cards, listings and notes, folders and Studio projects can open at the addressed item.

The Hub can list and switch native modules. The production manifest declares three handoffs: character sheet to reference mesh, reference mesh to articulated mesh or game or posed figure asset, and coloured 3MF to mesh validation for a slicer check.

- Vulcan is a Faustus plugin (`faustus-plugin.json`, default port 5186) and a member of the Hoard Hub family. It vendors Hoard Link in `vulcan/hoard_link/`.
- The manifest's `x-knowledge` block tells the family's central memory what this app knows: it writes no kind; the events it emits (`vulcan.model.added`, `vulcan.model.annotation_changed`, `vulcan.job.done`, `gepetto.export.done`, `plato.export.done`, `gulliver.model.ready`, `gulliver.export.done`); and the tables its catalog may read (`models`, `listings`, `albums`, `album_models` without their hidden columns). See the Hub's docs/KNOWLEDGE.md.
- The floating Faustus button opens the shared copilot panel. In the library, it can pass the current model, folder listing, root or album, filters, selection and form draft. Faustus runs the conversation and tool calls. See [the copilot contract](docs/copilot.md).
- The studio shell registers four App Dock actions beside a Faustus chat: `vulcan_project` selects a shared project, `vulcan_filter` filters projects, `vulcan_module` opens an enabled module, and `vulcan_view` shows Functions or Shared Projects.
- MCP: `mcp_server.py` serves the static catalogue over stdio. The base tool list is also available from the running studio at `GET /api/agent/tools`. Calls go to `POST /api/agent/call` using the studio's token from `<DATA_DIR>/mcp-token` (`VULCAN_URL`, `VULCAN_TOKEN_FILE`). Use `vulcan_modules` to check availability, `vulcan_set_module` to switch an explicitly requested module and the `vulcan_studio_*` tools to work with shared projects. The base catalogue has more than two hundred tools, including library search, listings, tags, notes, deletion, statistics, duplicates, roots, rescans, import and comparison, plus CAD, preparation, animation, validation, texturing, code modelling, impostors, rooms, spatial analysis and namespaced tools for the other modules. The tool instructions use measured library data for model descriptions.
- The [shared skills shelf](docs/mcp-skills.md) can expose `print-ready-3d-model`, `web-3d-asset-pipeline`, `blender-asset-production`, `verification-loop`, `studio-vulcan-image-to-3d` and `studio-figure-print-and-slice` when available.
- Older MCP and Hub identities keep working through cold compatibility adapters (`docs/NATIVE-CONNECTIONS.md`).

The [API guide](docs/API.md) lists the studio routes under `/api/` and the native module prefixes. The library's status, roots, models, search, collections, listings, organiser, CAD, inspection and animation routes are under `/library/api/` in the studio.

## Layout

| Path | Contents |
|---|---|
| `vulcan/` | Python package: scanner, geometry, thumbnails, database, API, CAD, MCP tools |
| `vulcan/studio_native/` | The studio modules (Daedalus, Gepetto, Gulliver, Heron, Plato) |
| `vulcan/hoard_link/` | Vendored Hoard Link |
| `client/` | React interface of the library |
| `vulcan/studio/` | Studio shell, module controls, shared projects and static tool catalogue |
| `scripts/` | Launcher, dev server, self-test, studio build, Node helpers |
| `docs/` | Guides: studio, CAD fitting, comparison, mesh tools, rooms, spatial analysis, copilot |
| `tests/` | pytest and Node tests |
| `data/` | Default local data directory (untracked) |

## Tests

```bat
venv\Scripts\python -m pytest -q
node --test tests/test_copilot_forms.mjs
```

## Limits

- The library scans STL, 3MF, OBJ, GLB and glTF, plus FBX with Blender. STEP, AMF and PLY are outside the library's scan formats.
- The volume of an open mesh is a signed-volume estimate. Near-duplicate groups are suggestions, not proof of copies.
- The library's CAD generator exports STL. It uses the installed boolean engine or the built-in Python fallback, which has a time budget. Use Heron for STEP export.
- Minimum wall thickness is a sampled estimate, not a bound.
- Room sketches produce a parametric scene with vertical walls, not certified measurements.

## Licence

GPL-3.0 for the combined studio. Original component grants are kept in [NOTICE-STUDIO.md](NOTICE-STUDIO.md).
