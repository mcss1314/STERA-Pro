#!/usr/bin/env python3
# -*- coding: utf-8 -*-
import posixpath
from html import escape as html_escape
from regex import compile
from os import path, walk
from .clear_core import getbsn
from .regrex_core import bs, reg
from .cpsimg_core import getpic

# EPUB重构
olwrap, tunwrap, tit, bookid, navws = compile(r'(?s)<ol>\s*(.*?)\s*</ol>$'), compile(r'(?:[\n\r]+ *(?=[^< ])|\s*\\?(?= )|\s*(?=</a>))'), compile(
    r'<dc:title.*?>(.*?)</dc:title>'), compile(r'<dc:identifier.*?id="BookId".*?>(.*?)</dc:identifier>'), compile(r'[\r\n\t]+')
fixnav = ('', '', ('', {
          r'</li>((?:\s*<li>\s*<a[^>]*?>　[^<]*?</a>\s*</li>)+)': r'\n<ol>\1\n</ol>\n</li>', r'(<a[^>]*?>)　': r'\1'}))
buildncx = ('', '', ('', {r'<a[^>]*href="[^"]*?([^"/]+)"[^>]*>\s*(.*?)\s*</a>': r'<navLabel>\n<text>\2</text>\n</navLabel>\n<content src="Text/\1"/>',
            r'</li>(?:\s*</ol>)?': '</navPoint>', r'(*)^([\s\S]*?)(?:<ol[^>]*>\s*)?<li[^>]*>': r'\1<navPoint id="navPoint*">'}))
buildxml = {'META-INF/com.apple.ibooks.display-options.xml': '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n<display_options>\n<platform name="*">\n<option name="specified-fonts">true</option>\n</platform>\n</display_options>',
            'META-INF/zhangyue-expansion.xml': '<?xml version="1.0" encoding="UTF-8"?>\n<zhangyue-expansion version="3.4.2">\n<book_id></book_id>\n</zhangyue-expansion>'}


def _xml_esc(val):
    return html_escape(str(val or ''), quote=True)


def gettype(bk, etype):
    if bk._w.guide:
        for i in bk._w.guide:
            if etype == i[0]:
                return i[2].rsplit('/', 1)[-1]
    return ''


def _find_cover_page_and_img(bk):
    """安全查找封面页与封面图 (cover_page_id, cover_img_id) 及插图页集合，无纯图页时不崩溃"""
    cover = None
    picpg = set()
    for i1, i2 in getpic(bk):
        if cover is None:
            cover = (i1, i2)
        else:
            picpg.add(i1)
    if cover is None and hasattr(bk, 'manifest_epub3_iter'):
        for item in bk.manifest_epub3_iter():
            if len(item) > 3 and item[3] and 'cover-image' in str(item[3]).split():
                cover = (None, item[0])
                break
    return cover, picpg


def getdepth(soup):
    def _(soup, level=0):
        if soup:
            level += 1
            for i in soup.findAll('li', recursive=False):
                _(i.ol, level)
        else:
            depth.add(level)
    depth = {0}
    _(soup)
    return max(depth)


def _extract_link_text(tag):
    for sub in tag.find_all(('rt', 'rp')):
        sub.decompose()
    for br in tag.find_all('br'):
        br.replace_with(' ')
    text = navws.sub(' ', tag.get_text()).strip(' \r\n\t　')
    if not text:
        img = tag.find('img', alt=True)
        if img:
            text = navws.sub(' ', img['alt']).strip(' \r\n\t　')
    return text


def buildtoc(bk, mode='ncx'):
    navid = bk.getnavid()
    if not navid:
        print('　-未找到 EPUB3 导航页 (nav)，跳过目录重构')
        return
    NAV = bk.readfile(navid)
    while '>　' in NAV:
        new_nav = reg(NAV, fixnav, False)
        if new_nav == NAV:
            break
        NAV = new_nav
    NAV = bs(NAV)
    toc_nav = NAV.find('nav', {'epub:type': 'toc'})
    toc = toc_nav.ol if (toc_nav and toc_nav.ol) else None
    guide = NAV.find('nav', {'epub:type': 'landmarks'})
    if toc is None:
        print('　-导航页缺少有效的 toc <ol> 列表，跳过目录重构')
        return

    if mode == 'ctt':
        print('\n生成目录页……')
        for i in toc('li'):
            i.name, i['class'] = 'ctt', 'toc'
            for j in i('ol'):
                j.name, j['class'] = 'ctt', 'part'
        for i in reversed(list(toc('a'))):
            text = _extract_link_text(i)
            i.clear()
            if text:
                ch = NAV.new_tag('ch')
                ch.string = text
                i.append(ch)
            else:
                parent = i.parent
                if parent and parent.name == 'ctt' and not parent.find('ctt'):
                    grand = parent.parent
                    parent.decompose()
                    while grand and grand.name == 'ctt' and 'part' in grand.get('class', ()) and not grand.find('ctt'):
                        nxt = grand.parent
                        grand.decompose()
                        grand = nxt
        toc = olwrap.sub(r'<?xml version="1.0" encoding="utf-8" standalone="no"?>\n<!DOCTYPE html>\n<html xmlns="http://www.w3.org/1999/xhtml" xml:lang="zh" xmlns:epub="http://www.idpf.org/2007/ops" xmlns:xml="http://www.w3.org/XML/1998/namespace">\n<head>\n<title>目錄</title>\n<link href="../Styles/stylesheet.css" type="text/css" rel="stylesheet"/>\n<script type="text/javascript" src="../Misc/script.js"></script>\n</head>\n<body>\n<h3 class="ctt">Contents</h3>\n\1\n</body>\n</html>', str(toc))
        toc_landmark = guide.find('a', {'epub:type': 'toc'}) if guide else None
        toc_target_id = bk.basename_to_id(getbsn(toc_landmark['href'])) if (toc_landmark and toc_landmark.has_attr('href')) else None
        if toc_target_id:
            bk._w.guide = [('toc', '目錄', bk.id_to_href(build(bk, toc_target_id, toc, 'application/xhtml+xml')))]
        else:
            bk._w.guide = [('toc', '目錄', bk.id_to_href(
                build(bk, 'contents.xhtml', toc, 'application/xhtml+xml')))]
            bk.spine_insert_before(0, 'contents.xhtml', 'yes')
    elif mode == 'nav':
        print('\n重构NAV……')
        pics = tuple(getpic(bk))
        cover = bk.id_to_href(pics[0][0]).rsplit('/', 1)[-1] if pics else ''
        ctt, intro = gettype(bk, 'toc'), gettype(bk, 'introduction')
        ctt_id = bk.basename_to_id(ctt) if ctt else None
        nav_body_lis = ''
        if ctt_id:
            nav = bs(bk.readfile(ctt_id))
            if nav.body:
                for i in nav.body('p'):
                    if i.has_attr('class') and 'ctit' in i['class']:
                        i.insert(0, '\\ ')
                    i.unwrap()
                for i in nav.body(class_=['toc', 'part']):
                    i.name = 'li' if 'toc' in i['class'] else 'ol'
                    del i['class']
                nav_body_lis = tunwrap.sub('', '\n'.join(str(i) for i in nav.body('li', recursive=False)))
        cov_toc_li = f'<li><a href="{cover}">封面</a></li>\n' if cover else ''
        cov_lm_li = f'<li><a epub:type="cover" href="{cover}">封面</a></li>' if cover else ''
        ctt_toc_li = f'\n<li><a href="{ctt}">目錄</a></li>\n' if ctt else '\n'
        ctt_lm_li = f'\n<li><a epub:type="toc" href="{ctt}">目錄</a></li>' if ctt else ''
        intro_toc_li = intro.join(('\n<li><a href="', '">簡介</a></li>')) if intro else ''
        intro_lm_li = intro.join(('\n<li><a epub:type="introduction" href="', '">簡介</a></li>')) if intro else ''
        bk.writefile(navid, bs(''.join((
            '<?xml version="1.0" encoding="utf-8" standalone="no"?>\n<!DOCTYPE html>\n'
            '<html xmlns="http://www.w3.org/1999/xhtml" xml:lang="zh" xmlns:epub="http://www.idpf.org/2007/ops" xmlns:xml="http://www.w3.org/XML/1998/namespace">\n'
            '<head>\n<title>導航</title>\n<link href="../Styles/stylesheet.css" type="text/css" rel="stylesheet"/>\n'
            '<script type="text/javascript" src="../Misc/script.js"></script>\n</head>\n'
            '<body epub:type="frontmatter" id="nav">\n<nav epub:type="toc" id="toc" role="doc-toc">\n<ol>\n',
            cov_toc_li,
            '<li><a href="title.xhtml">標題</a></li>\n<li><a href="message.xhtml">製作信息</a></li>',
            intro_toc_li, ctt_toc_li, nav_body_lis,
            '\n</ol>\n</nav>\n<nav epub:type="landmarks" id="landmarks" hidden="">\n<ol>\n',
            cov_lm_li, intro_lm_li, ctt_lm_li,
            '\n</ol>\n</nav>\n</body>\n</html>'
        )), True))
        print('　+重构：【', bk.id_to_href(navid).rsplit('/', 1)[-1], '】', sep='')
    else:
        print('\n生成NCX与GUIDE……')
        meta = bk.getmetadataxml() or ''
        m_tit, m_bid = tit.search(meta), bookid.search(meta)
        title = m_tit.group(1) if m_tit else ''
        bid = m_bid.group(1) if m_bid else ''
        for i in toc('a'):
            text = _extract_link_text(i)
            i.clear()
            i.append(text)
        opf_dir = posixpath.dirname(bk.get_opfbookpath().replace('\\', '/'))
        bk._w.group_paths['ncx'] = [opf_dir] if opf_dir else ['']
        NCX = '\n'.join((
            '<?xml version="1.0" encoding="utf-8"?>\n<ncx xmlns="http://www.daisy.org/z3986/2005/ncx/" version="2005-1">\n<head>',
            bid.join(('<meta name="dtb:uid" content="', '"/>')),
            str(getdepth(toc)).join(('<meta name="dtb:depth" content="', '"/>')),
            title.join(('<meta name="dtb:totalPageCount" content="0"/>\n<meta name="dtb:maxPageNumber" content="0"/>\n</head>\n<docTitle>\n<text>', '</text>\n</docTitle>\n<navMap>')),
            reg(str(toc), buildncx, False),
            '</navMap>\n</ncx>'
        ))
        build(bk, 'toc.ncx', NCX, 'application/x-dtbncx+xml')
        bk._w.guide, bk._w.modified[bk.get_opfbookpath()] = [
            (i['epub:type'], _extract_link_text(i), bk.id_to_href(bk.basename_to_id(getbsn(i['href']))))
            for i in guide.findAll('a')
            if i.has_attr('epub:type') and i.has_attr('href') and bk.basename_to_id(getbsn(i['href']))
        ] if guide else [], 'file'


def buildtem(bk, info=None):
    if info:
        print('\n生成信息页……')
        e_tit = _xml_esc(info.get('tit', ''))
        e_stit = _xml_esc(info.get('stit', ''))
        e_vol = _xml_esc(info.get('vol', ''))
        e_isbn = _xml_esc(info.get('isbn', ''))
        e_writer = _xml_esc(info.get('writer', ''))
        e_painter = _xml_esc(info.get('painter', ''))
        e_translator = _xml_esc(info.get('translator', ''))
        e_introducer = _xml_esc(info.get('introducer', ''))
        e_inputer = _xml_esc(info.get('inputer', ''))
        e_epuber = _xml_esc(info.get('epuber', ''))
        raw_summary = info.get('summary', '')

        titid = build(bk, 'title.xhtml', ''.join((
            '<?xml version="1.0" encoding="utf-8" standalone="no"?>\n<!DOCTYPE html>\n'
            '<html xmlns="http://www.w3.org/1999/xhtml" xml:lang="zh" xmlns:epub="http://www.idpf.org/2007/ops" xmlns:xml="http://www.w3.org/XML/1998/namespace">\n'
            '<head>\n<title>標題</title>\n<link href="../Styles/stylesheet.css" type="text/css" rel="stylesheet"/>\n'
            '<script type="text/javascript" src="../Misc/script.js"></script>\n</head>\n<body>\n<div class="title">\n'
            '<div class="center" style="margin:4em auto 0;">\n<p class="tilh em18 bold">', e_tit, '</p>\n',
            e_stit.join(('<p class="tilh em09 bold" style="margin:1em 0 0;">～', '～</p>\n')) if e_stit else '',
            '</div>\n<div class="center" style="margin:3em auto 4em;">\n',
            e_vol.join(('<p class="tilh em15 bold">', '</p>\n')) if e_vol else '',
            '</div>\n<div class="center">\n<p class="tilh em07 bold">作者</p>\n'
            '<p class="tilh em11 bold" style="margin:0.2em 0 0.75em;">', e_writer, '</p>\n'
            '<p class="tilh em07 bold">插畫</p>\n<p class="tilh bold" style="margin:0.15em 0 0;">', e_painter,
            '</p>\n</div>\n</div>\n</body>\n</html>'
        )))
        mesid = build(bk, 'message.xhtml', ''.join((
            '<div class="message">\n<div>\n<div class="meg">\n<p>製 作 信 息</p>\n</div>\n<div class="meghr"/>\n'
            '<div class="creator">\n<p>作者</p>\n</div>\n<div>\n<p>', e_writer, '</p>\n</div>\n'
            '<div class="creator">\n<p>插畫</p>\n</div>\n<div>\n<p>', e_painter, '</p>\n</div>\n'
            '<div class="creator">\n<p>譯者</p>\n</div>\n<div>\n<p>', e_translator, '</p>\n</div>\n'
            '<div class="creator">\n<p>圖源</p>\n</div>\n<div>\n<p>', e_introducer, '</p>\n</div>\n'
            '<div class="creator">\n<p>錄入</p>\n</div>\n<div>\n<p>', e_inputer, '</p>\n</div>\n'
            '<div class="group">\n<p><a href="https://www.lightnovel.fun">輕之國度錄入組</a>×<a href="https://www.voidlord.com">虛空文學旅團</a></p>\n</div>\n'
            '<div class="logo">\n<img alt="logo" src="../Images/logo.png" zy-enlarge-src="none"/>\n</div>\n</div>\n</div>'
        )).join((
            '<?xml version="1.0" encoding="utf-8" standalone="no"?>\n<!DOCTYPE html>\n'
            '<html xmlns="http://www.w3.org/1999/xhtml" xml:lang="zh" xmlns:epub="http://www.idpf.org/2007/ops" xmlns:xml="http://www.w3.org/XML/1998/namespace">\n'
            '<head>\n<title>製作信息</title>\n<link href="../Styles/stylesheet.css" type="text/css" rel="stylesheet"/>\n'
            '<script type="text/javascript" src="../Misc/script.js"></script>\n</head>\n<body>\n', '\n</body>\n</html>'
        )))
        sumid = build(bk, 'summary.xhtml', raw_summary.join((
            '<?xml version="1.0" encoding="utf-8" standalone="no"?>\n<!DOCTYPE html>\n'
            '<html xmlns="http://www.w3.org/1999/xhtml" xml:lang="zh" xmlns:epub="http://www.idpf.org/2007/ops" xmlns:xml="http://www.w3.org/XML/1998/namespace">\n'
            '<head>\n<title>簡介</title>\n<link href="../Styles/stylesheet.css" type="text/css" rel="stylesheet"/>\n'
            '<script type="text/javascript" src="../Misc/script.js"></script>\n</head>\n<body>\n<div class="summary">\n<h3>簡介</h3>\n<hr/>\n',
            '\n</div>\n</body>\n</html>'
        ))) if raw_summary else ''
        if sumid:
            bk._w.guide.append(('introduction', '簡介', bk.id_to_href(sumid)))

        print('\n重构OPF……')
        title = ' '.join(x for x in (e_tit, e_vol, e_stit) if x).strip()
        cover, picpg = _find_cover_page_and_img(bk)
        cover_pg_id = cover[0] if cover else None
        cover_img_id = cover[1] if cover else None

        meta_parts = [
            f'<dc:identifier id="BookId">urn:isbn:{e_isbn}</dc:identifier>',
            f'<dc:title id="title">{title}</dc:title>',
        ]
        if e_vol:
            meta_parts.extend([
                f'<meta property="belongs-to-collection" id="num">{e_tit}</meta>',
                '<meta refines="#num" property="collection-type">series</meta>',
                f'<meta refines="#num" property="group-position">{e_vol}</meta>',
            ])
        meta_parts.extend([
            f'<dc:creator id="create">{e_writer}</dc:creator>',
            f'<dc:contributor>{e_epuber}</dc:contributor>',
            '<meta property="file-as" refines="#create">明日✿咲葉</meta>',
            '<dc:subject>lightnovel</dc:subject>',
            '<dc:rights>voidlord</dc:rights>',
            '<dc:language>zh</dc:language>',
            '<meta property="ibooks:specified-fonts">true</meta>',
            '<meta property="ibooks:binding">true</meta>',
            '<dc:identifier id="duokan-book-id">none</dc:identifier>',
            '<meta property="opf:scheme" refines="#duokan-book-id">DKID</meta>',
            '<dc:identifier id="zhangyue-book-id">none</dc:identifier>',
            '<meta property="opf:scheme" refines="#zhangyue-book-id">ZYID</meta>',
        ])
        if cover_img_id:
            meta_parts.append(f'<meta name="cover" content="{_xml_esc(cover_img_id)}"/>')

        bk.setmetadataxml(
            '\n<metadata xmlns:dc="http://purl.org/dc/elements/1.1/" xmlns:dcterms="http://purl.org/dc/terms/" xmlns:opf="http://www.idpf.org/2007/opf">\n'
            + '\n'.join(meta_parts)
            + '\n</metadata>\n'
        )
        bk.setpackagetag('<package version="3.0" unique-identifier="BookId" prefix="rendition: http://www.idpf.org/vocab/rendition/#" xmlns="http://www.idpf.org/2007/opf">')
        bk.setspine_ppd('ltr')

        navid, cttid = None, gettype(bk, 'toc')
        for i in bk.manifest_epub3_iter():
            if i[3] and 'nav' in str(i[3]).split():
                navid = i[0]
            elif i[2].endswith('xhtml+xml'):
                bk.set_manifest_epub3_attributes(i[0], 'scripted')
            elif cover_img_id and i[0] == cover_img_id:
                bk.set_manifest_epub3_attributes(i[0], 'cover-image')
            else:
                bk.set_manifest_epub3_attributes(i[0], None)

        spine = [i[0] for i in bk.getspine() if i and i[0]]
        line = {}
        if cover_pg_id:
            line[cover_pg_id] = 0
        if titid:
            line[titid] = 1
        if mesid:
            line[mesid] = 2
        if sumid:
            line[sumid] = 3
        if navid:
            line[navid] = 1000000

        cttid_resolved = bk.basename_to_id(cttid) if cttid else None
        for i, _ in bk.text_iter():
            if i not in line:
                if i in spine:
                    line[i] = (spine.index(i) + 1) * 1000
                elif i == cttid or (cttid_resolved and i == cttid_resolved):
                    spine.append(i)
                    line[i] = 4
                else:
                    spine.append(i)
                    s = i.rsplit('_part', 1)
                    if len(s) == 2 and s[0] in spine and s[1].isdigit():
                        line[i] = (spine.index(s[0]) + 1) * 1000 + int(s[1])
                    else:
                        line[i] = (len(spine) + 1) * 1000
            elif i not in spine:
                spine.append(i)

        spine = [i for i in spine if i and i in line]
        spine.sort(key=lambda x: line[x])
        linear, prop = [], []
        for i in spine:
            linear.append('no' if i == navid else 'yes')
            if cover_pg_id and i == cover_pg_id:
                prop.append('duokan-page-fullscreen')
            elif i in picpg:
                prop.append('duokan-page-fitwindow')
            else:
                prop.append(None)
        bk.setspine_epub3(tuple(zip(spine, linear, prop)))
        print('　+重构：【', bk.get_opfbookpath(), '】', sep='')
    else:
        print('\n添加XML至META-INF……')
        for i1, i2 in buildxml.items():
            if i1 not in bk._w.other:
                print('　+生成：【', i1, '】', sep='')
                bk.addotherfile(i1, i2)
            else:
                print('　-已存在：【', i1, '】', sep='')
        print('\n添加素材文件……')
        mat_dir = path.join(bk._w.plugin_dir, bk._w.plugin_name, 'materials')
        if path.isdir(mat_dir):
            for r, _d, f in walk(mat_dir):
                for n in f:
                    with open(path.join(r, n), 'rb') as fp:
                        build(bk, n, fp.read())
        else:
            print('　-未找到素材目录 materials，跳过素材导入')
        print('\n添加汇总样式表……')
        css = tuple(getbsn(i[1]).join(('@import "', '";'))
                    for i in bk.css_iter())
        build(bk, 'stylesheet.css', '\n'.join(css).join(
            ('/*虚空文学旅团STERAePub++*/\n', '\n/*虚空文学旅团STERAePub++*/'))) if css else print('　-无有效样式表')


def build(bk, bsn, data, mime=None, prop=None):
    mid = bsn
    try:
        bk.addfile(bsn, bsn, data, mime, prop)
        print('　+生成：【', bsn, '】', sep='')
    except Exception:
        try:
            bk.writefile(bsn, data)
        except Exception:
            mid = bk.basename_to_id(bsn)
            bk.writefile(mid, data)
            bsn = getbsn(bk.id_to_href(mid))
        print('　-覆盖：【', bsn, '】', sep='')
    return mid
