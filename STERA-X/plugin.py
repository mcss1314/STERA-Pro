#!/usr/bin/env python3
# -*- coding: utf-8 -*-
import traceback
from STERAEPUB import start
from sys import exit


def run(bk):
    if bk.launcher_version() <= 20220101:
        print('Sigil版本过低，请更新至Sigil1.9.0+！')
        return -1
    elif not bk.epub_is_standard():
        print('文档不符合Sigil规范，请先执行规范化！')
        return -1
    elif not bk.epub_version().startswith('3'):
        print('文件不是有效的EPUB3文档，请先转换至EPUB3！')
        return -1
    else:
        try:
            rc = start(bk)
            return -1 if rc else 0
        except Exception:
            print('\n【运行异常，已中止提交以保护原电子书】')
            print(traceback.format_exc())
            return -1


if __name__ == '__main__':
    print('程序运行环境异常！')
    exit(-1)
