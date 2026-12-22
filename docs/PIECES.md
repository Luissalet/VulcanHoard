# Parts to measure

**Piezas** (`/heron/piezas/`, in the CAD module) makes the small parts a house or a workshop is missing. A sentence, a hand sketch or a photograph becomes a solid whose dimensions are dragged or typed over the drawing; it is computed again each time. The CAD kernel is CadQuery, in a process of its own that starts with the first part and closes after twenty idle minutes.

## From what you have

| You give | What happens |
| --- | --- |
| A sentence | The words choose the recipe and its numbers, without a language model: sizes in mm, cm, m or inches, screws, loads, and objects of known size (batteries, boards, phones, cables, pipes). With the shared model available, it is asked only when no recipe matches. |
| A photograph of a flat part | Its outline, straight edges, rounded corners and holes in millimetres. It needs something of known size at the same height: a euro coin, a bank card, an A4 sheet, or two points on a ruler. One and two euro coins are told by their two metals; the others are chosen. The tilt of the camera is worked out from the coin or the card and from the straight edges of the part, and undone; shadows, sides and what is seen through the holes are left out. **Copy across** mirrors the good side over the one that broke; when a whole end is missing, it needs the length the part had. The thickness is asked, because a picture cannot tell. |
| A hand sketch | Its largest closed shape and its circles. The width is asked, or read from the figures on the drawing by the shared vision model. |

At most three questions follow, over the part. Closing them leaves the values the recipe supposes.

## Recipes

| | |
| --- | --- |
| Mounts | device on a wall, shelf bracket, pipe clip, rod socket, phone or tablet stand, tool rack, under-desk bracket |
| Hooks | wall, over a door or an edge, S |
| Lids | clip lid, round press lid, hole plug, screw lid, blank plate |
| Boxes | click lid, board enclosure, sliding lid |
| Hinges and clips | one-piece hinge, cable clip, board edge clip |
| Fasteners | threaded standoff, spacer or washer, knob |
| Organisers | drawer dividers, tray, 42 mm grid base and bins, holder for batteries, pots or bits |
| Around the house | bag clip, roll stand, funnel, plant pot with saucer, photo frame, wall fork for tools and guitars, corner guard, cable winder |
| Other | tube adapter, foot, furniture riser, leg cap, wedge, desk grommet, cable comb, gear, wheel or pulley, handle, vent grille, mending plate, free outline |

A dimension that was not set follows the others and is shown in grey. Setting it fixes it; the cross beside it lets it follow again. Holes for screws, threads and heat-set inserts have the size of the hardware, and the part lists what to buy.

## Clearances and the fit test

A clearance is per side and depends on the kind of fit (pressed, snug, sliding, loose, hinge), the plastic and the nozzle. The starting table is for PLA with a 0.4 mm nozzle.

**Fit test** prints only the zone that has to fit, at five clearances, each with its number. Pressing the number that went in well keeps that clearance for the printer, plastic and nozzle of the part. Every part with that kind of fit follows it, also the ones already made. The kinds that were not tested move by the same difference. When all of them are tight or loose, another series further on is made.

## The workshop

**Check** computes the stress of the real shape under the load of the part, or the one a hand would make, with its walls, its infill and the weaker bond between layers. It says:

* with how many kilos it breaks and where, drawn over the part, with the margin left for a load that never goes away;
* how to lay it on the bed so that the layers work in its favour, and which way needs supports;
* walls thinner than two lines, and parts that do not fit the bed;
* plastics that soften where the part will be;
* grams and hours, estimated from the walls, the infill and the speed of the printer: within a tenth of the grams and about a quarter of the time a slicer gives. The print queue has the exact figures.

Each remark brings its fix already computed, with what it changes in margin, grams and time. **Try** leaves it over the part as a pending change: keep it or discard it. The changes an agent proposes wait in the same place.

The computation takes the part as linear and still. It does not know about impacts, printing defects or fatigue.

## Files and where it goes

`plate.3mf` has the bodies laid out for the bed, `part.step` the solids, and there is an STL per body. A finished part can go to the library with its print settings, to the slicer, to the print queue when there is one, to a drawer or room of HomeHoard, and to a printed label with the code of that place. A part made for a thing of the home is linked to it. From the page of a broken thing in HomeHoard, on the phone too, the part is asked for with a sentence or a photograph and stays on that thing, ready to print.

Every change is a step that can be undone. Parts are kept in `<data>/native/heron/data/pieces/`.

## Tools

`heron_piece_catalog`, `heron_piece_from_text`, `heron_piece_from_photo`, `heron_piece_create`, `heron_piece_list`, `heron_piece_get`, `heron_piece_set` (with `propose` for a change to be decided), `heron_piece_check`, `heron_piece_fit_test`, `heron_piece_fit_result`, `heron_piece_finish`. They turn the CAD module on when they are called.

## HTTP

| Method | Path under `/heron` | |
| --- | --- | --- |
| GET | `/api/pieces/catalog` | recipes with their dimensions, limits and questions, plastics, known fits |
| POST | `/api/pieces/ask` | `{text}`: recipe, values and questions of a sentence |
| POST | `/api/pieces/view` | `{recipe, params, setup, orient}`: triangles, edges, dimensions and figures, without keeping anything |
| POST | `/api/pieces/photo` | a picture and its options: outline in millimetres |
| GET, POST | `/api/pieces` | list, create |
| GET, PATCH, DELETE | `/api/pieces/{id}` | one part |
| POST | `/api/pieces/{id}/{action}` | `undo`, `redo`, `copy`, `restore`, `check`, `test`, `files`, `propose`, `library`, `slicer`, `queue`, `settle`, `label` |
| GET | `/api/pieces/{id}/files/{name}` | STL, 3MF, STEP and picture |
| PUT, POST, DELETE | `/api/pieces/setup`, `/api/pieces/fits` | printer and fits |
