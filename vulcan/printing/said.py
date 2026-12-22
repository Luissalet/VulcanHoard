"""What the bench refuses, in the language of the person. The tools answer in English; the page asks for its own."""

from __future__ import annotations

import re

_ROWS = [
    (r"No slicer is installed or configured: set its path in the library's settings\.", "No hay ningún laminador instalado: pon su ruta en los ajustes de la biblioteca."),
    (r"The slicer is not installed on this computer: set its path in the library's settings\.", "El laminador no está en este ordenador: pon su ruta en los ajustes de la biblioteca."),
    (r"The slicer did not finish in (.+) s\.", "El laminador no ha terminado en {0} s."),
    (r"Beds are sliced with OrcaSlicer or Bambu Studio\. With another slicer, open the bed and save its G-code\.", "Las camas se laminan con OrcaSlicer o Bambu Studio. Con otro laminador, abre la cama y guarda su G-code."),
    (r"This printer has no slicer presets: choose its machine and process presets\.", "A esta impresora le faltan los perfiles del laminador: elige su máquina y su proceso."),
    (r"The (machine|process|filament) preset '(.+)' is not in the slicer on this computer\.", "El perfil «{1}» no está en el laminador de este ordenador."),
    (r"The (machine|process|filament) preset '(.+)' cannot be read: (.+)", "El perfil «{1}» no se puede leer: {2}"),
    (r"The (machine|process|filament) preset '(.+)' is not a preset\.", "«{1}» no es un perfil del laminador."),
    (r"(?is).*g-?code conflicts? detected.*", "Los soportes o el borde de dos piezas se tocan. Sepáralas un poco y lamina otra vez."),
    (r"(?is).*(?:nothing to be sliced|no object is fully inside|outside the (?:plate|print volume)|partly outside).*", "Alguna pieza se sale de la cama."),
    (r"The bed changed while it was being sliced\.", "La cama ha cambiado mientras se laminaba. Lamínala otra vez."),
    (r"(.+) goes from (.+) to (.+)\.", "{0} va de {1} a {2}."),
    (r"Unknown setting '(.+)'\. .*", "No conozco el ajuste «{0}»."),
    (r"Unknown field '(.+)'.*", "No conozco el campo «{0}»."),
    (r"Unknown fault '(.+)'\. .*", "No conozco el fallo «{0}»."),
    (r"There is no printer '(.*)'\.", "No hay ninguna impresora «{0}»."),
    (r"bed is \[width, depth, height\] in millimetres\.", "La cama son tres medidas en milímetros: ancho, fondo y alto."),
    (r"(?:speed|status|result|action|support_type|The connection) is .*", "Ese valor no vale."),
    (r"Give the printer a name\.", "Ponle un nombre a la impresora."),
    (r"There is already a printer called (.+)\.", "Ya hay una impresora que se llama {0}."),
    (r"This printer has (\d+) slots?\.", "Esta impresora admite {0} a la vez."),
    (r"That spool is not here\.", "Ese rollo ya no está."),
    (r"(.+) still has a bed on it: say first how it came out\.", "{0} tiene una cama puesta: di antes cómo ha salido."),
    (r"(.+) has (.+) on it: say how it came out", "{0} tiene puesta {1}: di cómo ha salido"),
    (r"The measures of that piece are gone\.", "Se han perdido las medidas de esa pieza: añádela otra vez."),
    (r"The file does not exist: (.+)", "No existe el archivo {0}"),
    (r"Model (\d+) is not in the library, or its file is gone\.", "El modelo {0} no está en la biblioteca o falta su archivo."),
    (r"No printable file came out of (.+)\.", "De ahí no ha salido ningún archivo que se pueda imprimir."),
    (r"Say what to print: .*", "Di qué hay que imprimir: un archivo o un modelo de la biblioteca."),
    (r"'(.+)' cannot be printed: .*", "«{0}» no se puede imprimir. Valen STL, 3MF, OBJ, GLB y G-code ya laminado."),
    (r"That piece is not in the queue\.", "Esa pieza ya no está en la cola."),
    (r"That bed is not here any more: the plan has changed\.", "Esa cama ya no está: el plan ha cambiado."),
    (r"That piece is not on (?:this bed|a bed that can change)\.|Some of those pieces are not on a bed that can change\.", "Esa pieza ya no está en una cama que se pueda cambiar."),
    (r"That bed has already started\.", "Esa cama ya ha empezado."),
    (r"It is a file already sliced: its pieces cannot be moved\.", "Es un archivo ya laminado: sus piezas no se mueven."),
    (r"This bed is (\S+) with (\S+) mm layers, and (.+) is (\S+) with (\S+) mm\.", "Esta cama es de {0} con capas de {1} mm, y {2} es de {3} con capas de {4} mm."),
    (r"(.+) takes (\d+) colours? at a time, and this bed would have (\d+)\.", "{0} admite {1} a la vez, y esta cama tendría {2} colores."),
    (r"(.+) does not fit on this bed any more\.", "{0} ya no cabe en esta cama."),
    (r"(\d+) of its pieces do not fit on (.+)\.", "{0} de sus piezas no caben en {1}."),
    (r"There is nothing to undo\.", "No hay nada que deshacer."),
    (r"Nothing is missing\.", "No falta nada."),
    (r"That bed is not printing\.|Nothing is being printed\.", "No se está imprimiendo nada ahí."),
    (r"The printer says by itself when it ends\.", "La impresora avisa sola cuando acaba."),
    (r"It is still printing\.|(?P<who>.+) is printing\.|It is already printing\.", "Todavía está imprimiendo."),
    (r"That bed is not waiting for its result\.", "Esa cama todavía no ha terminado."),
    (r"The result of that bed is already written down\.", "El resultado de esa cama ya está apuntado."),
    (r"(.+) is an amount, 0 or more\.", "{0} es una cantidad, cero o más."),
    (r"Unknown material '(.*)'\. .*", "No conozco el material «{0}»."),
    (r"'(.+)' is not a colour: .*", "«{0}» no es un color."),
    (r"'(.*)' is not an hour.*", "«{0}» no es una hora: escríbela así, 18:30."),
    (r"'(.*)' is not a date.*", "«{0}» no es una fecha."),
    (r"An hour ends before it starts: .*", "Un tramo acaba antes de empezar. Si pasa de medianoche, pártelo en dos."),
    (r"It ends before it starts\.", "Acaba antes de empezar."),
    (r"It measures (.+): the file is not in millimetres\.", "Mide {0}: el archivo no está en milímetros."),
    (r"The G-code does not say how long it takes: .*", "El G-code no dice cuánto tarda. Lamínalo con OrcaSlicer, Bambu Studio o PrusaSlicer."),
    (r"Unknown connection '(.+)'\. .*", "No conozco la conexión «{0}»."),
    (r"Give the address of the printer, .*", "Falta la dirección de la impresora, por ejemplo http://192.168.1.40."),
    (r"(.+) does not answer(?: at (\S+) \(.+\))?\.", "{0} no contesta."),
    (r"(.+) asks for its key or password\.", "{0} pide su clave o su contraseña."),
    (r"(.+) refused it: (.+)\.", "{0} no lo ha aceptado: {1}."),
    (r"The folder is not there: (.+)\. .*", "No encuentro la carpeta {0}. Pon la tarjeta o elige otra."),
    (r"There is no file called (.+)\.", "En la impresora no hay ningún archivo {0}."),
    (r"The file is gone\.|That picture is gone\.|There is no picture of that bed now\.|This printer has no camera\.|It has not been sliced yet\.", "Eso ya no está."),
    (r"(.+): (.+) does not print (\S+)", "{0}: {1} no imprime {2}"),
    (r"(.+) has more colours than (.+) takes", "{0} lleva más colores de los que admite {1}"),
    (r"(.+) is taller than (.+)", "{0} es más alta que {1}"),
    (r"(.+) does not fit on the bed of (.+)", "{0} no cabe en la cama de {1}"),
    (r"(.+) asks for another nozzle than the one of (.+)", "{0} pide otra boquilla que la de {1}"),
    (r"(.+) is meant for another printer", "{0} está pedida para otra impresora"),
    (r"(.+) does not fit in the coming weeks", "{0} no cabe en las próximas semanas"),
]
_TABLE = [(re.compile(pattern), words) for pattern, words in _ROWS]


def in_spanish(text: str) -> str:
    """The Spanish of a refusal; the text itself when nobody has written it."""
    for pattern, words in _TABLE:
        found = pattern.fullmatch(text.strip())
        if found:
            return words.format(*(g or "" for g in found.groups()))
    return text


def for_page(text: str, accept: str | None) -> str:
    return text if (accept or "es").strip().lower().startswith("en") else in_spanish(text)
