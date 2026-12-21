# Comparing relief measurements

In a project, open **Check in Figure Tools → Compare relief in mm**. Select a reference JSON and a result JSON. The inspector shows the signed heights, the change in millimeters and the relationships to review. It reads the measurements only. The project, texture maps and mesh remain unchanged.

Measure the same locations on aligned meshes with the same reference surface. Name each relationship in the intended order. A positive value means the first landmark is raised above the second. An artist can intentionally specify a raised rim above a recessed feature. Color brightness has no role in this comparison.

Use `POST /api/relief/compare` in the figure module or pass the same object as the `body` argument to `gepetto_compare_relief`. The external preparation server offers `compare_relief`.

```json
{
  "before": {"plan":"portrait","ref":"base-v1","unit":"BU","estimated_mm_per_BU":4,"delta":{"rim above glass":0.07}},
  "after": {"plan":"portrait","ref":"base-v1","unit":"mm","delta":{"rim above glass":0.23},"passed":{"rim above glass":true}}
}
```

The two reports must identify the same plan. If either includes a reference identifier, both must include the same one. When both omit it, only the plan identifier is checked. Provide a reference identifier to distinguish measurements made against different original surfaces. For reports expressed in Blender units, include the positive physical scale. Omit an unavailable measurement or use null. An optional `passed` flag communicates the original measurement tool's acceptance test for each pair. A measured inversion or flat feature takes priority over that flag. Without a physical target, a positive reading only establishes layer order. The inspector compares the supplied measurements and cannot verify probe placement or print quality.
