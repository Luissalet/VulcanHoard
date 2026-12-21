"""Compare signed offsets from corresponding probes without editing a project."""
from math import isfinite
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator


class Measurement(BaseModel):
    # Reports can contain dense samples too. Only use the declared relations.
    model_config = ConfigDict(strict=True, allow_inf_nan=False)
    plan: str = Field(min_length=1)
    ref: str | None = None
    unit: Literal["mm", "BU"]
    estimated_mm_per_BU: float | None = Field(default=None, gt=0)
    delta: dict[str, float | None]
    passed: dict[str, bool] = Field(default_factory=dict)

    @model_validator(mode="after")
    def check_scale(self):
        if self.unit == "BU" and self.estimated_mm_per_BU is None:
            raise ValueError("A physical scale is required for Blender units")
        if not self.plan.strip() or any(not key.strip() for key in self.delta):
            raise ValueError("Missing plan or relationship name")
        return self

    def millimeters(self, key):
        value = self.delta.get(key)
        if value is None:
            return None
        result = value if self.unit == "mm" else value * self.estimated_mm_per_BU
        if not isfinite(result):
            raise ValueError("Non-finite measurement")
        return result


class Comparison(BaseModel):
    before: Measurement
    after: Measurement


def compare(pair: Comparison):
    a, b = pair.before, pair.after
    if a.plan != b.plan or a.ref != b.ref:
        raise ValueError("reference_mismatch")
    rows = []
    priority = ("inverted", "flat", "missing", "below_target", "reference", "kept")
    counts = dict.fromkeys(priority, 0)
    for name in dict.fromkeys([*a.delta, *b.delta, *a.passed, *b.passed]):
        start, end = a.millimeters(name), b.millimeters(name)
        change = None
        if start is not None and end is not None:
            change = end - start
            if not isfinite(change):
                raise ValueError("Non-finite change")
        if end is None or start is None:
            state = "missing"
        elif end < 0:
            state = "inverted"
        elif end == 0:
            state = "flat"
        elif b.passed.get(name) is False:
            state = "below_target"
        elif start <= 0 or a.passed.get(name) is False:
            state = "reference"
        else:
            state = "kept"
        counts[state] += 1
        rows.append(dict(name=name, before_mm=start, after_mm=end, change_mm=change,
                         status=state, before_passed=a.passed.get(name), after_passed=b.passed.get(name)))
    if not rows:
        raise ValueError("empty_report")
    rows.sort(key=lambda row: priority.index(row["status"]))
    return dict(plan=a.plan, counts=counts, rows=rows)
