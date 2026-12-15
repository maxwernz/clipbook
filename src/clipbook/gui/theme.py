"""Central design tokens for Clipbook's GUI.

Every color, spacing step, corner radius, control height, and typography size
lives here so all views and future additions stay visually consistent.
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Theme:
    # Surfaces
    bg_canvas: str = "#f8f9fb"       # main workspace canvas behind cards/panels
    bg_sidebar: str = "#f6f7f9"      # left navigation rail (subtle contrast to white)
    bg_surface: str = "#ffffff"      # top bar, panels, cards, inputs, popups
    bg_subtle: str = "#f2f4f7"       # inset cards, pill tracks, table headers
    bg_hover: str = "#edf0f5"        # subtle neutral hover fill
    bg_active: str = "#e4e9f0"       # pressed neutral fill
    bg_selected: str = "#e8f1fa"     # selected item tint

    # Borders
    border: str = "#e6e9ef"          # hairline dividers, panel & card borders
    border_strong: str = "#d0d7e2"   # inputs and secondary buttons
    border_hover: str = "#b9c3d2"    # hovered inputs/buttons
    border_selected: str = "#b8d2ee" # selected item border

    # Text & monochrome icons
    text: str = "#181c24"            # primary body & headings
    text_secondary: str = "#475166"  # secondary labels & default icons
    muted: str = "#6c7587"           # captions, subtitles, hints
    text_subtle: str = "#949dad"     # placeholders, disabled, low-emphasis icons
    text_on_accent: str = "#ffffff"  # text/icons on primary accent fill

    # Brand accent (Profil-Clip blue)
    accent: str = "#0160b2"
    accent_hover: str = "#014e92"
    accent_pressed: str = "#013f77"
    accent_soft: str = "#eaf3fc"
    accent_disabled: str = "#a6c1de"
    accent_banner_link: str = "#dbe9f7"

    # Semantic status
    ok: str = "#1a7f4b"
    ok_soft: str = "#f2faf5"
    ok_border: str = "#bde0cb"
    warn: str = "#9a5800"
    warn_soft: str = "#fdf4e7"
    warn_border: str = "#f0d3a8"
    error: str = "#b42318"
    error_soft: str = "#fef3f2"
    error_border: str = "#f3c5c1"

    # Diff syntax highlighting (RevisionDialog)
    diff_add_bg: str = "#ecfdf3"
    diff_add_fg: str = "#067647"
    diff_del_bg: str = "#fef3f2"
    diff_del_fg: str = "#b42318"
    diff_hunk_fg: str = "#0160b2"

    # Scrollbars & chrome
    scrollbar: str = "#cdd4df"
    scrollbar_hover: str = "#aeb8c7"
    tooltip_bg: str = "#181c24"
    tooltip_fg: str = "#ffffff"
    shadow: str = "#181c24"

    # Spacing scale (px)
    space_xs: int = 4
    space_sm: int = 8
    space_md: int = 12
    space_lg: int = 16
    space_xl: int = 24

    # Corner radii (px)
    radius_sm: int = 6
    radius_md: int = 8
    radius_lg: int = 10
    radius_xl: int = 12
    radius_pill: int = 999

    # Typography sizes (px)
    font_display: int = 20
    font_title: int = 18
    font_heading: int = 15
    font_subheading: int = 14
    font_body: int = 13
    font_caption: int = 12
    font_overline: int = 11

    # Motion
    view_transition_ms: int = 145
    sidebar_transition_ms: int = 220

    # Layout & control metrics (px)
    topbar_height: int = 40
    header_padding: int = 14
    panel_splitter_hit_width: int = 12
    panel_splitter_grip_length: int = 32
    panel_splitter_grip_width: int = 3
    sidebar_default_width: int = 264
    sidebar_min_width: int = 212
    release_notes_width: int = 600
    release_notes_height: int = 420
    btn_height_sm: int = 28
    btn_height_md: int = 32
    btn_height_lg: int = 36
    input_height: int = 32
    input_height_sm: int = 28
    mac_traffic_light_inset: int = 76


THEME = Theme()

# Convenience aliases used throughout the GUI
ACCENT = THEME.accent
ACCENT_HOVER = THEME.accent_hover
ACCENT_SOFT = THEME.accent_soft
TEXT = THEME.text
TEXT_SECONDARY = THEME.text_secondary
MUTED = THEME.muted
TEXT_SUBTLE = THEME.text_subtle
TEXT_ON_ACCENT = THEME.text_on_accent
BORDER = THEME.border
BORDER_STRONG = THEME.border_strong
BG = THEME.bg_canvas
BG_CANVAS = THEME.bg_canvas
BG_SIDEBAR = THEME.bg_sidebar
BG_SURFACE = THEME.bg_surface
BG_SUBTLE = THEME.bg_subtle
BG_HOVER = THEME.bg_hover
BG_SELECTED = THEME.bg_selected
OK = THEME.ok
WARN = THEME.warn
ERROR = THEME.error

# Module category colors (Profil-Clip palette)
SLOT_COLORS: dict[str, str] = {
    "general": "#0160b2",
    "dosing": "#2b94b4",
    "film": "#014e92",
    "clipper": "#d9732f",
    "control": "#2b7bb9",
    "options": "#647084",
    "service": "#c94a46",
    "consumables": "#2f8548",
    "ce": "#a67c0e",
}
DEFAULT_SLOT_COLOR = "#647084"


def rgba(hex_color: str, alpha: float | int) -> str:
    """Convert '#rrggbb' to a CSS rgba(...) string.

    `alpha` may be 0..1 (float) or 0..255 (int).
    """
    h = hex_color.lstrip("#")
    r, g, b = (int(h[i:i + 2], 16) for i in (0, 2, 4))
    a = round(alpha * 255) if isinstance(alpha, float) and alpha <= 1.0 else int(alpha)
    a = max(0, min(255, a))
    return f"rgba({r}, {g}, {b}, {a})"
