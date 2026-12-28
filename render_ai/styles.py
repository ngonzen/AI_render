"""Style presets offered in the Brief. The name is what the user sees; the guide is added to the concept prompt."""
from __future__ import annotations

from .i18n import EN

PRESETS: dict[str, str] = {
    "hiện đại": "contemporary: clean lines, large glazing, neutral base with one accent, concealed lighting",
    "tối giản": "minimalist: very few materials, flush surfaces, generous empty space, soft diffuse light",
    "Scandinavian": "Scandinavian: pale timber, white walls, wool and linen, bright natural light",
    "Japandi": "Japandi: low furniture, oak and ash, paper and linen, muted earthy tones, calm",
    "Indochine": "Indochine: dark timber, rattan, patterned cement tiles, shutters, ochre and green, ceiling fans",
    "tân cổ điển": "neoclassical: symmetry, wall mouldings, marble, brass details, cream palette",
    "công nghiệp nhẹ": "light industrial: exposed concrete and brick, black steel, warm timber accents",
    "ấm, công nghiệp nhẹ": "warm light industrial: brick, black steel, plenty of warm wood and warm bulbs",
    "wabi-sabi": "wabi-sabi: lime plaster, rough stone, aged wood, irregular handmade objects, soft shadows",
    "nhiệt đới": "tropical: greenery, natural timber, breeze blocks, open to outdoors, dappled sunlight",
    "đương đại sang trọng": "contemporary luxury: veined stone, walnut, bronze metal, layered warm lighting",
    "rustic": "rustic: reclaimed wood, stone, terracotta, hand-finished textures",
    "Địa Trung Hải": "Mediterranean: white lime walls, arches, terracotta floors, blue accents, strong sun",
    "vintage retro": "retro: mid-century furniture, terrazzo, mustard and teal, rounded shapes",
    "cổ điển": "classic European: rich timber panelling, columns, cornices, deep colours, chandeliers",
}


def guide(style: str) -> str | None:
    """Prompt text of a preset, matched by its Vietnamese or English name (any letter case)."""
    wanted = style.strip().casefold()
    for name, text in PRESETS.items():
        if wanted in (name.casefold(), EN.get(name, name).casefold()):
            return text
    return None
