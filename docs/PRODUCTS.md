# Pieces for sale

`product_prepare` takes a mesh file, several, or a folder, and leaves for each product everything a shop asks for in `<data>/products/made/<name>-<key>/`: photos (`*.jpg`), a turning video (`spin.mp4`), the files laid out to print (`<name>.3mf`) and `product.json` with every figure. It works in the background, one product after another, and publishes nothing.

In a folder each file is a product and each folder inside is one product with its parts. A lid goes on its box and a saucer under its pot; the rest stand side by side. `product_scan` shows the grouping before starting.

## Photos

| Id | What it shows |
| --- | --- |
| `hero` | The cover |
| `use` | The piece at work: a plant in the pot, pens in the holder, headphones on the stand, a cable through the clip, keys on the hook. Without a use of its own, on a desk |
| `side`, `back` | The other sides |
| `detail` | Two close-ups where the surface has most to say |
| `scale` | Beside a coin, a battery, a pencil, a mug or a book, whichever says best how big it is |
| `colors` | The same piece in the filaments of the palette |
| `measures` | Width, depth and height |
| `parts` | Every part as it is printed, when there are several |

`look` sets the series: `style` (`studio`, `oak`, `walnut`, `stone`, `night`), the filament of each part, the palette, the finish and the paper. The layers of the print are in the surface, along the direction it is printed in. The name of the files decides the use; `kind` says it when the name does not. `product_looks` lists every value.

Blender 4.0 or later renders with Cycles in its own process. `device` is `cpu` unless the graphics card is asked for; `threads`, `samples` and `size` bound the work. A build of Blender without its own denoiser can use Open Image Denoise from `VULCAN_DENOISER`, the path of `oidnDenoise`. The video needs `ffmpeg`.

The same piece with the same look is not rendered again: only missing photos are.

## Print check

`product_check` measures walls thinner than the nozzle, overhangs, the contact with the bed, loose bodies, open meshes and the size against the printer, and tries the other sides of the piece to lay it on. The verdict is `ready`, `care` or `no`, with each finding in Spanish and English.

Grams and hours come from `print_estimate` when the print module answers with a slicer (`source: "slicer"`), and from the volume and the surface of the mesh otherwise (`source: "model"`).

## The queue

`product_job` tells the state, the time left and what each finished product has. `product_cancel` stops it and keeps what is done; `product_resume` goes on and retries what failed. A job also goes on by itself after a restart, once a tool of the queue is used. Each finished product sends `vulcan.product.ready`.

The same over REST: `/api/products/looks`, `scan`, `check`, `jobs`, `jobs/{id}`, `jobs/{id}/cancel`, `jobs/{id}/resume` and `files/{output}/{name}`.

Wood textures: Poly Haven, CC0 (`vulcan/product/blender/textures/LICENSE.txt`).
