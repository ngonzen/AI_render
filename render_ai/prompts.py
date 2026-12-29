"""Prompt builders. Every image is named by role and position so the model knows what each one is."""
from __future__ import annotations

import json

from .styles import guide


def role_list(roles: list[tuple[str, str]]) -> str:
    return "\n".join(f"Image {i + 1}: {desc}" for i, (_, desc) in enumerate(roles))


def concept_prompt(brief: dict, direction: dict, roles: list[tuple[str, str]], instruction: str | None = None) -> str:
    parts = [
        "Create ONE architectural concept image (presentation quality).",
        f"Direction: {direction.get('name')} - {direction.get('intent')}",
        f"Palette: {', '.join(direction.get('palette', []))}",
        f"Materials: {json.dumps(direction.get('materials', []), ensure_ascii=False)}",
        f"Lighting: {direction.get('lighting')}",
        f"Brief: {json.dumps(brief, ensure_ascii=False)}",
        "Hard constraints that must stay unchanged: " + "; ".join(brief.get("must_keep", []) or ["none given"]),
    ]
    preset = guide(str(brief.get("style", "")))
    if preset:
        parts.append(f"Style guide: {preset}")
    if roles:
        parts.append("Input images, in order:\n" + role_list(roles))
        parts.append("Keep the perspective and geometry of the line drawing (Image 1) exactly.")
    if instruction:
        parts.append(f"Edit instruction: {instruction}")
    return "\n".join(parts)


def render_prompt(view_name: str, roles: list[tuple[str, str]], direction: dict, regions: list[dict],
                  materials: dict | None) -> str:
    reg = [f"{r['code']} {r['name']}: {r.get('material') or ''} {r.get('color') or ''} {r.get('finish') or ''} "
           f"({r['visibility']})".strip() for r in regions]
    return "\n".join([
        f"Render the view '{view_name}' from the SketchUp line drawing with the approved materials.",
        "Input images, in order:\n" + role_list(roles),
        "GEOMETRY RULE: Image 1 fixes camera, perspective and every edge position. Do not move, add or "
        "remove any geometry. Do not crop or change the frame.",
        "STYLE RULE: use the concept image for palette, materials and mood only, never for geometry.",
        "MATERIAL RULE: use close-up samples for the surfaces they are labelled with.",
        "Surfaces visible in this view:\n" + "\n".join(reg),
        f"Approved direction: {direction.get('name')}; lighting: {direction.get('lighting')}",
        f"Material table: {json.dumps(materials or {}, ensure_ascii=False)}",
    ])


def post_prompt(view_name: str, light: dict, roles: list[tuple[str, str]]) -> str:
    return "\n".join([
        f"Post-process the approved render of view '{view_name}'.",
        "Input images, in order:\n" + role_list(roles),
        f"Lighting group settings (apply identically across the group): {json.dumps(light, ensure_ascii=False)}",
        "Change only light, warmth, time of day and atmosphere. Keep every edge, material and object at the "
        "same pixel position; keep the frame unchanged.",
    ])


def edit_prompt(view_name: str, instruction: str, region: dict | None) -> str:
    parts = [f"Edit the finished render of view '{view_name}' (Image 1).", f"Change requested: {instruction}"]
    if region:
        parts.append(f"Apply it only to the surface {region['code']} {region['name']}.")
    parts.append("Change nothing else: keep camera, perspective, frame, lighting and every other object and "
                 "material exactly as they are.")
    return "\n".join(parts)
