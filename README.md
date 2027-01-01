# STERA-Pro (STERA-X)

面向 Sigil 的 EPUB 3 轻小说自动化精排插件，基于 [STERA](https://github.com/Minami926494/STERA) 持续演进优化。

## 主要功能

- **自动化精排流程**：样式整理、标签规范、文本与标点处理、章节重构与标题去重、行内/页尾弹注生成、图片版式规范、页面复查（支持切换「按照原版处理」兼容模式）。
- **模板与导航重构**：生成标题页 / 制作信息页 / 简介页 / 目录页，重构 EPUB 3 OPF、NAV 与 NCX。
- **繁简转换**：基于多字词前缀树 + 单字映射单遍转换正文与 OPF 可读元数据，不破坏标签、属性、路径与脚本样式。
- **字体子集化**：分析外部样式表、内联 `<style>`（含 `@import`）、`font` 简写与伪元素 `content` 字形，自动执行子集化并转为 `.ttf`（存在少量缺字时仍对已命中字形执行子集化并提示缺字清单）。
- **图片压缩**：并发转换为 WebP / 封面 JPEG，保留动图、EXIF 方向与 ICC 配置，并按路径边界更新引用。

## 安装与素材配置

1. 将仓库中的 `STERA-X/` 打包为 `STERA-X.zip`（确保顶层为 `STERA-X/`），在 Sigil 中通过 **插件 → 管理插件 → 添加插件** 安装。
2. 如需启用「生成标准模板」自带的自定义样式表、字体与图标，请在插件安装目录 `STERA-X/` 下自行放置 `materials/` 文件夹（可包含 `.css`、字体文件、`logo.png`、`note.png`、`script.js` 等）。
   - 若本地未放置 `materials/` 目录，插件会自动跳过素材导入并保留原书已有的样式表与字体。

## 运行环境

- Sigil（推荐 2.x，内置 Python 3 + PySide6 / PyQt6 / PyQt5）
- 仅支持 **EPUB 3** 文档（EPUB 2 请先在 Sigil 中转换至 EPUB 3）

## 开源协议与致谢

- 基于 [MIT License](LICENSE) 开源
- 原项目：[Minami926494/STERA](https://github.com/Minami926494/STERA)
