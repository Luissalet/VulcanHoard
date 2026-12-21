# Printed labels, spare parts and printing again

## Labels

**Labels** in the library makes plates of labels with a code a phone reads. `label3d_plan` measures and draws them; `label3d_make` builds them, checks them, writes `<data>/labels3d/*.3mf` and `*.stl` and adds each 3MF to the library.

| Setting | Values |
| --- | --- |
| Code | QR with the link. When it does not fit, a Data Matrix with the link, and then a Data Matrix with only the short code, which needs a reader that knows it (`opens: false`). `symbol` forces one of them. |
| Finish | `relief`: the code stands out. `engraved`: the code is sunk over a floor of its colour. Both need one filament change at a height. `inlay`: both colours in the same layers, printed face down, with several filaments loaded at once. |
| Mounting | plain, a hole for a screw or a tie, or a recess behind for adhesive tape |
| Size | what the content needs, or the width and height given |

Squares measure 0.8 mm or more, which a 0.4 mm nozzle lays with two passes. Letters are drawn at a size and weight the nozzle can follow. Every body is closed; `label3d_make` refuses to deliver one that is not. `checks` gives the smallest square and the share of the code the nozzle can lay.

The 3MF is written for the slicer in use:

* PrusaSlicer: one body and a filament change by height, or two volumes with their extruders for `inlay`.
* Bambu Studio and OrcaSlicer: two parts per label with their filament, and the 0.2 mm layer on each object.
* Others: two bodies with their colours; the change is set by hand at `colour_change_mm`.

## What a model was made for

`made_for_link` ties a model to `hoard://homehoard/item/<id>`. HomeHoard keeps the same link and shows the part on the page of that thing. Either app can make or remove it and tells the other. `made_for_list` returns the parts of a thing with their settings and last print.

## Printing again

A recipe holds the slicer, material, colour, printer, nozzle, layer, walls, infill, top and bottom layers, supports, brim, temperatures, orientation, a note and the saved project. It is typed in **Print again** on the page of the model, or read with `print_recipe` and `from_file` from a G-code or a project (3MF) of PrusaSlicer, Bambu Studio or OrcaSlicer.

`print_again` opens the slicer on the computer that runs Vulcan:

1. The saved project, for one copy, if the file is still there.
2. Otherwise a 3MF in `<data>/print_jobs` with the copies laid out. Layer, walls, infill, solid layers, supports and brim travel on each object and win over the profile in use. Material, printer and temperatures are chosen in the slicer.
3. A 3MF with parts, colours or settings of its own is opened as it is. `settings_applied` is then false and `copies_laid` is 1.

The person slices and starts the print. Each opening is kept with its date, copies, settings and what it was for, and publishes `vulcan.print.opened`.

## HTTP

| Method | Path under `/library` | |
| --- | --- | --- |
| POST | `/api/labels3d/plan` | sizes and drawings |
| POST | `/api/labels3d` | build the plates |
| GET | `/api/labels3d/stl/{name}` | an STL of a plate |
| GET, PUT | `/api/models/{id}/print` | recipe, prints and links; `{set, from_file}` |
| POST | `/api/models/{id}/print` | `{copies, slicer, for_ref, dry_run}` |
| POST | `/api/models/{id}/made-for` | `{ref, name, label, remove}` |
| GET | `/api/home-things?q=` | things of HomeHoard by name |
