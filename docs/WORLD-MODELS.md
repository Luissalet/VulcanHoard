# Relief models of invented maps

The terrain module (Gulliver) also prints maps that do not exist: the world of a novel, a game or a drawing. Another app hands over the map as one JSON file (`hoard-relief-map` v1) and the module turns it into a model for the table: land with its relief, coast and rivers cut at a width that prints, woods, towns, roads, names, a compass, a base with the title and, when the map brings one, a journey and the clouds over what is still unknown.

## Tools

- `vulcan_model_from_map` takes the map file and starts the model. When the file brings a `model` block, those are its settings; the ones passed in the call win.
- `gulliver_world_model_create`, `gulliver_world_model_update` and `gulliver_world_model_options` do the same inside the module and list every setting with its choices.
- `gulliver_model_status`, `gulliver_model_files` and the rest of the project tools work as with real terrain.

## What comes out

- `model.stl` and `model.3mf` (one body per colour, in the order the filaments should be loaded), `model.glb` for the viewer and a picture.
- One file per tile when the model does not fit the bed. Straight pieces join with bow-tie keys or pins; hexagons stay whole, each on its own tile.
- The journey as a raised cord, or as pins and flags to stick in. Loose parts go to their own plate.
- `report.json`: size, pieces, parts by colour, and the mesh checks of `asset_inspect` for flat printing (closed, one body, thinnest wall, overhangs).

## Settings that matter

| Setting | What it does |
|---|---|
| `size_mm`, `relief_mm` | Longest side, and how tall the highest mountain stands. Without `relief_mm` the height follows the size and how rough the land is |
| `nozzle_mm`, `layer_mm` | Nothing is made thinner than the nozzle can print: rivers, roads, letters and walls grow to it or are left out |
| `places`, `names` | Which towns stand, and whether names are raised, engraved or left off. Names that would not fit are dropped, smallest places first |
| `theme`, `max_colors`, `color` | `natural`, `antique`, `winter`, `desert`, `stone`; colours merge down to the number of filaments |
| `base`, `title`, `subtitle`, `compass`, `scale_bar` | `plinth`, `frame` or `none`, and what is written on it |
| `trail`, `fog` | The journey as `cord`, `pins`, `both` or `none`; clouds over the unknown |
| `tiles`, `joint`, `expand` | Split for the bed, with `keys`, `pins` or no joint |

## The map file

`{"format": "hoard-relief-map", "version": 1, "title", "lang", "source": {"uri", "revision"}, "frame": {"cols", "rows", "widthKm", "heightKm"}, "crop", "elevationM", "water", "ground", "rivers", "roads", "borders", "places", "labels", "story"?, "model"?}`

Grids travel in base64, row by row from the north: `elevationM` as signed 16-bit metres, `water` (0 land, 1 sea, 2 lake) and `ground` (open, wood, conifer, jungle, marsh, sand, rock, snow, field) as bytes. Everything else is in kilometres from the north-west corner. `crop` is a set of rings, or an island and the sea to keep round it.
