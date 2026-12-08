# PPCut

> [中文说明](README.md)

An offline, local **PDF & Image Free-Cut Tool** designed for **A4 printing**: drag any number of horizontal and vertical cut lines, preview every piece, clean light/color watermarks offline, and export print-ready A4 PDFs or PNGs.

> ⚠️ Honest Note: This is a personal project mostly generated with an AI coding assistant, directed and tested by the author. Built for practical daily use rather than "enterprise grade".

---

## Open-core scope and future Pro

This repository is the **PPCut Community (free) core**, licensed under **MIT**. You may use, modify, and redistribute it, including commercially.

To keep the project sustainable:

- Features **in this repo** stay free and open source;
- **Future Pro / paid features** (if any; details will be announced later) are **not part of this repository** and will use a **separate commercial license**;
- Please do not use the **PPCut** name or branding in a way that implies an official Pro build when redistributing forks;
- Issues and PRs that improve the free core are welcome.

In short: **the core is open; paid capabilities, if added later, ship as a separate product line.**

## Why PPCut

Two everyday headaches when printing exam papers, worksheets, or newspapers:

- Splitting **A3** sheets into two **A4** pages for easy binding;
- Cutting multi-column papers/workbooks into individual columns, enlarging them to fill A4, and printing cleanly.

Most PDF tools only crop margins or split evenly; most image grid splitters don't support PDFs or A4 print sizing. PPCut combines both and focuses on **printing**.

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
- **Per-page independent cuts** & page selection checkboxes in the sidebar
- **Auto-Cut**: auto-trims outer white margins and splits each page in half along whitespace bands
- **Click handle/label** to toggle a line between horizontal and vertical; double-click to delete; click a cell to exclude it
- **Offline Watermark / Background Cleanup** (100% local, no internet needed):
  - Soft / Standard / Strong light-gray watermark & scan background whitening
  - Color watermark / stamp filtering (red/blue/green)
  - Vector PDF watermark layer & annotation stripping
- **Paper Sizing**: A4 Max Fit (auto portrait/landscape, content always upright), A4 Fit (centered), A4 Fill (crop overflow), Original Size
- Automatic **sharpening** (~350 DPI unsharp mask) when enlarging scanned pages
- Optional **bold page numbers** (1, 2, 3…) at bottom-right
- **Live Preview** before downloading
- Exports **PDF** (vector lossless when pixel cleanup is off) or **PNG**
- **UI Languages**: Simplified Chinese (`简体中文`), Traditional Chinese (`繁體中文`), and `English`
- Runs as a standalone Windows desktop window (WebView2, no external browser or console window)

## Download & Usage (Windows)

Grab either package from **Releases**:

- **Installer (Recommended)**: `PPCut-v1.0.0-Setup.exe` — wizard with install drive selection, progress bar, Desktop/Start Menu shortcuts, uninstaller, and faster startup.
- **Portable Single-File**: `PPCut.exe` — zero installation, double-click to run.

> Note: As an unsigned personal open-source build, Windows SmartScreen may show a warning on first run ("More info" → "Run anyway"), or you can run/build from source and verify the SHA-256 checksum on the Release page.

## Run from Source

Requires Python 3.10+.

```bash
pip install -r requirements.txt
python app.py
```

On Windows, double-click `启动.bat` to launch without a console window. Pass `--browser` to open in your default web browser instead.

## Build EXE & Installer

Portable single-file EXE:

```bash
pyinstaller PDFCutter.spec --noconfirm
```

Directory build + Inno Setup 6 installer (`dist/PPCut-v1.0.0-Setup.exe`):

```bash
pyinstaller PDFCutter-onedir.spec --noconfirm
iscc installer\PPCut.iss
```

## License

[MIT](LICENSE)

The app **does not require or request any network permission**; it makes no network requests.
