#!/usr/bin/env python3
# -*- coding: utf-8 -*-
from html import unescape
from urllib.parse import unquote
from regex import compile

# 清理多余文件
tourl = compile(
    r'(?i)(?:url\(\s*(?:"([^"]+)"|\'([^\']+)\'|([^)\s"\']+))\s*\)'
    r'|(?<![A-Za-z0-9_-])(?:[A-Za-z0-9_-]+:)?(?:href|src|poster|data)\s*=\s*(?:"([^"]+)"|\'([^\']+)\'))'
)
_SRCSET_ATTR_PAT = compile(r'(?i)(?<![A-Za-z0-9_-])srcset\s*=\s*(?:"([^"]+)"|\'([^\']+)\')')
_META_COVER_PAT = compile(r'(?i)<meta\b[^>]*\bname\s*=\s*["\']cover["\'][^>]*>')
_META_CONTENT_PAT = compile(r'(?i)\bcontent\s*=\s*["\']([^"\']+)["\']')
expg = compile(r'(?i)(?:<title></title>|colophon|logo[-_]|bookwalker[^"\n]*?\.)')


def _extract_basename(raw_url):
    u = unescape(str(raw_url or '')).strip('\'" \t\r\n')
    if not u or u.startswith(('#', 'data:', 'http://', 'https://', 'mailto:')):
        return ''
    u = u.split('#', 1)[0].split('?', 1)[0]
    return u.rsplit('/', 1)[-1].strip()


def _extract_srcset_basenames(text):
    out = set()
    for m in _SRCSET_ATTR_PAT.finditer(text):
        val = m.group(1) or m.group(2) or ''
        for part in val.split(','):
            cand = part.strip().split()
            if cand:
                bsn = _extract_basename(cand[0])
                if bsn:
                    out.add(bsn)
    return out


def getbsn(p, completily=False):
    if not completily:
        res = tourl.findall(p)
        if res:
            raw = next((g for g in res[0] if g), '')
            return _extract_basename(raw)
        return _extract_basename(p)
    found = set()
    for groups in tourl.findall(p):
        raw = next((g for g in groups if g), '')
        bsn = _extract_basename(raw)
        if bsn:
            found.add(bsn)
    found.update(_extract_srcset_basenames(p))
    return found


def _protected_cover_ids(bk):
    protected = set()
    if hasattr(bk, 'manifest_epub3_iter'):
        for item in bk.manifest_epub3_iter():
            if len(item) > 3 and item[3] and 'cover-image' in str(item[3]).split():
                protected.add(item[0])
    try:
        meta = bk.getmetadataxml() or ''
        for m in _META_COVER_PAT.finditer(meta):
            cm = _META_CONTENT_PAT.search(m.group(0))
            if cm and cm.group(1).strip():
                protected.add(cm.group(1).strip())
    except Exception:
        pass
    return protected


def clear(bk, mode='unused', clear_assets=True):
    delitem = False
    if mode == 'misc':
        print('\n清理杂项文件……')
        # 使用快照列表迭代，避免 deleteotherfile 修改 bk._w.other 导致跳过后续条目
        for i in list(bk._w.other):
            if i != 'mimetype' and i != 'META-INF/container.xml' and not i.endswith('opf'):
                print('　-删除：【', i, '】', sep='')
                bk.deleteotherfile(i)
                delitem = True
        if clear_assets:
            for i in list(bk.manifest_iter()):
                if not (i[2].endswith('ml') or i[2].startswith('image')):
                    print('　-删除：【', getbsn(i[1]), '】', sep='')
                    bk.deletefile(i[0])
                    delitem = True
    elif mode == 'page':
        print('\n清理多余文档页……')
        navid = bk.getnavid()
        for i in list(bk.text_iter()):
            if i[0] != navid and expg.search(bk.readfile(i[0])):
                print('　-删除：【', getbsn(i[1]), '】', sep='')
                bk.deletefile(i[0])
                delitem = True
    elif mode == 'unused':
        print('\n清理未使用的文件……')
        protected = _protected_cover_ids(bk)
        UNUSED = {
            i[0] for i in bk.manifest_iter()
            if i[0] not in protected and not i[2].startswith(('application', 'text'))
        }
        for i in bk.manifest_iter():
            if i[2].endswith(('xhtml+xml', 'css', 'svg+xml')):
                content = bk.readfile(i[0])
                if not content:
                    continue
                for j in getbsn(content, True):
                    for cand in (j, unquote(j)):
                        if not cand:
                            continue
                        mid = bk.basename_to_id(cand)
                        if mid:
                            UNUSED.discard(mid)
        for i in list(UNUSED):
            print('　-删除：【', bk.id_to_href(i).rsplit('/', 1)[-1], '】', sep='')
            bk.deletefile(i)
            delitem = True
    if not delitem:
        print('　+无多余文件')
