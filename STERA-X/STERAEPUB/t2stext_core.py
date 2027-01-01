#!/usr/bin/env python3
# -*- coding: utf-8 -*-
from regex import compile
from .t2stext_dict import zht2s

# 繁简转换（仅转换可见文本节点与可读 OPF 文本元素，绝不破坏 HTML/XML 标签、属性、路径、ID 与实体）
_decode = compile(r'\0(\d+)\0')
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


def t2stext(bk):
    print('\n繁简转换……')
    tdic = tuple(sorted(zht2s, reverse=True, key=len))
    meta = bk.getmetadataxml()
    if meta:
        bk.setmetadataxml(t2s_opf(meta, tdic))
    for i in bk.text_iter():
        bk.writefile(i[0], t2s_xhtml(bk.readfile(i[0]), tdic))
    print('　+繁简转换完成')


def t2s(text, tran_dict):
    if not text:
        return text
    for i in range(len(tran_dict)):
        text = text.replace(tran_dict[i], str(i).join(('\0', '\0')))
    return _decode.sub(lambda x: zht2s[tran_dict[int(x.group(1))]], text)


def t2s_xhtml(xhtml, tran_dict):
    """仅对 XHTML 正文文本节点执行繁简转换，保护标签、href/src/id/class 属性、script/style 与实体"""
    if not xhtml or xhtml.isascii():
        return xhtml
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
    # 将所有非 ASCII 文本节点合并为单次 t2s 扫描，避免按节点重复遍历整张词典导致性能退化
    sep = '\x1f'
    if any(sep in c for c in text_chunks):
        n = 0
        while True:
            cand = f'\x1f__STERA_T2S_{n}__\x1f'
            if all(cand not in c for c in text_chunks):
                sep = cand
                break
            n += 1
    converted = t2s(sep.join(text_chunks), tran_dict).split(sep)
    if len(converted) == len(text_indices):
        for idx, val in zip(text_indices, converted):
            parts[idx] = val
    else:
        for idx, orig in zip(text_indices, text_chunks):
            parts[idx] = t2s(orig, tran_dict)
    return ''.join(parts)


def t2s_opf(meta_xml, tran_dict):
    """仅对 OPF 可读文本元素内容执行繁简转换，保护 dc:identifier、meta cover ID 与标签属性"""
    if not meta_xml or meta_xml.isascii():
        return meta_xml
    return _OPF_TEXT_ELEM.sub(
        lambda m: m.group(1) + (m.group(2) if m.group(2).isascii() else t2s(m.group(2), tran_dict)) + m.group(3),
        meta_xml,
    )
