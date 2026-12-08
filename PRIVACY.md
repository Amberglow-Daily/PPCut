# PPCut 隐私政策 / Privacy Policy

**最后更新：2026-12-08**

## 简体中文

### 一句话
PPCut 是一个**完全离线的本地工具**：你的文件不会离开这台电脑，我们也不收集任何数据。

### 我们收集什么
**什么都不收集。** 具体来说：

- **不上传文件**：PDF、图片只在你本机的内存和临时目录中处理，处理完即从临时目录删除
- **不联网**：程序运行期间不发起任何网络请求（不含统计、崩溃上报、广告 SDK）
- **无网络权限需求**：本软件不需要、也不申请任何网络权限
- **不收集设备信息**：不读取设备 ID、位置、通讯录、相册、剪贴板
- **不需要账号**：没有注册、没有登录、没有云端同步
- **不写系统级位置**：设置只保存在用户目录下的配置文件中（`%APPDATA%\PPCut`），可随时删除

### 权限说明
- **读取你选择的文件**：只在你通过文件对话框主动选择文件时发生
- **写入你指定的位置**：只在你点击"导出"并选择保存位置时发生

### 第三方组件
程序内含 pypdfium2、pypdf、Pillow、NumPy、pywebview 等开源组件，均不收集数据（见 `THIRD_PARTY_NOTICES.md`）。界面由系统自带的 Microsoft Edge WebView2 渲染，该组件由 Microsoft 提供并可能按其自身策略更新，与本程序无关。

### 儿童
本程序不面向儿童收集任何信息，也不含广告。

### 变更
本政策如有变更，会更新本文件并在发布说明中注明。

### 联系方式
联系方式：请通过本项目的 [GitHub Issues](https://github.com/Amberglow-Daily/PPCut/issues) 反馈（仓库地址以正式发布为准）。

---

## English

**PPCut is a fully offline desktop tool.** Your files never leave your computer, and we collect nothing.

- **No uploads** — PDFs and images are processed in local memory / a temporary folder and deleted afterwards.
- **No network access** — the app makes no requests; no analytics, no crash reporting, no ads.
- **No network permission required** — the app does not require or request any network permission.
- **No personal data** — no device IDs, location, contacts, photos, or clipboard access.
- **No account** — nothing to sign up for, nothing synced.
- **Settings** live in `%APPDATA%\PPCut` and can be deleted at any time.

**Permissions:** reading only the files you pick in the file dialog; writing only to the location you choose when exporting.

**Third parties:** bundled open-source components (pypdfium2, pypdf, Pillow, NumPy, pywebview) collect no data. The UI is rendered by Microsoft Edge WebView2, supplied by the operating system.

**Children:** no data is collected from anyone, including children. No ads.

**Contact:** please use this project's [GitHub Issues](https://github.com/Amberglow-Daily/PPCut/issues) (URL finalized on first release).
