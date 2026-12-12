"""Read-only correction of a partition dimension on a measured plan."""
from __future__ import annotations

from pydantic import BaseModel, ConfigDict, Field

from .room_sketch import Number, RoomPlan, room_zones

EPS = 1e-8


class ResizeArgs(BaseModel):
    model_config = ConfigDict(extra='forbid')
    plan: RoomPlan
    partition: int = Field(ge=0, description='Zero-based partition index.')
    offset_m: Number = Field(gt=0, description='New centerline distance from min X (vertical) or min Y (horizontal).')


def _match_rooms(original, proposed, strip):
    """Match by a stationary interior point. Centroid sorting can change after a move."""
    from shapely.geometry import Point

    before, after = room_zones(original), room_zones(proposed)
    available = set(range(len(after)))
    changes = []
    for i, zone in enumerate(before):
        fixed = zone.difference(strip)
        if fixed.area < EPS:
            raise ValueError('La cota eliminaría una estancia.')
        anchor = fixed.representative_point()
        j = next((k for k in available if after[k].contains(anchor)), None)
        if j is None:
            raise ValueError('La cota cambia la distribución de las estancias.')
        available.remove(j)
        label = next((k for k, s in enumerate(original.spaces) if zone.contains(Point(s.center))), None)
        if label is not None and not after[j].contains(Point(original.spaces[label].center)):
            proposed.spaces[label].center = after[j].representative_point().coords[0]
        changes.append({
            'before_index': i, 'after_index': j,
            'name': original.spaces[label].name if label is not None else f'Estancia {i + 1}',
            'before_m2': round(zone.area, 4), 'after_m2': round(after[j].area, 4),
            'delta_m2': round(after[j].area - zone.area, 4),
        })
    if available:
        raise ValueError('La cota dividiría una estancia.')
    return changes


def resize(args: ResizeArgs):
    from shapely.geometry import LineString, Point, Polygon

    original = args.plan
    if args.partition >= len(original.partitions):
        raise ValueError('El tabique seleccionado no existe.')
    selected = original.partitions[args.partition]
    axis = next((i for i in (0, 1) if abs(selected.start[i] - selected.end[i]) < EPS), None)
    if axis is None:
        raise ValueError('Elige un tabique vertical u horizontal. Los oblicuos se editan por sus extremos.')
    origin = min(point[axis] for point in original.outline)
    target = origin + args.offset_m
    delta = target - selected.start[axis]
    if abs(delta) < EPS:
        raise ValueError('Introduce una cota distinta de la actual.')

    def shifted(point):
        return (target, point[1]) if axis == 0 else (point[0], target)

    proposed = original.model_copy(deep=True)
    moved = proposed.partitions[args.partition]
    moved.start, moved.end = shifted(selected.start), shifted(selected.end)
    old_line = LineString([selected.start, selected.end])
    strip = Polygon([selected.start, selected.end, moved.end, moved.start])
    if not Polygon(original.outline).buffer(EPS).covers(strip):
        raise ValueError('La cota sale del perímetro de la planta.')
    swept_wall = strip.buffer(original.thickness / 2 - EPS)
    for block in original.blocks:
        if swept_wall.intersection(block.footprint()).area > EPS:
            raise ValueError(f'El tabique atravesaría el mueble «{block.name}».')

    def check_wall(start, end, gaps, name):
        wall = LineString([start, end])
        if wall.distance(strip) >= original.thickness - EPS:
            return
        if abs(start[1-axis] - end[1-axis]) > EPS:
            raise ValueError(f'La cota invade otra pared o una unión oblicua ({name}).')
        # Never pass another junction or leave a wall narrower than its thickness.
        for point in (start, end):
            if old_line.distance(Point(point)) >= EPS and strip.distance(Point(point)) < original.thickness - EPS:
                raise ValueError(f'La cota alcanza un extremo de {name}.')
        for gap in gaps:
            opening = LineString([wall.interpolate(gap.offset), wall.interpolate(gap.offset + gap.width)])
            if strip.distance(opening) < original.thickness / 2 - EPS:
                raise ValueError(f'El tabique atravesaría una puerta o ventana de {name}.')

    for i, start in enumerate(original.outline):
        check_wall(start, original.outline[(i + 1) % len(original.outline)],
                   [o for o in original.openings if o.wall == i], f'P{i + 1}')
    adjusted = []
    for i, part in enumerate(proposed.partitions):
        if i == args.partition:
            continue
        check_wall(part.start, part.end, part.openings, f'T{i + 1}')
        if old_line.distance(Point(part.start)) < EPS:
            # Offsets are measured from start. Keep the actual openings stationary.
            direction = 1 if part.end[axis] > part.start[axis] else -1
            for gap in part.openings:
                gap.offset -= direction * delta
            part.start = shifted(part.start)
            adjusted.append(i)
        elif old_line.distance(Point(part.end)) < EPS:
            part.end = shifted(part.end)
            adjusted.append(i)

    changes = _match_rooms(original, proposed, strip)
    validated = RoomPlan.model_validate(proposed.model_dump())
    return {
        'ok': True, 'partition': args.partition, 'axis': 'xy'[axis],
        'previous_offset_m': selected.start[axis] - origin, 'offset_m': args.offset_m,
        'adjusted_partitions': adjusted, 'rooms': changes, 'plan': validated.model_dump(mode='json'),
    }
