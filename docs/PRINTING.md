# Print queue, beds, filament and results

**Imprimir** (`/print/`) takes pieces to the printer: what is wanted and for when, how it is shared out in beds, which spool each bed uses, how it goes and how it came out. Opening the page or calling one of its tools turns the module on, and it stays on because it follows what is being printed.

## The queue

A piece is an STL, OBJ, GLB or 3MF file, a sliced G-code, a model of the library or a thing of another app of the family (`print_queue_add`, or dropped on the page). It carries how many copies, for when, the plastic, its colours and any setting that differs from the usual one. The colours of a 3MF are read from the file, bodies and painted faces alike. Before anything is spent, each piece says what a person at the printer would: it barely rests on the bed, it needs supports, it is tall for its base.

## The plan

The queue is shared out in beds for every printer that is in the plan:

- One plastic per bed, layers of the same height and pieces of similar height. Pieces go apart by colour when changing it would pour away more than another bed costs.
- A bed starts, and is taken off, when somebody is there. Long beds run at night or while nobody is home. The hours are in **Impresoras**, with absences.
- What has a date goes first. What does not fit says why: size, height, plastic or number of colours.

Pieces are placed by their real shadow, holes and concave corners included. Drag them, turn them with the handle or `R`, move them with the arrows, send them back with `Del`, or drop them on another bed of the week; the hours, grams and cost are worked out again and the plan leaves that bed as it is. `Ctrl Z` takes the last change back.

Until a bed is sliced, its time and grams come from a model fitted against OrcaSlicer. **Laminar** slices it with OrcaSlicer or Bambu Studio without opening them, with the presets chosen for the printer, and the plan uses the exact figures. A printer learns from its own prints how far it strays from them. When the supports of two pieces run into each other, a bed made by the plan is spread out and sliced again; one arranged by hand says so and stays as it is.

## Filament

Spools are kept by HomeHoard; while it is closed the changes wait here and are sent when it opens. Each bed says which spool it will use, what will be left and, when it does not reach, which other one would do. A print takes what it used, what it poured away included, also when it stops half way. What the plan is short of goes to the shopping list with one click.

## While it prints

Progress, time left and the picture of the camera show in the page, and the bed can be left on the Hub's table. A notice comes when a bed ends, or when a printer stops or does not answer.

| Connection | What it needs |
| --- | --- |
| No connection | Nothing. The G-code goes to a folder or is downloaded, and the person says when it starts and ends |
| Klipper (Moonraker) | Address, and its key if it asks for one |
| OctoPrint | Address and key |
| PrusaLink | Address, user and password |
| Simulated | Nothing. It prints on the clock, to try the bench |

Nothing is looked for on the network. A print starts only when it is asked for in the page or with `print_start` and `confirm=true`, after checking that the printer is free, the pieces do not touch and the filament reaches.

## How it came out

A finished bed asks how it came out: well, or which pieces failed and what happened (came loose, strings, layer shift, support stuck, warped, weak and others), with a picture and a note. What failed goes back to the queue. The next piece that is the same or alike, in the same plastic, is offered the change that worked before; when nothing has been tried yet, the usual first step. It is counted from the kept results, without a model.

## Cost

Filament with its supports and colour changes, electricity, wear of the machine, time of the person and the share of prints that fail, per piece and per bed. `print_estimate` gives it before queuing, with the exact figures of the slicer when `slice` is true; `print_cost` gives what a piece has really cost.

## Tools

`print_queue`, `print_queue_add`, `print_queue_change`, `print_plan`, `print_bed_get`, `print_bed_change`, `print_bed_slice`, `print_start`, `print_control`, `print_result`, `print_advice`, `print_estimate`, `print_cost`, `print_printers`, `print_printer_save`, `print_filament`, `print_fit`, `print_settings`, `print_history`, `print_undo`.

`print_fit` keeps the gap that made two parts fit on a printer with a plastic, for the apps that draw parts.

## Limits

Beds are written for OrcaSlicer and Bambu Studio; PrusaSlicer users can bring the G-code it saves. A printer with one nozzle and no filament changer takes pieces of one colour. Sliced G-codes brought from outside take a whole bed each.
