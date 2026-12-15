"""Look & feel: token-driven QSS stylesheet, Manrope typography, identical on macOS and Windows."""

from __future__ import annotations

import tempfile
from pathlib import Path

from PySide6.QtGui import QColor, QFont, QFontDatabase, QPalette
from PySide6.QtWidgets import QApplication, QProxyStyle, QStyle, QStyleFactory

from .components import ASSETS, Dropdown, PopupMenu
from .theme import (
    ACCENT, ACCENT_HOVER, ACCENT_SOFT, BG, BORDER, ERROR, MUTED, OK, TEXT,
    TEXT_SECONDARY, TEXT_SUBTLE, THEME, WARN,
)

__all__ = [
    "ACCENT", "ACCENT_HOVER", "ACCENT_SOFT", "ASSETS", "BG", "BORDER", "Dropdown",
    "ERROR", "MUTED", "OK", "PopupMenu", "QSS", "TEXT", "TEXT_SECONDARY",
    "TEXT_SUBTLE", "THEME", "WARN", "apply", "load_font",
]


def _build_qss() -> str:
    t = THEME
    return f"""
* {{
    font-size: {t.font_body}px;
    color: {t.text};
}}

QMainWindow, QDialog, #page {{
    background: {t.bg_canvas};
}}

QScrollArea, QScrollArea > QWidget > QWidget {{
    background: transparent;
    border: none;
}}

/* ---- Unified window top bar & sidebar chrome ---- */
#sidebar {{
    background: {t.bg_sidebar};
    border: none;
}}

#sidebarHeader {{
    background: {t.bg_sidebar};
    border-bottom: 1px solid {t.border};
}}

#sidebarFooter {{
    background: {t.bg_sidebar};
    border-top: 1px solid {t.border};
}}

#workspaceHeader {{
    background: {t.bg_surface};
    border-bottom: 1px solid {t.border};
}}

#workspaceBody {{
    background: {t.bg_canvas};
}}

#brandTitle {{
    font-size: {t.font_body}px;
    font-weight: 700;
    color: {t.text};
}}

#hairline {{
    background: {t.border};
    border: none;
}}

/* ---- Typography ---- */
#title {{
    font-size: {t.font_display}px;
    font-weight: 700;
    color: {t.text};
}}

#titleEdit {{
    min-height: {t.btn_height_sm - 2}px;
    max-height: {t.btn_height_sm - 2}px;
    font-size: {t.font_subheading}px;
    font-weight: 600;
    color: {t.text};
    border: 1px solid transparent;
    border-radius: {t.radius_sm}px;
    background: transparent;
    padding: 0 7px;
}}
#titleEdit:hover {{
    border-color: {t.border};
    background: {t.bg_canvas};
}}
#titleEdit:focus {{
    border-color: {t.accent};
    background: {t.bg_surface};
}}

#subtitle, #hint {{
    color: {t.muted};
}}
#hint {{
    font-size: {t.font_caption}px;
}}
#sectionTitle {{
    font-size: {t.font_subheading}px;
    font-weight: 600;
    color: {t.text};
}}
#panelTitle {{
    font-size: {t.font_heading}px;
    font-weight: 600;
    color: {t.text};
}}
#panelCaption {{
    color: {t.muted};
    font-size: {t.font_overline}px;
    font-weight: 600;
    letter-spacing: 0.6px;
}}
#fieldLabel {{
    color: {t.muted};
    font-size: {t.font_overline}px;
    font-weight: 500;
}}
#emptyTitle {{
    font-size: {t.font_subheading}px;
    font-weight: 600;
    color: {t.text_secondary};
}}
#stepNumber {{
    background: {t.accent};
    color: {t.text_on_accent};
    border-radius: 11px;
    font-size: {t.font_caption}px;
    font-weight: 700;
    min-width: 22px;
    max-width: 22px;
    min-height: 22px;
    max-height: 22px;
}}

/* ---- Surfaces, panels & cards ---- */
#panel {{
    background: {t.bg_surface};
    border: 1px solid {t.border};
    border-radius: {t.radius_xl}px;
}}
#panel[dropTarget="true"] {{
    border: 2px dashed {t.error};
    background: {t.error_soft};
}}

#card {{
    background: {t.bg_surface};
    border: 1px solid {t.border};
    border-radius: {t.radius_xl}px;
}}

#subCard {{
    background: {t.bg_canvas};
    border: 1px solid {t.border};
    border-radius: {t.radius_lg}px;
}}

#statusPill {{
    background: {t.bg_subtle};
    color: {t.text_secondary};
    border-radius: {t.radius_sm}px;
    padding: 2px 8px;
    font-size: {t.font_overline}px;
    font-weight: 600;
}}
#statusPill[tone="accent"] {{
    background: {t.accent_soft};
    color: {t.accent};
}}
#statusPill[tone="ok"] {{
    background: {t.ok_soft};
    color: {t.ok};
}}
#statusPill[tone="warn"] {{
    background: {t.warn_soft};
    color: {t.warn};
}}
#statusPill[tone="error"] {{
    background: {t.error_soft};
    color: {t.error};
}}

/* ---- Sidebar machine rows ---- */
#machineItem {{
    border-radius: {t.radius_md}px;
    border: 1px solid transparent;
    background: transparent;
}}
#machineItem:hover {{
    background: {t.bg_hover};
}}
#machineItem[selected="true"] {{
    background: {t.bg_surface};
    border-color: {t.border};
}}
#machineName {{
    font-weight: 600;
    font-size: {t.font_body}px;
    color: {t.text};
}}

/* ---- Library & manual tiles ---- */
#tile {{
    background: {t.bg_surface};
    border: 1px solid {t.border};
    border-radius: {t.radius_lg}px;
}}
#tile:hover {{
    border-color: {t.accent};
    background: {t.bg_surface};
}}
#tile[used="true"] {{
    background: {t.ok_soft};
    border-color: {t.ok_border};
}}
#tile[used="true"]:hover {{
    border-color: {t.ok};
}}
#tileTitle {{
    font-weight: 600;
    font-size: {t.font_body}px;
    color: {t.text};
}}

#chapterTile {{
    background: {t.bg_surface};
    border: 1px solid {t.border};
    border-radius: {t.radius_lg}px;
}}
#chapterTile:hover {{
    border-color: {t.border_hover};
    background: {t.bg_canvas};
}}
#chapterNo {{
    color: {t.accent};
    font-weight: 700;
    font-size: {t.font_subheading}px;
}}
#outlineText {{
    font-size: {t.font_caption}px;
    color: {t.text_secondary};
}}
#dropIndicator {{
    background: {t.accent};
    border-radius: 2px;
}}
#emptyDrop {{
    border: 1.5px dashed {t.border_strong};
    border-radius: {t.radius_lg}px;
    color: {t.muted};
    font-size: {t.font_body}px;
    background: {t.bg_canvas};
}}
#dropZone {{
    border: 1.5px dashed {t.border_strong};
    border-radius: {t.radius_lg}px;
    background: {t.bg_canvas};
    padding: 12px;
}}
#dropZone[dragActive="true"] {{
    border-color: {t.accent};
    background: {t.accent_soft};
}}

/* ---- Buttons (uniform heights by size, semantic variants via properties) ---- */
QPushButton {{
    min-height: 28px;
    padding: 2px 13px;
    border: 1px solid {t.border_strong};
    border-radius: {t.radius_md}px;
    background: {t.bg_surface};
    color: {t.text};
    font-weight: 500;
}}
QPushButton:hover {{
    background: {t.bg_hover};
    border-color: {t.border_hover};
}}
QPushButton:pressed {{
    background: {t.bg_active};
}}
QPushButton:focus {{
    border-color: {t.accent};
}}
QPushButton:disabled {{
    color: {t.text_subtle};
    background: {t.bg_subtle};
    border-color: {t.border};
}}

QPushButton[controlSize="sm"] {{
    min-height: {t.btn_height_sm - 2}px;
    max-height: {t.btn_height_sm - 2}px;
    padding: 0 10px;
    font-size: {t.font_caption}px;
    border-radius: {t.radius_sm}px;
}}
QPushButton[controlSize="md"] {{
    min-height: {t.btn_height_md - 2}px;
    max-height: {t.btn_height_md - 2}px;
    padding: 0 13px;
}}
QPushButton[controlSize="lg"] {{
    min-height: {t.btn_height_lg - 2}px;
    max-height: {t.btn_height_lg - 2}px;
    padding: 0 16px;
    font-size: {t.font_subheading}px;
}}

QPushButton[variant="primary"], QPushButton#primary {{
    background: {t.accent};
    color: {t.text_on_accent};
    border: 1px solid {t.accent};
    font-weight: 600;
}}
QPushButton[variant="primary"]:hover, QPushButton#primary:hover {{
    background: {t.accent_hover};
    border-color: {t.accent_hover};
}}
QPushButton[variant="primary"]:pressed, QPushButton#primary:pressed {{
    background: {t.accent_pressed};
    border-color: {t.accent_pressed};
}}
QPushButton[variant="primary"]:disabled, QPushButton#primary:disabled {{
    background: {t.accent_disabled};
    border-color: {t.accent_disabled};
    color: {t.text_on_accent};
}}

QPushButton[variant="danger"] {{
    background: {t.error};
    color: {t.text_on_accent};
    border: 1px solid {t.error};
    font-weight: 600;
}}
QPushButton[variant="danger"]:hover {{
    background: {t.error};
}}

QPushButton[variant="ghost"], QPushButton#flat {{
    border: 1px solid transparent;
    background: transparent;
    color: {t.text_secondary};
    padding: 0 10px;
    text-align: left;
}}
QPushButton[variant="ghost"]:hover, QPushButton#flat:hover {{
    background: {t.bg_hover};
    color: {t.text};
}}
QPushButton[variant="ghost"]:pressed, QPushButton#flat:pressed {{
    background: {t.bg_active};
}}

QPushButton[variant="link"], QPushButton#link {{
    min-height: 0;
    max-height: 999px;
    border: none;
    background: transparent;
    color: {t.accent};
    padding: 4px 2px;
    font-weight: 500;
}}
QPushButton[variant="link"]:hover, QPushButton#link:hover {{
    text-decoration: underline;
    background: transparent;
}}

/* ---- Modern pill segmented control ---- */
#segmentedTrack {{
    background: {t.bg_subtle};
    border: 1px solid {t.border};
    border-radius: {t.radius_md}px;
}}
#segmentedTrack[controlSize="sm"] {{
    border-radius: {t.radius_sm}px;
}}
QPushButton#segmentedBtn {{
    min-height: 22px;
    max-height: 22px;
    padding: 0 10px;
    border: 1px solid transparent;
    border-radius: {t.radius_sm}px;
    background: transparent;
    color: {t.muted};
    font-size: {t.font_caption}px;
    font-weight: 600;
}}
QPushButton#segmentedBtn[controlSize="sm"] {{
    min-height: 20px;
    max-height: 20px;
    padding: 0 8px;
    border-radius: 4px;
    font-size: {t.font_overline}px;
}}
QPushButton#segmentedBtn:hover {{
    color: {t.text};
    background: {t.bg_hover};
}}
QPushButton#segmentedBtn:checked {{
    background: {t.bg_surface};
    color: {t.text};
    border-color: {t.border};
}}
QPushButton#segmentedBtn:disabled {{
    color: {t.text_subtle};
    background: transparent;
    border-color: transparent;
}}

/* ---- Icon buttons ---- */
QToolButton#iconButton {{
    border: 1px solid transparent;
    border-radius: {t.radius_sm}px;
    padding: 4px;
    background: transparent;
}}
QToolButton#iconButton:hover {{
    background: {t.bg_hover};
}}
QToolButton#iconButton:pressed {{
    background: {t.bg_active};
}}
QToolButton#iconButton[menuOpen="true"] {{
    background: {t.accent_soft};
    border-color: {t.border_selected};
}}
QToolButton#iconButton:disabled {{
    background: transparent;
}}
QToolButton#iconButton::menu-indicator {{
    image: none;
    width: 0;
}}

/* ---- Inputs, combos, spinboxes, lists ---- */
QLineEdit, QComboBox, QSpinBox, QPlainTextEdit, QTextBrowser {{
    padding: 0 9px;
    border: 1px solid {t.border_strong};
    border-radius: {t.radius_md}px;
    background: {t.bg_surface};
    color: {t.text};
    selection-background-color: {t.accent};
    selection-color: {t.text_on_accent};
}}
QPlainTextEdit, QTextBrowser {{
    padding: 7px 9px;
}}
QLineEdit, QComboBox, QSpinBox {{
    min-height: {t.input_height - 2}px;
    max-height: {t.input_height - 2}px;
}}
QLineEdit:hover, QComboBox:hover, QSpinBox:hover, QPlainTextEdit:hover {{
    border-color: {t.border_hover};
}}
QLineEdit:focus, QComboBox:focus, QSpinBox:focus, QPlainTextEdit:focus {{
    border-color: {t.accent};
}}
QLineEdit:read-only {{
    background: {t.bg_canvas};
    color: {t.text_secondary};
}}

QLineEdit#searchField {{
    border-radius: {t.radius_md}px;
    padding: 0 8px;
}}
QLineEdit#searchField[compact="true"] {{
    min-height: {t.input_height_sm - 2}px;
    max-height: {t.input_height_sm - 2}px;
    border-radius: {t.radius_sm}px;
    font-size: {t.font_caption}px;
}}
QLineEdit#searchField[subtle="true"] {{
    background: {t.bg_surface};
    border-color: {t.border};
}}
QLineEdit#searchField[subtle="true"]:focus {{
    border-color: {t.accent};
}}

QComboBox {{
    padding-right: 28px;
    combobox-popup: 0;
}}
QComboBox QLineEdit {{
    border: none;
    padding: 0;
    margin: 0;
    min-height: 0;
    max-height: 999px;
    background: transparent;
}}
QComboBox::drop-down {{
    border: none;
    width: 26px;
}}
QComboBox::down-arrow {{
    image: url({{ICONS}}/chevron.svg);
    width: 12px;
    height: 12px;
}}
QComboBox > QFrame {{
    border: none;
    background: transparent;
}}
QComboBox QAbstractItemView {{
    border: none;
    padding: 5px;
    background: transparent;
    selection-background-color: {t.bg_selected};
    selection-color: {t.text};
    outline: none;
}}
QComboBox QAbstractItemView::item {{
    min-height: 28px;
    padding: 3px 10px;
    border-radius: {t.radius_sm}px;
}}
QComboBox QAbstractItemView::item:hover {{
    background: {t.bg_hover};
}}

QSpinBox {{
    padding-right: 22px;
}}
QSpinBox::up-button, QSpinBox::down-button {{
    subcontrol-origin: border;
    width: 20px;
    border: none;
    background: transparent;
}}
QSpinBox::up-button {{
    subcontrol-position: top right;
}}
QSpinBox::down-button {{
    subcontrol-position: bottom right;
}}
QSpinBox::up-arrow {{
    image: url({{ICONS}}/chevron-up.svg);
    width: 10px;
    height: 10px;
}}
QSpinBox::down-arrow {{
    image: url({{ICONS}}/chevron.svg);
    width: 10px;
    height: 10px;
}}

QListWidget {{
    background: {t.bg_surface};
    border: 1px solid {t.border};
    border-radius: {t.radius_lg}px;
    padding: 4px;
    outline: none;
}}
QListWidget::item {{
    padding: 8px 10px;
    border-radius: {t.radius_sm}px;
    color: {t.text};
}}
QListWidget::item:hover {{
    background: {t.bg_hover};
}}
QListWidget::item:selected {{
    background: {t.bg_selected};
    color: {t.text};
}}

QTextBrowser {{
    border-color: {t.border};
    border-radius: {t.radius_lg}px;
    padding: 8px 12px;
}}

QPlainTextEdit#codeView {{
    background: {t.bg_surface};
    border: 1px solid {t.border};
    border-radius: {t.radius_lg}px;
    padding: 8px 10px;
}}

/* ---- Checkboxes & radios ---- */
QCheckBox {{
    spacing: 8px;
}}
QCheckBox::indicator {{
    width: 16px;
    height: 16px;
    border: 1.5px solid {t.border_strong};
    border-radius: 4px;
    background: {t.bg_surface};
}}
QCheckBox::indicator:hover {{
    border-color: {t.accent};
}}
QCheckBox::indicator:checked {{
    background: {t.accent};
    border-color: {t.accent};
    image: url({{ICONS}}/check.svg);
}}
QRadioButton::indicator {{
    width: 16px;
    height: 16px;
    border: 1.5px solid {t.border_strong};
    border-radius: 9px;
    background: {t.bg_surface};
}}
QRadioButton::indicator:checked {{
    border: 5px solid {t.accent};
}}

/* ---- Slim scrollbars ---- */
QScrollBar:vertical {{
    background: transparent;
    width: 8px;
    margin: 2px;
}}
QScrollBar::handle:vertical {{
    background: {t.scrollbar};
    border-radius: 3px;
    min-height: 28px;
}}
QScrollBar::handle:vertical:hover {{
    background: {t.scrollbar_hover};
}}
QScrollBar:horizontal {{
    background: transparent;
    height: 8px;
    margin: 2px;
}}
QScrollBar::handle:horizontal {{
    background: {t.scrollbar};
    border-radius: 3px;
    min-width: 28px;
}}
QScrollBar::handle:horizontal:hover {{
    background: {t.scrollbar_hover};
}}
QScrollBar::add-line, QScrollBar::sub-line {{
    width: 0;
    height: 0;
}}
QScrollBar::add-page, QScrollBar::sub-page {{
    background: transparent;
}}

/* ---- Splitters ---- */
QSplitter::handle {{
    background: transparent;
}}
QSplitter::handle:hover {{
    background: {t.border_selected};
    border-radius: 2px;
}}
QSplitter#panelSplit::handle, QSplitter#panelSplit::handle:hover {{
    background: transparent;
    border: none;
}}
QSplitter#mainSplit::handle {{
    background: {t.border};
}}
QSplitter#mainSplit::handle:hover {{
    background: {t.accent};
}}

/* ---- Update banner ---- */
#updateBanner {{
    background: {t.accent};
}}
#bannerText {{
    color: {t.text_on_accent};
}}
QPushButton#bannerPrimary {{
    min-height: {t.btn_height_sm}px;
    background: {t.bg_surface};
    color: {t.accent};
    border: none;
    border-radius: {t.radius_sm}px;
    font-weight: 600;
    padding: 0 12px;
}}
QPushButton#bannerPrimary:hover {{
    background: {t.bg_selected};
}}
QPushButton#bannerLink {{
    min-height: {t.btn_height_sm}px;
    background: transparent;
    border: none;
    color: {t.accent_banner_link};
    padding: 0 8px;
}}
QPushButton#bannerLink:hover {{
    color: {t.text_on_accent};
    text-decoration: underline;
    background: transparent;
}}

/* ---- Tooltips & Menus ---- */
QToolTip {{
    background: {t.tooltip_bg};
    color: {t.tooltip_fg};
    border: none;
    padding: 5px 9px;
    border-radius: {t.radius_sm}px;
    font-size: {t.font_caption}px;
}}

QMenu {{
    background: {t.bg_surface};
    border: 1px solid {t.border_strong};
    border-radius: {t.radius_lg}px;
    padding: 5px;
}}
QMenu::item {{
    padding: 6px 14px 6px 10px;
    border-radius: {t.radius_sm}px;
    margin: 1px 0;
    color: {t.text};
}}
QMenu::item:selected {{
    background: {t.bg_hover};
    color: {t.text};
}}
QMenu::item:disabled {{
    color: {t.text_subtle};
}}
QMenu::icon {{
    padding-left: 8px;
}}
QMenu::separator {{
    height: 1px;
    background: {t.border};
    margin: 5px 6px;
}}
QMenu::indicator {{
    width: 14px;
    height: 14px;
    padding-left: 8px;
}}
QMenu::indicator:checked {{
    image: url({{ICONS}}/menu-selected.svg);
}}
QMenu::indicator:unchecked {{
    image: none;
}}
QLabel#menuSection {{
    color: {t.muted};
    font-size: {t.font_overline}px;
    font-weight: 600;
    letter-spacing: 0.6px;
    padding: 5px 10px 3px 10px;
}}

/* ---- Inline sidebar new-machine bar & active settings button ---- */
#inlineCreateRow {{
    background: {t.bg_surface};
    border: 1px solid {t.accent};
    border-radius: {t.radius_md}px;
}}
#inlineCreateRow QLineEdit {{
    border: none;
    padding: 0 4px;
    min-height: {t.input_height_sm - 6}px;
    max-height: {t.input_height_sm - 6}px;
    background: transparent;
    font-size: {t.font_caption}px;
}}
#workspaceHeader QComboBox, #workspaceHeader QSpinBox {{
    min-height: {t.input_height_sm - 2}px;
    max-height: {t.input_height_sm - 2}px;
    border-radius: {t.radius_sm}px;
    font-size: {t.font_caption}px;
}}
QPushButton#sidebarFooterBtn[active="true"] {{
    background: {t.bg_surface};
    border-color: {t.border};
    color: {t.text};
    font-weight: 600;
}}

/* ---- Progress, tabs, tables, dialogs ---- */
QProgressBar {{
    border: none;
    background: {t.bg_subtle};
    border-radius: 3px;
    max-height: 5px;
}}
QProgressBar::chunk {{
    background: {t.accent};
    border-radius: 3px;
}}

QTabWidget::pane {{
    border: 1px solid {t.border};
    border-radius: {t.radius_lg}px;
    background: {t.bg_surface};
    top: -1px;
}}
QTabBar::tab {{
    padding: 8px 14px;
    border: none;
    color: {t.muted};
    font-weight: 500;
}}
QTabBar::tab:hover {{
    color: {t.text};
}}
QTabBar::tab:selected {{
    color: {t.accent};
    border-bottom: 2px solid {t.accent};
    font-weight: 600;
}}

QTableWidget {{
    border: none;
    gridline-color: {t.border};
}}
QHeaderView::section {{
    background: {t.bg_subtle};
    border: none;
    border-bottom: 1px solid {t.border};
    padding: 6px 8px;
    font-weight: 600;
}}
QGroupBox {{
    border: 1px solid {t.border};
    border-radius: {t.radius_lg}px;
    margin-top: 14px;
    padding: 12px;
    background: {t.bg_surface};
}}
QGroupBox::title {{
    subcontrol-origin: margin;
    left: 12px;
    padding: 0 4px;
    font-weight: 600;
}}
QMessageBox {{
    background: {t.bg_surface};
}}
"""


QSS = _build_qss()

_CHEVRON = (
    '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 12 12">'
    f'<path d="M2.5 4.5l3.5 3.5 3.5-3.5" fill="none" stroke="{MUTED}" '
    'stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round"/></svg>'
)
_CHEVRON_UP = (
    '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 12 12">'
    f'<path d="M2.5 7.5l3.5-3.5 3.5 3.5" fill="none" stroke="{MUTED}" '
    'stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round"/></svg>'
)
_CHECK = (
    '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 16 16">'
    f'<path d="M3.5 8.5l3 3 6-6.5" fill="none" stroke="{THEME.text_on_accent}" '
    'stroke-width="2" stroke-linecap="round" stroke-linejoin="round"/></svg>'
)
_MENU_SELECTED = (
    '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 14 14">'
    f'<path d="M2.8 7.4l2.8 2.8 5.6-5.8" fill="none" stroke="{ACCENT}" '
    'stroke-width="2" stroke-linecap="round" stroke-linejoin="round"/></svg>'
)


def _icon_dir() -> str:
    d = Path(tempfile.gettempdir()) / "clipbook-icons"
    d.mkdir(exist_ok=True)
    (d / "chevron.svg").write_text(_CHEVRON, encoding="utf-8")
    (d / "chevron-up.svg").write_text(_CHEVRON_UP, encoding="utf-8")
    (d / "check.svg").write_text(_CHECK, encoding="utf-8")
    (d / "menu-selected.svg").write_text(_MENU_SELECTED, encoding="utf-8")
    return d.as_posix()


def load_font(app: QApplication) -> None:
    """Manrope is the font of profil-clip.de (SIL Open Font License, bundled)."""
    fid = QFontDatabase.addApplicationFont(str(ASSETS / "Manrope.ttf"))
    families = QFontDatabase.applicationFontFamilies(fid) if fid >= 0 else []
    if families:
        f = QFont(families[0])
        f.setPixelSize(THEME.font_body)
        f.setHintingPreference(QFont.HintingPreference.PreferNoHinting)
        app.setFont(f)


class _ClipbookStyle(QProxyStyle):
    """Fusion base with crisp 15px menu icons so SVG line icons never downscale blurry."""

    def pixelMetric(self, metric, option=None, widget=None):  # noqa: N802
        if metric == QStyle.PixelMetric.PM_SmallIconSize:
            return 15
        return super().pixelMetric(metric, option, widget)


def apply(app: QApplication) -> None:
    t = THEME
    app.setStyle(_ClipbookStyle(QStyleFactory.create("Fusion")))
    load_font(app)
    pal = QPalette()
    for role, color in (
        (QPalette.ColorRole.Window, t.bg_canvas),
        (QPalette.ColorRole.Base, t.bg_surface),
        (QPalette.ColorRole.AlternateBase, t.bg_subtle),
        (QPalette.ColorRole.Text, t.text),
        (QPalette.ColorRole.WindowText, t.text),
        (QPalette.ColorRole.Button, t.bg_surface),
        (QPalette.ColorRole.ButtonText, t.text),
        (QPalette.ColorRole.Highlight, t.accent),
        (QPalette.ColorRole.HighlightedText, t.text_on_accent),
        (QPalette.ColorRole.PlaceholderText, t.text_subtle),
        (QPalette.ColorRole.ToolTipBase, t.tooltip_bg),
        (QPalette.ColorRole.ToolTipText, t.tooltip_fg),
        (QPalette.ColorRole.Link, t.accent),
        (QPalette.ColorRole.LinkVisited, t.accent_hover),
    ):
        pal.setColor(role, QColor(color))
    app.setPalette(pal)
    app.setStyleSheet(QSS.replace("{ICONS}", _icon_dir()))
