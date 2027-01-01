#!/usr/bin/env python3
# -*- coding: utf-8 -*-
import os
from concurrent.futures import ThreadPoolExecutor
from io import BytesIO
from sys import stdout
from urllib.parse import quote, unquote
from PIL import Image, ImageOps
from regex import compile, escape as re_escape
from .clear_core import getbsn

# 图片压缩
catchimg = compile(
    r'<body[^一-龥あ-ヶー]*?<ima?ge?[^>]*?(?:src|href)="[^"]*?([^"/]+)"[^>]*?/?>'
    r'(?:(?!<img|<image)[^一-龥あ-ヶー])*?/body>')
_HTML_URL_ATTR_PAT = compile(
    r'(?i)((?<![A-Za-z0-9_-])(?:[A-Za-z0-9_-]+:)?(?:href|src|poster|data|srcset)\s*=\s*)(["\'])([^"\']+)\2'
)
_CSS_URL_PAT = compile(r'(?i)(url\(\s*)(["\']?)([^)"\']+)\2(\s*\))')
_META_COVER_CONTENT_PAT = compile(r'(?i)(<meta\b[^>]*\bname\s*=\s*["\']cover["\'][^>]*\bcontent\s*=\s*["\'])([^"\']+)(["\'][^>]*>)')
_META_COVER_CONTENT_REV_PAT = compile(r'(?i)(<meta\b[^>]*\bcontent\s*=\s*["\'])([^"\']+)(["\'][^>]*\bname\s*=\s*["\']cover["\'][^>]*>)')


def _safe_print(*args, sep=''):
    text = sep.join(str(a) for a in args)
    try:
        print(text)
    except UnicodeEncodeError:
        enc = getattr(stdout, 'encoding', None) or 'utf-8'
        print(text.encode(enc, errors='backslashreplace').decode(enc, errors='replace'))


def getpic(bk):
    for i in bk.text_iter():
        catch = catchimg.search(bk.readfile(i[0]))
        if catch:
            raw_name = catch.group(1)
            mid = bk.basename_to_id(raw_name) or bk.basename_to_id(unquote(raw_name))
            if mid:
                yield i[0], mid


def _get_cover_id(bk):
    try:
        pics = tuple(getpic(bk))
    except Exception:
        pics = ()
    if pics:
        return pics[0][1]
    if hasattr(bk, 'manifest_epub3_iter'):
        for item in bk.manifest_epub3_iter():
            if len(item) > 3 and item[3] and 'cover-image' in item[3].split():
                return item[0]
    return None


def _to_jpeg_compatible(pic):
    has_alpha = (
        pic.mode in ('RGBA', 'LA', 'PA', 'RGBa')
        or (pic.mode in ('P', 'RGB', 'L') and 'transparency' in pic.info)
    )
    if has_alpha:
        rgba = pic.convert('RGBA')
        bg = Image.new('RGB', rgba.size, (255, 255, 255))
        bg.paste(rgba, mask=rgba.getchannel('A'))
        return bg
    if pic.mode.startswith('I;16'):
        return pic.point(lambda i: i * (1.0 / 256.0)).convert('L')
    if pic.mode not in ('RGB', 'L'):
        return pic.convert('RGB')
    return pic


def _to_webp_compatible(pic):
    has_alpha = (
        pic.mode in ('PA', 'RGBa')
        or (pic.mode in ('P', 'RGB', 'L') and 'transparency' in pic.info)
    )
    if has_alpha:
        return pic.convert('RGBA')
    if pic.mode.startswith('I;16'):
        return pic.point(lambda i: i * (1.0 / 256.0)).convert('L')
    if pic.mode not in ('RGB', 'RGBA', 'L', 'LA'):
        return pic.convert('RGB')
    return pic


def _build_url_rewriter(img_map):
    """预编译单次联合正则与查表映射，将引用改写从 O(章节×图片数) 降为单遍查表"""
    ordered = sorted(img_map.items(), key=lambda kv: len(kv[0]), reverse=True)
    lookup = {}
    cands = []
    for old_name, new_name in ordered:
        enc_new = quote(new_name, safe='')
        for cand in (old_name, quote(old_name, safe='')):
            if cand and cand not in lookup:
                lookup[cand] = enc_new
                cands.append(cand)
    if not cands:
        return None
    cands.sort(key=len, reverse=True)
    combined_pat = compile(r'(?<=^|/|[\s,])(?:' + '|'.join(re_escape(c) for c in cands) + r')(?=$|[?#\s,])')

    def _sub_val(val):
        return combined_pat.sub(lambda m: lookup[m.group(0)], val)

    return _sub_val


def _rewrite_url_refs(text, img_map, is_css=False, _sub_val=None):
    """仅在 HTML 属性与 CSS url(...) 内按路径边界替换图片文件名，绝不误改正文文本或同名子串（如 1.png 误伤 11.png）"""
    if not text or (not img_map and _sub_val is None):
        return text
    sub_val = _sub_val or _build_url_rewriter(img_map)
    if sub_val is None:
        return text

    if is_css:
        return _CSS_URL_PAT.sub(lambda m: m.group(1) + m.group(2) + sub_val(m.group(3)) + m.group(2) + m.group(4), text)

    text = _HTML_URL_ATTR_PAT.sub(lambda m: m.group(1) + m.group(2) + sub_val(m.group(3)) + m.group(2), text)
    text = _CSS_URL_PAT.sub(lambda m: m.group(1) + m.group(2) + sub_val(m.group(3)) + m.group(2) + m.group(4), text)
    return text


def _update_opf_cover_id(bk, id_map):
    if not id_map:
        return
    try:
        meta = bk.getmetadataxml()
        if not meta:
            return
        new_meta = _META_COVER_CONTENT_PAT.sub(
            lambda m: m.group(1) + id_map.get(m.group(2).strip(), m.group(2)) + m.group(3),
            meta,
        )
        new_meta = _META_COVER_CONTENT_REV_PAT.sub(
            lambda m: m.group(1) + id_map.get(m.group(2).strip(), m.group(2)) + m.group(3),
            new_meta,
        )
        if new_meta != meta:
            bk.setmetadataxml(new_meta)
    except Exception:
        pass


def cpsimg(bk):
    _safe_print('\n图片压缩……')
    PIC, IMG, ID_MAP = {}, {}, {}
    cover_id = _get_cover_id(bk)
    props = {}
    existing_ids = {item[0] for item in bk.manifest_iter()}
    if hasattr(bk, 'manifest_epub3_iter'):
        for item in bk.manifest_epub3_iter():
            if len(item) > 3 and item[3]:
                props[item[0]] = item[3]
    tasks = []
    for i in bk.image_iter():
        bsn = getbsn(i[1])
        mime_in = i[2] if len(i) > 2 else ''
        if mime_in == 'image/svg+xml' or bsn.lower().endswith('.svg'):
            continue
        try:
            raw = bk.readfile(i[0])
        except Exception as exc:
            _safe_print('　-跳过：【', bsn, '】（读取失败：', exc, '）')
            continue
        if not raw:
            _safe_print('　-跳过：【', bsn, '】（空文件）')
            continue
        fm = bsn.rsplit('.', 1)[-1].lower() if '.' in bsn else ''
        tasks.append((i[0], bsn, mime_in, i[0] == cover_id, raw, fm))
    if tasks:
        max_workers = max(1, min(os.cpu_count() or 4, 8, len(tasks)))
        with ThreadPoolExecutor(max_workers=max_workers) as pool:
            for pid, bsn, mime_in, cover, raw, fm in tasks:
                if cover:
                    PIC[(pid, bsn, mime_in, True)] = pool.submit(cps, raw, fm, 'jpeg')
                else:
                    PIC[(pid, bsn, mime_in, False)] = pool.submit(cps, raw, fm)
    for (pid, bsn, orig_mime, cover), fut in PIC.items():
        ext, mime = ('jpg', 'image/jpeg') if cover else ('webp', 'image/webp')
        try:
            img = fut.result()
        except Exception as exc:
            _safe_print('　-跳过：【', bsn, '】（压缩失败：', exc, '）')
            continue
        if not img:
            _safe_print('　-未压缩：【', bsn, '】')
            continue
        bsn_low = bsn.lower()
        same_fmt_ext = (bsn_low.endswith(('.jpg', '.jpeg')) if ext == 'jpg' else bsn_low.endswith('.' + ext))
        if same_fmt_ext:
            try:
                bk.writefile(pid, img)
                _safe_print('　+压缩：【', bsn, '】')
            except Exception as exc:
                _safe_print('　-跳过：【', bsn, '】（写回失败：', exc, '）')
        else:
            prop = props.get(pid)
            try:
                orig_raw = bk.readfile(pid)
            except Exception:
                orig_raw = None
            try:
                bk.deletefile(pid)
            except Exception as exc:
                _safe_print('　-跳过：【', bsn, '】（删除原文件失败：', exc, '）')
                continue
            n = bsn.rsplit('.', 1)[0]
            # 生成全新唯一 Manifest ID，避免 Sigil 事务内同 ID 先删后增冲突
            new_pid = f"{pid}_{ext}"
            id_idx = 1
            while new_pid in existing_ids:
                new_pid = f"{pid}_{ext}_{id_idx}"
                id_idx += 1
            added_name = None
            last_err = None
            for _ in range(64):
                name = '.'.join((n, ext))
                try:
                    if prop:
                        try:
                            bk.addfile(new_pid, name, img, mime, prop)
                        except TypeError:
                            bk.addfile(new_pid, name, img, mime)
                    else:
                        bk.addfile(new_pid, name, img, mime)
                    existing_ids.add(new_pid)
                    added_name = name
                    break
                except Exception as exc:
                    last_err = exc
                    n += '_'
            if added_name is not None:
                IMG[bsn] = added_name
                ID_MAP[pid] = new_pid
                _safe_print('　+压缩：【', bsn, '】')
            else:
                _safe_print('　-跳过：【', bsn, '】（写回失败：', last_err, '）')
                if orig_raw is not None:
                    try:
                        if prop:
                            try:
                                bk.addfile(pid, bsn, orig_raw, orig_mime or None, prop)
                            except TypeError:
                                bk.addfile(pid, bsn, orig_raw, orig_mime or None)
                        else:
                            bk.addfile(pid, bsn, orig_raw, orig_mime or None)
                    except Exception:
                        pass
    if IMG:
        sub_val = _build_url_rewriter(IMG)
        for j in bk.manifest_iter():
            if j[2].endswith(('xhtml+xml', 'css', 'svg+xml')):
                try:
                    inner = bk.readfile(j[0])
                    if not inner:
                        continue
                    updated = _rewrite_url_refs(inner, IMG, is_css=j[2].endswith('css'), _sub_val=sub_val)
                    if updated != inner:
                        bk.writefile(j[0], updated)
                except Exception as exc:
                    _safe_print('　-跳过更新引用：【', getbsn(j[1]), '】（', exc, '）')
    _update_opf_cover_id(bk, ID_MAP)


def cps(img, fm=None, tofm='webp'):
    bsize = len(img)
    tofm_lower = tofm.lower()
    with Image.open(BytesIO(img)) as pic:
        # 跳过多帧动图（GIF / APNG / 动画 WebP），避免压扁为静态单帧
        if getattr(pic, 'is_animated', False) and getattr(pic, 'n_frames', 1) > 1:
            return None
        orig_icc = pic.info.get('icc_profile')
        orig_mode = pic.mode
        pic = ImageOps.exif_transpose(pic)
        if tofm_lower in ('jpeg', 'jpg'):
            pic = _to_jpeg_compatible(pic)
        elif tofm_lower == 'webp':
            pic = _to_webp_compatible(pic)
        size = pic.size
        if max(size) > 2048:
            resample = Image.Resampling.LANCZOS if hasattr(Image, 'Resampling') else Image.LANCZOS
            new_size = (
                (2048, max(1, int(round(size[1] * 2048 / size[0]))))
                if size[0] >= size[1]
                else (max(1, int(round(size[0] * 2048 / size[1]))), 2048)
            )
            pic = pic.resize(new_size, resample)
        save_kw = {'optimize': True, 'quality': 80 if bsize > 100000 else 90}
        if orig_icc and orig_mode != 'CMYK' and pic.mode in ('RGB', 'RGBA'):
            save_kw['icc_profile'] = orig_icc
        out = BytesIO()
        pic.save(out, tofm, **save_kw)
        image = out.getvalue()
        out.close()
    fm_lower = (fm or '').lower()
    need_convert = (fm_lower != 'webp') if tofm_lower == 'webp' else (fm_lower not in ('jpg', 'jpeg'))
    return image if image and (bsize / len(image) >= 1.1 or need_convert) else None
