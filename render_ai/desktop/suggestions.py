"""Common choices offered in the Brief fields. Pure data (no Qt) so it is unit-tested.

Every field is still free text: the user can pick a suggestion or type anything. `append` fields hold a
comma-separated list (picking adds to it); the others hold one value (picking replaces it)."""
from __future__ import annotations

from ..i18n import tr

# field key -> (mode, [(label, value)]). A plain string means label == value.
BRIEF: dict[str, tuple[str, list]] = {
    "building_type": ("replace", [
        "tiệm bánh mì", "quán cà phê", "nhà hàng", "cửa hàng thời trang", "showroom", "văn phòng", "căn hộ",
        "nhà phố", "biệt thự", "khách sạn", "spa", "phòng khám", "trường học"]),
    "space": ("replace", [
        "mặt tiền", "phòng khách", "phòng ngủ", "bếp", "phòng ăn", "phòng tắm", "sảnh", "quầy bar",
        "khu bán hàng", "sân vườn", "ban công", "hành lang"]),
    "style": ("replace", [
        "hiện đại", "tối giản", "Scandinavian", "Japandi", "Indochine", "tân cổ điển", "công nghiệp nhẹ",
        "ấm, công nghiệp nhẹ", "wabi-sabi", "nhiệt đới", "đương đại sang trọng", "rustic"]),
    "lighting": ("replace", [
        "nắng sáng", "nắng chiều", "hoàng hôn", "ban đêm", "trời nhiều mây", "ánh sáng dịu", "đèn vàng ấm",
        "ánh sáng tự nhiên"]),
    "budget": ("replace", ["tiết kiệm", "trung bình", "khá", "cao cấp", "không bắt buộc"]),
    "brand_colors": ("append", [
        ("Trắng #ffffff", "#ffffff"), ("Đen #111111", "#111111"), ("Be #f5f0e6", "#f5f0e6"),
        ("Xám #9aa0a6", "#9aa0a6"), ("Đỏ #c0392b", "#c0392b"), ("Cam #e67e22", "#e67e22"),
        ("Vàng #f1c40f", "#f1c40f"), ("Xanh lá #3f8f33", "#3f8f33"), ("Xanh dương #2e6fd9", "#2e6fd9"),
        ("Nâu gỗ #8d6e63", "#8d6e63"), ("Tím #5b4cdb", "#5b4cdb")]),
    "materials": ("append", [
        "gỗ sồi", "gỗ óc chó", "gỗ tần bì", "thép sơn đỏ", "thép đen", "inox", "kính", "bê tông trần",
        "gạch thẻ", "gạch men", "đá marble", "đá granite", "vữa trắng", "sơn trắng", "vải", "da", "mây tre"]),
}
# multi-line field: picking appends a new line
MUST_KEEP = ["mép quầy", "khung kết cấu", "tường chính", "cửa chính", "cửa sổ", "bảng hiệu", "cầu thang",
             "trần", "sàn", "bồn rửa", "đồ nội thất cố định"]


def must_keep() -> list[str]:
    return [tr(x) for x in MUST_KEEP]


def items(key: str) -> list[tuple[str, str]]:
    """[(label, value)] for a brief field."""
    return [(tr(x), tr(x)) if isinstance(x, str) else (tr(x[0]), x[1]) for x in BRIEF[key][1]]


def mode(key: str) -> str:
    return BRIEF[key][0]


def apply(mode_: str, current: str, value: str) -> str:
    """Text of the field after picking `value`: replaces, or appends to the comma list (no duplicates)."""
    if mode_ != "append":
        return value
    parts = [p.strip() for p in current.split(",") if p.strip()]
    if value not in parts:
        parts.append(value)
    return ", ".join(parts)


def apply_line(current: str, value: str) -> str:
    """Multi-line field: add `value` as a new line unless it is already there."""
    lines = [x.strip() for x in current.splitlines() if x.strip()]
    if value not in lines:
        lines.append(value)
    return "\n".join(lines)
