# PPCut

**English** · [简体中文说明](README_ZH.md)

An **offline**, local **PDF & image free-cut** tool for **A4 printing**: drag any number of horizontal and vertical cut lines, preview every piece, clean light/color watermarks offline, and export print-ready A4 PDFs or PNGs.

> Note: Personal project. Much of the code was written with an AI coding assistant; the author owns requirements, judgment, testing, and releases. Practical over “enterprise-grade.”

---

## Open-core scope and future Pro

This repository is the **PPCut Community (free) core**, licensed under **MIT**. You may use, modify, and redistribute it, including commercially.

To keep the project sustainable:

- Features **in this repo** stay free and open source
- **Future Pro / paid features** (if any; details later) are **not in this repository** and will use a **separate commercial license**
- Please do not use the **PPCut** name or branding in a way that implies an official Pro build when redistributing forks
- Issues and PRs that improve the free core are welcome

In short: **the core is open; paid capabilities, if added later, ship as a separate product line.**

See also [OPEN_CORE.md](OPEN_CORE.md).

## Why PPCut

Two everyday headaches when printing exam papers, worksheets, or newspapers:

- Splitting **A3** sheets into two **A4** pages for easy binding
- Cutting multi-column papers/workbooks into columns, enlarging them to fill A4, and printing cleanly

Most PDF tools only crop margins or split evenly; most image grid splitters don’t support PDFs or A4 print sizing. PPCut combines both and focuses on **printing**.

## Screenshots

**Auto Cut: trim margins + split along whitespace**

![Auto Cut](docs/screenshots/01-auto-cut.png)

**Manual cut lines: split into 4 pieces with live dimensions**

![Manual lines](docs/screenshots/02-manual-lines.png)

**Preview before export (English UI): A4 Auto Fit (portrait/landscape)**

![Preview](docs/screenshots/03-preview-en.png)

## Features

- Supports **PDF**, PNG / JPG / WEBP / BMP / TIF
- Unlimited draggable **vertical & horizontal cut lines**
- **Per-page independent cuts** and page selection in the sidebar
- **Auto-Cut**: trim outer white margins and split each page in half along whitespace
- Toggle a line between horizontal/vertical; exclude cells; clear back to start
- **Offline watermark / background cleanup** (100% local)
- **Paper sizing**: A4 Max Fit (auto portrait/landscape), A4 Fit, A4 Fill, Original Size
- Optional sharpening for scans, optional page numbers, live preview
- Export **PDF** or **PNG**
- UI languages: Simplified Chinese / Traditional Chinese / English
- Standalone Windows desktop window (WebView2; no external browser or console)
- **Fully offline**: no uploads, no analytics — the app **does not require or request any network permission**

## Download (Windows)

From **[Releases](https://github.com/Amberglow-Daily/PPCut/releases)**:

- **Installer (recommended):** `PPCut-v1.0.0-Setup.exe`
- **Portable:** `PPCut.exe`

Unsigned personal build: Windows SmartScreen may warn on first run — “More info” → “Run anyway”. Verify SHA-256 on the Release page if you prefer.

## Run from source

Python 3.10+:

```bash
pip install -r requirements.txt
python app.py
```

On Windows, double-click `启动.bat` for a window without a console. Use `--browser` to open in your default browser instead.

## Build

```bash
pyinstaller PDFCutter.spec --noconfirm
pyinstaller PDFCutter-onedir.spec --noconfirm
iscc installer\PPCut.iss
```

## Privacy & license

- Privacy: [PRIVACY.md](PRIVACY.md) — fully offline, no data collection, **no network permission required**
- License: [MIT](LICENSE)
- Third-party notices: [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md)

## Chinese docs

完整中文说明见 [README_ZH.md](README_ZH.md)。
