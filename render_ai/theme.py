"""Visual theme from DESIGN.md (navy-teal + bright green, pill buttons, 12px cards, underline tabs).

Colours, fonts and radii that Streamlit exposes are set in .streamlit/config.toml; this module adds what the
theme options cannot express. Pure strings, no Streamlit import, so the header markup is unit-tested offline.
"""
from __future__ import annotations

from html import escape

C = {
    "green": "#00ed64", "green_deep": "#00b545", "green_pressed": "#008c34", "green_dark": "#00684a",
    "green_soft": "#c3f0d2", "teal_deep": "#001e2b", "teal_mid": "#00684a", "ink": "#001e2b",
    "charcoal": "#1c2d38", "slate": "#3d4f5b", "steel": "#5c6c7a", "muted": "#a8b3bc", "canvas": "#ffffff",
    "surface": "#f9fbfa", "hairline": "#e1e5e8", "hairline_soft": "#eceff1", "hairline_strong": "#c1ccd6",
    "hairline_dark": "#1c2d38", "warn_bg": "#fff8e0", "warn_text": "#946f3f",
}

CSS = """<style>
:root {{--ink:{ink}; --green:{green}; --green-dark:{green_dark}}}
[data-testid="stMainBlockContainer"] {{padding-top: 1.25rem; padding-bottom: 2rem; max-width: 1280px}}
[data-testid="stSidebarUserContent"] {{padding-top: 0}}
[data-testid="stSidebarHeader"] {{height: 2.75rem; min-height: 2.75rem; margin-bottom: 0}}
h1, h2, h3, h4 {{color: {ink}; letter-spacing: -.3px}}
h1 {{font-size: 1.7rem !important; padding: 0 0 .25rem 0 !important}}
h4 {{font-size: 1rem !important; font-weight: 600 !important; padding: .35rem 0 0 0 !important}}

/* buttons: pills; primary = bright green with navy label (button-primary) */
button[data-testid^="stBaseButton"] {{font-weight: 600; padding: 0 1rem}}
button[data-testid^="stBaseButton-primary"], [data-testid="stPopoverButton"][kind="primary"] {{color: {ink} !important; background: {green}; border-color: {green} !important}}
button[data-testid^="stBaseButton-primary"]:hover, [data-testid="stPopoverButton"][kind="primary"]:hover {{background: {green_deep} !important; border-color: {green_deep} !important}}
button[data-testid^="stBaseButton-primary"]:active, [data-testid="stPopoverButton"][kind="primary"]:active {{background: {green_pressed} !important}}
button[data-testid^="stBaseButton-primary"] p, [data-testid="stPopoverButton"][kind="primary"] p {{color: {ink} !important}}
button[data-testid^="stBaseButton"]:disabled, [data-testid="stPopoverButton"]:disabled {{background: {hairline} !important; color: {steel} !important;
    border-color: {hairline} !important}}
button[data-testid^="stBaseButton"]:disabled p {{color: {steel} !important}}
[data-testid="stMain"] button[data-testid^="stBaseButton-secondary"],
[data-testid="stMain"] [data-testid="stPopoverButton"]:not([kind="primary"]) {{background: transparent; border-color: {hairline_strong}}}

/* inputs: white, 1px strong hairline, 2px green-dark when focused (text-input) */
[data-testid="stMain"] [data-testid$="RootElement"], [data-testid="stMain"] [data-baseweb="select"] > div,
[data-testid="stMain"] [data-baseweb="textarea"], [data-testid="stMain"] [data-baseweb="input"] {{
    background: {canvas} !important; border-color: {hairline_strong}}}
[data-testid="stMain"] [data-testid$="RootElement"]:focus-within, [data-baseweb="textarea"]:focus-within,
[data-baseweb="input"]:focus-within {{border-color: {green_dark} !important; box-shadow: 0 0 0 1px {green_dark}}}

/* tabs: underline style, active = green-dark (segmented-tab) */
[data-testid="stTabs"] [role="tablist"] {{gap: .25rem; border-bottom: 1px solid {hairline}}}
[data-testid="stTabs"] [role="tab"] {{padding: .45rem .9rem !important; color: {steel}}}
[data-testid="stTabs"] [role="tab"] p {{color: {steel}; font-weight: 500; font-size: .9rem}}
[data-testid="stTabs"] [role="tab"][aria-selected="true"], [data-testid="stTabs"] [role="tab"][aria-selected="true"] p {{
    color: {green_dark} !important; font-weight: 600}}
[data-testid="stTabs"] .react-aria-SelectionIndicator, [data-testid="stTabs"] [data-baseweb="tab-highlight"] {{
    background: {green_dark} !important; height: 2px}}

/* sliders/checkbox values: no bright-green text (green is for CTAs only) */
[data-testid="stSliderThumbValue"], [data-testid="stSliderTickBarMin"] {{color: {green_dark} !important}}

/* cards: white, 1px hairline, 12px corners, flat (card-base) */
[data-testid="stMain"] [data-testid="stVerticalBlock"][class*="border"],
[data-testid="stMain"] [data-testid="stVerticalBlockBorderWrapper"] {{border-radius: 12px; border-color: {hairline};
    background: {canvas}}}
[data-testid="stExpander"] details {{border-radius: 12px; border-color: {hairline}}}
[data-testid="stExpander"] summary p {{font-weight: 600}}
[data-testid="stPopoverBody"] {{border-radius: 12px; box-shadow: rgba(0,30,43,.16) 0 16px 48px -8px}}
[data-testid="stImage"] img {{border-radius: 8px}}
[data-testid="stAlert"] > div {{border-radius: 12px}}

/* sidebar: dark navy-teal band */
[data-testid="stSidebar"] {{border-right: 1px solid {hairline_dark}}}
[data-testid="stSidebar"] h1 {{color: #fff; font-size: 1.25rem !important}}
[data-testid="stSidebar"] button[data-testid^="stBaseButton-secondary"],
[data-testid="stSidebar"] [data-testid="stPopoverButton"] {{background: transparent; color: #fff;
    border: 1px solid {hairline_dark}}}

/* project header band (hero-band-dark, compact) */
.rai-band {{background: {teal_deep}; color: #fff; border-radius: 12px; padding: 1rem 1.5rem;
    display: flex; align-items: center; gap: 1rem; margin-bottom: .25rem;
    background-image: radial-gradient(circle at 100% 0, rgba(0,237,100,.14), transparent 45%)}}
.rai-band .main {{flex: 1; min-width: 0}}
.rai-eyebrow {{font-size: 11px; font-weight: 600; letter-spacing: 1px; text-transform: uppercase; color: {green}}}
.rai-title {{font-size: 1.6rem; font-weight: 500; letter-spacing: -.5px; line-height: 1.2; margin: .1rem 0;
    white-space: nowrap; overflow: hidden; text-overflow: ellipsis}}
.rai-next {{font-size: 14px; color: {muted}}}
.rai-next b {{color: #fff; font-weight: 500}}
.rai-pill {{display: inline-block; border-radius: 9999px; padding: 4px 10px; font-size: 12px; font-weight: 600;
    white-space: nowrap}}
.rai-pill.live {{background: {teal_mid}; color: {green}}}
.rai-pill.off {{background: {warn_bg}; color: {warn_text}}}
.rai-pill.ok {{background: {green_soft}; color: {green_dark}}}
</style>""".format(**C)


def header_band(project: str, design_code: str, design_n: int, live: bool, next_hint: str | None,
                next_tab: str | None) -> str:
    """Compact dark band at the top of the page: project name, design version, next step, API mode."""
    mode = ('<span class="rai-pill live">● LIVE</span>' if live
            else '<span class="rai-pill off">● OFFLINE</span>')
    if next_hint:
        nxt = f'Tiếp theo: <b>{escape(next_hint)}</b>' + (f' · {escape(next_tab)}' if next_tab else "")
    else:
        nxt = '<span class="rai-pill ok">✓ Đã xuất bộ ảnh</span>'
    return (f'<div class="rai-band"><div class="main">'
            f'<div class="rai-eyebrow">Thiết kế {escape(design_code)} · #{design_n}</div>'
            f'<div class="rai-title">{escape(project)}</div>'
            f'<div class="rai-next">{nxt}</div></div>{mode}</div>')
