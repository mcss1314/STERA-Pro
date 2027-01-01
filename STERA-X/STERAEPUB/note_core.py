#!/usr/bin/env python3
# -*- coding: utf-8 -*-
from bisect import bisect_right
from functools import lru_cache
from html import escape as html_escape, unescape
from urllib.parse import unquote
from regex import compile, escape as re_escape
from .clear_core import getbsn

_PAGE_PAT = compile(r'(?s)(<page\b([^>]*)>)(.*?)(</page>)')
_HREF_ATTR_PAT = compile(r'(?i)\bhref\s*=\s*(?:"([^"]*)"|\'([^\']*)\')')
_PART_STEM_PAT = compile(r'(?i)(?:_part\d+)?(\.[^./]+)$')
_BODY_PAT = compile(r'(?is)(<body\b[^>]*>)(.*?)(</body>)')
_EXISTING_NOTE_ID_PAT = compile(r'(?i)\bid\s*=\s*["\']note(\d+)["\']')
_ASIDE_OPEN_PAT = compile(r'(?i)<aside\b[^>]*>')
_NOTE_OPEN_PAT = compile(r'(?i)<note\b[^>]*>')
_BLOCK_OPEN_PAT = compile(r'(?i)<(p|h[1-6]|li|dd|aside|div|blockquote)\b[^>]*>')
_BLOCK_ANY_PAT = compile(r'(?i)<(/?)(p|h[1-6]|li|dd|aside|div|blockquote)(?=[\s/>])[^>]*>')
_P_ANY_PAT = compile(r'(?i)<(/?)p(?=[\s/>])[^>]*>')
_ELEM_WITH_ID_PAT = compile(
    r'(?i)<([A-Za-z][A-Za-z0-9:_-]*)\b[^>]*\bid\s*=\s*(?:"\s*([^"\s]+)\s*"|\'\s*([^\'\s]+)\s*\')[^>]*>'
)
_ANY_ID_VAL_PAT = compile(r'(?i)\bid\s*=\s*(?:"\s*([^"\s]+)\s*"|\'\s*([^\'\s]+)\s*\')')
_FORBIDDEN_DIV_CHILD_PAT = compile(r'(?i)<(?:div|section|article|table|ul|ol|blockquote)\b')
_P_TAG_PAT = compile(r'(?i)<p\b')
_MEDIA_TAG_PAT = compile(r'(?i)<(?:img|svg)\b')
_TAG_PAT = compile(r'<[^>]+>')
_SPACE_COLLAPSE_PAT = compile(r'[\r\n\t]+|\s{2,}')

# Ruby formatting inside notes: handles <ruby>base<rt>reading</rt></ruby> and <rb>/<rp> forms
_RUBY_BLOCK_PAT = compile(r'(?is)<ruby\b[^>]*>(.*?)</ruby>')
_RUBY_RP_PAT = compile(r'(?is)<rp\b[^>]*>.*?</rp>')
_RUBY_PAIR_PAT = compile(r'(?is)(?:<rb\b[^>]*>)?([^<>]+?)(?:</rb>)?\s*<rt\b[^>]*>(.*?)</rt>')

# Back-link arrow removal inside footnote definitions (e.g. <a href="#ref1">↑</a>)
_BACKLINK_ARROW_PAT = compile(r'(?is)<a\b[^>]*>[\s　]*[↑↩↵▲⇧]+[\s　]*</a>')
_LEADING_ARROW_PAT = compile(r'^[↑↩↵▲⇧]+[\s　]*')
_TRAILING_ARROW_PAT = compile(r'[\s　]*[↑↩↵▲⇧]+$')
_NOTE_PREFIX_PAT = compile(r'^[※﹡*\s　]*([譯译編编]?[註注])(?:[\s　]*(\d+)[\s　：:]*|[\s　：:]+)([\s\S]*)$')
_OUTER_PAREN_NOTE_PAT = compile(r'^（([※﹡*\s　]*[譯译編编]?[註注][\s\S]*)）$')

# Empty wrapper cleanup around exact deletion sites
_OPEN_EMPTY_WRAP_PAT = compile(r'(?i)<(ol|ul|dl|li|dd|div|section|aside)(?:(?!\bid\s*=)[^>])*>[\s　]*$')
_CLOSE_EMPTY_WRAP_PAT = compile(r'(?i)[\s　]*</(ol|ul|dl|li|dd|div|section|aside)>[ \t]*\n?')

# Footnote reference patterns (must contain non-empty #fragment and exclude already-converted duokan-footnote)
_ENDNOTE_REF_PAT = compile(
    r'(?is)'
    r'(?:(<(span|sup)\b[^>]*>)[\s　]*)?'
    r'(?:'
    r'<a\b(?![^>]*\bclass\s*=\s*["\'][^"\']*duokan-footnote)[^>]*\bhref\s*=\s*["\']([^"\'#]*)#([^"\'\s#]+)\s*["\'][^>]*>'
    r'[\s　]*（[※﹡*\s　]*[譯译編编]?[註注][\s　]*\d*[\s　]*）[\s　]*</a>'
    r'|'
    r'（[\s　]*<a\b(?![^>]*\bclass\s*=\s*["\'][^"\']*duokan-footnote)[^>]*\bhref\s*=\s*["\']([^"\'#]*)#([^"\'\s#]+)\s*["\'][^>]*>'
    r'[\s　]*[※﹡*\s　]*[譯译編编]?[註注][\s　]*\d*[\s　]*</a>[\s　]*）'
    r'|'
    r'（[※﹡*\s　]*[譯译編编]?[註注][\s　]*<a\b(?![^>]*\bclass\s*=\s*["\'][^"\']*duokan-footnote)[^>]*\bhref\s*=\s*["\']([^"\'#]*)#([^"\'\s#]+)\s*["\'][^>]*>'
    r'[\s　]*\d*[\s　]*</a>[\s　]*）'
    r'|'
    r'<a\b(?![^>]*\bclass\s*=\s*["\'][^"\']*duokan-footnote)(?=[^>]*\bepub:type\s*=\s*["\'][^"\']*noteref)[^>]*\bhref\s*=\s*["\']([^"\'#]*)#([^"\'\s#]+)\s*["\'][^>]*>'
    r'(?:(?!</a>)[\s\S])*?</a>'
    r')'
    r'(?(1)[\s　]*</\2>)'
)

# Inline note pattern: （[※*] [译/编]注 [编号] [空格/冒号] 内容）, optional matched <span> wrapper
_INLINE_NOTE_PAT = compile(
    r'(<span\b[^>]*>[\s　]*)?'
    r'（[※﹡*\s　]*([譯译編编]?[註注])[\s　]*(\d*)[\s　：:]+'
    r'((?:[^（）<>\n]|<(?!/?(?:p|div|h[1-6]|li|aside|note|body|page|table|tr|td|section|article)\b)[^>]+>|'
    r'（(?:[^（）<>\n]|<(?!/?(?:p|div|h[1-6]|li|aside|note|body|page|table|tr|td|section|article)\b)[^>]+>)*）)+)'
    r'）'
    r'(?(1)[\s　]*</span>)'
)

_ANY_TAG_PAT = compile(r'(?i)<(/?)([A-Za-z][A-Za-z0-9:_-]*)\b[^>]*>')
_VOID_TAGS = frozenset((
    'area', 'base', 'br', 'col', 'embed', 'hr', 'img', 'input',
    'link', 'meta', 'param', 'source', 'track', 'wbr',
))
_SUP_HREF_NOTE_PAT = compile(r'(?i)\bhref\s*=\s*["\'][^"\'#]*#(note\d+)["\']')
_ASIDE_ID_PAT = compile(r'(?i)\bid=["\'](note\d+)["\']')
_PLACEHOLDER_PAT = compile(r'\x00STERA_NOTE_(\d+)\x00')
_PREV_P_CLOSE_PAT = compile(r'(?is)(</(?:p|h[1-6])>)([\s　]*)$')
_EMPTY_PARA_PAT = compile(r'(?is)^<p\b[^>]*>(.*?)</p>$')


@lru_cache(maxsize=64)
def _tag_balance_pat(tag_lower):
    return compile(r'(?i)<(/?)' + re_escape(tag_lower) + r'(?=[\s/>])[^>]*>')


def _find_balanced_element(html, tag, start_pos, open_end_pos):
    if html[open_end_pos - 2:open_end_pos] == '/>':
        return start_pos, open_end_pos
    pat = _tag_balance_pat(tag.lower())
    depth = 1
    for m in pat.finditer(html, open_end_pos):
        if m.group(1):
            depth -= 1
            if depth == 0:
                return start_pos, m.end()
        elif not m.group(0).endswith('/>'):
            depth += 1
    return None


def _collect_tag_spans(html, open_pat, tag_name):
    spans = []
    pos = 0
    while True:
        m = open_pat.search(html, pos)
        if not m:
            break
        span = _find_balanced_element(html, tag_name, m.start(), m.end())
        if span:
            spans.append(span)
            pos = span[1]
        else:
            pos = m.end()
    return spans


def _inside_any(pos, spans):
    """在已排序不重叠区间列表中二分判定 pos 是否落入任意区间（O(log M)）"""
    if not spans:
        return False
    idx = bisect_right(spans, (pos, 1 << 60)) - 1
    return idx >= 0 and spans[idx][0] <= pos < spans[idx][1]


def _index_blocks(body):
    """单遍 O(N) 栈扫描索引全部平衡块级标签区间，取代 O(N*K) 从头重扫"""
    stacks = {}
    blocks = []
    for m in _BLOCK_ANY_PAT.finditer(body):
        closing = bool(m.group(1))
        tag = m.group(2).lower()
        if not closing:
            if m.group(0).endswith('/>'):
                blocks.append((m.start(), m.end(), tag))
            else:
                stacks.setdefault(tag, []).append(m.start())
        else:
            st = stacks.get(tag)
            if st:
                blocks.append((st.pop(), m.end(), tag))
    blocks.sort(key=lambda x: (x[0], -(x[1] - x[0])))
    return blocks


def _has_balanced_inline_tags(html):
    stack = []
    for m in _ANY_TAG_PAT.finditer(html):
        closing = bool(m.group(1))
        tag = m.group(2).lower()
        if m.group(0).endswith('/>') or (not closing and tag in _VOID_TAGS):
            continue
        if closing:
            if not stack or stack[-1] != tag:
                return False
            stack.pop()
        else:
            stack.append(tag)
    return not stack


def _next_note_index(pg):
    nums = [int(m.group(1)) for m in _EXISTING_NOTE_ID_PAT.finditer(pg)]
    return (max(nums) + 1) if nums else 1


def _format_note_text(raw_html, default_prefix='註'):
    text = _BACKLINK_ARROW_PAT.sub('', raw_html)

    def _convert_ruby(m):
        inner = _RUBY_RP_PAT.sub('', m.group(1))
        converted = _RUBY_PAIR_PAT.sub(lambda pm: f'{pm.group(1)}（{pm.group(2)}）', inner)
        return _TAG_PAT.sub('', converted)

    text = _RUBY_BLOCK_PAT.sub(_convert_ruby, text)
    text = unescape(_TAG_PAT.sub('', text))
    text = _SPACE_COLLAPSE_PAT.sub(' ', text).strip()
    text = _LEADING_ARROW_PAT.sub('', text)
    text = _TRAILING_ARROW_PAT.sub('', text).strip()
    if not text:
        return ''

    m_outer = _OUTER_PAREN_NOTE_PAT.match(text)
    if m_outer:
        text = m_outer.group(1).strip()

    m_prefix = _NOTE_PREFIX_PAT.match(text)
    if m_prefix:
        prefix, num, body = m_prefix.groups()
        num = num or ''
        body = body.strip()
        if not body:
            return ''
        return f'{prefix}{num}：{body}'

    if '：' not in text:
        return f'{default_prefix}：{text}'
    return text


def _build_sup_html(note_num, note_text):
    nid = str(note_num).zfill(3)
    attr_text = html_escape(note_text, quote=True)
    return (
        f'<sup><a class="duokan-footnote" epub:type="noteref" '
        f'href="#note{nid}" id="note_ref{nid}">'
        f'<img alt="note" class="zhangyue-footnote" src="../Images/note.png" '
        f'zy-footnote="{attr_text}"/></a></sup>'
    )


def _build_aside_html(note_num, note_text):
    nid = str(note_num).zfill(3)
    body_text = html_escape(note_text, quote=False)
    return (
        f'<aside epub:type="footnote" id="note{nid}">\n'
        f'<a href="#note_ref{nid}">\n'
        f'<ol class="duokan-footnote-content">\n'
        f'<li class="duokan-footnote-item" value="{nid}">\n'
        f'<p>{body_text}</p>\n'
        f'</li>\n'
        f'</ol>\n'
        f'</a>\n'
        f'</aside>'
    )


def _find_enclosing_block(body, target_start, target_end, allowed_tags=None, blocks=None):
    if blocks is None:
        best = None
        for m in _BLOCK_OPEN_PAT.finditer(body, 0, target_start + 1):
            tag = m.group(1).lower()
            if allowed_tags is not None and tag not in allowed_tags:
                continue
            span = _find_balanced_element(body, tag, m.start(), m.end())
            if span and span[0] <= target_start and span[1] >= target_end:
                if best is None or (span[1] - span[0]) < (best[2] - best[1]):
                    best = (tag, span[0], span[1])
        return best

    # 利用预索引块列表做快速范围查找
    best = None
    best_len = 1 << 60
    limit = bisect_right(blocks, (target_start, 1 << 60, ''))
    for i in range(limit - 1, -1, -1):
        bs, be, btag = blocks[i]
        if be < target_end:
            continue
        if allowed_tags is not None and btag not in allowed_tags:
            continue
        blen = be - bs
        if blen < best_len:
            best = (btag, bs, be)
            best_len = blen
    return best


def _reorder_asides_in_note(note_html):
    m_open = _NOTE_OPEN_PAT.match(note_html)
    if not m_open or not note_html.lower().endswith('</note>'):
        return note_html
    inner = note_html[m_open.end():-7]
    aside_spans = _collect_tag_spans(inner, _ASIDE_OPEN_PAT, 'aside')
    if len(aside_spans) <= 1:
        return note_html

    first_aside = aside_spans[0][0]
    head_part = inner[:first_aside].rstrip()
    ref_order = _SUP_HREF_NOTE_PAT.findall(head_part)

    asides = []
    for s, e in aside_spans:
        block = inner[s:e]
        m_id = _ASIDE_ID_PAT.search(block)
        aid = m_id.group(1) if m_id else ''
        asides.append((aid, block))

    order_map = {nid: idx for idx, nid in enumerate(ref_order)}
    asides.sort(key=lambda item: order_map.get(item[0], len(order_map)))
    rebuilt = '\n'.join([head_part] + [blk for _, blk in asides])
    return f'{m_open.group(0)}\n{rebuilt.strip()}\n</note>'


def _merge_standalone_paras(text):
    """单遍 O(N) 合并仅含注释占位符的独立 <p> 到前一段 </p> / </h1-6> 或前一 </note> 内"""
    # 线性收集全部独立纯占位符 <p> 区间
    p_stack = []
    standalone = []
    for m in _P_ANY_PAT.finditer(text):
        if not m.group(1):
            if not m.group(0).endswith('/>'):
                p_stack.append(m.start())
        elif p_stack:
            ps = p_stack.pop()
            pe = m.end()
            if p_stack:
                continue
            p_html = text[ps:pe]
            if '\x00STERA_NOTE_' not in p_html or _MEDIA_TAG_PAT.search(p_html):
                continue
            m_inner = _EMPTY_PARA_PAT.match(p_html)
            if not m_inner:
                continue
            inner = m_inner.group(1)
            tokens = _PLACEHOLDER_PAT.findall(inner)
            if not tokens:
                continue
            stripped = _TAG_PAT.sub('', _PLACEHOLDER_PAT.sub('', inner)).strip(' \t\r\n　')
            if not stripped:
                standalone.append((ps, pe, ''.join(f'\x00STERA_NOTE_{t}\x00' for t in tokens)))

    if not standalone:
        return text

    # 顺序构建输出分段；仅在局部尾段插入 token_str，消除 O(K^2) 整串重扫与复制
    out_chunks = []
    cursor = 0
    for ps, pe, token_str in standalone:
        if ps > cursor:
            out_chunks.append(text[cursor:ps])

        # 找到最后一个非空白分片尝试合入
        target_idx = len(out_chunks) - 1
        while target_idx >= 0 and not out_chunks[target_idx].strip():
            target_idx -= 1

        merged = False
        if target_idx >= 0:
            tail = ''.join(out_chunks[target_idx:])
            m_prev = _PREV_P_CLOSE_PAT.search(tail)
            if m_prev:
                ins = m_prev.start(1)
                out_chunks[target_idx:] = [tail[:ins] + token_str + tail[ins:]]
                merged = True
            elif tail.rstrip().lower().endswith('</note>'):
                # 定位该 </note> 对应的 <note...> 片段（只回溯到包含 <note 的分片）
                note_idx = target_idx
                joined = tail
                while note_idx > 0 and '<note' not in joined.lower():
                    note_idx -= 1
                    joined = out_chunks[note_idx] + joined
                note_spans = _collect_tag_spans(joined, _NOTE_OPEN_PAT, 'note')
                if note_spans and not joined[note_spans[-1][1]:].strip():
                    ns, ne = note_spans[-1]
                    note_blk = joined[ns:ne]
                    aside_in_note = _collect_tag_spans(note_blk, _ASIDE_OPEN_PAT, 'aside')
                    cut = aside_in_note[0][0] if aside_in_note else len(note_blk) - 7
                    m_np = _PREV_P_CLOSE_PAT.search(note_blk[:cut])
                    if m_np:
                        ins = ns + m_np.start(1)
                        out_chunks[note_idx:] = [joined[:ins] + token_str + joined[ins:]]
                        merged = True

        if merged:
            cursor = pe + 1 if text[pe:pe + 1] == '\n' else pe
        else:
            out_chunks.append(text[ps:pe])
            cursor = pe

    if cursor < len(text):
        out_chunks.append(text[cursor:])
    return ''.join(out_chunks)


def _apply_edits_linear(text, edits):
    """按升序区间单遍 O(N) 拼接替换结果，取代循环切片复制"""
    if not edits:
        return text
    out = []
    cursor = 0
    for s, e, rep in edits:
        if s > cursor:
            out.append(text[cursor:s])
        out.append(rep)
        cursor = e
    if cursor < len(text):
        out.append(text[cursor:])
    return ''.join(out)


def _render_placeholders_in_body(body, notes_by_token):
    """Replace placeholder tokens with <sup> and wrap/update enclosing block in <note> + <aside>."""
    if not notes_by_token:
        return body

    body = _merge_standalone_paras(body)

    note_spans = _collect_tag_spans(body, _NOTE_OPEN_PAT, 'note')
    blocks = _index_blocks(body)

    # 扫描线 O(N + M + K * depth) 定位每个占位符的最小外层容器
    containers = {}
    ni = 0
    n_notes = len(note_spans)
    bi = 0
    n_blocks = len(blocks)
    active = []

    for m in _PLACEHOLDER_PAT.finditer(body):
        tok_id = int(m.group(1))
        pos, end = m.start(), m.end()

        while ni < n_notes and note_spans[ni][1] <= pos:
            ni += 1
        if ni < n_notes and note_spans[ni][0] <= pos < note_spans[ni][1]:
            key = (True, note_spans[ni][0], note_spans[ni][1])
        else:
            while bi < n_blocks and blocks[bi][0] <= pos:
                if blocks[bi][1] > pos:
                    active.append(blocks[bi])
                bi += 1
            if active:
                active = [b for b in active if b[1] > pos]
            best = None
            best_len = 1 << 60
            for bs, be, _btag in active:
                if be >= end:
                    blen = be - bs
                    if blen < best_len:
                        best = (bs, be)
                        best_len = blen
            if best is not None:
                key = (False, best[0], best[1])
            else:
                ls = body.rfind('\n', 0, pos) + 1
                le = body.find('\n', end)
                if le == -1:
                    le = len(body)
                key = (False, ls, le)
        containers.setdefault(key, []).append((pos, tok_id))

    # Coalesce nested or overlapping container spans into their outermost enclosing span
    merged_containers = []
    for key in sorted(containers.keys(), key=lambda k: (k[1], -k[2])):
        is_note, c_start, c_end = key
        items = containers[key]
        if merged_containers and c_start < merged_containers[-1][2]:
            outer = merged_containers[-1]
            if c_end > outer[2]:
                outer[2] = c_end
                outer[0] = False
            outer[3].extend(items)
        else:
            merged_containers.append([is_note, c_start, c_end, list(items)])

    def _sub_tok(m):
        tid = int(m.group(1))
        note_num, note_text = notes_by_token[tid]
        return _build_sup_html(note_num, note_text)

    # 单遍前向拼接所有容器替换（O(N) 内存与时间）
    out_parts = []
    cursor = 0
    for is_note, c_start, c_end, items in merged_containers:
        if c_start > cursor:
            out_parts.append(body[cursor:c_start])
        segment = body[c_start:c_end]
        ordered_tokens = [tok for _, tok in sorted(items, key=lambda x: x[0])]
        rendered_seg = _PLACEHOLDER_PAT.sub(_sub_tok, segment)
        asides_to_add = [
            _build_aside_html(*notes_by_token[tid]) for tid in ordered_tokens
        ]
        if is_note:
            updated_note = rendered_seg[:-7].rstrip() + '\n' + '\n'.join(asides_to_add) + '\n</note>'
            out_parts.append(_reorder_asides_in_note(updated_note))
        else:
            out_parts.append('<note>\n' + rendered_seg + '\n' + '\n'.join(asides_to_add) + '\n</note>')
        cursor = c_end

    if cursor < len(body):
        out_parts.append(body[cursor:])
    return ''.join(out_parts)


def _parse_pages(pg):
    matches = list(_PAGE_PAT.finditer(pg))
    if not matches:
        return False, [{
            'prefix': '',
            'open': '',
            'close': '',
            'href_bsn': '',
            'content': pg,
        }], ''

    pages = []
    pos = 0
    for m in matches:
        href_m = _HREF_ATTR_PAT.search(m.group(2))
        href_val = (href_m.group(1) or href_m.group(2)) if href_m else ''
        pages.append({
            'prefix': pg[pos:m.start()],
            'open': m.group(1),
            'close': m.group(4),
            'href_bsn': getbsn(href_val) if href_val else '',
            'content': m.group(3),
        })
        pos = m.end()
    return True, pages, pg[pos:]


def _reassemble_pages(has_pages, pages, tail):
    if not has_pages:
        return pages[0]['content']
    parts = []
    for p in pages:
        parts.append(p['prefix'])
        parts.append(p['open'])
        parts.append(p['content'])
        parts.append(p['close'])
    parts.append(tail)
    return ''.join(parts)


def _index_page_ids(body):
    """单遍索引页面中所有带 id 属性的元素位置（按大小写不敏感键分组）"""
    id_map = {}
    for m in _ELEM_WITH_ID_PAT.finditer(body):
        id_val = (m.group(2) or m.group(3) or '').strip()
        if id_val:
            id_map.setdefault(id_val.lower(), []).append((m.group(1).lower(), m.start(), m.end(), m.group(0)))
    return id_map


def _find_footnote_target(body, target_id, other_ref_ids_lower, existing_aside_spans, id_index, blocks):
    candidates = id_index.get(target_id.lower())
    if not candidates:
        return None
    target_lower = target_id.lower()
    for tag, start, end, open_tag in candidates:
        if _inside_any(start, existing_aside_spans):
            continue
        if tag in ('html', 'head', 'body', 'meta', 'link', 'script', 'style'):
            continue
        open_low = open_tag.lower()
        if 'noteref' in open_low or 'duokan-footnote' in open_low:
            continue
        span = _find_balanced_element(body, tag, start, end)
        if not span:
            continue

        if tag in ('p', 'li', 'dd', 'aside', 'div'):
            t_start, t_end = span
            t_tag = tag
        elif tag in ('a', 'span', 'sup', 'b', 'strong', 'em'):
            blk = _find_enclosing_block(body, span[0], span[1], allowed_tags={'p', 'li', 'dd', 'aside', 'div'}, blocks=blocks)
            if not blk:
                continue
            t_tag, t_start, t_end = blk
        else:
            continue

        block_html = body[t_start:t_end]
        if t_tag == 'div':
            if _FORBIDDEN_DIV_CHILD_PAT.search(block_html[block_html.find('>') + 1:]):
                continue
            if len(_P_TAG_PAT.findall(block_html)) > 3:
                continue
        if _MEDIA_TAG_PAT.search(block_html):
            continue
        plain_len = len(_TAG_PAT.sub('', block_html).strip())
        if plain_len == 0 or plain_len > 2000:
            continue
        # O(1) 集合查询冲突 ID，避免 O(K^2) 循环编译正则
        conflict = False
        for m_id in _ANY_ID_VAL_PAT.finditer(block_html):
            found_id = (m_id.group(1) or m_id.group(2) or '').strip().lower()
            if found_id and found_id != target_lower and found_id in other_ref_ids_lower:
                conflict = True
                break
        if conflict:
            continue

        return t_start, t_end, block_html
    return None


def _apply_endnote_ops_linear(body, ops_asc):
    """单遍前向应用引用占位与目标块删除（含空包裹标签收缩），时间复杂度 O(N)"""
    out_parts = []
    cursor = 0
    for s, e, kind, rep in ops_asc:
        if s > cursor:
            out_parts.append(body[cursor:s])
        if kind == 'ref':
            out_parts.append(rep)
            cursor = e
        else:
            if body[e:e + 1] == '\n':
                e += 1
            cursor = e
            # 收缩围绕删除点的空包裹标签（仅操作局部前后边界）
            while True:
                m_close = _CLOSE_EMPTY_WRAP_PAT.match(body, cursor)
                if not m_close:
                    break
                close_tag = m_close.group(1).lower()
                # 从 out_parts 尾部定位非空白片段检查匹配开标签
                idx = len(out_parts) - 1
                while idx >= 0 and not out_parts[idx].strip():
                    idx -= 1
                if idx < 0:
                    break
                tail = ''.join(out_parts[idx:])
                m_open = _OPEN_EMPTY_WRAP_PAT.search(tail)
                if m_open and m_open.group(1).lower() == close_tag:
                    out_parts[idx:] = [tail[:m_open.start()]] if m_open.start() > 0 else []
                    cursor = m_close.end()
                else:
                    break
    if cursor < len(body):
        out_parts.append(body[cursor:])
    return ''.join(out_parts)


def process_endnotes(pg):
    """Process linked footnotes/endnotes independently without global text deletion."""
    has_pages, pages, tail = _parse_pages(pg)
    bsn_to_idx = {}
    split_groups = {}
    idx_to_stem = {}
    for idx, p in enumerate(pages):
        if p['href_bsn']:
            bsn_to_idx[p['href_bsn']] = idx
            decoded = unquote(p['href_bsn'])
            if decoded not in bsn_to_idx:
                bsn_to_idx[decoded] = idx
            stem = _PART_STEM_PAT.sub('', decoded).lower()
            idx_to_stem[idx] = stem
            split_groups.setdefault(stem, []).append(idx)

    # Parse <body> slice for each page (lazy id_index & blocks only for referenced target pages)
    page_bodies = []
    for p in pages:
        bm = _BODY_PAT.search(p['content'])
        if bm:
            b_html = bm.group(2)
            aside_spans = _collect_tag_spans(b_html, _ASIDE_OPEN_PAT, 'aside')
            note_spans = _collect_tag_spans(b_html, _NOTE_OPEN_PAT, 'note')
            gen_aside_spans = [
                (s, e) for s, e in aside_spans
                if 'duokan-footnote-content' in b_html[s:e].lower() or _inside_any(s, note_spans)
            ]
            page_bodies.append({
                'bm': bm,
                'body': b_html,
                'aside_spans': aside_spans,
                'gen_aside_spans': gen_aside_spans,
                'id_index': None,
                'blocks': None,
            })
        else:
            page_bodies.append(None)

    raw_refs = []
    target_ids_by_page = {}
    for p_idx, pb in enumerate(page_bodies):
        if pb is None:
            continue
        body = pb['body']
        aside_spans = pb['aside_spans']
        for m in _ENDNOTE_REF_PAT.finditer(body):
            if _inside_any(m.start(), aside_spans):
                continue
            href_file = m.group(3) or m.group(5) or m.group(7) or m.group(9) or ''
            target_id = m.group(4) or m.group(6) or m.group(8) or m.group(10) or ''
            if not target_id:
                continue
            if href_file:
                href_bsn = getbsn(href_file)
                t_idx = bsn_to_idx.get(href_bsn)
                if t_idx is None:
                    t_idx = bsn_to_idx.get(unquote(href_bsn))
                if t_idx is None:
                    continue
            else:
                t_idx = p_idx
            raw_refs.append((p_idx, m.start(), m.end(), t_idx, target_id))
            tid_low = target_id.lower()
            target_ids_by_page.setdefault(t_idx, set()).add(tid_low)
            stem = idx_to_stem.get(t_idx)
            if stem and len(split_groups.get(stem, ())) > 1:
                for sib_idx in split_groups[stem]:
                    target_ids_by_page.setdefault(sib_idx, set()).add(tid_low)

    if not raw_refs:
        return pg, 0

    next_num = _next_note_index(pg)
    next_tok = 0
    total_count = 0

    ref_edits = {}
    notes_per_page = {}
    del_targets = {}
    resolved_cache = {}

    for p_idx, r_start, r_end, t_idx, target_id in raw_refs:
        cache_key = (t_idx, target_id)
        if cache_key not in resolved_cache:
            cand_pages = [t_idx]
            stem = idx_to_stem.get(t_idx)
            if stem and len(split_groups.get(stem, ())) > 1:
                cand_pages.extend(s for s in split_groups[stem] if s != t_idx)
            resolved = None
            for cand_idx in cand_pages:
                tpb = page_bodies[cand_idx]
                if tpb is None:
                    continue
                if tpb['id_index'] is None:
                    tpb['id_index'] = _index_page_ids(tpb['body'])
                    tpb['blocks'] = _index_blocks(tpb['body'])
                found = _find_footnote_target(
                    tpb['body'],
                    target_id,
                    target_ids_by_page.get(cand_idx, set()),
                    tpb['gen_aside_spans'],
                    tpb['id_index'],
                    tpb['blocks'],
                )
                if found:
                    t_start, t_end, block_html = found
                    formatted = _format_note_text(block_html)
                    if formatted:
                        resolved = (cand_idx, t_start, t_end, formatted)
                        break
            resolved_cache[cache_key] = resolved

        target_info = resolved_cache[cache_key]
        if not target_info:
            continue
        actual_t_idx, t_start, t_end, formatted = target_info

        if p_idx == actual_t_idx and not (r_end <= t_start or r_start >= t_end):
            continue

        tok_id = next_tok
        next_tok += 1
        note_num = next_num
        next_num += 1
        total_count += 1

        ref_edits.setdefault(p_idx, []).append((r_start, r_end, f'\x00STERA_NOTE_{tok_id}\x00'))
        notes_per_page.setdefault(p_idx, {})[tok_id] = (note_num, formatted)
        del_targets.setdefault(actual_t_idx, set()).add((t_start, t_end))

    if total_count == 0:
        return pg, 0

    for p_idx, pb in enumerate(page_bodies):
        if pb is None:
            continue
        r_list = ref_edits.get(p_idx, [])
        d_set = del_targets.get(p_idx, set())
        if not r_list and not d_set:
            continue

        safe_dels = []
        for ds, de in sorted(d_set, key=lambda x: (x[0], -x[1])):
            if any(not (de <= rs or ds >= re) for rs, re, _ in r_list):
                continue
            if any(not (de <= ps or ds >= pe) for ps, pe in safe_dels):
                continue
            safe_dels.append((ds, de))

        ops_asc = [(s, e, 'ref', rep) for s, e, rep in r_list] + [(s, e, 'del', '') for s, e in safe_dels]
        ops_asc.sort(key=lambda x: x[0])

        body = _apply_endnote_ops_linear(pb['body'], ops_asc)
        if p_idx in notes_per_page:
            body = _render_placeholders_in_body(body, notes_per_page[p_idx])

        bm = pb['bm']
        content = pages[p_idx]['content']
        pages[p_idx]['content'] = content[:bm.start(2)] + body + content[bm.end(2):]

    return _reassemble_pages(has_pages, pages, tail), total_count


def process_inline_notes(pg):
    """Process inline parenthesized notes per page without touching body outside matched notes."""
    has_pages, pages, tail = _parse_pages(pg)
    next_num = _next_note_index(pg)
    total_count = 0

    for p in pages:
        bm = _BODY_PAT.search(p['content'])
        if not bm:
            continue
        body = bm.group(2)
        aside_spans = _collect_tag_spans(body, _ASIDE_OPEN_PAT, 'aside')

        edits = []
        notes_map = {}
        next_tok = 0

        for m in _INLINE_NOTE_PAT.finditer(body):
            if _inside_any(m.start(), aside_spans):
                continue
            prefix, num, raw_content = m.group(2), m.group(3), m.group(4)
            if not _has_balanced_inline_tags(raw_content):
                continue
            cleaned_body = _format_note_text(f'{prefix}{num}：{raw_content}')
            if not cleaned_body:
                continue

            tok_id = next_tok
            next_tok += 1
            note_num = next_num
            next_num += 1
            total_count += 1

            edits.append((m.start(), m.end(), f'\x00STERA_NOTE_{tok_id}\x00'))
            notes_map[tok_id] = (note_num, cleaned_body)

        if not edits:
            continue

        body = _apply_edits_linear(body, edits)
        body = _render_placeholders_in_body(body, notes_map)
        p['content'] = p['content'][:bm.start(2)] + body + p['content'][bm.end(2):]

    if total_count == 0:
        return pg, 0
    return _reassemble_pages(has_pages, pages, tail), total_count
