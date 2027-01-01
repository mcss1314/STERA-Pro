#!/usr/bin/env python3
# -*- coding: utf-8 -*-
from regex import compile
from io import BytesIO
from multiprocessing import Pool
from sys import stdout
from PIL import Image
from .clear_core import getbsn

# 图片压缩
catchimg = compile(
    r'<body[^一-龥あ-ヶー]*?<ima?ge?[^>]*?(?:src|href)="[^"]*?([^"/]+)"[^>]*?/?>'
    r'(?:(?!<img|<image)[^一-龥あ-ヶー])*?/body>')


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
            yield i[0], bk.basename_to_id(catch.group(1))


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


def cpsimg(bk):
    _safe_print('\n图片压缩……')
    PIC, IMG = {}, {}
    cover_id = _get_cover_id(bk)
    props = {}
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
        pool = Pool()
        try:
            for pid, bsn, mime_in, cover, raw, fm in tasks:
                if cover:
                    PIC[(pid, bsn, mime_in, True)] = pool.apply_async(
                        cps, args=(raw, fm, 'jpeg'))
                else:
                    PIC[(pid, bsn, mime_in, False)] = pool.apply_async(
                        cps, args=(raw, fm))
        finally:
            pool.close()
            pool.join()
    for (pid, bsn, orig_mime, cover), res in PIC.items():
        ext, mime = ('jpg', 'image/jpeg') if cover else ('webp', 'image/webp')
        try:
            img = res.get()
        except Exception as exc:
            _safe_print('　-跳过：【', bsn, '】（压缩失败：', exc, '）')
            continue
        if not img:
            _safe_print('　-未压缩：【', bsn, '】')
            continue
        if bsn.endswith('.' + ext):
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
            added_name = None
            last_err = None
            for _ in range(64):
                name = '.'.join((n, ext))
                try:
                    if prop:
                        try:
                            bk.addfile(pid, name, img, mime, prop)
                        except TypeError:
                            bk.addfile(pid, name, img, mime)
                    else:
                        bk.addfile(pid, name, img, mime)
                    added_name = name
                    break
                except Exception as exc:
                    last_err = exc
                    n += '_'
            if added_name is not None:
                IMG[bsn] = added_name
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
    for i in sorted(IMG, reverse=True, key=len):
        for j in bk.manifest_iter():
            if j[2].endswith(('xhtml+xml', 'css')):
                try:
                    inner = bk.readfile(j[0])
                    if i in inner:
                        bk.writefile(j[0], inner.replace(i, IMG[i]))
                except Exception as exc:
                    _safe_print('　-跳过更新引用：【', getbsn(j[1]), '】（', exc, '）')


def cps(img, fm=None, tofm='webp'):
    bsize = len(img)
    tofm_lower = tofm.lower()
    with Image.open(BytesIO(img)) as pic:
        if tofm_lower in ('jpeg', 'jpg'):
            pic = _to_jpeg_compatible(pic)
        elif tofm_lower == 'webp':
            pic = _to_webp_compatible(pic)
        size = pic.size
        if max(size) > 2048:
            resample = Image.Resampling.LANCZOS if hasattr(Image, 'Resampling') else Image.LANCZOS
            new_size = (
                (2048, max(1, int(size[1] * 2048 / size[0])))
                if size[0] >= size[1]
                else (max(1, int(size[0] * 2048 / size[1])), 2048)
            )
            pic = pic.resize(new_size, resample)
        out = BytesIO()
        pic.save(out, tofm, optimize=True, quality=80 if bsize > 100000 else 90)
        image = out.getvalue()
        out.close()
    fm_lower = (fm or '').lower()
    need_convert = (fm_lower != 'webp') if tofm_lower == 'webp' else (fm_lower != 'jpg')
    return image if image and (bsize / len(image) >= 1.1 or need_convert) else None
