"""Flat SVG drawings as the outlines the silhouette engine extrudes."""
import math

import pytest

from vulcan.studio_native.plato.silhouettes.artwork import drawing, outline_svg
from vulcan.studio_native.plato.silhouettes.vector import parse_vector, vector_to_polygons

HEAD = '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 100 100">'


def area(body, head=HEAD):
    return drawing(head + body + "</svg>")[0].area


def test_basic_shapes_and_arcs_have_their_area():
    assert area('<circle cx="50" cy="50" r="20" fill="#d33"/>') == pytest.approx(math.pi * 400, rel=0.01)
    assert area('<path d="M30 50 a20 20 0 1 0 40 0 a20 20 0 1 0 -40 0 Z"/>') == pytest.approx(math.pi * 400, rel=0.01)
    assert area('<rect x="10" y="10" width="40" height="20" rx="5"/>') == pytest.approx(800 - (4 - math.pi) * 25, rel=0.01)
    assert area('<polygon points="0,0 40,0 0,40"/>') == pytest.approx(800, rel=0.001)


def test_white_takes_material_away_and_strokes_are_bands():
    assert area('<rect width="100" height="100" fill="white"/><circle cx="50" cy="50" r="30"/><circle cx="50" cy="50" r="10" fill="#fff"/>') \
        == pytest.approx(math.pi * 800, rel=0.01)
    assert area('<line x1="10" y1="50" x2="60" y2="50" stroke="navy" stroke-width="6"/>') == pytest.approx(300, rel=0.001)
    assert area('<style>.a{fill:none;stroke:#222;stroke-width:4}</style><g transform="scale(.5)"><path class="a" d="M20 20H120"/></g>') == pytest.approx(100, rel=0.001)


def test_the_outline_goes_through_the_engine_and_a_drawing_without_shapes_is_refused():
    svg = outline_svg('<svg xmlns="http://www.w3.org/2000/svg" width="40mm" height="40mm"><circle cx="20" cy="20" r="15" fill="red"/><circle cx="20" cy="20" r="5" fill="white"/></svg>')
    polygons = vector_to_polygons(parse_vector(svg))
    assert len(polygons) == 1 and len(polygons[0].interiors) == 1
    with pytest.raises(ValueError):
        outline_svg(HEAD + "<text>hola</text></svg>")
