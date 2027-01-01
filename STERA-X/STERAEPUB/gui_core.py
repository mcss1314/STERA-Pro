#!/usr/bin/env python3
# -*- coding: utf-8 -*-
from regex import compile
from html import unescape
from os import path, remove
from sys import argv, platform
from json import loads, dumps
from subprocess import call
from urllib.parse import unquote
from .userpanel_ui import (
    QtCore,
    QtGui,
    QtWidgets,
    Ui_panel,
    apply_modern_theme,
    resolve_system_ui_font,
)
try:
    from os import startfile
except ImportError:
    startfile = None

# 用户面板UI
f2p, gettit, getisbn, getsub, getvol, getsum, setsum, chkisbn = (
    compile(r'[ａ-ｚＡ-Ｚ０-９]'),
    compile(r'<dc:title.*?>\s*([^<>]*?)\s*</dc:title>'),
    compile(r'(?i)<dc:identifier.*?>[^<>]*?isbn[^<>]*?([\d\s-]+)</dc:identifier>'),
    compile(r'[~～\s](\S*?[^\d\sA-z]\S*?)(?:[~～\s]|$)'),
    compile(r'([(（【〈-])?(\d+)(?(1)[)）】〉]|(?:[\s.-]|$))'),
    compile(r'(?:^[\s\S]+<body.*?>\s*|\s*</body>[\s\S]+$)|(?<=<p)[^>]+|(?<=<br)[^/]+'),
    compile(r'<[^>]+>'),
    compile(r'\D+'),
)

_NAV_TOC_PAT = compile(
    r'(?is)<nav\b[^>]*\bepub:type\s*=\s*["\'](?:[^"\']*\s)?toc(?:\s[^"\']*)?["\'][^>]*>([\s\S]*?)</nav>'
)
_NAV_LINK_PAT = compile(r'(?is)<a\b[^>]*\bhref\s*=\s*["\']([^"\']+)["\'][^>]*>([\s\S]*?)</a>')
_BODY_PAT = compile(r'(?is)<body\b[^>]*>([\s\S]*?)</body>')
_STRIP_NON_TEXT_PAT = compile(
    r'(?is)<(?:script|style|rt|rp)\b[^>]*>[\s\S]*?</(?:script|style|rt|rp)>'
)
_TABLE_CELL_SEP_PAT = compile(r'(?is)</t[dh]\s*>\s*<t[dh]\b[^>]*>')
_LINE_BREAK_PAT = compile(
    r'(?is)<br\b[^>]*>|<\s*/?\s*(?:p|div|li|tr|h[1-6]|dt|dd|section|article|blockquote)\b[^>]*>'
)
_INLINE_LABEL_SPLIT_PAT = compile(
    r'(?=(?:作[\s　]*者|插[\s　]*[畫画]|[譯译][\s　]*者)[\s　]*[：:／/])'
)
_COLOPHON_FIELD_PATS = (
    ('writer', compile(r'^[\s　]*作[\s　]*者(?:[\s　]*[：:／/][\s　]*|[\s　]+)(.+)$')),
    ('painter', compile(r'^[\s　]*插[\s　]*[畫画](?:[\s　]*[：:／/][\s　]*|[\s　]+)(.+)$')),
    ('translator', compile(r'^[\s　]*[譯译][\s　]*者(?:[\s　]*[：:／/][\s　]*|[\s　]+)(.+)$')),
)


def _find_colophon_page_id(bk):
    if not hasattr(bk, 'getnavid'):
        return None
    navid = bk.getnavid()
    if not navid:
        return None
    nav_html = bk.readfile(navid)
    if not nav_html:
        return None
    m_toc = _NAV_TOC_PAT.search(nav_html)
    if not m_toc:
        return None
    for m_link in _NAV_LINK_PAT.finditer(m_toc.group(1)):
        href, inner = m_link.group(1), m_link.group(2)
        title = unescape(setsum.sub('', inner)).strip(' \t\r\n\u3000\xa0')
        if title == '版權頁':
            bsn = href.split('#', 1)[0].strip().rsplit('/', 1)[-1]
            if not bsn:
                return None
            pid = bk.basename_to_id(bsn)
            if not pid:
                pid = bk.basename_to_id(unquote(bsn))
            return pid
    return None


def _parse_colophon_credits(xhtml):
    m_body = _BODY_PAT.search(xhtml)
    text = m_body.group(1) if m_body else xhtml
    text = _STRIP_NON_TEXT_PAT.sub('', text)
    text = _TABLE_CELL_SEP_PAT.sub('：', text)
    text = _LINE_BREAK_PAT.sub('\n', text)
    text = unescape(setsum.sub('', text))

    result = {}
    for raw_line in text.splitlines():
        for segment in _INLINE_LABEL_SPLIT_PAT.split(raw_line):
            line = segment.strip(' \t\r\n\u3000\xa0')
            if not line:
                continue
            for key, pat in _COLOPHON_FIELD_PATS:
                if key in result:
                    continue
                m = pat.match(line)
                if m:
                    val = m.group(1).strip(' \t\r\n\u3000\xa0')
                    if val:
                        result[key] = val
                    break
        if len(result) == 3:
            break
    return result


def _enable_high_dpi():
    if QtCore.qVersion().startswith('5.'):
        for attr_name in ('AA_EnableHighDpiScaling', 'AA_UseHighDpiPixmaps'):
            attr = getattr(QtCore.Qt, attr_name, None)
            if attr is not None:
                QtCore.QCoreApplication.setAttribute(attr, True)
    rounding_enum = getattr(QtCore.Qt, 'HighDpiScaleFactorRoundingPolicy', None)
    if rounding_enum is not None and hasattr(QtGui.QGuiApplication, 'setHighDpiScaleFactorRoundingPolicy'):
        QtGui.QGuiApplication.setHighDpiScaleFactorRoundingPolicy(rounding_enum.PassThrough)


def launch(bk):
    app = QtWidgets.QApplication.instance()
    if app is None:
        _enable_high_dpi()
        app = QtWidgets.QApplication(argv)
    app.setFont(resolve_system_ui_font(app))
    win = QtWidgets.QMainWindow()
    ui = UI(win, bk)
    if hasattr(app, 'exec'):
        app.exec()
    else:
        app.exec_()
    return ui.para


def getstr(qtext):
    try:
        return qtext.text().strip()
    except Exception:
        return ''


class UI(Ui_panel):
    def __init__(self, panel, bk):
        sdir, self.bk, self.panel = path.join(bk._w.plugin_dir, bk._w.plugin_name), bk, panel
        self.config, self.para = path.join(sdir, 'config.json'), None
        self.setupUi(panel)
        apply_modern_theme(panel, QtWidgets.QApplication.instance(), bk)

        icon_path = path.join(sdir, 'plugin.png')
        if path.exists(icon_path):
            panel.setWindowIcon(QtGui.QIcon(icon_path))
            self.set_header_icon(icon_path)

        # Ensure QSS polish is applied before computing baseline expanded width
        self._polish_tree()
        self._activate_layouts()
        self._base_width = max(560, panel.sizeHint().width())

        self.auto_check.toggled.connect(self._update_panel_size)
        self.load_config()
        self._update_panel_size(self.auto_check.isChecked())

        self.auto_check.toggled.connect(self.check_input)
        self.t2s_check.toggled.connect(self.check_input)
        self.cps_check.toggled.connect(self.check_input)
        self.sub_check.toggled.connect(self.check_input)
        self.chk_check.toggled.connect(self.check_input)
        self.tem_check.toggled.connect(self.check_input)
        self.del_check.toggled.connect(self.check_input)
        self.orig_check.toggled.connect(self.check_input)
        self.flow_class.toggled.connect(self.check_input)
        self.flow_tag.toggled.connect(self.check_input)
        self.flow_text.toggled.connect(self.check_input)
        self.flow_title.toggled.connect(self.check_input)
        self.flow_note.toggled.connect(self.check_input)
        self.flow_image.toggled.connect(self.check_input)
        self.flow_page.toggled.connect(self.check_input)
        self.isbn.textChanged.connect(self._sanitize_isbn)
        self.title.textChanged.connect(self.check_input)
        self.subtitle.textChanged.connect(self.check_input)
        self.volume.textChanged.connect(self.check_input)
        self.isbn.textChanged.connect(self.check_input)
        self.writer.textChanged.connect(self.check_input)
        self.painter.textChanged.connect(self.check_input)
        self.translator.textChanged.connect(self.check_input)
        self.introducer.textChanged.connect(self.check_input)
        self.inputer.textChanged.connect(self.check_input)
        self.epuber.textChanged.connect(self.check_input)
        self.summary.textChanged.connect(self.check_input)
        self.launch_start.clicked.connect(self.submit)
        self.config_reset.clicked.connect(self.reset_config)
        self.to_content.clicked.connect(lambda: self.to_fold(sdir))
        self.to_github.clicked.connect(lambda: QtGui.QDesktopServices.openUrl(
            QtCore.QUrl('https://github.com/Minami926494/STERA')))
        self.from_opf.clicked.connect(self.get_opfinfo)
        self.from_colophon.clicked.connect(self.get_colophoninfo)
        self.check_input()
        panel.show()

    def _activate_layouts(self):
        self._polish_tree()
        central = self.panel.centralWidget() if hasattr(self.panel, 'centralWidget') else None
        if central is not None and central.layout() is not None:
            central.layout().invalidate()
            central.layout().activate()
        if self.panel.layout() is not None:
            self.panel.layout().invalidate()
            self.panel.layout().activate()

    def _polish_tree(self):
        self.panel.ensurePolished()
        for child in self.panel.findChildren(QtWidgets.QWidget):
            child.ensurePolished()

    def _update_panel_size(self, expanded):
        self.info_inputer.setVisible(expanded)
        self.info_inputer.setEnabled(expanded)
        self._activate_layouts()
        hint = self.panel.sizeHint()
        min_hint = self.panel.minimumSizeHint()
        self._base_width = max(self._base_width, min_hint.width())
        target_w = max(self._base_width, self.panel.width() if self.panel.isVisible() else 0)
        min_w = max(min_hint.width(), 440)
        min_h = min_hint.height()
        target_h = max(min_h, hint.height())
        self.panel.setMinimumSize(min_w, min_h)
        self.panel.resize(target_w, target_h)

    def _sanitize_isbn(self):
        cleaned = chkisbn.sub('', self.isbn.text())[:13]
        if cleaned != self.isbn.text():
            self.isbn.setText(cleaned)

    def load_config(self):
        if path.exists(self.config):
            try:
                with open(self.config, encoding='utf-8') as config:
                    para = loads(config.read())
            except Exception:
                return
            if not isinstance(para, dict):
                return
            self.auto_check.setChecked(bool(para.get('auto', True)))
            self.t2s_check.setChecked(bool(para.get('t2s', True)))
            self.sub_check.setChecked(bool(para.get('sub', True)))
            self.cps_check.setChecked(bool(para.get('cps', True)))
            self.chk_check.setChecked(bool(para.get('chk', True)))
            self.tem_check.setChecked(bool(para.get('tem', True)))
            self.del_check.setChecked(bool(para.get('del', True)))
            self.orig_check.setChecked(bool(para.get('orig', False)))
            self.flow_class.setChecked(bool(para.get('flow_class', True)))
            self.flow_tag.setChecked(bool(para.get('flow_tag', True)))
            self.flow_text.setChecked(bool(para.get('flow_text', True)))
            self.flow_title.setChecked(bool(para.get('flow_title', True)))
            self.flow_note.setChecked(bool(para.get('flow_note', True)))
            self.flow_image.setChecked(bool(para.get('flow_image', True)))
            self.flow_page.setChecked(bool(para.get('flow_page', True)))
            self.title.setText(str(para.get('tit') or ''))
            self.volume.setText(str(para.get('vol') or ''))
            self.subtitle.setText(str(para.get('stit') or ''))
            self.isbn.setText(str(para.get('isbn') or ''))
            self.writer.setText(str(para.get('writer') or ''))
            self.painter.setText(str(para.get('painter') or ''))
            self.translator.setText(str(para.get('translator') or ''))
            self.introducer.setText(str(para.get('introducer') or ''))
            self.inputer.setText(str(para.get('inputer') or ''))
            self.epuber.setText(str(para.get('epuber') or ''))
            self.summary.setPlainText(unescape(setsum.sub('', str(para.get('summary') or ''))))

    def reset_config(self):
        if path.exists(self.config):
            try:
                remove(self.config)
            except OSError:
                pass
        self.auto_check.setChecked(True)
        self.t2s_check.setChecked(True)
        self.sub_check.setChecked(True)
        self.cps_check.setChecked(True)
        self.chk_check.setChecked(True)
        self.tem_check.setChecked(True)
        self.del_check.setChecked(True)
        self.orig_check.setChecked(False)
        self.flow_class.setChecked(True)
        self.flow_tag.setChecked(True)
        self.flow_text.setChecked(True)
        self.flow_title.setChecked(True)
        self.flow_note.setChecked(True)
        self.flow_image.setChecked(True)
        self.flow_page.setChecked(True)
        self.title.setText('')
        self.volume.setText('')
        self.subtitle.setText('')
        self.isbn.setText('')
        self.writer.setText('')
        self.painter.setText('')
        self.translator.setText('')
        self.introducer.setText('')
        self.inputer.setText('')
        self.epuber.setText('')
        self.summary.setPlainText('')

    def check_input(self):
        if self.auto_check.isChecked():
            required = (
                ('书名', self.title),
                ('ISBN', self.isbn),
                ('作者', self.writer),
                ('插画', self.painter),
                ('译者', self.translator),
                ('图源', self.introducer),
                ('录入', self.inputer),
                ('EPUB', self.epuber),
            )
            missing = [label for label, field in required if not len(getstr(field))]
            has_flow = (
                self.flow_class.isChecked()
                or self.flow_tag.isChecked()
                or self.flow_text.isChecked()
                or self.flow_title.isChecked()
                or self.flow_note.isChecked()
                or self.flow_image.isChecked()
                or self.flow_page.isChecked()
            )
            enabled = (not missing) and has_flow
            if enabled:
                self.launch_start.setToolTip('')
            elif missing:
                self.launch_start.setToolTip('请填写必填项：' + '、'.join(missing))
            else:
                self.launch_start.setToolTip('请至少勾选一项自动化流程')
        else:
            enabled = bool(
                self.t2s_check.isChecked()
                or self.cps_check.isChecked()
                or self.sub_check.isChecked()
            )
            self.launch_start.setToolTip('' if enabled else '请至少勾选一项功能选项')
        self.launch_start.setEnabled(enabled)

    def get_opfinfo(self):
        raw_meta = self.bk.getmetadataxml() or ''
        meta = f2p.sub(lambda x: chr(ord(x.group(0)) - 65248),
                       raw_meta)
        tit, isbn = gettit.search(meta), getisbn.search(meta)
        if tit:
            title = unescape(tit.group(1))
            vol = getvol.search(title)
            if vol:
                title = title.replace(vol.group(0), '')
                self.volume.setText(vol.group(2).zfill(2))
            else:
                self.volume.setText('')
            sub = getsub.search(title)
            if sub:
                title = title.replace(sub.group(0), '')
                self.subtitle.setText(sub.group(1))
            else:
                self.subtitle.setText('')
            self.title.setText(title.strip())
        self.isbn.setText(isbn.group(1) if isbn else '')

    def get_colophoninfo(self):
        try:
            pid = _find_colophon_page_id(self.bk)
            if not pid:
                return
            xhtml = self.bk.readfile(pid)
            if not xhtml:
                return
        except Exception:
            return
        credits = _parse_colophon_credits(xhtml)
        if 'writer' in credits:
            self.writer.setText(credits['writer'])
        if 'painter' in credits:
            self.painter.setText(credits['painter'])
        if 'translator' in credits:
            self.translator.setText(credits['translator'])

    def to_fold(self, sdir):
        if startfile is not None:
            try:
                startfile(sdir)
                return
            except Exception:
                pass
        if QtGui.QDesktopServices.openUrl(QtCore.QUrl.fromLocalFile(sdir)):
            return
        cmd = 'open' if platform == 'darwin' else 'xdg-open'
        try:
            call((cmd, sdir))
        except Exception:
            pass

    def submit(self):
        self.para = {
            'auto': self.auto_check.isChecked(),
            't2s': self.t2s_check.isChecked(),
            'sub': self.sub_check.isChecked(),
            'cps': self.cps_check.isChecked(),
            'chk': self.chk_check.isChecked(),
            'tem': self.tem_check.isChecked(),
            'del': self.del_check.isChecked(),
            'orig': self.orig_check.isChecked(),
            'flow_class': self.flow_class.isChecked(),
            'flow_tag': self.flow_tag.isChecked(),
            'flow_text': self.flow_text.isChecked(),
            'flow_title': self.flow_title.isChecked(),
            'flow_note': self.flow_note.isChecked(),
            'flow_image': self.flow_image.isChecked(),
            'flow_page': self.flow_page.isChecked(),
            'tit': getstr(self.title),
            'vol': getstr(self.volume),
            'stit': getstr(self.subtitle),
            'isbn': getstr(self.isbn),
            'writer': getstr(self.writer),
            'painter': getstr(self.painter),
            'translator': getstr(self.translator),
            'introducer': getstr(self.introducer),
            'inputer': getstr(self.inputer),
            'epuber': getstr(self.epuber),
            'summary': getsum.sub('', self.summary.toHtml()) if self.summary.toPlainText() else '',
        }
        with open(self.config, mode='w', encoding='utf-8') as config:
            config.write(dumps(self.para))
        QtCore.QCoreApplication.quit()
