# Changes over a part

Any part of the library can be cut, added to, trimmed and scaled, whether Vulcan made it or it was downloaded. The file is never
touched. The changes are a list, and the part with all of them is one variant that is written again when the list changes.
Without changes there is no variant.

## In the part

**Changes** has the tools: a hole, a block or cylinder joined or cut away, a flat cut, a scale and another part of the library
joined or cut away. The hole, the block and the other part go where you click. While you set the numbers the viewer shows what
goes in amber and what comes off in red, with the width, depth, height, volume and printed grams before and after. **Make the
change** adds it to the list. Each kept change can be taken away, whatever its place in the list.

A part made from a CAD recipe also has its measures there, each with its slider and its limits. Moving one shows the new part
over the old one before anything is written, and the change can be undone from the notice that follows it.

The grams come from the volume and the surface: the walls take the whole skin and the rest is filled at the chosen infill. Press
the weight of a part to choose filament, infill and walls. The choice is for the whole library.

## Proposals of an agent

In proposal mode (`X-Hoard-Mode: propose`, `mode` or `_mode`) an agent changes nothing. Its edits, the new measures of a recipe
and what it writes in the listing, notes, tags or name wait over the part. The viewer shows them together, or one by one when you
choose it. Keep some, discard others and undo any of them. The balance is always that of what is left.

`piece_edit` proposes on its own, even outside that mode, unless it is called with `apply=true`.

## Tools

| Tool | What it does |
|---|---|
| `piece_edit` | Cut, add, trim or scale a part: `edits=[{op, shape, label, reason}]`. `image=true` returns the picture of the change. |
| `piece_changes_get` | The kept and the waiting changes of a part, with millimetres and grams. |
| `print_weight_set` | Filament, infill and walls used for the grams. |
| `cad_regenerate` | New numbers for a recipe. In proposal mode they wait as changes. |
| `proposal_*` | The proposals of the family: open, add, rehearse, read, decide and undo. |

`op` is `cut`, `add`, `trim` or `scale`. The shape of a cut or an addition is any node of a CAD recipe (`box`, `cylinder`,
`sphere`, `translate`, `rotate`, `difference`...) or one of these:

```json
{"type": "drill", "at": [0, -40, 25], "direction": [0, -1, 0], "diameter": 4.2, "depth": 6, "countersink": 8}
{"type": "model", "model_id": 12, "at": [0, 0, 40], "angles": [0, 0, 90], "scale": 0.5}
```

`at` and `direction` are the point of the surface and the way out of it, in the millimetres of the file. Without `depth` the hole
goes through. `trim` takes `{"axis": "z", "at": 36, "keep": "below"}` and `scale` takes `{"factor": 1.1}` or three factors.

## REST

Under `/library/` in the studio.

| Route | |
|---|---|
| `GET, POST /api/models/{id}/edits` | The list, and one more edit |
| `PUT, DELETE /api/models/{id}/edits/{edit}` | Change one, take one away |
| `POST /api/models/{id}/edits/preview` | `{edits, without, params}`: what they would do, without keeping them |
| `GET /api/models/{id}/part-changes` | What waits: measures, grams and the meshes of what stays, goes in and comes off |
| `GET, PUT /api/print-weight` | Filament, infill and walls |
| `/api/family/proposals` | The proposals, with the routes of the family |

The solids are computed exactly over closed meshes. A mesh that is open is closed first when that is possible. When it is not, the
edit is refused and says why. A list keeps up to 60 edits.
