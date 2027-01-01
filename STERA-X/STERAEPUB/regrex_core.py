#!/usr/bin/env python3
# -*- coding: utf-8 -*-
from functools import lru_cache
from regex import compile
from .regrex_dict import XH, XH_ORIG
from .clear_core import getbsn
try:
    from sigil_bs4 import BeautifulSoup
except ImportError:
    from bs4 import BeautifulSoup

# DOM正则读写
wrap = compile(r'(?:\r\n|(?<![\r\n])\r(?![\r\n]))')
pginfo = compile(r'<page id="([^"]*?)" href="([^"]*?)">')
pgsplit = compile(r'\s*</page>\s*')
_PAGE_BLOCK_PAT = compile(r'(?s)<page id="([^"]*?)" href="([^"]*?)">\s*(.*?)\s*</page>(?=\s*(?:<page id="|\Z))')
_CHECK_ATTR_PAT = compile(r'\s*type="check"')
_MAX_STAR_ITER = 10000
_MAX_STAR_GROWTH_RATIO = 16
_MIN_STAR_LEN_LIMIT = 1024 * 1024


@lru_cache(maxsize=1024)
def _compile_rule_pat(raw_pat):
    """展开 ^^/$$ 并缓存编译后的正则对象，避免多章节循环重复编译"""
    norm = raw_pat.replace('^^', '(?<![^\\n])').replace('$$', '(?![^\\n])')
    if norm.startswith('(*'):
        e = norm.find(')')
        n = int(norm[2:e]) if e > 2 else 0
        return True, n, compile(norm[e + 1:])
    return False, 0, compile(norm)


@lru_cache(maxsize=64)
def _compile_pre_pat(raw_pre):
    return compile(raw_pre.replace('^^', '(?<![^\\n])').replace('$$', '(?![^\\n])'))


def bs(xt, prettify=False):
    if prettify:
        try:
            return BeautifulSoup(xt, 'lxml').prettyprint_xhtml()
        except Exception:
            return BeautifulSoup(xt, 'lxml').prettify()
    else:
        return BeautifulSoup(xt, 'lxml')


class dom:
    def __init__(self, bk, chk=True, orig=False):
        self.bk, self.chk, self.orig = bk, chk, orig
        self._committed = False
        self.page = '\n'.join((''.join(('<page id="', i[0], '" href="', getbsn(
            i[1]), '">\n', wrap.sub('\n', bs(bk.readfile(i[0]), True).expandtabs(1)), '\n</page>')) for i in bk.text_iter()))

    def __call__(self, *flow):
        rules = XH_ORIG if self.orig else XH
        for i in range(len(flow)):
            if flow[i]:
                self.page = reg(self.page, rules[i])
        self.commit()
        return self

    def commit(self):
        """显式、确定性地将正则排版结果写回 Sigil 缓冲区（取代依赖 GC 的 __del__ 写回）"""
        if self._committed:
            return
        existing_ids = {item[0] for item in self.bk.manifest_iter()}
        pages = list(_PAGE_BLOCK_PAT.finditer(self.page))
        for m in pages:
            pid, bsn, data = m.group(1), m.group(2), m.group(3)
            if not self.chk:
                data = _CHECK_ATTR_PAT.sub('', data)
            rendered = bs(data, True)
            if pid in existing_ids:
                self.bk.writefile(pid, rendered)
            else:
                self.bk.addfile(pid, bsn, rendered, 'application/xhtml+xml')
                existing_ids.add(pid)
        self._committed = True


def reg(aim, regrex, log=True, debug=False):
    if log and regrex[0]:
        print('\n', regrex[0], '……', sep='')
    pre = _compile_pre_pat(regrex[1]) if regrex[1] else None
    subrules = regrex[2:]
    if pre and len(subrules) > 1:
        # 仅扫描一次 pre 分段，避免多条子规则重复切分与拼接整书字符串
        chunks = []
        match_indices = []
        cursor = 0
        for m in pre.finditer(aim):
            if m.start() > cursor:
                chunks.append(aim[cursor:m.start()])
            match_indices.append(len(chunks))
            chunks.append(m.group(0))
            cursor = m.end()
        if cursor < len(aim):
            chunks.append(aim[cursor:])
        if not match_indices:
            for s in subrules:
                if debug:
                    print('　-【', s[0], '】：', sep='')
                if log:
                    print(''.join(('　-未匹配到：【', s[0], '】')))
            return aim
        for s in subrules:
            if debug:
                print('　-【', s[0], '】：', sep='', end='')
            r = 0
            for idx in match_indices:
                part, _r = rex(chunks[idx], s, debug)
                if _r:
                    chunks[idx] = part
                    r += _r
            if debug:
                print()
            if log:
                print(''.join(('　+替换', str(r), '项：【', s[0], '】') if r else ('　-未匹配到：【', s[0], '】')))
        return ''.join(chunks)

    for s in subrules:
        if debug:
            print('　-【', s[0], '】：', sep='', end='')
        if pre:
            r = 0

            def _apply_part(match):
                nonlocal r
                part, _r = rex(match.group(0), s, debug)
                r += _r
                return part

            aim = pre.sub(_apply_part, aim)
        else:
            aim, r = rex(aim, s, debug)
        if debug:
            print()
        if log:
            print(''.join(('　+替换', str(r), '项：【', s[0], '】') if r else ('　-未匹配到：【', s[0], '】')))
    return aim


def rex(pg, dic, debug=False):
    ti, step, d = 0, 0, dic[1]
    if callable(d):
        return d(pg)
    for raw_m, r in d.items():
        if debug:
            step += 1
            print('[', step, '/', len(d), ']', sep='', end='')
        is_star, n, pat = _compile_rule_pat(raw_m)
        t = 0
        if is_star:
            x = 1
            max_iter = n if n > 0 else _MAX_STAR_ITER
            len_limit = max(len(pg) * _MAX_STAR_GROWTH_RATIO, _MIN_STAR_LEN_LIMIT)
            has_star_placeholder = isinstance(r, str) and ('*' in r)
            while x <= max_iter:
                if not pat.search(pg):
                    break
                rep = r.replace('*', str(x).zfill(3)) if has_star_placeholder else r
                new_pg, _t = pat.subn(rep, pg)
                if _t == 0 or new_pg == pg:
                    break
                if n == 0 and len(new_pg) > len_limit:
                    print(f'　!警告：规则【{dic[0]}】触发长度膨胀上限，已强制中止以防死循环')
                    break
                pg = new_pg
                t += _t
                x += 1
            else:
                if n == 0:
                    print(f'　!警告：规则【{dic[0]}】触发迭代上限({_MAX_STAR_ITER})，已强制中止以防死循环')
        else:
            pg, t = pat.subn(r, pg)
        ti += t
    return pg, ti
