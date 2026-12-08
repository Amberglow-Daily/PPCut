# 第三方组件与许可（Third-Party Notices）

PPCut 以 **MIT License** 发布（见 `LICENSE`）。它依赖并随安装包分发以下第三方开源组件，全部采用宽松开源协议，允许开源或商业分发（分发时需保留各自的版权与许可声明）：

| 组件 | 许可 | 用途 |
|---|---|---|
| **pypdfium2 / PDFium** | Apache-2.0 / BSD-3-Clause | PDF 页面渲染与位图裁剪 |
| **pypdf** | BSD-3-Clause | 矢量 PDF 拆分、重排、页码与水印层清理 |
| **Pillow** | MIT-CMU / HPND | 图片读取、缩放、锐化与 PDF/PNG 输出 |
| **NumPy** | BSD-3-Clause | 白边检测、自动切割线分析与离线去水印像素计算 |
| **pywebview** | BSD-3-Clause | Windows 原生 WebView2 独立桌面窗口 |
| **pythonnet** | MIT | pywebview 在 Windows 上的 .NET/WinForms 桥接 |
| **Python 3.12** | PSF License | Python 运行时 |
| **PyInstaller** | GPL-2.0 + Bootloader Exception | 仅用于构建打包，允许以任意许可分发打包产物 |
| **Inno Setup 6** | Inno Setup License | 仅用于生成 Windows 安装程序，允许免费或商业分发 |
| **Microsoft Edge WebView2 Runtime** | Microsoft 许可 | 系统提供，不随本程序打包 |
