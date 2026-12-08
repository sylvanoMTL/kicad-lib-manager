"""Single source of Phase 5 colours, spacing and shared stylesheets; plain constants, no Qt import."""

# ── Colours ─────────────────────────────────────────────────────────────────
AMBER = "#8A5200"
AMBER_TINT = "#FFF8E1"
ERROR = "#CC0000"
ERROR_TINT = "#FDECEA"
SUCCESS = "#007700"
SUCCESS_TINT = "#E6F4EA"
ACCENT = "#0078D4"
LINK = "#0057A0"
MUTED = "#595959"
SURFACE = "#F5F7FA"
SURFACE_HEADER = "#EEF1F5"
SURFACE_BASE = "#FFFFFF"  # plain button fill, and the text on a filled checked button
BORDER = "#C8C8C8"

# ── Spacing scale (px) ──────────────────────────────────────────────────────
SP_XS, SP_SM, SP_MD, SP_LG, SP_XL = 4, 8, 16, 24, 32

# ── Typography (pt) ─────────────────────────────────────────────────────────
HEADING_PT = 10
DISPLAY_PT = 12
MONO_FAMILY = "Consolas"
MONO_PT = 9

# ── Shared stylesheets ──────────────────────────────────────────────────────
PRIMARY_BUTTON_QSS = "\n".join([
    "QPushButton { background-color: #0078D4; color: white; padding: 8px 16px; "
    "font-weight: bold; min-height: 12px; }",
    "QPushButton:disabled { background-color: #E1E1E1; color: #595959; }",
])

# The green accent of the Import Part button in the action bar (A11): white text on #107C10 is about 5.4:1
ACCENT_BUTTON_QSS = "\n".join([
    "QPushButton { background-color: #107C10; color: white; padding: 8px 16px; "
    "font-weight: bold; min-height: 12px; }",
    "QPushButton:hover { background-color: #0B5A0B; }",
    "QPushButton:disabled { background-color: #E1E1E1; color: #595959; }",
])

FIELD_FRAME_QSS = "\n".join([
    "QFrame#fieldFrame { border: 2px solid transparent; border-radius: 2px; }",
    f'QFrame#fieldFrame[blocked="true"] {{ border: 2px solid {AMBER}; }}',
])


def fit_button_heights(floor: int, *buttons) -> int:
    """Give every button the same minimum height: `floor`, or what the tallest of them needs when that is more.

    A button with one of the stylesheets above has 8 px of padding and, with the Windows 11 style or a scaled screen,
    needs more than the 28 px floor of a control. A window whose height adds up minimum heights would draw the button
    at the floor and cut the bottom of its text. Call it after the stylesheet is set. Returns the height used.
    """
    height = max([floor, *(button.sizeHint().height() for button in buttons)])
    for button in buttons:
        button.setMinimumHeight(height)
    return height
