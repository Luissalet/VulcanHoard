"""Adapters between two diameters, straight or stepped."""
from __future__ import annotations

from ..catalog import choice, mm, recipe
from ..kit import need, rod, tube, turned

WAYS = [("outside", "Por fuera del tubo", "Over the tube", "por fuera exterior abraza outside over"), ("inside", "Por dentro del tubo", "Inside the tube", "por dentro interior mete inside"), ("barb", "Espiga para manguera", "Hose barb", "manguera espiga goma hose barb")]


@recipe("tube_adapter", "adapters", "Adaptador entre dos diámetros", "Adapter between two diameters",
        "adaptador, reductor, reducción, adaptador de tubo, adaptador aspiradora, aspiradora, manguera, manguito, unir tubos, empalme, racor, de un diámetro a otro, conector tubo, tube adapter, hose adapter, vacuum adapter, reducer, pipe adapter",
        [mm("first", 32, 3, 220, "Primer diámetro", "First diameter", "primer uno first", step=0.1), choice("first_way", "outside", WAYS, "El primero va", "The first goes"), mm("second", 40, 3, 220, "Segundo diámetro", "Second diameter", "segundo otro second", step=0.1), choice("second_way", "outside", WAYS, "El segundo va", "The second goes"),
         mm("grip", lambda v: min(45, max(14, max(v.first, v.second) * 0.7)), 5, 160, "Cuánto encaja", "Length of each socket", "encaja largo entra socket long"), mm("wall", lambda v: 2.0 if max(v.first, v.second) < 60 else 2.6, 1.0, 10, "Pared", "Wall", "pared wall", step=0.1), mm("neck", 0, 0, 200, "Tramo recto en medio", "Straight length between", detail=True)],
        ask=[("diameters", "¿Qué dos diámetros hay que unir?", "Which two diameters have to be joined?", ("first", "second")), ("first_way", "El primero, ¿va por fuera del tubo o por dentro?", "The first: over the tube or inside it?", ("first_way",)), ("second_way", "¿Y el segundo?", "And the second?", ("second_way",))],
        order=("first", "second", "grip"), stronger=("wall",), material="petg", sample={"first": 32, "second": 45})
def tube_adapter(k, v):
    w, g = v.wall, v.grip

    def section(d, way):
        """Inner and outer radius of an end, so that it goes over or into a tube that measures ``d``."""
        c = k.gap("snug")
        if way == "outside":
            return d / 2 + c, d / 2 + c + w
        if way == "barb":
            return d / 2 - w - 0.2, d / 2 - 0.2
        return d / 2 - c - w, d / 2 - c

    (ri1, ro1), (ri2, ro2) = section(v.first, v.first_way), section(v.second, v.second_way)
    need(min(ri1, ri2) > 0.8, "Con esa pared no queda paso por dentro", "That wall leaves no way through", "wall")
    # a step where the tube stops, and a cone at 45 degrees at least, so that it prints with nothing under it
    stop1, stop2 = (min(ri1, ro1 - w) - 1.2 if v.first_way == "outside" else ri1), (ri2 - 1.2 if v.second_way == "outside" else ri2)
    rise = max(abs(ro1 - ro2), abs(stop1 - stop2), 2.0) * 1.05 + v.neck
    z1, z2 = g, g + rise
    top = z2 + g
    outer, inner = [], []

    def end(ro, way, base, sign):
        """Outer points of an end, from its mouth to the cone."""
        if way != "barb":
            return [(ro if way == "outside" else ro - 0.5, base), (ro, base + sign * (0.01 if way == "outside" else 1.2))]
        pts, step = [(ro - 1.0, base)], g / 4
        for i in range(3):
            a = base + sign * step * (i + 0.95)
            pts += [(ro + 0.7, a), (ro - 0.5, a + sign * 1.25)]                     # 45 degrees: it prints with nothing under it
        return pts

    outer = [*end(ro1, v.first_way, 0, 1), (ro1 if v.first_way != "barb" else ro1 - 0.5, z1), (ro2 if v.second_way != "barb" else ro2 - 0.5, z2), *reversed(end(ro2, v.second_way, top, -1))]
    inner = [(ri2 + (0.6 if v.second_way == "outside" else 0), top), (ri2, top - 0.8)]
    inner += [(ri2, z2), (stop2, z2)] if v.second_way == "outside" else [(ri2, z2)]
    if v.first_way == "outside":                                         # the seat of the lower tube is a ceiling: it leans at 45 degrees
        inner += [(stop1, z1 + (ri1 - stop1)), (ri1, z1)]
    else:
        inner += [(ri1, z1)]
    inner += [(ri1, 0.8), (ri1 + (0.6 if v.first_way == "outside" else 0), 0)]
    k.body("main", turned(outer + inner), "Adaptador", "Adapter", down=(0, 0, -1) if ro1 >= ro2 or v.first_way == "outside" else (0, 0, 1))
    for d, way, base, sign in ((v.first, v.first_way, z1, -1), (v.second, v.second_way, z2, 1)):
        r_out, r_in = (d / 2, d / 2 - 1.6) if way == "outside" else (d / 2 + 1.6, d / 2)
        k.ghost(tube(r_out, max(0.5, r_in), g * 2, (0, 0, base if sign > 0 else base - 2 * g)))
    k.dim("first", (-v.first / 2, 0, 0), (v.first / 2, 0, 0), out=(0, 0, -1), gap=10, both=True, kind="diameter")
    k.dim("second", (-v.second / 2, 0, top), (v.second / 2, 0, top), out=(0, 0, 1), gap=10, both=True, kind="diameter")
    big = max(ro1, ro2)
    k.dim("grip", (ro1, 0, 0), (ro1, 0, z1), out=(1, 0, 0), gap=10 + big - ro1)
    k.dim("wall", (ri2, 0, top), (ro2, 0, top), out=(0, 0, 1), gap=20)
    if v.first_way != "barb":
        k.must_fit("first", "snug", (-ro1 - 1, ro1 + 1, -ro1 - 1, ro1 + 1, 0, 6), f"Boca de {v.first:g} mm".replace(".", ","), f"{v.first:g} mm end", "main")
    if v.second_way != "barb":
        k.must_fit("second", "snug", (-ro2 - 1, ro2 + 1, -ro2 - 1, ro2 + 1, top - 6, top), f"Boca de {v.second:g} mm".replace(".", ","), f"{v.second:g} mm end", "main")
