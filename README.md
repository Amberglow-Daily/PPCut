# PPCut

**中文 / English** · 完整英文说明见 [README_EN.md](README_EN.md)

本地离线的 **PDF / 图片自由切割**工具：任意多条横竖线自由拖，一键切块，按 A4 打印导出。

An **offline** local **PDF & image free-cut** tool: drag any number of horizontal/vertical cut lines, split in one click, and export for **A4 printing**.

> ⚠️ 诚实说明 / Note：这是一个**个人项目**，大部分代码由 **AI 编程助手**辅助生成；我负责需求、判断、测试和发布。功能以实用为主，不追求「工业级」。 / Personal project; much of the code was written with an AI coding assistant; I own the requirements, judgment, testing, and releases. Practical over “industrial-grade.”


---

## 开源范围与以后的 Pro

本仓库发布的是 **PPCut 免费核心（Community）**：源码按 **MIT** 开源，可自由使用、修改与再分发（含商业使用）。

为兼顾开源与后续可持续开发：

- **本仓库内的功能**属于免费核心，会持续以开源方式维护；
- **未来可能推出的 Pro / 高级功能**（例如进阶批处理、云同步、额外导出格式等，以届时说明为准）**不包含在本仓库中**，将采用**单独商业授权**，不会并入本 MIT 仓库；
- 软件名称 **PPCut** 及标识用于标识本项目；第三方发行衍生版时，请勿使用易造成「官方 PPCut / 官方 Pro」混淆的名称与图标；
- 欢迎提交 Issue / PR 改进免费核心；涉及 Pro 的需求可开 Issue 讨论，但不保证纳入免费版。

简单说：**开源的是核心；以后要收费的能力会另做产品线，不会用你的开源贡献去「关进闭源整包」卖钱。**

## 为什么做它

打印试卷 / 复习报纸时最常见的两件事：

- A3 要拆成两张 A4，才好装订；
- 报纸、练习册本身是两栏/多栏，要按栏切开、放大再打印。

市面上的工具要么只能裁一条线，要么只能对半，要么太重；手机端几乎没有「任意多线 + PDF 和图片都支持 + 面向打印」的。所以自己做了。

**自动切：去白边 + 按版面空白带一刀两半**

![自动切](docs/screenshots/01-auto-cut.png)

**手动任意横竖线：一页切四块，实时显示每块尺寸**

![手动切割线](docs/screenshots/02-manual-lines.png)

**导出前预览（英文界面）：A4 随纸最大化，自动横/竖纸**

![预览](docs/screenshots/03-preview-en.png)

## 功能

- 支持 **PDF**、PNG / JPG / WEBP / BMP / TIF
- 任意多条**竖线 / 横线**，自由拖动定位
- **逐页独立切割**（每页切法可以不同）
- 左侧缩略图**逐页勾选 / 全切**，预览与导出只处理选中的页
- **自动切**：每页自动去白边 + 一刀两半，自动判断横切还是竖切（按版面空白带定位）
- **手动**：点线条的手柄或标签，横线 ⇄ 竖线一键切换
- **去白边**：自动检测内容边界，预留打印安全边距
- **纸张**：A4 随纸最大化（自动横/竖纸，内容始终正立）、A4 放大铺满、A4 撑满裁边、原始尺寸
- **离线去水印 / 打印漂白**：无需联网，支持去除浅灰水印与扫描灰底（柔和/标准/强力）、过滤红蓝等彩色水印/印章，以及无损清理 PDF 原生水印层与水印注释，主界面与预览均可实时查看效果（仅用于处理你自己拥有或已获授权的文件）
- 扫描件放大**自动锐化**（约 350dpi unsharp），减少发糊
- 可选**页码**：右下角加粗 1、2、3…
- **预览**：先看切割结果，再下载
- 导出 **PDF**（矢量无损，文字可选中）或 **PNG**（原始分辨率）
- 支持界面语言一键切换：**简体中文 / 繁體中文 / English**（自动记住选择）
- 全程本地运行，文件不离开本机，不需要网络权限；Windows 版以独立桌面窗口打开（内置 WebView2，无需外接浏览器，无黑框控制台）

## 与同类区别

- PDF 裁剪 App 多为「裁白边 / 单刀 / 按页拆」，不做任意多线；
- 图片切格 App 多为「规则网格」发社媒，不支持 PDF；
- PPCut 把两者合起来，并且面向 **打印**（A4 横竖自适应、留边、页码）。

## 下载与使用（Windows）

从仓库的 **Releases** 页面按需选择任意一种：

- **安装版（推荐普通用户）**：`PPCut-v1.0.0-Setup.exe` — 标准向导安装，支持选择安装盘符（如 C 盘 / D 盘）、创建桌面图标、开始菜单快捷方式、控制面板卸载，且安装后启动更快；
- **绿色便携版**：`PPCut.exe` — 单文件免安装，下载即可直接双击运行，不写注册表，删掉即卸载。

> 说明：个人开源项目未购买商业代码签名证书，首次运行可能会触发 Windows SmartScreen（「Windows 已保护你的电脑」），点击「更多信息」→「仍要运行」即可；如不放心，可直接按下方源码方式自行运行或打包，也可核对 Release 页面附带的 SHA-256 校验值。

## 运行（源码）

依赖：Python 3.10+，`pypdfium2`、`pypdf`、`pillow`、`numpy`、`pywebview`

```
pip install -r requirements.txt
python app.py
```

Windows 下推荐直接双击 `启动.bat`，会以独立桌面窗口启动（无黑色控制台窗口）；关闭应用窗口即退出程序。如需改用系统默认浏览器调试，可加参数 `python app.py --browser`。

## 打包成 EXE 与安装包

绿色单文件版：

```
pyinstaller PDFCutter.spec --noconfirm
```

产物在 `dist/PPCut.exe`。

标准安装版（需先生成目录版再由 Inno Setup 6 编译）：

```
pyinstaller PDFCutter-onedir.spec --noconfirm
iscc installer\PPCut.iss
```

产物在 `dist/PPCut-v1.0.0-Setup.exe`。

## 目录结构

```
app.py                  后端（标准库 http.server + pypdfium2 + pypdf + pywebview）
web/index.html          界面
web/i18n.js             多语言字典（简体中文 / 繁體中文 / English）
web/app.js              交互逻辑
web/style.css           样式
web/icon.png            网页图标 / favicon
PDFCutter.spec          PyInstaller 单文件打包配置
PDFCutter-onedir.spec   PyInstaller 目录版打包配置（供安装程序使用）
installer/PPCut.iss     Inno Setup 6 安装包脚本
version_info.txt        Windows EXE 版本元数据
icon.ico                EXE 图标
启动.bat                Windows 一键启动脚本
requirements.txt        Python 依赖列表
LICENSE                 MIT 开源协议
README_EN.md            英文说明文档
```

## 已知限制

- 自动切割是**启发式**的，版面特别复杂时请手动微调切割线；
- 扫描件放大 + 锐化仍有像素损失，原件清晰度决定最终上限；
- 目前只有 **Windows** 版本；Android 在计划中（Kotlin + WebView + PDFBox-Android）；
- 默认端口 `8790`，被占用会自动换一个。

## Roadmap

- [ ] Android 版（离线 APK）
- [ ] GitHub Releases 提供打包好的 EXE
- [ ] 更多预设（等分、常见试卷版式）

## License

[MIT](LICENSE)（核心 PDF 渲染与矢量处理采用宽松开源协议组件：`pypdfium2` Apache-2.0、`pypdf` BSD-3-Clause、`Pillow` / `NumPy` / `pywebview`）

- 第三方组件与各自许可：[THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md)

## 隐私

**完全离线，不收集任何数据**：不联网、不上传文件、无统计/广告/账号；**本软件不需要、也不申请任何网络权限**。详见 [PRIVACY.md](PRIVACY.md)。

## 免责声明

个人兴趣项目，按「现状」提供，无任何担保。重要文件请先备份，先试切一小批再批量处理。

**关于去水印功能**：本工具仅用于处理你**自己拥有或已获授权**的文件（例如自己扫描的试卷底灰、自家印章、打印机水印）。请勿用于去除他人作品的版权标识或规避技术措施；由此产生的责任由使用者承担。

---

## English

PPCut is a small, **offline** tool to freely cut PDFs and images with any number of draggable vertical/horizontal cut lines, then export split pages sized for **A4 printing** (auto portrait/landscape paper, margins, optional page numbers, optional sharpening for scans). On Windows it runs as a standalone desktop window powered by WebView2 — nothing is uploaded.

Built mostly with an **AI coding assistant**, directed and tested by the author. Windows standalone desktop app (WebView2); an Android version is planned. **MIT** licensed. Provided as-is — back up your files and test on a small batch first. See [README_EN.md](README_EN.md) for full English documentation.
