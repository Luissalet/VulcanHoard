import asyncio
import json
from copy import deepcopy

import pytest
from pydantic import ValidationError

from vulcan.studio.catalog import native_catalog
from vulcan.studio_native.gepetto.backend.relief_comparison import Comparison, compare


def report(**extra):
    return {"plan":"profile","ref":"reference","unit":"mm","delta":{"outer layer":0.2}, **extra}


def test_order_is_explicit_and_never_edited():
    before = report(unit="BU", estimated_mm_per_BU=4.0, delta={
        "outer layer":.05, "pupil":.06, "seam":.03, "collar":.08, "spot":.2, "bow":-.04})
    after = report(estimated_mm_per_BU=9.0, delta={
        "outer layer":.21, "pupil":-.1, "seam":0., "collar":.1, "bow":.2}, passed={"collar":False})
    untouched = deepcopy([before, after])
    result = compare(Comparison(before=before,after=after))
    assert [r["status"] for r in result["rows"]] == ["inverted","flat","missing","below_target","reference","kept"]
    assert result["rows"][0]["change_mm"] == pytest.approx(-.34)
    assert result["rows"][-1]["change_mm"] == pytest.approx(.01)
    assert result["rows"][2]["after_mm"] is None
    assert [before, after] == untouched


@pytest.mark.parametrize("changes", [{"plan":"another"},{"ref":"other"},{"ref":None}])
def test_unrelated_measurements_are_not_comparable(changes):
    with pytest.raises(ValueError,match="reference_mismatch"):
        compare(Comparison(before=report(),after=report(**changes)))


@pytest.mark.parametrize("changes", [{"unit":"BU"},{"unit":"linear"},{"estimated_mm_per_BU":0},
                                      {"delta":{"sample":True}},{"delta":{"sample":float("inf")}}])
def test_unsigned_map_color_or_invalid_input_is_not_distance(changes):
    with pytest.raises(ValidationError):
        Comparison(before=report(),after=report(**changes))


def test_gepetto_mcp_read_only(tmp_path):
    from vulcan.studio_native.gepetto.backend.external_mcp import make_server
    entry, = [e for e in native_catalog() if e["name"]=="gepetto_compare_relief"]
    assert entry["annotations"]["readOnlyHint"] and entry["rest"]["path"]=="/api/relief/compare"
    data = {"body":{"before":report(), "after":report(delta={"outer layer":-.1})}}
    server = make_server(tmp_path)
    output = asyncio.run(server.call_tool("compare_relief",data))
    result = output[1] if isinstance(output, tuple) else json.loads(output[0].text)
    assert result["counts"]["inverted"] == 1
