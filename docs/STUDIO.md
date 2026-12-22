# Native 3D studio

Run `python -m vulcan` and open the displayed URL (default port 5186). The shell controls seven independently owned native modules. No module or automation is enabled on first use. Switching a module OFF waits for its requests, native jobs and asynchronous cleanup before releasing its resources. Disconnect and simultaneous OFF/close share a single cancellation. The interface keeps the module marked as stopping until cleanup completes.

| Module | Native editor/API prefix | Preserved capabilities |
| --- | --- | --- |
| library | /library/ | Existing STL/3MF/OBJ/GLB/glTF/FBX library, animated assets (inspection, preparation, FBX, retargeting), [mesh articulation](ARTICULATION.md), measurements, CPU thumbnails, collections, listings, parametric STL CAD and family contracts |
| gepetto | /gepetto/ | Figure/UV/texture relief, semantic proposals, editable Blender/.gepettos/portable projects, reference pose and native maps |
| daedalus | /daedalus/ | Image-to-3D generation, refinement, repair, optimization and game-ready results |
| plato | /plato/ | Full silhouette editor and legacy view, composition/fitting/frame, native .silhouettes packages and SVG/PNG/STL exports |
| heron | /heron/ | Measured CadQuery recipes, validated solids and STEP/STL; assemblies with relations and interference; constrained sketches (lines, arcs, circles; drag editing) extruded or revolved, with holes, patterns, fillets, chamfers, shells, pads and pockets on named faces |
| gulliver | /gulliver/ | Printable geographic terrain/cities and STL/3MF results |
| print | /print/ | [Print queue](PRINTING.md): beds planned and arranged by hand, slicing, spools, progress, results and cost. Its first use turns it on |

Library API routes start at `/library/api/`. Host control, shared projects and MCP catalogue and calls stay under `/api/`. See the [API guide](API.md). Existing library tool names are unchanged. The static catalogue publishes the other modules' native tools under namespaces and preserves their argument schemas. The native UI and API support multipart uploads.

Shared projects use `studio-projects.json`: native owner/ID/revision/deep link and retained artifact path/full SHA256/size. Creating or reading a common project starts no engine. Read pieces explicitly from an enabled module, link the chosen revision, register an exported file, and index it through the library's real `model_import_file` operation. Turning modules OFF keeps the common project and downloadable retained files. Original project formats and authoritative stores are retained. A retained file is a reference to a completed revision: changed bytes/size produce409 rather than a new file under the old SHA. Indexing also verifies the SHA actually recorded by the library. Windows keeps a mandatory read-sharing lease through complete import/download/Range/HEAD/error/cancellation, preventing overwrite or replacement until consumption finishes; an already-open writer causes an immediate conflict. Downloads reuse the exact verified descriptor; off-thread read/seek operations are joined before releasing it, including repeated cancellation. Range handling uses the verified Starlette1.9+ file-opening hook. No original is copied. Non-Windows pre/post hashes detect changes but do not provide that Windows mandatory sharing guarantee.

Text and vision use Faustus's `/api/global-model` descriptor and `/api/global-model/v1/chat/completions`. Each job pins endpoint, model and connection revision; static/provider credentials never leave Faustus. JSON schema, images, reasoning and SSE completion metadata are preserved. Truncation, filtering, missing completion or selection changes fail explicitly. The synchronous family facade retains the global consumer and the same job pin, including a CAD repair round. No Ollama text-model fallback, load, download or unload is performed. This requires the corresponding Faustus transport to be installed; missing transport is an explicit unavailable state.

Library automation controls initial rescan and folder watching. Generation automation separately controls recovery of historical queued jobs. Neither automation is enabled by merely enabling its module. A cold MCP catalogue contains 327 tools and imports no native engine or SQLite store; it starts no app or worker.

The studio catalogue preserves each native tool's top-level `x-timeout-s` in seconds and repeats it inside `inputSchema` so MCP clients can read it. The extension sits alongside the argument schema, outside its `properties`. For example, `anim_prepare` declares 300 seconds, `cad_fit_parameters` declares 45 seconds, and `texture_project` declares 600 seconds. Tools without a declared timeout, such as `texture_project_status`, use the client's default.

The figures workspace follows the browser language. It uses English for English locales and Spanish (Spain) otherwise, including the pose setup and review.

For a source installation, run `pip install -r requirements.txt` and `python scripts/build_studio.py`. Wheel consumers install the `studio` extra. Daedalus uses a separate GPU runtime: `DAEDALUS_ENGINE_PYTHON` selects its Python and `DAEDALUS_MODEL_DIR` its model store. `DAEDALUS_DRAFT_PYTHON` and `DAEDALUS_MULTIVIEW_PYTHON` can select separate environments for draft and multiview generation. GPU jobs use Hub leases. Gepetto's Blender executable is configured through `SCULPTORS_HOARD_BLENDER` or `RELIEF_BLENDER`. Enabling the shell or discovering tools starts no downloads.

## Migration boundary

Fisiones task934 owns the real rollout after source review. Before moving anything: inventory every native store (including SQLite companions, secrets, IDs, queues, models and binaries), stop its explicit resource owner under the app lock, and perform same-volume atomic moves with receipts. Default target data paths are `data/` for the original library and `data/native/<module>/data` for incorporated modules; explicit data_paths can override these in studio-modules.json. Nested stores move before their parents. No symlink/junction, data copy or dependency on the retired source checkout is introduced.

Preserve old native formats, tokens, project IDs and source paths that still denote user assets. Compatibility app/tool aliases remain internal and point at the same owning module, without autostart or independent Hub cards. Source incorporation and synthetic QA alone do not certify real migration, installation or live GPU/model quality. See STUDIO-STATUS.md for the current delivery state.
