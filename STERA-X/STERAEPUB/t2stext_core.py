#!/usr/bin/env python3
# -*- coding: utf-8 -*-
import re
from regex import compile
from .t2stext_dict import zht2s

# 繁简转换（单遍前缀树 Trie + C 层 str.translate；仅转换可见文本节点与可读 OPF 文本元素）
_HTML_SKIP_OR_TEXT = compile(
    r'(?is)'
    r'(?P<skip><!--[\s\S]*?-->'
    r'|<!\[CDATA\[[\s\S]*?\]\]>'
    r'|<\?[\s\S]*?\?>'
    r'|<!DOCTYPE[^>]*>'
    r'|<script\b[^>]*>[\s\S]*?</script\s*>'
    r'|<style\b[^>]*>[\s\S]*?</style\s*>'
    r'|<[^>]+>'
    r'|&(?:#\d+|#x[0-9a-fA-F]+|[A-Za-z][A-Za-z0-9]+);)'
    r'|(?P<text>[^<&]+)'
)
_OPF_TEXT_ELEM = compile(
    r'(?is)(<(?:dc:(?:title|creator|contributor|description|subject|publisher|rights)\b[^>]*'
    r'|meta\b[^>]*\bproperty\s*=\s*["\']belongs-to-collection["\'][^>]*)>)'
    r'([^<]*)'
    r'(</(?:dc:(?:title|creator|contributor|description|subject|publisher|rights)|meta)\s*>)'
)

_DEFAULT_ENGINE = None


def _build_trie_pattern(words):
    """将多字词条编译为最长匹配优先的前缀树正则（stdlib re C 引擎）"""
    if not words:
        return None
    trie = {}
    for w in words:
        node = trie
        for ch in w:
            node = node.setdefault(ch, {})
        node[''] = True

    depth_cache = {}

    def _max_depth(node):
        nid = id(node)
        if nid not in depth_cache:
            depth_cache[nid] = max(
                (1 + _max_depth(v) for k, v in node.items() if k != ''),
                default=0,
            )
        return depth_cache[nid]

    def _emit(node):
        has_end = '' in node
        children = [(k, v) for k, v in node.items() if k != '']
        if not children:
            return ''
        alts = [
            re.escape(ch) + _emit(sub)
            for ch, sub in sorted(children, key=lambda kv: (-_max_depth(kv[1]), kv[0]))
        ]
        body = alts[0] if len(alts) == 1 else '(?:' + '|'.join(alts) + ')'
        return f'(?:{body})?' if has_end else body

    return re.compile(_emit(trie))


def _build_engine(mapping):
    single = {}
    multi = []
    for k, v in mapping.items():
        if not k:
            continue
        if len(k) == 1:
            single[k] = v
        else:
            multi.append(k)
    trans = str.maketrans(single) if single else None
    multi_pat = _build_trie_pattern(multi)
    return multi_pat, trans, mapping


def _get_default_engine():
    global _DEFAULT_ENGINE
    if _DEFAULT_ENGINE is None:
        _DEFAULT_ENGINE = _build_engine(zht2s)
    return _DEFAULT_ENGINE


def _run_engine(text, engine):
    if not text or text.isascii():
        return text
    multi_pat, trans, mapping = engine
    if multi_pat is None:
        return text.translate(trans) if trans is not None else text
    parts = []
    last = 0
    for m in multi_pat.finditer(text):
        s, e = m.start(), m.end()
        if s > last:
            seg = text[last:s]
            parts.append(seg.translate(trans) if trans is not None else seg)
        parts.append(mapping[m.group(0)])
        last = e
    if last == 0:
        return text.translate(trans) if trans is not None else text
    if last < len(text):
        seg = text[last:]
        parts.append(seg.translate(trans) if trans is not None else seg)
    return ''.join(parts)


def t2stext(bk):
    print('\n繁简转换……')
    engine = _get_default_engine()
    meta = bk.getmetadataxml()
    if meta:
        bk.setmetadataxml(t2s_opf(meta, engine))
    for i in bk.text_iter():
        bk.writefile(i[0], t2s_xhtml(bk.readfile(i[0]), engine))
    print('　+繁简转换完成')


def _resolve_engine(tran_dict):
    if tran_dict is None:
        return _get_default_engine()
    if isinstance(tran_dict, tuple) and len(tran_dict) == 3 and isinstance(tran_dict[2], dict):
        return tran_dict
    if isinstance(tran_dict, dict):
        return _get_default_engine() if tran_dict is zht2s else _build_engine(tran_dict)
    # 兼容旧调用方传入 tuple(sorted(zht2s, ...))
    if len(tran_dict) == len(zht2s):
        return _get_default_engine()
    return _build_engine({k: zht2s[k] for k in tran_dict if k in zht2s})


def t2s(text, tran_dict=None):
    if not text or text.isascii():
        return text
    return _run_engine(text, _resolve_engine(tran_dict))


def t2s_xhtml(xhtml, tran_dict=None):
    """仅对 XHTML 正文文本节点执行繁简转换，保护标签、href/src/id/class 属性、script/style 与实体"""
    if not xhtml or xhtml.isascii():
        return xhtml
    engine = _resolve_engine(tran_dict)
    parts = []
    text_indices = []
    text_chunks = []
    for m in _HTML_SKIP_OR_TEXT.finditer(xhtml):
        skip = m.group('skip')
        if skip is not None:
            parts.append(skip)
        else:
            txt = m.group('text')
            if txt.isascii():
                parts.append(txt)
            else:
                text_indices.append(len(parts))
                text_chunks.append(txt)
                parts.append(txt)
    if not text_chunks:
        return xhtml
    sep = '\x1f'
    if any(sep in c for c in text_chunks):
        n = 0
        while True:
            cand = f'\x1f__STERA_T2S_{n}__\x1f'
            if all(cand not in c for c in text_chunks):
                sep = cand
                break
            n += 1
    converted = _run_engine(sep.join(text_chunks), engine).split(sep)
    if len(converted) == len(text_indices):
        for idx, val in zip(text_indices, converted):
            parts[idx] = val
    else:
        for idx, orig in zip(text_indices, text_chunks):
            parts[idx] = _run_engine(orig, engine)
    return ''.join(parts)


def t2s_opf(meta_xml, tran_dict=None):
    """仅对 OPF 可读文本元素内容执行繁简转换，保护 dc:identifier、meta cover ID 与标签属性"""
    if not meta_xml or meta_xml.isascii():
        return meta_xml
    engine = _resolve_engine(tran_dict)
    return _OPF_TEXT_ELEM.sub(
        lambda m: m.group(1) + (m.group(2) if m.group(2).isascii() else _run_engine(m.group(2), engine)) + m.group(3),
        meta_xml,
    )
