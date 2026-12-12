# Prepare a rigid model for painting

Open the GLB in the model library. Under **UV atlas by material**, set the template side length and choose **Create UV variant**. Open the new model to inspect it. Each material has a separate transparent PNG drawing of its triangle edges. Open the PNG in an editor, paint on a layer below the lines and hide the guide before saving the texture. The PNG and GLB use the same upper-left origin.

The original keeps its data. Each run creates a new GLB with replacement `TEXCOORD_0`. Use **Measure UVs** on the resulting library model to recover its guides. The guides only appear while the file matches the recorded content hash.

## How the layout works

Connected coplanar triangles share a chart. The projection preserves scale and separates overlapping faces into individual charts. A curved surface can produce many small charts. Each material gets its own square tile with the same pixels per metre. Tiles can reuse coordinates across materials. A shelf layout leaves two pixels of padding on every side of an island. Increase resolution or simplify the model when the margins cannot fit. Coverage and overlap in the inspector are estimates on the existing 128 × 128 sample grid.

Supported inputs are static, uncompressed GLBs with embedded triangle meshes, one node per mesh, positions, optional normals, vertex colours (`COLOR_0`) and optional first UV set. The layout splits vertices at seams and retains triangle order. Bake scaling and reflections before import. Textures, tangents, additional attributes, animation, skinning, morph targets and extensions require preparation in the authoring tool. The operation does not transfer an existing texture to different UVs.

## Automation

Call `asset_uv_layout` with a library `id` and optional `resolution` (512, 1024, 2048 or 4096, default 1024). The studio HTTP endpoint is `POST /library/api/models/{id}/uv-layout?resolution=1024`. The response includes the new `id`, `source_id`, `sha256`, `texels_per_m`, `padding_px`, `glb_url`, validation when available and `materials` with island counts, sampled coverage and overlap, and each `template_url`. Use the returned links directly. `asset_uv_inspect` on the variant ID returns the saved report under `layout` together with the current inspection.
