#!/usr/bin/env python3
# -*- coding: utf-8 -*-
import logging
import os
from concurrent.futures import ThreadPoolExecutor
from io import BytesIO
from html import unescape
from sys import stdout
from urllib.parse import quote, unquote
from css_parser import CSSParser
from fontTools.pens.cu2quPen import Cu2QuPen
from fontTools.pens.ttGlyphPen import TTGlyphPen
from fontTools.subset import load_font, Subsetter, Options
from fontTools.ttLib import TTFont, TTCollection, newTable
from lxml.html import HTMLParser, document_fromstring
from regex import compile, escape
from .clear_core import getbsn

# 字体子集化
white_clear = compile(r'[\s　]+')
html_clear = compile(
    r'(?is)(?:<!--(?:(?!-->).)*?-->|<script\b[^>]*>[\s\S]*?</script>|<style\b[^>]*>[\s\S]*?</style>)'
)
css_comment = compile(r'/\*[\s\S]*?\*/')
css_import = compile(r'(?i)@import\s+(?:url\(\s*)?[\'"]?([^\'"()\s;]+)[\'"]?\s*\)?[^;]*;')
css_link = compile(r'(?i)<link[^>]*?href=[\'"]([^\'"]+)[\'"]')
style_font = compile(r'(?is)<style[^>]*?>([\s\S]*?)</style>')
line_font = compile(r'(?i)(?:^|[;\s])font-family\s*:\s*([^;]+?)(?:\s*(!important))?\s*(?:;|$)')
_LINE_FONT_SHORTHAND = compile(r'(?i)(?:^|[;\s])font\s*:\s*([^;]+?)(?:\s*(!important))?\s*(?:;|$)')
_FONT_SHORTHAND_SIZE = compile(
    r'(?i)(?:^|\s)(?:\d*\.?\d+(?:px|pt|em|rem|ex|ch|vw|vh|vmin|vmax|%|cm|mm|in|pc|q)'
    r'|xx-small|x-small|small|medium|large|x-large|xx-large|smaller|larger)'
    r'(?:\s*/\s*(?:normal|\d*\.?\d+(?:px|pt|em|rem|%|cm|mm|in|pc|q)?))?\s+(.+)$'
)
_PSEUDO_CONTENT_STR = compile(r'"((?:\\.|[^"\\])*)"|\'((?:\\.|[^\'\\])*)\'')
_CSS_HEX_ESC = compile(r'\\([0-9a-fA-F]{1,6})[ \t\r\n\f]?')
_PSEUDO_SUFFIX = compile(r'(?i)::?((?:before|after|first-line|first-letter))$')
src_url = compile(r'(?i)url\(\s*[\'"]?([^\'"()\s]+)[\'"]?\s*\)')
sel_id = compile(r'#[A-Za-z_\-\d]+')
sel_cls = compile(r'(?:\.[A-Za-z_\-\d]+|\[[^\]]+\]|:(?!:)[A-Za-z_\-]+(?:\([^)]*\))?)')
sel_tag = compile(r'(?:^|[\s>+~])([A-Za-z][A-Za-z\d_-]*)')
_CSS_KEYWORDS = frozenset(('initial', 'unset', 'inherit', 'revert'))


def _safe_print(*args, sep=''):
    text = sep.join(str(a) for a in args)
    try:
        print(text)
    except UnicodeEncodeError:
        enc = getattr(stdout, 'encoding', None) or 'utf-8'
        print(text.encode(enc, errors='backslashreplace').decode(enc, errors='replace'))


def _clean_family(name):
    return name.strip().strip('\'"').strip()


def _parse_families(value):
    return [f for f in (_clean_family(part) for part in value.split(',')) if f]


def _extract_font_family_from_shorthand(font_val):
    """从 CSS font 简写属性提取末尾 font-family 列表（如 font: bold 1.2em/1.5 "MyFont", serif）"""
    if not font_val:
        return ''
    m = _FONT_SHORTHAND_SIZE.search(font_val.strip())
    return m.group(1).strip() if m else ''


def _decode_css_content_chars(content_val):
    """提取 CSS content 属性中引号字符串字面量字符（含 \\XXXX Unicode 转义）"""
    if not content_val:
        return ''
    out = []
    for m in _PSEUDO_CONTENT_STR.finditer(content_val):
        raw = m.group(1) if m.group(1) is not None else m.group(2)
        if not raw:
            continue

        def _unesc_hex(hm):
            try:
                cp = int(hm.group(1), 16)
                return chr(cp) if 0 < cp <= 0x10FFFF else ''
            except ValueError:
                return ''

        decoded = _CSS_HEX_ESC.sub(_unesc_hex, raw)
        decoded = decoded.replace('\\"', '"').replace("\\'", "'").replace('\\\\', '\\')
        out.append(decoded)
    return white_clear.sub('', ''.join(out))


def _split_selectors(selector_text):
    parts, buf, depth, quote_ch = [], [], 0, None
    for ch in selector_text:
        if quote_ch:
            buf.append(ch)
            if ch == quote_ch:
                quote_ch = None
        elif ch in ('"', "'"):
            quote_ch = ch
            buf.append(ch)
        elif ch in ('[', '('):
            depth += 1
            buf.append(ch)
        elif ch in (']', ')'):
            depth = max(0, depth - 1)
            buf.append(ch)
        elif ch == ',' and depth == 0:
            sel = ''.join(buf).strip()
            if sel:
                parts.append(sel)
            buf = []
        else:
            buf.append(ch)
    sel = ''.join(buf).strip()
    if sel:
        parts.append(sel)
    return parts


def _selector_specificity(selector, important):
    s = selector.strip()
    ids = len(sel_id.findall(s))
    s_no_id = sel_id.sub('', s)
    cls_attr = len(sel_cls.findall(s_no_id))
    s_no_cls = sel_cls.sub('', s_no_id)
    tags = len(sel_tag.findall(s_no_cls))
    return (1 if important else 0, 0, ids, cls_attr, tags)


def _expand_css(bk, css_text, visited):
    cleaned = css_comment.sub('', css_text)

    def _replace_import(match):
        imp_bsn = getbsn(match.group(1))
        if not imp_bsn or imp_bsn in visited:
            return ''
        imp_id = bk.basename_to_id(imp_bsn) or bk.basename_to_id(unquote(imp_bsn))
        if not imp_id:
            return ''
        visited.add(imp_bsn)
        try:
            imp_text = bk.readfile(imp_id)
        except Exception:
            return ''
        return _expand_css(bk, imp_text, visited)

    return css_import.sub(_replace_import, cleaned)


def _collect_rules(rules, bk, id2fmls, fml2ids, out_rules, pseudo_rules):
    for rule in rules:
        rtype = getattr(rule, 'type', None)
        if rtype == getattr(rule, 'FONT_FACE_RULE', 5):
            style = getattr(rule, 'style', None)
            if not style or not style.fontFamily or not style.src:
                continue
            fam = _clean_family(style.fontFamily)
            if not fam:
                continue
            urls = src_url.findall(style.src) or [style.src]
            for u in urls:
                ubsn = getbsn(u)
                fid = bk.basename_to_id(ubsn) or bk.basename_to_id(unquote(ubsn))
                if fid:
                    id2fmls.setdefault(fid, [])
                    if fam not in id2fmls[fid]:
                        id2fmls[fid].append(fam)
                    fml2ids.setdefault(fam, [])
                    if fid not in fml2ids[fam]:
                        fml2ids[fam].append(fid)
                    break
        elif rtype == getattr(rule, 'STYLE_RULE', 1):
            style = getattr(rule, 'style', None)
            if not style:
                continue
            fml = style.fontFamily
            imp = bool(style.getPropertyPriority('font-family'))
            if not fml and style.font:
                fml = _extract_font_family_from_shorthand(style.font)
                imp = bool(style.getPropertyPriority('font'))
            content_chars = _decode_css_content_chars(style.content) if style.content else ''
            if content_chars:
                pseudo_rules.append((rule.selectorText, content_chars, fml or ''))
            if fml:
                out_rules.append((rule.selectorText, fml, imp))
        elif hasattr(rule, 'cssRules'):
            _collect_rules(rule.cssRules, bk, id2fmls, fml2ids, out_rules, pseudo_rules)


def _cff_to_ttf(tt):
    if 'glyf' in tt or ('CFF ' not in tt and 'CFF2' not in tt):
        return tt
    glyph_order = tt.getGlyphOrder()
    glyph_set = tt.getGlyphSet()
    glyf = newTable('glyf')
    glyf.glyphs = {}
    glyf.glyphOrder = glyph_order
    max_err = max(1.0, tt['head'].unitsPerEm / 1000.0) if 'head' in tt else 1.0
    for gname in glyph_order:
        tt_pen = TTGlyphPen(glyph_set)
        cu2qu_pen = Cu2QuPen(tt_pen, max_err=max_err, reverse_direction=True)
        glyph_set[gname].draw(cu2qu_pen)
        glyph = tt_pen.glyph()
        glyph.recalcBounds(glyf)
        glyf.glyphs[gname] = glyph

    tt['glyf'] = glyf
    tt['loca'] = newTable('loca')
    tt['maxp'] = maxp = newTable('maxp')
    maxp.tableVersion = 0x00010000
    maxp.maxZones = 1
    maxp.maxTwilightPoints = 0
    maxp.maxStorage = 0
    maxp.maxFunctionDefs = 0
    maxp.maxInstructionDefs = 0
    maxp.maxStackElements = 0
    maxp.maxSizeOfInstructions = 0
    maxp.maxComponentElements = max(
        (len(g.components) for g in glyf.glyphs.values() if g.isComposite()),
        default=0,
    )

    for tag in ('CFF ', 'CFF2', 'VORG'):
        if tag in tt:
            del tt[tag]

    if 'post' in tt:
        post = tt['post']
        post.formatType = 2.0
        post.extraNames = []
        post.mapping = {}
    if 'head' in tt:
        tt['head'].glyphDataFormat = 0

    tt.recalcBBoxes = True
    tt.sfntVersion = '\x00\x01\x00\x00'
    return tt


def subfont(bk):
    _safe_print('\n字体子集化……')
    parser = CSSParser(loglevel=logging.CRITICAL)
    CSS, CSS_PSEUDO, INLINE_STYLE, INLINE_PSEUDO = {}, {}, {}, {}
    ID2FMLS, FML2IDS = {}, {}
    ID2CMAP, GLYPH, ID2DATA, ID2MIME, FONT, CHANGED = {}, {}, {}, {}, {}, {}

    for item in bk.manifest_iter():
        if len(item) > 2:
            ID2MIME[item[0]] = item[2]

    for i in bk.css_iter():
        bsn = getbsn(i[1])
        CSS[bsn] = []
        CSS_PSEUDO[bsn] = []
        try:
            expanded = _expand_css(bk, bk.readfile(i[0]), {bsn})
            sheet = parser.parseString(expanded)
            _collect_rules(sheet.cssRules, bk, ID2FMLS, FML2IDS, CSS[bsn], CSS_PSEUDO[bsn])
        except Exception as exc:
            _safe_print('　-跳过样式表：【', bsn, '】（解析失败：', exc, '）')

    # Collect @font-face, @import & style rules from inline <style> blocks before pruning unused fonts
    for i in bk.text_iter():
        try:
            xh = bk.readfile(i[0])
            inline_css = ''.join(style_font.findall(xh))
            if inline_css.strip():
                INLINE_STYLE[i[0]] = []
                INLINE_PSEUDO[i[0]] = []
                expanded_inline = _expand_css(bk, inline_css, set())
                sheet = parser.parseString(expanded_inline)
                _collect_rules(sheet.cssRules, bk, ID2FMLS, FML2IDS, INLINE_STYLE[i[0]], INLINE_PSEUDO[i[0]])
        except Exception as exc:
            _safe_print('　-跳过内联样式：【', getbsn(i[1]), '】（解析失败：', exc, '）')

    for i in bk.font_iter():
        fid = i[0]
        bsn = getbsn(i[1])
        if fid in ID2FMLS:
            try:
                raw = bk.readfile(fid)
            except Exception as exc:
                _safe_print('　-跳过：【', bsn, '】（读取失败：', exc, '）')
                continue
            if not raw:
                _safe_print('　-跳过：【', bsn, '】（空文件）')
                continue
            cmap = None
            try:
                tt = TTFont(BytesIO(raw))
                try:
                    cmap = set(tt.getBestCmap() or ())
                finally:
                    tt.close()
                ID2DATA[fid] = raw
            except Exception as tt_exc:
                try:
                    tc = TTCollection(BytesIO(raw))
                    try:
                        fc = tc.fonts[0]
                        cmap = set(fc.getBestCmap() or ())
                        buf = BytesIO()
                        try:
                            fc.save(buf)
                            ID2DATA[fid] = buf.getvalue()
                        finally:
                            buf.close()
                    finally:
                        tc.close()
                except Exception:
                    _safe_print('　-跳过：【', bsn, '】（无法解析：', tt_exc, '）')
                    continue
            if cmap:
                ID2CMAP[fid] = cmap
                for fam in ID2FMLS[fid]:
                    GLYPH.setdefault(fam, set()).update(cmap)
        else:
            _safe_print('　-删除：【', bsn, '】')
            try:
                bk.deletefile(fid)
            except Exception as exc:
                _safe_print('　-跳过删除：【', bsn, '】（', exc, '）')

    fml_lookup = {k.lower(): k for k in GLYPH}
    chain_cache = {}

    def _resolve_chain(fml_str):
        if not fml_str:
            return None
        cached = chain_cache.get(fml_str)
        if cached is not None:
            return cached
        chain = []
        for f in _parse_families(fml_str):
            fl = f.lower()
            if fl in _CSS_KEYWORDS:
                continue
            canonical = fml_lookup.get(fl)
            if canonical and canonical not in chain:
                chain.append(canonical)
        res = tuple(chain)
        chain_cache[fml_str] = res
        return res

    def _resolve_inherit(fml_str, parent_fml):
        if not parent_fml or 'inherit' not in fml_str.lower():
            return fml_str
        fams = _parse_families(fml_str)
        if not any(f.lower() == 'inherit' for f in fams):
            return fml_str
        parent_fams = _parse_families(parent_fml)
        resolved = []
        for f in fams:
            if f.lower() == 'inherit':
                resolved.extend(parent_fams)
            else:
                resolved.append(f)
        return ', '.join(resolved)

    def _record_text(chain, raw_text):
        if not chain or not raw_text:
            return
        chars = white_clear.sub('', unescape(raw_text))
        if not chars:
            return
        bucket = FONT.get(chain)
        if bucket is None:
            FONT[chain] = {ord(c) for c in chars}
        else:
            bucket.update(ord(c) for c in chars)

    html_parser = HTMLParser(encoding='utf-8')

    for i in bk.text_iter():
        try:
            xh = bk.readfile(i[0])
            cleaned_html = html_clear.sub('', xh).encode('utf-8')
            if not cleaned_html.strip():
                continue
            dom = document_fromstring(cleaned_html, parser=html_parser)
        except Exception as exc:
            _safe_print('　-跳过页面：【', getbsn(i[1]), '】（解析失败：', exc, '）')
            continue

        STYLE = []
        PSEUDO = []
        for j in css_link.findall(xh):
            jbsn = getbsn(j)
            jbsn_unq = unquote(jbsn)
            linked = CSS.get(jbsn) or CSS.get(jbsn_unq)
            if linked:
                STYLE.extend(linked)
            lp = CSS_PSEUDO.get(jbsn) or CSS_PSEUDO.get(jbsn_unq)
            if lp:
                PSEUDO.extend(lp)
        inline_rules = INLINE_STYLE.get(i[0])
        if inline_rules:
            STYLE.extend(inline_rules)
        inline_pseudo = INLINE_PSEUDO.get(i[0])
        if inline_pseudo:
            PSEUDO.extend(inline_pseudo)

        # 直接记录每个元素的最高优先级直接命中字体，避免 O(N*depth) 后代集合拷贝与相减
        DIRECT = {}
        for sel_text, fml, imp in STYLE:
            for single_sel in _split_selectors(sel_text):
                if _PSEUDO_SUFFIX.search(single_sel):
                    continue
                spec = _selector_specificity(single_sel, imp)
                try:
                    matched_nodes = dom.cssselect(single_sel, translator='xhtml')
                except Exception:
                    continue
                for k in matched_nodes:
                    prev = DIRECT.get(k)
                    if prev is None or prev[1] <= spec:
                        DIRECT[k] = (fml, spec)

        for j in dom.xpath('//*[@style]'):
            style_attr = j.get('style') or ''
            low = style_attr.lower()
            if 'font' not in low:
                continue
            m = line_font.search(style_attr)
            if m:
                fml, imp = m.groups()
            else:
                ms = _LINE_FONT_SHORTHAND.search(style_attr)
                if not ms:
                    continue
                fml = _extract_font_family_from_shorthand(ms.group(1))
                imp = ms.group(2)
                if not fml:
                    continue
            spec = (1 if imp else 0, 1, 0, 0, 0)
            prev = DIRECT.get(j)
            if prev is None or prev[1] <= spec:
                DIRECT[j] = (fml, spec)

        # 单遍 O(N) 自顶向下 DFS：继承解析 + 直接收集节点文本与子元素 tail 文本
        EFF_FML = {} if PSEUDO else None
        stack = [(dom, None)]
        while stack:
            el, parent_fml = stack.pop()
            direct = DIRECT.get(el)
            eff_fml = _resolve_inherit(direct[0], parent_fml) if direct is not None else parent_fml
            if EFF_FML is not None and eff_fml:
                EFF_FML[el] = eff_fml
            chain = _resolve_chain(eff_fml) if eff_fml else None
            if chain:
                if el.text:
                    _record_text(chain, el.text)
                for ch in el:
                    if ch.tail:
                        _record_text(chain, ch.tail)
            # 逆序入栈保持文档顺序遍历
            children = list(el)
            for ch in reversed(children):
                if isinstance(ch.tag, str):
                    stack.append((ch, eff_fml))

        # 收集 ::before / ::after content 生成字符所需字形
        if PSEUDO:
            for sel_text, pchars, pfml in PSEUDO:
                for single_sel in _split_selectors(sel_text):
                    base_sel = _PSEUDO_SUFFIX.sub('', single_sel).strip() or '*'
                    try:
                        matched_nodes = dom.cssselect(base_sel, translator='xhtml')
                    except Exception:
                        continue
                    for host in matched_nodes:
                        host_fml = EFF_FML.get(host)
                        eff_p = _resolve_inherit(pfml, host_fml) if pfml else host_fml
                        chain = _resolve_chain(eff_p)
                        if chain:
                            _record_text(chain, pchars)

    HAS = {k: set() for k in GLYPH}
    LOSS = {k: set() for k in GLYPH}
    for chain, chars in FONT.items():
        rem = set(chars)
        for fname in chain:
            if not rem:
                break
            matched = rem & GLYPH[fname]
            if matched:
                HAS[fname] |= matched
                rem -= matched
        if rem:
            LOSS[chain[0]] |= rem

    FID_HAS = {fid: set() for fid in ID2CMAP}
    FID_LOSS = {fid: set() for fid in ID2CMAP}
    for fam, fids in FML2IDS.items():
        if fam not in GLYPH:
            continue
        fam_has = HAS[fam]
        fam_loss = LOSS[fam]
        for fid in fids:
            if fid not in ID2CMAP:
                continue
            cmap = ID2CMAP[fid]
            FID_HAS[fid] |= (fam_has & cmap)
            FID_LOSS[fid] |= fam_loss | (fam_has - cmap)

    subset_jobs = []
    for fid in ID2CMAP:
        has_chars = FID_HAS[fid]
        loss_chars = FID_LOSS[fid]
        bsn = bk.id_to_href(fid).rsplit('/', 1)[-1]
        if loss_chars:
            ll = len(loss_chars)
            loss_str = ''.join(chr(j) for j in sorted(loss_chars))
            _safe_print(
                '　-缺字', str(ll), '个：【', bsn, '】=>【',
                loss_str[:80], '】' if ll <= 80 else '】等',
            )
        # 即使存在少量缺字，只要已有命中字形仍对已有字形执行子集化，避免整套几 MB 字体白白残留
        if has_chars:
            hl = len(has_chars)
            has_str = ''.join(chr(j) for j in sorted(has_chars))
            keep = set(has_chars)
            if 30340 in ID2CMAP[fid]:
                keep.add(30340)
            subset_jobs.append((fid, bsn, keep))
            _safe_print(
                '　+保留', str(hl), '个：【', bsn, '】=>【',
                has_str[:80], '】' if hl <= 80 else '】等',
            )
        elif not loss_chars:
            _safe_print('　-删除：【', bsn, '】')
            try:
                bk.deletefile(fid)
            except Exception as exc:
                _safe_print('　-跳过删除：【', bsn, '】（', exc, '）')

    if subset_jobs:
        max_workers = max(1, min(os.cpu_count() or 4, 8, len(subset_jobs)))
        with ThreadPoolExecutor(max_workers=max_workers) as pool:
            for fid, bsn, keep in subset_jobs:
                CHANGED[(fid, bsn)] = pool.submit(sbf, ID2DATA[fid], keep)

    existing_ids = {item[0] for item in bk.manifest_iter()}
    font_renames = {}
    for (fid, bsn), fut in sorted(CHANGED.items(), key=lambda x: len(x[0][1]), reverse=True):
        try:
            data = fut.result()
        except Exception as exc:
            _safe_print('　-跳过：【', bsn, '】（子集化失败：', exc, '）')
            continue
        if not data:
            _safe_print('　-跳过：【', bsn, '】（子集化结果为空）')
            continue
        n, f = bsn.rsplit('.', 1) if '.' in bsn else (bsn, '')
        if f.lower() == 'ttf':
            try:
                bk.writefile(fid, data)
            except Exception as exc:
                _safe_print('　-跳过：【', bsn, '】（写回失败：', exc, '）')
        else:
            try:
                orig_raw = bk.readfile(fid)
            except Exception:
                orig_raw = None
            try:
                bk.deletefile(fid)
            except Exception as exc:
                _safe_print('　-跳过：【', bsn, '】（删除原文件失败：', exc, '）')
                continue
            new_fid = f"{fid}_ttf"
            id_idx = 1
            while new_fid in existing_ids:
                new_fid = f"{fid}_ttf_{id_idx}"
                id_idx += 1
            added_bsn = None
            last_err = None
            for _ in range(64):
                nbsn = ''.join((n, '.ttf'))
                try:
                    bk.addfile(new_fid, nbsn, data, 'font/ttf')
                    existing_ids.add(new_fid)
                    added_bsn = nbsn
                    break
                except Exception as exc:
                    last_err = exc
                    n += '_'
            if added_bsn is None:
                _safe_print('　-跳过：【', bsn, '】（写回失败：', last_err, '）')
                if orig_raw is not None:
                    try:
                        bk.addfile(fid, bsn, orig_raw, ID2MIME.get(fid))
                    except Exception:
                        pass
                continue
            font_renames[bsn] = added_bsn

    if font_renames:
        css_url_pat = compile(r'(?i)(url\(\s*)(["\']?)([^)"\']+)\2(\s*\))')
        ordered = sorted(font_renames.items(), key=lambda kv: len(kv[0]), reverse=True)
        url_pats = []
        for old_bsn, new_bsn in ordered:
            cands = [old_bsn]
            enc_old = quote(old_bsn, safe='')
            if enc_old != old_bsn:
                cands.append(enc_old)
            alt = '|'.join(escape(c) for c in cands)
            url_pats.append((
                compile(r'(?<=^|/)(?:' + alt + r')(?=$|[?#])'),
                quote(new_bsn, safe=''),
                compile(r'(?i)(url\([^)]*' + escape(quote(new_bsn, safe='')) + r'[^)]*\)\s*)format\([^)]*\)'),
            ))

        def _rewrite_font_urls(text):
            def _sub_u(m):
                u = m.group(3)
                for pat, rep, _ in url_pats:
                    u = pat.sub(rep, u)
                return m.group(1) + m.group(2) + u + m.group(2) + m.group(4)

            updated = css_url_pat.sub(_sub_u, text)
            for _, _, fpat in url_pats:
                updated = fpat.sub(r'\1format("truetype")', updated)
            return updated

        for j in bk.manifest_iter():
            if j[2].endswith(('xhtml+xml', 'css')):
                try:
                    inner = bk.readfile(j[0])
                    if not inner:
                        continue
                    updated = _rewrite_font_urls(inner)
                    if updated != inner:
                        bk.writefile(j[0], updated)
                except Exception as exc:
                    _safe_print('　-跳过更新引用：【', getbsn(j[1]), '】（', exc, '）')


def sbf(data, d):
    opt = Options()
    opt.layout_features = '*'
    opt.glyph_names = True
    opt.desubroutinize = True
    opt.drop_tables = ['DSIG']
    opt.flavor = None
    buf_in = BytesIO(data)
    font = load_font(buf_in, opt)
    # 清除 OpenType 规范保留位 (bits 123..127)，避免内嵌 fontTools 4.39.4 在 recalcUnicodeRanges 时抛 ValueError
    if 'OS/2' in font and hasattr(font['OS/2'], 'ulUnicodeRange4'):
        font['OS/2'].ulUnicodeRange4 &= 0x07FFFFFF
    subsetter = Subsetter(opt)
    subsetter.populate(unicodes=d)
    subsetter.subset(font)
    _cff_to_ttf(font)
    font.flavor = None
    out = BytesIO()
    font.save(out)
    font.close()
    buf_in.close()
    result = out.getvalue()
    out.close()
    return result
