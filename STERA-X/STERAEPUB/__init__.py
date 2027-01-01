#!/usr/bin/env python3
# -*- coding: utf-8 -*-
import logging
from os import path
from time import time
from .gui_core import launch
from .clear_core import clear
from .build_core import buildtoc, buildtem
from .regrex_core import dom
from .t2stext_core import t2stext
from .subfont_core import subfont
from .cpsimg_core import cpsimg

version = __version__ = '1.4.0'
__all__ = ['start', 'version', '__version__']


def _configure_third_party_logging():
    """仅抑制第三方库冗余日志，避免全局 logging.disable() 掩盖真实告警"""
    logging.getLogger('fontTools').setLevel(logging.ERROR)
    logging.getLogger('css_parser').setLevel(logging.CRITICAL)


def _has_materials_dir(bk):
    try:
        mat_dir = path.join(bk._w.plugin_dir, bk._w.plugin_name, 'materials')
        return path.isdir(mat_dir)
    except Exception:
        return False


def start(bk):
    _configure_third_party_logging()
    print('【虚空文学旅团STERAePub++ ver', version, '】', sep='')
    para = launch(bk)
    if para:
        st = time()
        if para['auto']:
            if para['del']:
                # 仅在勾选「套用模板」且本地存在 materials 素材目录时清理旧样式/字体，防止无替代素材时清空全书样式与字体
                clear(bk, mode='misc', clear_assets=bool(para['tem'] and _has_materials_dir(bk)))
            if para['tem']:
                buildtem(bk)
            if para['flow_title']:
                buildtoc(bk, mode='ctt')
            dom(bk, para['chk'], para.get('orig', False))(
                para['flow_class'],
                para['flow_tag'],
                para['flow_text'],
                para['flow_title'],
                para['flow_note'],
                para['flow_image'],
                para['flow_page'])
            if para['del']:
                clear(bk, mode='page')
            if para['tem']:
                buildtem(bk, para)
            if para['flow_title']:
                buildtoc(bk, mode='nav')
            if para['del']:
                clear(bk)
        if para['t2s']:
            t2stext(bk)
        if para['sub']:
            subfont(bk)
        if para['cps']:
            cpsimg(bk)
        buildtoc(bk), print('\n【运行结束，共计耗时%.2f秒】' % (time()-st))
        return 0
    else:
        print('\n【运行中止】')
        return -1
