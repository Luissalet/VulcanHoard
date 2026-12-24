from vulcan import geometry


def test_a_text_stl_with_accents_in_another_encoding_is_read(tmp_path):
    path = tmp_path / "soporte.stl"
    path.write_bytes(
        b"solid soporte peque\xf1o\n facet normal 0 0 1\n  outer loop\n   vertex 0 0 0\n   vertex 10 0 0\n"
        b"   vertex 0 10 0\n  endloop\n endfacet\nendsolid soporte\n"
    )
    assert geometry.inspect_file(path).triangles == 1
