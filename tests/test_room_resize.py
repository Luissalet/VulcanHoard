"""Partition adjustments keep a stable correspondence between preview and GLB."""
import io

import pytest
import trimesh

from vulcan import room_sketch as room
from vulcan.agent_tools import call_tool
from vulcan.room_resize import ResizeArgs, resize


def apartment(**overrides):
    return room.RoomPlan.model_validate({
        'outline': [[1, -1], [9, -1], [9, 4], [1, 4]],
        'partitions': [{'start': [5, -1], 'end': [5, 4],
                        'openings': [{'offset': .4, 'width': .9, 'kind': 'door'}]}],
        'spaces': [{'name': 'West', 'center': [2, 1], 'floor_material': 'tile'},
                   {'name': 'East', 'center': [5.1, 3], 'floor_material': 'oak'}],
        **overrides,
    })


def move(plan, offset=4.5):
    return resize(ResizeArgs(plan=plan, partition=0, offset_m=offset))


def test_resize_preview_preserves_original_and_moves_labels_with_their_floors():
    plan = apartment()
    original = plan.model_dump()
    result = move(plan)
    assert plan.model_dump() == original
    assert result['axis'] == 'x' and result['previous_offset_m'] == 4
    changed = room.RoomPlan.model_validate(result['plan'])
    assert changed.partitions[0].start == (5.5, -1)
    assert changed.partitions[0].openings == plan.partitions[0].openings
    assert changed.spaces[1].center[0] > 5.5
    assert [(r['name'], r['before_m2'], r['after_m2'], r['delta_m2']) for r in result['rooms']] == [
        ('West', 20, 22.5, 2.5), ('East', 20, 17.5, -2.5)]
    scene, report = room.room_scene(changed)
    assert [r['area_m2'] for r in report['rooms']] == [22.5, 17.5]
    assert report['connections'] == [{'partition': 0, 'rooms': [0, 1], 'width_m': .9}]
    assert scene.geometry['floor-1'].visual.material.name == 'oak'


@pytest.mark.parametrize('wall,expected', [
    ({'start': [5, 1], 'end': [9, 1]}, .5),
    ({'start': [5, 1], 'end': [1, 1]}, 1.5),
    ({'start': [9, 1], 'end': [5, 1]}, 1),
])
def test_perpendicular_junction_and_door_keep_world_position(wall, expected):
    result = move(apartment(spaces=[], partitions=[
        {'start': [5, -1], 'end': [5, 4]},
        {**wall, 'openings': [{'offset': 1, 'width': .9}]},
    ]))
    assert result['adjusted_partitions'] == [1]
    other = result['plan']['partitions'][1]
    assert [5.5, 1] in (other['start'], other['end'])
    assert other['openings'][0]['offset'] == expected
    assert len(result['rooms']) == 3
    assert sum(r['delta_m2'] for r in result['rooms']) == pytest.approx(0)


def test_horizontal_reversed_partition_and_unchanged_room():
    plan = apartment(spaces=[], partitions=[
        {'start': [6, 1], 'end': [1, 1]}, {'start': [6, -1], 'end': [6, 4]}])
    result = move(plan, 3)
    assert result['axis'] == 'y' and result['previous_offset_m'] == 2
    assert result['plan']['partitions'][0]['end'] == [1, 2]
    assert [r['delta_m2'] for r in result['rooms']] == [5, -5, 0]


def test_preview_matches_regions_even_when_centroid_order_changes():
    plan = apartment(partitions=[
        {'start': [4, -1], 'end': [4, 1]},
        {'start': [1, 1], 'end': [9, 1]},
        {'start': [1, 2], 'end': [9, 2]},
        {'start': [5, 2], 'end': [5, 4]}],
        spaces=[{'name': 'West', 'center': [2, 0]}, {'name': 'East', 'center': [5, 0]}])
    changes = move(plan, 5)['rooms']
    west = next(r for r in changes if r['name'] == 'West')
    east = next(r for r in changes if r['name'] == 'East')
    assert (west['before_index'], west['after_index'], west['delta_m2']) == (0, 1, 4)
    assert (east['before_index'], east['after_index'], east['delta_m2']) == (3, 4, -4)


@pytest.mark.parametrize('changes,offset', [
    ({}, 4),
    ({}, 8.5),
    ({}, 7.99),
    ({'openings': [{'wall': 0, 'offset': 4.3, 'width': .9}]}, 6),
    ({'openings': [{'wall': 2, 'offset': 2.55, 'width': .9}]}, 4.5),
    ({'blocks': [{'name': 'Chair', 'center': [6, 2], 'size': [1, .6, .9]}]}, 4.5),
    ({'blocks': [{'name': 'Chair', 'center': [6, 2], 'size': [1, .6, .9]}]}, 6),
    ({'spaces': [], 'partitions': [{'start': [5, -1], 'end': [6, 4]}]}, 4.5),
    ({'spaces': [], 'partitions': [{'start': [5, -1], 'end': [5, 4]},
      {'start': [6, -1], 'end': [6, 4]}]}, 6),
    ({'spaces': [], 'partitions': [{'start': [5, -1], 'end': [5, 4]},
      {'start': [5, 2], 'end': [9, 2], 'openings': [{'offset': .5, 'width': .9}]}]}, 5.5),
])
def test_invalid_move_cannot_change_input(changes, offset):
    plan = apartment(**changes)
    before = plan.model_dump()
    with pytest.raises(ValueError):
        move(plan, offset)
    assert plan.model_dump() == before


def test_rest_and_native_preview_then_build_new_model(client):
    original = client.post('/api/rooms/build', json={'plan': apartment().model_dump()}).json()
    glb = client.get(original['downloads']['glb']).content
    payload = {'plan': original['plan'], 'partition': 0, 'offset_m': 4.5}
    response = client.post('/api/rooms/resize', json=payload)
    assert response.status_code == 200
    preview = call_tool(client.services, 'room_resize', payload, cap=False)
    assert preview == response.json()
    assert client.post('/api/rooms/resize', json={**payload, 'partition': 5}).status_code == 400
    built = client.post('/api/rooms/build', json={'plan': preview['plan']}).json()
    assert built['id'] != original['id']
    assert client.get(original['downloads']['glb']).content == glb
    assert client.get(original['downloads']['plan']).json() == original['plan']
    new_glb = client.get(built['downloads']['glb']).content
    scene = trimesh.load(io.BytesIO(new_glb), file_type='glb', force='scene')
    assert abs(scene.geometry['floor-0'].volume) == pytest.approx(22.5 * .08)
    assert abs(scene.geometry['floor-1'].volume) == pytest.approx(17.5 * .08)
    assert 'opening-4-0-leaf' in scene.geometry
