# Variants of a piece

A piece is the set of library models made from the same original. Simplified copies, UV layouts and textured versions join on their own because they record the model they come from. A colour variant from the colouring studio, a remodelled mesh from the sculpting studio or a voxel model joins when that app delivers it. Use **Add variant** to relate two models by hand and **Separate** to take one out. Neither changes a file.

Each variant shows its picture, what changed (shape or colour), its size, the change in volume and triangles against the original, its colours and what other apps have made with it. Opening another variant keeps the point of view of the 3D viewer.

## Comparing two variants

**Compare** opens both models with one camera, at the same scale or fitted, with or without their colours. The table gives each measure with its difference. **Measure the gap between surfaces** samples both meshes where they stand and reports the largest distance. `model_compare` does the same with alignment, units and more samples.

## Taking a variant to another app

**Take to another app** sends the exact revision on screen, in millimetres with Z up, through the shared project you choose:

| Destination | What arrives |
| --- | --- |
| Thermal study | The mesh, a material and the ambient temperature |
| Colour it | The mesh, its separate bodies as regions and its starting colours |
| Remodel it | The mesh as an editable project |
| Plan a batch | One line per part, the number of sets and the date |
| Sensor enclosure | The model, and the thermal study if there is one, attached to the sensor record |

The answer stays on the variant as a link. It says so when it was made from an earlier revision of the file. Sending the same request again returns the same result, and an interrupted one asks the destination before repeating.

## Automation

- `piece_get` takes the `id` or the `uri` of any model of the piece. Other apps read the piece through it.
- `piece_link` relates (`variant_of`) or separates a model. `piece_compare` returns the table, and the measured gap with `surface=true`.
- `variant_send` takes `id`, `to` (`remodel`, `colour`, `thermal`, `batch`, `enclosure`) and the fields of that destination. `variant_projects` lists the shared projects.
- `catalogue_variant` receives a delivery: `geometry` (STL, OBJ, 3MF or GLB), `preview`, `unit` and `variant_of`. It checks the size and digest, converts to millimetres and returns the library address with the stored revision. `family_delivery_get` recovers the answer.

Over HTTP: `GET`, `PUT` and `DELETE /library/api/models/{id}/piece`, `GET /library/api/piece-comparison?a=&b=&surface=`, `POST /library/api/variant-deliveries` and `GET /library/api/shared-projects`.
