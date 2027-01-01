#!/usr/bin/env python3
# -*- coding: utf-8 -*-
import ctypes
import sys

try:
    from PySide6 import QtCore, QtGui, QtWidgets
except ImportError:
    try:
        from PyQt6 import QtCore, QtGui, QtWidgets
    except ImportError:
        from PyQt5 import QtCore, QtGui, QtWidgets

_Qt = QtCore.Qt
_WindowModality = getattr(_Qt, 'WindowModality', _Qt)
_Alignment = getattr(_Qt, 'AlignmentFlag', _Qt)
_InputMethodHint = getattr(_Qt, 'InputMethodHint', _Qt)
_TextFormat = getattr(_Qt, 'TextFormat', _Qt)
_CursorShape = getattr(_Qt, 'CursorShape', _Qt)
_ScrollBarPolicy = getattr(_Qt, 'ScrollBarPolicy', _Qt)
_SizePolicy = getattr(QtWidgets.QSizePolicy, 'Policy', QtWidgets.QSizePolicy)
_FrameShape = getattr(QtWidgets.QFrame, 'Shape', QtWidgets.QFrame)
_StyleStrategy = getattr(QtGui.QFont, 'StyleStrategy', QtGui.QFont)
_HintingPreference = getattr(QtGui.QFont, 'HintingPreference', QtGui.QFont)
_RenderHint = getattr(QtGui.QPainter, 'RenderHint', QtGui.QPainter)
_PenCapStyle = getattr(_Qt, 'PenCapStyle', _Qt)
_PenJoinStyle = getattr(_Qt, 'PenJoinStyle', _Qt)
_PrimitiveElement = getattr(QtWidgets.QStyle, 'PrimitiveElement', QtWidgets.QStyle)
_SubElement = getattr(QtWidgets.QStyle, 'SubElement', QtWidgets.QStyle)
_StateFlag = getattr(QtWidgets.QStyle, 'StateFlag', QtWidgets.QStyle)
_MouseButton = getattr(_Qt, 'MouseButton', _Qt)
_AspectRatioMode = getattr(_Qt, 'AspectRatioMode', _Qt)
_TransformationMode = getattr(_Qt, 'TransformationMode', _Qt)
_PaletteRole = getattr(QtGui.QPalette, 'ColorRole', QtGui.QPalette)

_LEGACY_WIN_FONTS = frozenset((
    '',
    'simsun',
    'nsimsun',
    '宋体',
    '新宋体',
    'ms shell dlg',
    'ms shell dlg 2',
    'system',
    'fixedsys',
    'terminal',
))


def _available_font_families():
    if hasattr(QtGui.QFontDatabase, 'families'):
        try:
            return set(QtGui.QFontDatabase.families())
        except TypeError:
            pass
    return set(QtGui.QFontDatabase().families())


def _query_windows_message_font():
    """Read the real Windows UI message font via SystemParametersInfoW(SPI_GETNONCLIENTMETRICS)."""
    if sys.platform != 'win32':
        return None, None
    try:
        from ctypes import wintypes

        class LOGFONTW(ctypes.Structure):
            _fields_ = [
                ('lfHeight', wintypes.LONG),
                ('lfWidth', wintypes.LONG),
                ('lfEscapement', wintypes.LONG),
                ('lfOrientation', wintypes.LONG),
                ('lfWeight', wintypes.LONG),
                ('lfItalic', wintypes.BYTE),
                ('lfUnderline', wintypes.BYTE),
                ('lfStrikeOut', wintypes.BYTE),
                ('lfCharSet', wintypes.BYTE),
                ('lfOutPrecision', wintypes.BYTE),
                ('lfClipPrecision', wintypes.BYTE),
                ('lfQuality', wintypes.BYTE),
                ('lfPitchAndFamily', wintypes.BYTE),
                ('lfFaceName', wintypes.WCHAR * 32),
            ]

        class NONCLIENTMETRICSW(ctypes.Structure):
            _fields_ = [
                ('cbSize', wintypes.UINT),
                ('iBorderWidth', ctypes.c_int),
                ('iScrollWidth', ctypes.c_int),
                ('iScrollHeight', ctypes.c_int),
                ('iCaptionWidth', ctypes.c_int),
                ('iCaptionHeight', ctypes.c_int),
                ('lfCaptionFont', LOGFONTW),
                ('iSmCaptionWidth', ctypes.c_int),
                ('iSmCaptionHeight', ctypes.c_int),
                ('lfSmCaptionFont', LOGFONTW),
                ('iMenuWidth', ctypes.c_int),
                ('iMenuHeight', ctypes.c_int),
                ('lfMenuFont', LOGFONTW),
                ('lfStatusFont', LOGFONTW),
                ('lfMessageFont', LOGFONTW),
                ('iPaddedBorderWidth', ctypes.c_int),
            ]

        ncm = NONCLIENTMETRICSW()
        ncm.cbSize = ctypes.sizeof(ncm)
        if not ctypes.windll.user32.SystemParametersInfoW(0x0029, ncm.cbSize, ctypes.byref(ncm), 0):
            return None, None

        face = (ncm.lfMessageFont.lfFaceName or '').strip()
        lf_h = abs(int(ncm.lfMessageFont.lfHeight))
        pt = None
        if lf_h > 0:
            hdc = ctypes.windll.user32.GetDC(0)
            dpi_y = ctypes.windll.gdi32.GetDeviceCaps(hdc, 90) if hdc else 96  # LOGPIXELSY = 90
            if hdc:
                ctypes.windll.user32.ReleaseDC(0, hdc)
            if dpi_y <= 0:
                dpi_y = 96
            pt = max(9, int(round(lf_h * 72.0 / dpi_y)))
        return face, pt
    except Exception:
        return None, None


def resolve_system_ui_font(app=None):
    """Build a crisp QFont matching the OS default UI font with proper CJK fallback."""
    sys_font_enum = getattr(QtGui.QFontDatabase, 'SystemFont', QtGui.QFontDatabase)
    general_font = QtGui.QFontDatabase.systemFont(sys_font_enum.GeneralFont)
    base_pt = general_font.pointSize()
    if app is not None and app.font().pointSize() > 0:
        # Preserve caller/system accessibility font size if enlarged
        base_pt = max(base_pt, app.font().pointSize())
    if base_pt <= 0:
        base_pt = 9

    installed = _available_font_families()
    candidates = []

    if sys.platform == 'win32':
        win_face, win_pt = _query_windows_message_font()
        if win_pt and win_pt > base_pt:
            base_pt = win_pt
        if win_face and win_face.lower() not in _LEGACY_WIN_FONTS and win_face in installed:
            candidates.append(win_face)
        gen_face = (general_font.family() or '').strip()
        if gen_face and gen_face.lower() not in _LEGACY_WIN_FONTS and gen_face in installed:
            candidates.append(gen_face)
        for fallback in ('Microsoft YaHei UI', 'Microsoft YaHei', 'Segoe UI'):
            if fallback in installed:
                candidates.append(fallback)
    elif sys.platform == 'darwin':
        gen_face = (general_font.family() or '').strip()
        if gen_face:
            candidates.append(gen_face)
        for fallback in ('PingFang SC', 'Hiragino Sans GB', 'Helvetica Neue'):
            if fallback in installed:
                candidates.append(fallback)
    else:
        gen_face = (general_font.family() or '').strip()
        if gen_face:
            candidates.append(gen_face)
        for fallback in ('Noto Sans CJK SC', 'Source Han Sans SC', 'WenQuanYi Micro Hei', 'DejaVu Sans'):
            if fallback in installed:
                candidates.append(fallback)

    # Deduplicate while preserving priority order
    families = []
    seen = set()
    for fam in candidates:
        key = fam.lower()
        if key not in seen:
            seen.add(key)
            families.append(fam)

    font = QtGui.QFont(general_font)
    if families:
        font.setFamily(families[0])
        if hasattr(font, 'setFamilies'):
            font.setFamilies(families)
    font.setPointSize(base_pt)
    font.setBold(False)
    font.setStyleStrategy(_StyleStrategy.PreferAntialias)
    font.setHintingPreference(_HintingPreference.PreferDefaultHinting)
    return font


def _is_dark_mode(app=None, bk=None):
    if bk is not None and hasattr(bk, 'colorMode'):
        try:
            mode = str(bk.colorMode()).strip().lower()
            if mode == 'dark':
                return True
            if mode == 'light':
                return False
        except Exception:
            pass
    if app is not None and hasattr(app, 'styleHints'):
        hints = app.styleHints()
        if hasattr(hints, 'colorScheme'):
            scheme = hints.colorScheme()
            cs_enum = getattr(_Qt, 'ColorScheme', None)
            if cs_enum is not None:
                if scheme == cs_enum.Dark:
                    return True
                if scheme == cs_enum.Light:
                    return False
    if app is not None:
        return app.palette().color(_PaletteRole.Window).lightness() < 128
    return False


def _get_theme(dark=False):
    if dark:
        return {
            'dark': True,
            'window_bg': '#1B1E24',
            'card_bg': '#242830',
            'card_border': '#343A46',
            'subtle_bg': '#2B303A',
            'subtle_border': '#3B4252',
            'hover_bg': '#323846',
            'pressed_bg': '#282D38',
            'text': '#ECEFF4',
            'text_secondary': '#9BA5B4',
            'text_muted': '#6E7787',
            'accent': '#3B82F6',
            'accent_hover': '#60A5FA',
            'accent_pressed': '#2563EB',
            'accent_soft': '#1E3252',
            'accent_soft_border': '#3B82F6',
            'accent_text': '#FFFFFF',
            'disabled_bg': '#2E3440',
            'disabled_text': '#6B7485',
            'disabled_border': '#39404F',
            'input_bg': '#1E2229',
            'input_border': '#3B4252',
            'input_hover': '#4E576B',
            'tab_bar_bg': '#20242C',
            'scroll_handle': '#4B5568',
            'scroll_hover': '#64748B',
        }
    return {
        'dark': False,
        'window_bg': '#F3F5F8',
        'card_bg': '#FFFFFF',
        'card_border': '#E2E7EF',
        'subtle_bg': '#F7F9FC',
        'subtle_border': '#DCE3EC',
        'hover_bg': '#EEF2F8',
        'pressed_bg': '#E3E9F2',
        'text': '#1C2026',
        'text_secondary': '#5B6574',
        'text_muted': '#8C96A5',
        'accent': '#2563EB',
        'accent_hover': '#1D4ED8',
        'accent_pressed': '#1E40AF',
        'accent_soft': '#EFF5FF',
        'accent_soft_border': '#93C5FD',
        'accent_text': '#FFFFFF',
        'disabled_bg': '#E5E9F0',
        'disabled_text': '#94A0B2',
        'disabled_border': '#D8DFE9',
        'input_bg': '#FFFFFF',
        'input_border': '#D3DBE6',
        'input_hover': '#AEBACB',
        'tab_bar_bg': '#EAEFF6',
        'scroll_handle': '#C6CFDC',
        'scroll_hover': '#9AA7BA',
    }


class _ModernStyle(QtWidgets.QProxyStyle):
    """Lightweight Fusion proxy style that renders crisp HiDPI vector checkboxes."""

    def __init__(self, theme):
        super().__init__('Fusion')
        self._theme = theme

    def subElementRect(self, element, option, widget=None):
        if (
            element == _SubElement.SE_CheckBoxIndicator
            and widget is not None
            and widget.property('role') == 'flowCheck'
        ):
            r = option.rect
            side = min(r.width(), r.height())
            x = r.x() + (r.width() - side) // 2
            y = r.y() + (r.height() - side) // 2
            return QtCore.QRect(x, y, side, side)
        return super().subElementRect(element, option, widget)

    def drawPrimitive(self, element, option, painter, widget=None):
        if element == _PrimitiveElement.PE_FrameFocusRect:
            return
        if element == _PrimitiveElement.PE_IndicatorCheckBox:
            t = self._theme
            if widget is not None and widget.property('role') == 'flowCheck':
                base_r = QtCore.QRectF(widget.rect())
            else:
                base_r = QtCore.QRectF(option.rect)
            rect = base_r.adjusted(0.75, 0.75, -0.75, -0.75)
            side = min(rect.width(), rect.height())
            cx = rect.center().x()
            cy = rect.center().y()
            box = QtCore.QRectF(cx - side / 2.0, cy - side / 2.0, side, side)

            enabled = bool(option.state & _StateFlag.State_Enabled)
            checked = bool(option.state & _StateFlag.State_On)
            hovered = bool(option.state & _StateFlag.State_MouseOver)

            painter.save()
            painter.setRenderHint(_RenderHint.Antialiasing, True)

            if checked:
                fill = t['accent_hover'] if (enabled and hovered) else (t['accent'] if enabled else t['disabled_bg'])
                border = fill if enabled else t['disabled_border']
                painter.setPen(QtGui.QPen(QtGui.QColor(border), 1.2))
                painter.setBrush(QtGui.QColor(fill))
                painter.drawRoundedRect(box, 4.0, 4.0)

                # Vector checkmark path
                check_color = t['accent_text'] if enabled else t['disabled_text']
                pen = QtGui.QPen(QtGui.QColor(check_color), max(1.6, side * 0.13))
                pen.setCapStyle(_PenCapStyle.RoundCap)
                pen.setJoinStyle(_PenJoinStyle.RoundJoin)
                painter.setPen(pen)
                painter.setBrush(QtGui.QBrush())
                path = QtGui.QPainterPath()
                path.moveTo(box.left() + side * 0.24, box.top() + side * 0.52)
                path.lineTo(box.left() + side * 0.43, box.top() + side * 0.72)
                path.lineTo(box.left() + side * 0.77, box.top() + side * 0.30)
                painter.drawPath(path)
            else:
                bg = t['hover_bg'] if (enabled and hovered) else (t['input_bg'] if enabled else t['disabled_bg'])
                border = t['accent'] if (enabled and hovered) else (t['input_hover'] if enabled else t['disabled_border'])
                painter.setPen(QtGui.QPen(QtGui.QColor(border), 1.25))
                painter.setBrush(QtGui.QColor(bg))
                painter.drawRoundedRect(box, 4.0, 4.0)

            painter.restore()
            return
        super().drawPrimitive(element, option, painter, widget)


class _CardBox(QtWidgets.QFrame):
    """Modern rounded card container with a DPI-safe QLabel header and QGroupBox-like setTitle API."""

    def __init__(self, parent=None, subtle=False):
        super().__init__(parent)
        self.setProperty('cardRole', 'subtle' if subtle else 'primary')
        self.setFrameShape(_FrameShape.NoFrame)

        self._outer = QtWidgets.QVBoxLayout(self)
        self._outer.setContentsMargins(14, 10, 14, 12)
        self._outer.setSpacing(0)

        self._header = QtWidgets.QWidget(self)
        self._header.setProperty('role', 'cardHeader')
        header_lay = QtWidgets.QHBoxLayout(self._header)
        header_lay.setContentsMargins(0, 0, 0, 7)
        header_lay.setSpacing(6)

        self._accent_bar = QtWidgets.QFrame(self._header)
        self._accent_bar.setProperty('role', 'cardAccent')
        self._accent_bar.setFrameShape(_FrameShape.NoFrame)
        self._accent_bar.setFixedSize(3, 13)
        header_lay.addWidget(self._accent_bar, 0, _Alignment.AlignVCenter)

        self._title_label = QtWidgets.QLabel(self._header)
        self._title_label.setProperty('role', 'sectionTitle')
        header_lay.addWidget(self._title_label, 1, _Alignment.AlignVCenter)
        self._outer.addWidget(self._header, 0)

        self._divider = QtWidgets.QFrame(self)
        self._divider.setProperty('role', 'cardDivider')
        self._divider.setFrameShape(_FrameShape.NoFrame)
        self._divider.setFixedHeight(1)
        self._outer.addWidget(self._divider, 0)

        self._outer.addSpacing(9)

        self._body = QtWidgets.QWidget(self)
        self._body.setProperty('role', 'cardBody')
        self._outer.addWidget(self._body, 1)

    def body(self):
        return self._body

    def setTitle(self, text):
        has_title = bool(text)
        self._title_label.setText(text)
        self._header.setVisible(has_title)
        self._divider.setVisible(has_title)

    def title(self):
        return self._title_label.text()


class _FlowTile(QtWidgets.QFrame):
    """Clickable vertical pipeline step tile synchronized with its QCheckBox."""

    def __init__(self, checkbox, label, parent=None, check_size=16):
        super().__init__(parent)
        self._checkbox = checkbox
        self._label = label
        self._check_size = check_size
        self._pref_w = 42
        self._fixed_h = 104
        self.setProperty('role', 'flowTile')
        self.setFrameShape(_FrameShape.NoFrame)
        self.setCursor(QtGui.QCursor(_CursorShape.PointingHandCursor))
        label.setCursor(QtGui.QCursor(_CursorShape.PointingHandCursor))
        checkbox.setCursor(QtGui.QCursor(_CursorShape.PointingHandCursor))

        checkbox.setProperty('role', 'flowCheck')
        checkbox.setFixedSize(check_size, check_size)
        label.setAlignment(_Alignment.AlignHCenter | _Alignment.AlignTop)

        lay = QtWidgets.QVBoxLayout(self)
        lay.setContentsMargins(6, 8, 6, 8)
        lay.setSpacing(6)
        lay.addWidget(checkbox, 0, _Alignment.AlignHCenter | _Alignment.AlignVCenter)
        lay.addWidget(label, 0)

        self._sync_checked(checkbox.isChecked())
        checkbox.toggled.connect(self._sync_checked)

    def sync_bounds(self):
        self.ensurePolished()
        self._label.ensurePolished()
        fm = QtGui.QFontMetrics(self._label.font())
        lbl_sh = self._label.sizeHint()
        advance = fm.horizontalAdvance('样') if hasattr(fm, 'horizontalAdvance') else fm.width('样')
        char_w = max(advance, lbl_sh.width(), self._check_size)
        min_w = char_w + 16
        pref_w = max(42, char_w + 24)
        max_w = max(44, char_w + 26)
        # Exact tight height: top/bottom border (2) + margins (16) + checkbox + spacing (6) + label sizeHint
        fixed_h = self._check_size + 6 + lbl_sh.height() + 18
        self._pref_w = pref_w
        self._fixed_h = fixed_h
        self.setSizePolicy(_SizePolicy.Preferred, _SizePolicy.Fixed)
        self.setMinimumSize(min_w, fixed_h)
        self.setMaximumSize(max_w, fixed_h)
        self.updateGeometry()

    def sizeHint(self):
        return QtCore.QSize(self._pref_w, self._fixed_h)

    def _sync_checked(self, state):
        self.setProperty('checked', bool(state))
        st = self.style()
        if st is not None:
            st.unpolish(self)
            st.polish(self)
        self.update()

    def mouseReleaseEvent(self, event):
        if event.button() == _MouseButton.LeftButton and self._checkbox.isEnabled():
            self._checkbox.toggle()
            event.accept()
            return
        super().mouseReleaseEvent(event)


def _derive_font(base_font, delta_pt=0, bold=False):
    font = QtGui.QFont(base_font)
    pt = base_font.pointSize()
    if pt > 0:
        font.setPointSize(max(8, pt + delta_pt))
    font.setBold(bold)
    font.setStyleStrategy(_StyleStrategy.PreferAntialias)
    font.setHintingPreference(_HintingPreference.PreferDefaultHinting)
    return font


def _build_stylesheet(theme, base_font):
    t = theme
    fm = QtGui.QFontMetrics(base_font)
    flow_chk_side = max(16, min(20, int(round(fm.height() * 1.0))))
    fams = base_font.families() if hasattr(base_font, 'families') else [base_font.family()]
    fams = [f for f in fams if f]
    if not fams and base_font.family():
        fams = [base_font.family()]
    font_css = ', '.join(f'"{f}"' for f in fams)
    font_decl = f'font-family: {font_css};' if font_css else ''

    return f"""
    QMainWindow, QWidget#panel, QWidget#centralwidget {{
        background-color: {t['window_bg']};
        color: {t['text']};
        {font_decl}
    }}
    QWidget {{
        color: {t['text']};
        {font_decl}
    }}
    QWidget[role="cardHeader"], QWidget[role="cardBody"], QWidget#auto_option, QWidget#book_info,
    QWidget#edit_info, QWidget#summary_inputer {{
        background-color: transparent;
    }}

    /* Header */
    QLabel#header_title {{
        color: {t['text']};
        font-weight: bold;
    }}
    QLabel#header_subtitle {{
        color: {t['text_secondary']};
    }}

    /* Cards */
    QFrame[cardRole="primary"] {{
        background-color: {t['card_bg']};
        border: 1px solid {t['card_border']};
        border-radius: 10px;
    }}
    QFrame[cardRole="subtle"] {{
        background-color: {t['subtle_bg']};
        border: 1px solid {t['subtle_border']};
        border-radius: 8px;
    }}
    QFrame[role="cardAccent"] {{
        background-color: {t['accent']};
        border: none;
        border-radius: 1px;
    }}
    QFrame[role="cardDivider"] {{
        background-color: {t['card_border']};
        border: none;
    }}
    QLabel[role="sectionTitle"] {{
        color: {t['text']};
        font-weight: bold;
        background: transparent;
    }}
    QLabel[role="formLabel"] {{
        color: {t['text']};
        font-weight: bold;
        background: transparent;
    }}

    /* Pipeline step tiles */
    QFrame[role="flowTile"] {{
        background-color: {t['card_bg']};
        border: 1px solid {t['subtle_border']};
        border-radius: 7px;
    }}
    QFrame[role="flowTile"][checked="true"] {{
        background-color: {t['accent_soft']};
        border: 1px solid {t['accent_soft_border']};
    }}
    QFrame[role="flowTile"]:hover {{
        border: 1px solid {t['accent']};
    }}
    QFrame[role="flowTile"] QLabel {{
        color: {t['text_secondary']};
        background: transparent;
    }}
    QFrame[role="flowTile"][checked="true"] QLabel {{
        color: {t['text']};
    }}

    /* Checkboxes */
    QCheckBox {{
        spacing: 7px;
        color: {t['text']};
        background: transparent;
        padding: 2px 0px;
    }}
    QCheckBox[role="flowCheck"] {{
        spacing: 0px;
        padding: 0px;
        margin: 0px;
    }}
    QCheckBox[role="flowCheck"]::indicator {{
        width: {flow_chk_side}px;
        height: {flow_chk_side}px;
        margin: 0px;
        padding: 0px;
    }}
    QCheckBox:disabled {{
        color: {t['disabled_text']};
    }}

    /* Buttons */
    QPushButton {{
        background-color: {t['card_bg']};
        color: {t['text']};
        border: 1px solid {t['input_border']};
        border-radius: 7px;
        padding: 5px 12px;
    }}
    QPushButton:hover {{
        background-color: {t['hover_bg']};
        border-color: {t['input_hover']};
    }}
    QPushButton:pressed {{
        background-color: {t['pressed_bg']};
    }}
    QPushButton:disabled {{
        background-color: {t['disabled_bg']};
        color: {t['disabled_text']};
        border-color: {t['disabled_border']};
    }}

    /* Primary CTA button */
    QPushButton#launch_start {{
        background-color: {t['accent']};
        color: {t['accent_text']};
        border: 1px solid {t['accent']};
        border-radius: 8px;
        font-weight: bold;
        padding: 8px 18px;
    }}
    QPushButton#launch_start:hover {{
        background-color: {t['accent_hover']};
        border-color: {t['accent_hover']};
    }}
    QPushButton#launch_start:pressed {{
        background-color: {t['accent_pressed']};
        border-color: {t['accent_pressed']};
    }}
    QPushButton#launch_start:disabled {{
        background-color: {t['disabled_bg']};
        color: {t['disabled_text']};
        border-color: {t['disabled_border']};
    }}

    /* Utility header ghost buttons */
    QPushButton#to_content, QPushButton#to_github {{
        background-color: transparent;
        color: {t['text_secondary']};
        border: 1px solid {t['card_border']};
        border-radius: 6px;
        padding: 4px 10px;
    }}
    QPushButton#to_content:hover, QPushButton#to_github:hover {{
        background-color: {t['card_bg']};
        color: {t['text']};
        border-color: {t['input_hover']};
    }}

    /* Accent subtle buttons (从OPF中获取 / 从版權頁获取) */
    QPushButton#from_opf, QPushButton#from_colophon {{
        background-color: {t['accent_soft']};
        color: {t['accent']};
        border: 1px solid {t['accent_soft_border']};
        border-radius: 6px;
        padding: 5px 12px;
        font-weight: bold;
    }}
    QPushButton#from_opf:hover, QPushButton#from_colophon:hover {{
        background-color: {t['accent']};
        color: {t['accent_text']};
        border-color: {t['accent']};
    }}
    QPushButton#from_opf:pressed, QPushButton#from_colophon:pressed {{
        background-color: {t['accent_pressed']};
        color: {t['accent_text']};
    }}

    /* Tabs */
    QTabWidget#info_inputer::pane {{
        background-color: {t['card_bg']};
        border: 1px solid {t['card_border']};
        border-radius: 10px;
        top: 0px;
        margin-top: 0px;
    }}
    QTabWidget#info_inputer::tab-bar {{
        alignment: left;
    }}
    QTabBar::tab {{
        background-color: transparent;
        color: {t['text_secondary']};
        border: none;
        border-bottom: 2px solid transparent;
        border-top-left-radius: 6px;
        border-top-right-radius: 6px;
        padding: 6px 14px;
        margin-right: 4px;
    }}
    QTabBar::tab:hover {{
        background-color: {t['hover_bg']};
        color: {t['text']};
    }}
    QTabBar::tab:selected {{
        color: {t['accent']};
        font-weight: bold;
        border-bottom: 2px solid {t['accent']};
        background-color: {t['card_bg']};
    }}

    /* Inputs */
    QLineEdit, QTextEdit {{
        background-color: {t['input_bg']};
        color: {t['text']};
        border: 1px solid {t['input_border']};
        border-radius: 6px;
        padding: 5px 9px;
        selection-background-color: {t['accent']};
        selection-color: {t['accent_text']};
    }}
    QLineEdit:hover, QTextEdit:hover {{
        border-color: {t['input_hover']};
    }}
    QLineEdit:focus, QTextEdit:focus {{
        border: 1.5px solid {t['accent']};
    }}
    QLineEdit:disabled, QTextEdit:disabled {{
        background-color: {t['disabled_bg']};
        color: {t['disabled_text']};
    }}

    /* Slim modern scrollbar */
    QScrollBar:vertical {{
        background: transparent;
        width: 8px;
        margin: 2px 1px 2px 1px;
    }}
    QScrollBar::handle:vertical {{
        background: {t['scroll_handle']};
        border-radius: 4px;
        min-height: 24px;
    }}
    QScrollBar::handle:vertical:hover {{
        background: {t['scroll_hover']};
    }}
    QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical,
    QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical {{
        background: transparent;
        height: 0px;
    }}
    """


def apply_modern_theme(panel, app=None, bk=None):
    """Apply OS default font, vector proxy style, and light/dark modern stylesheet."""
    if app is None:
        app = QtWidgets.QApplication.instance()
    dark = _is_dark_mode(app, bk)
    theme = _get_theme(dark)
    sys_font = resolve_system_ui_font(app)

    if app is not None:
        app.setFont(sys_font)
        if not isinstance(app.style(), _ModernStyle):
            app.setStyle(_ModernStyle(theme))
        else:
            app.style()._theme = theme

    panel.setFont(sys_font)
    panel.setStyleSheet(_build_stylesheet(theme, sys_font))
    return sys_font, theme


class Ui_panel(object):
    def setupUi(self, panel):
        panel.setObjectName("panel")
        panel.setWindowModality(_WindowModality.ApplicationModal)
        panel.setEnabled(True)
        panel.setAcceptDrops(True)

        app = QtWidgets.QApplication.instance()
        base_font = resolve_system_ui_font(app)
        if app is not None:
            app.setFont(base_font)
        panel.setFont(base_font)

        if isinstance(panel, QtWidgets.QMainWindow):
            self.centralwidget = QtWidgets.QWidget(panel)
            self.centralwidget.setObjectName("centralwidget")
            panel.setCentralWidget(self.centralwidget)
            root = self.centralwidget
        else:
            self.centralwidget = panel
            root = panel

        main_layout = QtWidgets.QVBoxLayout(root)
        main_layout.setContentsMargins(16, 14, 16, 16)
        main_layout.setSpacing(12)

        # Header bar: brand identity + quick utility buttons
        header_layout = QtWidgets.QHBoxLayout()
        header_layout.setContentsMargins(2, 0, 2, 0)
        header_layout.setSpacing(8)

        self.header_icon = QtWidgets.QLabel(root)
        self.header_icon.setObjectName("header_icon")
        self.header_icon.setSizePolicy(_SizePolicy.Fixed, _SizePolicy.Fixed)
        self.header_icon.setVisible(False)
        header_layout.addWidget(self.header_icon)

        self.header_title = QtWidgets.QLabel(root)
        self.header_title.setObjectName("header_title")
        self.header_title.setFont(_derive_font(base_font, delta_pt=3, bold=True))
        header_layout.addWidget(self.header_title)

        self.header_subtitle = QtWidgets.QLabel(root)
        self.header_subtitle.setObjectName("header_subtitle")
        self.header_subtitle.setFont(_derive_font(base_font, delta_pt=-1, bold=False))
        header_layout.addWidget(self.header_subtitle)

        header_layout.addStretch(1)

        self.to_content = QtWidgets.QPushButton(root)
        self.to_content.setObjectName("to_content")
        self.to_content.setCursor(QtGui.QCursor(_CursorShape.PointingHandCursor))
        self.to_content.setSizePolicy(_SizePolicy.Minimum, _SizePolicy.Fixed)
        header_layout.addWidget(self.to_content)

        self.to_github = QtWidgets.QPushButton(root)
        self.to_github.setObjectName("to_github")
        self.to_github.setCursor(QtGui.QCursor(_CursorShape.PointingHandCursor))
        self.to_github.setSizePolicy(_SizePolicy.Minimum, _SizePolicy.Fixed)
        header_layout.addWidget(self.to_github)

        main_layout.addLayout(header_layout, 0)

        # Top control row: left "功能选项" card + right action column ("开始" / "还原配置")
        top_layout = QtWidgets.QHBoxLayout()
        top_layout.setSpacing(12)

        self.func_option = _CardBox(root, subtle=False)
        self.func_option.setObjectName("func_option")
        self.func_option.setSizePolicy(_SizePolicy.Expanding, _SizePolicy.Preferred)

        func_body = self.func_option.body()
        func_layout = QtWidgets.QGridLayout(func_body)
        func_layout.setContentsMargins(2, 0, 2, 2)
        func_layout.setHorizontalSpacing(18)
        func_layout.setVerticalSpacing(8)

        self.auto_check = QtWidgets.QCheckBox(func_body)
        self.auto_check.setObjectName("auto_check")
        self.auto_check.setChecked(True)
        self.auto_check.setCursor(QtGui.QCursor(_CursorShape.PointingHandCursor))
        func_layout.addWidget(self.auto_check, 0, 0)

        self.t2s_check = QtWidgets.QCheckBox(func_body)
        self.t2s_check.setObjectName("t2s_check")
        self.t2s_check.setChecked(True)
        self.t2s_check.setCursor(QtGui.QCursor(_CursorShape.PointingHandCursor))
        func_layout.addWidget(self.t2s_check, 0, 1)

        self.sub_check = QtWidgets.QCheckBox(func_body)
        self.sub_check.setObjectName("sub_check")
        self.sub_check.setChecked(True)
        self.sub_check.setCursor(QtGui.QCursor(_CursorShape.PointingHandCursor))
        func_layout.addWidget(self.sub_check, 1, 0)

        self.cps_check = QtWidgets.QCheckBox(func_body)
        self.cps_check.setObjectName("cps_check")
        self.cps_check.setChecked(True)
        self.cps_check.setCursor(QtGui.QCursor(_CursorShape.PointingHandCursor))
        func_layout.addWidget(self.cps_check, 1, 1)

        func_layout.setColumnStretch(0, 1)
        func_layout.setColumnStretch(1, 1)

        top_layout.addWidget(self.func_option, 1)

        action_layout = QtWidgets.QVBoxLayout()
        action_layout.setContentsMargins(0, 0, 0, 0)
        action_layout.setSpacing(8)

        self.launch_start = QtWidgets.QPushButton(root)
        self.launch_start.setObjectName("launch_start")
        self.launch_start.setEnabled(False)
        self.launch_start.setFont(_derive_font(base_font, delta_pt=1, bold=True))
        self.launch_start.setCursor(QtGui.QCursor(_CursorShape.PointingHandCursor))
        self.launch_start.setSizePolicy(_SizePolicy.Minimum, _SizePolicy.Expanding)
        action_layout.addWidget(self.launch_start, 2)

        self.config_reset = QtWidgets.QPushButton(root)
        self.config_reset.setObjectName("config_reset")
        self.config_reset.setCursor(QtGui.QCursor(_CursorShape.PointingHandCursor))
        self.config_reset.setSizePolicy(_SizePolicy.Minimum, _SizePolicy.Preferred)
        action_layout.addWidget(self.config_reset, 1)

        top_layout.addLayout(action_layout, 0)
        main_layout.addLayout(top_layout, 0)

        # Bottom tabbed workspace ("自动化选项" / "书籍信息" / "制作信息" / "简介文本")
        self.info_inputer = QtWidgets.QTabWidget(root)
        self.info_inputer.setObjectName("info_inputer")
        self.info_inputer.setEnabled(True)
        self.info_inputer.setSizePolicy(_SizePolicy.Expanding, _SizePolicy.Expanding)
        self.info_inputer.setIconSize(QtCore.QSize(15, 15))
        self.info_inputer.setDocumentMode(False)
        self.info_inputer.setUsesScrollButtons(False)
        self.info_inputer.setMovable(False)
        self.info_inputer.tabBar().setCursor(QtGui.QCursor(_CursorShape.PointingHandCursor))

        # Tab 0: 自动化选项
        self.auto_option = QtWidgets.QWidget()
        self.auto_option.setObjectName("auto_option")
        auto_opt_layout = QtWidgets.QHBoxLayout(self.auto_option)
        auto_opt_layout.setContentsMargins(12, 12, 12, 12)
        auto_opt_layout.setSpacing(12)

        self.auto_flow = _CardBox(self.auto_option, subtle=True)
        self.auto_flow.setObjectName("auto_flow")
        self.auto_flow.setSizePolicy(_SizePolicy.Expanding, _SizePolicy.Preferred)

        flow_body = self.auto_flow.body()
        flow_layout = QtWidgets.QHBoxLayout(flow_body)
        flow_layout.setContentsMargins(0, 2, 0, 0)
        flow_layout.setSpacing(6)
        flow_layout.setAlignment(_Alignment.AlignLeft | _Alignment.AlignTop)

        flow_chk_side = max(16, min(20, int(round(QtGui.QFontMetrics(base_font).height() * 1.0))))

        flow_items = (
            ("flow_class", "label_class"),
            ("flow_tag", "label_tag"),
            ("flow_text", "label_text"),
            ("flow_title", "label_title"),
            ("flow_note", "label_note"),
            ("flow_image", "label_image"),
            ("flow_page", "label_page"),
        )
        self._flow_tiles = []
        for chk_name, lbl_name in flow_items:
            chk = QtWidgets.QCheckBox()
            chk.setObjectName(chk_name)
            chk.setChecked(True)
            setattr(self, chk_name, chk)

            lbl = QtWidgets.QLabel()
            lbl.setObjectName(lbl_name)
            lbl.setFont(base_font)
            lbl.setInputMethodHints(_InputMethodHint.ImhMultiLine)
            lbl.setTextFormat(_TextFormat.PlainText)
            lbl.setAlignment(_Alignment.AlignHCenter | _Alignment.AlignTop)
            lbl.setSizePolicy(_SizePolicy.Expanding, _SizePolicy.Minimum)
            setattr(self, lbl_name, lbl)

            tile = _FlowTile(chk, lbl, flow_body, check_size=flow_chk_side)
            self._flow_tiles.append(tile)
            flow_layout.addWidget(tile, 0, _Alignment.AlignLeft | _Alignment.AlignTop)

        auto_opt_layout.addWidget(self.auto_flow, 5)

        self.auto_func = _CardBox(self.auto_option, subtle=True)
        self.auto_func.setObjectName("auto_func")
        self.auto_func.setSizePolicy(_SizePolicy.Preferred, _SizePolicy.Preferred)

        auto_func_body = self.auto_func.body()
        auto_func_layout = QtWidgets.QVBoxLayout(auto_func_body)
        auto_func_layout.setContentsMargins(2, 2, 2, 2)
        auto_func_layout.setSpacing(6)

        self.chk_check = QtWidgets.QCheckBox(auto_func_body)
        self.chk_check.setObjectName("chk_check")
        self.chk_check.setChecked(True)
        self.chk_check.setCursor(QtGui.QCursor(_CursorShape.PointingHandCursor))
        auto_func_layout.addWidget(self.chk_check)

        self.tem_check = QtWidgets.QCheckBox(auto_func_body)
        self.tem_check.setObjectName("tem_check")
        self.tem_check.setChecked(True)
        self.tem_check.setCursor(QtGui.QCursor(_CursorShape.PointingHandCursor))
        auto_func_layout.addWidget(self.tem_check)

        self.del_check = QtWidgets.QCheckBox(auto_func_body)
        self.del_check.setObjectName("del_check")
        self.del_check.setChecked(True)
        self.del_check.setCursor(QtGui.QCursor(_CursorShape.PointingHandCursor))
        auto_func_layout.addWidget(self.del_check)

        self.orig_check = QtWidgets.QCheckBox(auto_func_body)
        self.orig_check.setObjectName("orig_check")
        self.orig_check.setChecked(False)
        self.orig_check.setCursor(QtGui.QCursor(_CursorShape.PointingHandCursor))
        auto_func_layout.addWidget(self.orig_check)
        auto_func_layout.addStretch(1)

        auto_opt_layout.addWidget(self.auto_func, 2)
        self.info_inputer.addTab(self.auto_option, "")

        # Shared system-derived fonts for form tabs (no hardcoded 11pt / no faux-bold)
        label_font = _derive_font(base_font, delta_pt=0, bold=True)
        input_font = _derive_font(base_font, delta_pt=0, bold=False)

        # Tab 1: 书籍信息
        self.book_info = QtWidgets.QWidget()
        self.book_info.setObjectName("book_info")
        book_layout = QtWidgets.QGridLayout(self.book_info)
        book_layout.setContentsMargins(14, 14, 14, 14)
        book_layout.setHorizontalSpacing(10)
        book_layout.setVerticalSpacing(10)

        self.lable_title = QtWidgets.QLabel(self.book_info)
        self.lable_title.setObjectName("lable_title")
        self.lable_title.setProperty("role", "formLabel")
        self.lable_title.setFont(label_font)
        self.lable_title.setAlignment(_Alignment.AlignRight | _Alignment.AlignVCenter)
        book_layout.addWidget(self.lable_title, 0, 0)

        title_row = QtWidgets.QHBoxLayout()
        title_row.setSpacing(8)

        self.title = QtWidgets.QLineEdit(self.book_info)
        self.title.setObjectName("title")
        self.title.setFont(input_font)
        self.title.setAlignment(_Alignment.AlignLeading | _Alignment.AlignVCenter)
        self.title.setClearButtonEnabled(True)
        self.title.setSizePolicy(_SizePolicy.Expanding, _SizePolicy.Preferred)
        title_row.addWidget(self.title, 3)

        self.volume = QtWidgets.QLineEdit(self.book_info)
        self.volume.setObjectName("volume")
        self.volume.setFont(input_font)
        self.volume.setAlignment(_Alignment.AlignLeading | _Alignment.AlignVCenter)
        self.volume.setClearButtonEnabled(True)
        self.volume.setSizePolicy(_SizePolicy.Expanding, _SizePolicy.Preferred)
        title_row.addWidget(self.volume, 1)

        book_layout.addLayout(title_row, 0, 1)

        self.lable_subtitle = QtWidgets.QLabel(self.book_info)
        self.lable_subtitle.setObjectName("lable_subtitle")
        self.lable_subtitle.setProperty("role", "formLabel")
        self.lable_subtitle.setFont(label_font)
        self.lable_subtitle.setAlignment(_Alignment.AlignRight | _Alignment.AlignVCenter)
        book_layout.addWidget(self.lable_subtitle, 1, 0)

        self.subtitle = QtWidgets.QLineEdit(self.book_info)
        self.subtitle.setObjectName("subtitle")
        self.subtitle.setFont(input_font)
        self.subtitle.setAlignment(_Alignment.AlignLeading | _Alignment.AlignVCenter)
        self.subtitle.setClearButtonEnabled(True)
        self.subtitle.setSizePolicy(_SizePolicy.Expanding, _SizePolicy.Preferred)
        book_layout.addWidget(self.subtitle, 1, 1)

        self.lable_isbn = QtWidgets.QLabel(self.book_info)
        self.lable_isbn.setObjectName("lable_isbn")
        self.lable_isbn.setProperty("role", "formLabel")
        self.lable_isbn.setFont(label_font)
        self.lable_isbn.setAlignment(_Alignment.AlignRight | _Alignment.AlignVCenter)
        book_layout.addWidget(self.lable_isbn, 2, 0)

        isbn_row = QtWidgets.QHBoxLayout()
        isbn_row.setSpacing(8)

        self.isbn = QtWidgets.QLineEdit(self.book_info)
        self.isbn.setObjectName("isbn")
        self.isbn.setFont(input_font)
        self.isbn.setInputMethodHints(
            _InputMethodHint.ImhDigitsOnly | _InputMethodHint.ImhPreferNumbers
        )
        self.isbn.setAlignment(_Alignment.AlignLeading | _Alignment.AlignVCenter)
        self.isbn.setClearButtonEnabled(True)
        self.isbn.setSizePolicy(_SizePolicy.Expanding, _SizePolicy.Preferred)
        isbn_row.addWidget(self.isbn, 3)

        self.from_opf = QtWidgets.QPushButton(self.book_info)
        self.from_opf.setObjectName("from_opf")
        self.from_opf.setFont(label_font)
        self.from_opf.setCursor(QtGui.QCursor(_CursorShape.PointingHandCursor))
        self.from_opf.setSizePolicy(_SizePolicy.Minimum, _SizePolicy.Preferred)
        isbn_row.addWidget(self.from_opf, 2)

        book_layout.addLayout(isbn_row, 2, 1)
        book_layout.setColumnStretch(0, 0)
        book_layout.setColumnStretch(1, 1)
        book_layout.setRowStretch(3, 1)
        self.info_inputer.addTab(self.book_info, "")

        # Tab 2: 制作信息
        self.edit_info = QtWidgets.QWidget()
        self.edit_info.setObjectName("edit_info")
        edit_layout = QtWidgets.QGridLayout(self.edit_info)
        edit_layout.setContentsMargins(14, 14, 14, 14)
        edit_layout.setHorizontalSpacing(10)
        edit_layout.setVerticalSpacing(10)

        edit_fields = (
            (0, 0, "lable_writer", "writer"),
            (0, 2, "lable_painter", "painter"),
            (1, 0, "lable_translator", "translator"),
            (1, 2, "lable_introducer", "introducer"),
            (2, 0, "lable_inputer", "inputer"),
            (2, 2, "lable_epuber", "epuber"),
        )
        for row, col, lbl_name, edit_name in edit_fields:
            lbl = QtWidgets.QLabel(self.edit_info)
            lbl.setObjectName(lbl_name)
            lbl.setProperty("role", "formLabel")
            lbl.setFont(label_font)
            lbl.setAlignment(_Alignment.AlignRight | _Alignment.AlignVCenter)
            setattr(self, lbl_name, lbl)
            edit_layout.addWidget(lbl, row, col)

            line_edit = QtWidgets.QLineEdit(self.edit_info)
            line_edit.setObjectName(edit_name)
            line_edit.setFont(input_font)
            line_edit.setAlignment(_Alignment.AlignLeading | _Alignment.AlignVCenter)
            line_edit.setClearButtonEnabled(True)
            line_edit.setSizePolicy(_SizePolicy.Expanding, _SizePolicy.Preferred)
            setattr(self, edit_name, line_edit)
            edit_layout.addWidget(line_edit, row, col + 1)

        self.from_colophon = QtWidgets.QPushButton(self.edit_info)
        self.from_colophon.setObjectName("from_colophon")
        self.from_colophon.setFont(label_font)
        self.from_colophon.setCursor(QtGui.QCursor(_CursorShape.PointingHandCursor))
        self.from_colophon.setSizePolicy(_SizePolicy.Expanding, _SizePolicy.Preferred)
        edit_layout.addWidget(self.from_colophon, 3, 0, 1, 4)

        edit_layout.setColumnStretch(0, 0)
        edit_layout.setColumnStretch(1, 1)
        edit_layout.setColumnStretch(2, 0)
        edit_layout.setColumnStretch(3, 1)
        edit_layout.setRowStretch(4, 1)
        self.info_inputer.addTab(self.edit_info, "")

        # Tab 3: 简介文本
        self.summary_inputer = QtWidgets.QWidget()
        self.summary_inputer.setObjectName("summary_inputer")
        summary_layout = QtWidgets.QVBoxLayout(self.summary_inputer)
        summary_layout.setContentsMargins(14, 14, 14, 14)

        self.summary = QtWidgets.QTextEdit(self.summary_inputer)
        self.summary.setObjectName("summary")
        self.summary.setFont(input_font)
        self.summary.setSizePolicy(_SizePolicy.Expanding, _SizePolicy.Ignored)
        self.summary.setMinimumHeight(
            max(84, QtGui.QFontMetrics(input_font).lineSpacing() * 4 + 14)
        )
        self.summary.viewport().setCursor(QtGui.QCursor(_CursorShape.IBeamCursor))
        self.summary.setAcceptDrops(True)
        self.summary.setFrameShape(_FrameShape.NoFrame)
        self.summary.setVerticalScrollBarPolicy(_ScrollBarPolicy.ScrollBarAsNeeded)
        self.summary.setHorizontalScrollBarPolicy(_ScrollBarPolicy.ScrollBarAlwaysOff)
        self.summary.setTabChangesFocus(True)
        self.summary.setAcceptRichText(False)
        summary_layout.addWidget(self.summary)
        self.info_inputer.addTab(self.summary_inputer, "")

        main_layout.addWidget(self.info_inputer, 1)

        self.retranslateUi(panel)
        self.info_inputer.setCurrentIndex(0)
        self.auto_check.toggled.connect(self.info_inputer.setVisible)
        self.auto_check.toggled.connect(self.info_inputer.setEnabled)
        QtCore.QMetaObject.connectSlotsByName(panel)

        panel.setTabOrder(self.auto_check, self.t2s_check)
        panel.setTabOrder(self.t2s_check, self.sub_check)
        panel.setTabOrder(self.sub_check, self.cps_check)
        panel.setTabOrder(self.cps_check, self.to_content)
        panel.setTabOrder(self.to_content, self.to_github)
        panel.setTabOrder(self.to_github, self.launch_start)
        panel.setTabOrder(self.launch_start, self.config_reset)
        panel.setTabOrder(self.config_reset, self.info_inputer)
        panel.setTabOrder(self.info_inputer, self.flow_class)
        panel.setTabOrder(self.flow_class, self.flow_tag)
        panel.setTabOrder(self.flow_tag, self.flow_text)
        panel.setTabOrder(self.flow_text, self.flow_title)
        panel.setTabOrder(self.flow_title, self.flow_note)
        panel.setTabOrder(self.flow_note, self.flow_image)
        panel.setTabOrder(self.flow_image, self.flow_page)
        panel.setTabOrder(self.flow_page, self.chk_check)
        panel.setTabOrder(self.chk_check, self.tem_check)
        panel.setTabOrder(self.tem_check, self.del_check)
        panel.setTabOrder(self.del_check, self.orig_check)
        panel.setTabOrder(self.orig_check, self.title)
        panel.setTabOrder(self.title, self.volume)
        panel.setTabOrder(self.volume, self.subtitle)
        panel.setTabOrder(self.subtitle, self.isbn)
        panel.setTabOrder(self.isbn, self.from_opf)
        panel.setTabOrder(self.from_opf, self.writer)
        panel.setTabOrder(self.writer, self.painter)
        panel.setTabOrder(self.painter, self.translator)
        panel.setTabOrder(self.translator, self.introducer)
        panel.setTabOrder(self.introducer, self.inputer)
        panel.setTabOrder(self.inputer, self.epuber)
        panel.setTabOrder(self.epuber, self.from_colophon)
        panel.setTabOrder(self.from_colophon, self.summary)

    def set_header_icon(self, icon_path):
        pix = QtGui.QPixmap(icon_path)
        if not pix.isNull():
            scaled = pix.scaled(
                22,
                22,
                _AspectRatioMode.KeepAspectRatio,
                _TransformationMode.SmoothTransformation,
            )
            self.header_icon.setPixmap(scaled)
            self.header_icon.setVisible(True)

    def retranslateUi(self, panel):
        _translate = QtCore.QCoreApplication.translate
        panel.setWindowTitle(_translate("panel", "STERA-X"))
        self.header_title.setText(_translate("panel", "STERA-X"))
        self.header_subtitle.setText(_translate("panel", "V1.4.0"))
        self.func_option.setTitle(_translate("panel", "功能选项"))
        self.t2s_check.setText(_translate("panel", "繁简转换"))
        self.cps_check.setText(_translate("panel", "图片压缩"))
        self.sub_check.setText(_translate("panel", "字体子集化"))
        self.auto_check.setText(_translate("panel", "自动化处理"))
        self.to_github.setText(_translate("panel", "访问主页"))
        self.to_content.setText(_translate("panel", "打开目录"))
        self.auto_flow.setTitle(_translate("panel", "自动化流程"))
        self.label_class.setText(_translate("panel", "样\n式\n整\n理"))
        self.label_text.setText(_translate("panel", "文\n本\n处\n理"))
        self.label_page.setText(_translate("panel", "页\n面\n复\n查"))
        self.label_image.setText(_translate("panel", "图\n片\n版\n式"))
        self.label_note.setText(_translate("panel", "注\n释\n生\n成"))
        self.label_title.setText(_translate("panel", "章\n节\n重\n构"))
        self.label_tag.setText(_translate("panel", "标\n签\n规\n范"))
        self.auto_func.setTitle(_translate("panel", "附加功能"))
        self.chk_check.setText(_translate("panel", "样式检查"))
        self.tem_check.setText(_translate("panel", "生成标准模板"))
        self.del_check.setText(_translate("panel", "清理多余文件"))
        self.orig_check.setText(_translate("panel", "按照原版处理"))
        self.orig_check.setToolTip(_translate("panel", "勾选后，标题去重、.cut分段符与注释生成将使用原版处理方式"))
        self.info_inputer.setTabText(
            self.info_inputer.indexOf(self.auto_option),
            _translate("panel", "自动化选项"),
        )
        self.lable_title.setText(_translate("panel", "书名"))
        self.lable_subtitle.setText(_translate("panel", "副标题"))
        self.subtitle.setPlaceholderText(_translate("panel", "副标题"))
        self.title.setPlaceholderText(_translate("panel", "标题（必填）"))
        self.lable_isbn.setText(_translate("panel", "ISBN"))
        self.volume.setPlaceholderText(_translate("panel", "卷号"))
        self.isbn.setPlaceholderText(_translate("panel", "13位数字（必填）"))
        self.from_opf.setText(_translate("panel", "从OPF中获取"))
        self.info_inputer.setTabText(
            self.info_inputer.indexOf(self.book_info),
            _translate("panel", "书籍信息"),
        )
        self.lable_writer.setText(_translate("panel", "作者"))
        self.writer.setPlaceholderText(_translate("panel", "（必填）"))
        self.introducer.setPlaceholderText(_translate("panel", "（必填）"))
        self.painter.setPlaceholderText(_translate("panel", "（必填）"))
        self.translator.setPlaceholderText(_translate("panel", "（必填）"))
        self.lable_epuber.setText(_translate("panel", "EPUB"))
        self.lable_painter.setText(_translate("panel", "插画"))
        self.epuber.setPlaceholderText(_translate("panel", "（必填）"))
        self.inputer.setPlaceholderText(_translate("panel", "（必填）"))
        self.lable_inputer.setText(_translate("panel", "录入"))
        self.lable_introducer.setText(_translate("panel", "图源"))
        self.lable_translator.setText(_translate("panel", "译者"))
        self.from_colophon.setText(_translate("panel", "从版權頁获取"))
        self.info_inputer.setTabText(
            self.info_inputer.indexOf(self.edit_info),
            _translate("panel", "制作信息"),
        )
        self.summary.setPlaceholderText(_translate("panel", "（若留空则不生成简介页）"))
        self.info_inputer.setTabText(
            self.info_inputer.indexOf(self.summary_inputer),
            _translate("panel", "简介文本"),
        )
        self.launch_start.setText(_translate("panel", "开始"))
        self.config_reset.setText(_translate("panel", "还原配置"))
        for tile in getattr(self, '_flow_tiles', ()):
            tile.sync_bounds()
