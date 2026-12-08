# -*- coding: utf-8 -*-
"""
PPCut —— 本地 PDF / 图片自由切割工具

特点:
  * 任意添加多条竖线 / 横线，自由拖动定位
  * 预览实时显示每块的实际尺寸，自动判断是否等于 A4
  * 导出 PDF 时矢量无损（文字版 PDF 切完依然可选中复制）
  * 图片 / 扫描件同样支持，PNG 导出按原始分辨率
  * 全程本地运行，文件不离开本机
"""

import http.server
import json
import os
import io
import base64
import re
import sys
import socket
import hashlib
import tempfile
import threading
import time
import urllib.parse
import webbrowser
import zipfile

import pypdf
from pypdf import PdfReader, PdfWriter, Transformation
from pypdf.generic import RectangleObject
import pypdfium2 as pdfium
from PIL import Image, ImageFilter, ImageOps, ImageSequence

try:
    if sys.stdout is None:
        sys.stdout = open(os.devnull, "w", encoding="utf-8")
    else:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass
try:
    if sys.stderr is None:
        sys.stderr = open(os.devnull, "w", encoding="utf-8")
    else:
        sys.stderr.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass

if getattr(sys, "frozen", False):
    # PyInstaller 打包后，资源被解到临时目录
    ROOT = getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(sys.executable)))
else:
    ROOT = os.path.dirname(os.path.abspath(__file__))

WEB = os.path.join(ROOT, "web")
PORT = int(os.environ.get("PDFCUT_PORT", "8790"))
TMPDIR = os.path.join(tempfile.gettempdir(), "pdfcutter_uploads")
os.makedirs(TMPDIR, exist_ok=True)
PREFS_DIR = os.path.join(
    os.environ.get("LOCALAPPDATA") or os.path.expanduser("~/.config"),
    "PPCut",
)
PREFS_PATH = os.path.join(PREFS_DIR, "prefs.json")
SUPPORTED_LANGS = ("zh-CN", "zh-TW", "en")
WATERMARK_MODES = ("off", "light", "medium", "strong", "color", "pdf_layer")

A4_W, A4_H = 595.276, 841.89  # A4 尺寸（点）
MAX_UPLOAD = 600 * 1024 * 1024

DOCS = {}
DOCS_LOCK = threading.Lock()


def load_prefs():
    try:
        with open(PREFS_PATH, "r", encoding="utf-8") as fh:
            data = json.load(fh)
            if isinstance(data, dict):
                return data
    except Exception:
        pass
    return {}


def save_prefs(updates):
    data = load_prefs()
    data.update(updates)
    try:
        os.makedirs(PREFS_DIR, exist_ok=True)
        with open(PREFS_PATH, "w", encoding="utf-8") as fh:
            json.dump(data, fh, ensure_ascii=False, indent=2)
    except OSError:
        pass
    return data


# ---------------------------------------------------------------- 工具函数
def cleanup_old_uploads(max_age=86400):
    now = time.time()
    try:
        for name in os.listdir(TMPDIR):
            p = os.path.join(TMPDIR, name)
            try:
                if now - os.path.getmtime(p) > max_age:
                    os.remove(p)
            except OSError:
                pass
    except OSError:
        pass


def guess_ctype(path):
    ext = os.path.splitext(path)[1].lower()
    return {
        ".html": "text/html; charset=utf-8",
        ".css": "text/css; charset=utf-8",
        ".js": "application/javascript; charset=utf-8",
        ".svg": "image/svg+xml",
        ".png": "image/png",
        ".ico": "image/x-icon",
    }.get(ext, "application/octet-stream")


class Rect:
    """轻量级矩形（左上角原点，单位点 pt），替代 fitz.Rect。"""

    __slots__ = ("x0", "y0", "x1", "y1")

    def __init__(self, x0=0.0, y0=0.0, x1=0.0, y1=0.0):
        self.x0 = float(x0)
        self.y0 = float(y0)
        self.x1 = float(x1)
        self.y1 = float(y1)

    @property
    def width(self):
        return max(0.0, self.x1 - self.x0)

    @property
    def height(self):
        return max(0.0, self.y1 - self.y0)

    def __and__(self, other):
        nx0 = max(self.x0, other.x0)
        ny0 = max(self.y0, other.y0)
        nx1 = min(self.x1, other.x1)
        ny1 = min(self.y1, other.y1)
        if nx1 < nx0:
            nx1 = nx0
        if ny1 < ny0:
            ny1 = ny0
        return Rect(nx0, ny0, nx1, ny1)


def _normalize_pdf_bytes(raw_bytes):
    """若 PDF 页面带有 /Rotate 旋转属性，将其烘焙到内容流，确保渲染与矢量坐标一致。"""
    reader = PdfReader(io.BytesIO(raw_bytes))
    has_rot = any((int(pg.get("/Rotate", 0) or 0) % 360) != 0 for pg in reader.pages)
    if not has_rot:
        return raw_bytes, reader
    writer = PdfWriter()
    for pg in reader.pages:
        writer.add_page(pg)
    for pg in writer.pages:
        if (int(pg.get("/Rotate", 0) or 0) % 360) != 0:
            try:
                pg.transfer_rotation_to_content()
            except Exception:  # noqa: BLE001
                pass
    buf = io.BytesIO()
    writer.write(buf)
    norm_bytes = buf.getvalue()
    return norm_bytes, PdfReader(io.BytesIO(norm_bytes))


class DocWrapper:
    """统一封装 PDF（pypdfium2 + pypdf）与多帧图片（Pillow）。"""

    def __init__(self, is_image, pdf_bytes=None, pdf_reader=None, frames=None):
        self.is_image = is_image
        self.pdf_bytes = pdf_bytes
        self.pdf_reader = pdf_reader
        self.pdfium_doc = pdfium.PdfDocument(pdf_bytes) if pdf_bytes is not None else None
        self.frames = frames or []
        self._rects = []
        if is_image:
            for im in self.frames:
                self._rects.append(Rect(0.0, 0.0, im.width, im.height))
        else:
            for i in range(len(self.pdfium_doc)):
                pg = self.pdfium_doc[i]
                pw, ph = pg.get_size()
                self._rects.append(Rect(0.0, 0.0, pw, ph))

    @property
    def page_count(self):
        return len(self._rects)

    def rect(self, pno):
        return self._rects[pno]

    def render_rgb(self, pno, zoom=1.0, clip=None):
        if self.is_image:
            im = self.frames[pno]
            if clip is not None:
                l = max(0, int(round(clip.x0)))
                t = max(0, int(round(clip.y0)))
                r = min(im.width, int(round(clip.x1)))
                b = min(im.height, int(round(clip.y1)))
                if r <= l or b <= t:
                    return Image.new("RGB", (1, 1), (255, 255, 255))
                im = im.crop((l, t, r, b))
            if abs(zoom - 1.0) > 1e-3:
                nw = max(1, int(round(im.width * zoom)))
                nh = max(1, int(round(im.height * zoom)))
                resample = Image.Resampling.LANCZOS if hasattr(Image, "Resampling") else Image.LANCZOS
                im = im.resize((nw, nh), resample)
            return im.convert("RGB")

        page = self.pdfium_doc[pno]
        pw, ph = self._rects[pno].width, self._rects[pno].height
        crop = (0, 0, 0, 0)
        if clip is not None:
            crop = (
                max(0.0, clip.x0),
                max(0.0, ph - clip.y1),
                max(0.0, pw - clip.x1),
                max(0.0, clip.y0),
            )
        bmp = page.render(scale=float(zoom), crop=crop)
        try:
            return bmp.to_pil().convert("RGB")
        finally:
            try:
                bmp.close()
            except Exception:  # noqa: BLE001
                pass

    def render_gray(self, pno, dpi=110):
        zoom = dpi / 72.0
        img = self.render_rgb(pno, zoom=zoom).convert("L")
        return img

    def page_is_bitmap(self, pno):
        if self.is_image:
            return True
        try:
            page = self.pdfium_doc[pno]
            tp = page.get_textpage()
            try:
                if tp.get_text_bounded().strip():
                    return False
            finally:
                tp.close()
            pypdf_pg = self.pdf_reader.pages[pno]
            res = pypdf_pg.get("/Resources") or {}
            if hasattr(res, "get_object"):
                res = res.get_object()
            xobjs = res.get("/XObject") if isinstance(res, dict) else None
            if xobjs and hasattr(xobjs, "get_object"):
                xobjs = xobjs.get_object()
            has_img = False
            if isinstance(xobjs, dict):
                for v in xobjs.values():
                    obj = v.get_object() if hasattr(v, "get_object") else v
                    if isinstance(obj, dict) and obj.get("/Subtype") == "/Image":
                        has_img = True
                        break
            return has_img
        except Exception:  # noqa: BLE001
            return False

    def close(self):
        if self.pdfium_doc is not None:
            try:
                self.pdfium_doc.close()
            except Exception:  # noqa: BLE001
                pass
            self.pdfium_doc = None


def open_document(path):
    """打开 PDF 或图片，统一返回 (DocWrapper, is_image)"""
    ext = os.path.splitext(path)[1].lower()
    is_pdf = ext == ".pdf"
    if not is_pdf:
        try:
            with open(path, "rb") as fh:
                is_pdf = fh.read(5) == b"%PDF-"
        except OSError:
            pass

    if is_pdf:
        with open(path, "rb") as fh:
            raw_bytes = fh.read()
        norm_bytes, reader = _normalize_pdf_bytes(raw_bytes)
        return DocWrapper(False, pdf_bytes=norm_bytes, pdf_reader=reader), False

    frames = []
    with Image.open(path) as im:
        for frame in ImageSequence.Iterator(im):
            tr = ImageOps.exif_transpose(frame)
            if tr.mode in ("RGBA", "LA", "PA"):
                bg = Image.new("RGB", tr.size, (255, 255, 255))
                bg.paste(tr.convert("RGBA"), mask=tr.convert("RGBA").split()[-1])
                frames.append(bg)
            else:
                frames.append(tr.convert("RGB"))
    return DocWrapper(True, frames=frames), True


def save_upload(data, name, ext):
    """按内容哈希落盘，服务重启后仍可按 id 找回"""
    doc_id = hashlib.sha1(data).hexdigest()[:16]
    path = os.path.join(TMPDIR, doc_id + ext)
    if not os.path.exists(path):
        with open(path, "wb") as fh:
            fh.write(data)
    meta_path = os.path.join(TMPDIR, doc_id + ".json")
    try:
        with open(meta_path, "w", encoding="utf-8") as fh:
            json.dump({"name": name, "ext": ext}, fh, ensure_ascii=False)
    except OSError:
        pass
    return doc_id, path


def get_doc(doc_id):
    """取文档；内存里没有就从磁盘恢复（服务重启 / 浏览器刷新后仍可用）"""
    if not doc_id:
        return None
    rec = DOCS.get(doc_id)
    if rec:
        return rec

    meta_path = os.path.join(TMPDIR, doc_id + ".json")
    if not os.path.isfile(meta_path):
        return None
    try:
        with open(meta_path, "r", encoding="utf-8") as fh:
            meta = json.load(fh)
        path = os.path.join(TMPDIR, doc_id + meta.get("ext", ".pdf"))
        if not os.path.isfile(path):
            return None
        doc, is_image = open_document(path)
    except Exception:  # noqa: BLE001
        return None

    rec = {"doc": doc, "name": meta.get("name", "file"), "is_image": is_image, "path": path}
    DOCS[doc_id] = rec
    return rec


def detect_content_box(doc, pno, tol=10, dpi=110, pad=14):
    """检测页面有效内容边界（去白边），返回 (x0, y0, x1, y1)，单位点。
    pad 为四周额外保留的空白（点），避免打印时贴边被裁掉；找不到内容时返回 None。"""
    try:
        import numpy as np
    except ImportError:
        np = None

    img = doc.render_gray(pno, dpi=dpi)
    w, h = img.width, img.height
    if w < 4 or h < 4:
        return None

    pr = doc.rect(pno)
    sx = pr.width / w
    sy = pr.height / h
    cutoff = 255 - max(0, min(80, tol))

    if np is not None:
        arr = np.asarray(img, dtype=np.uint8)
        mask = arr < cutoff
        if not mask.any():
            return None
        # 行/列要有足够的暗像素才算内容，避免零星噪点撑大边界
        min_row = max(2, int(w * 0.002))
        min_col = max(2, int(h * 0.002))
        rows = np.where(mask.sum(axis=1) > min_row)[0]
        cols = np.where(mask.sum(axis=0) > min_col)[0]
        if len(rows) == 0 or len(cols) == 0:
            return None
        top, bottom = int(rows[0]), int(rows[-1])
        left, right = int(cols[0]), int(cols[-1])
    else:
        mask = img.point(lambda v: 255 if v < cutoff else 0)
        box = mask.getbbox()
        if not box:
            return None
        left, top, right, bottom = box[0], box[1], box[2] - 1, box[3] - 1

    x0 = max(0.0, left * sx - pad)
    y0 = max(0.0, top * sy - pad)
    x1 = min(pr.width, (right + 1) * sx + pad)
    y1 = min(pr.height, (bottom + 1) * sy + pad)

    if x1 - x0 < 8 or y1 - y0 < 8:
        return None
    return (round(x0, 2), round(y0, 2), round(x1, 2), round(y1, 2))


def detect_cut_lines(doc, pno, dpi=110):
    """自动识别每页的「一分为二」切割位置：在内容中心附近找一条栏目空白带下刀（只切一刀）。
    返回 {'v': [x点], 'h': []}，坐标为页面点(pt)。"""
    try:
        import numpy as np
    except ImportError:
        return {"v": [], "h": []}

    img = doc.render_gray(pno, dpi=dpi)
    w, h = img.width, img.height
    if w < 20 or h < 20:
        return {"v": [], "h": []}
    arr = np.asarray(img, dtype=np.uint8)
    ink = arr < 180  # 墨迹为 True
    pr = doc.rect(pno)
    sx = pr.width / w
    sy = pr.height / h

    def runs_of_blank(blank_frac, lo, hi, thr, minlen):
        centers = []
        i = lo
        while i < hi:
            if blank_frac[i] >= thr:
                j = i
                while j < hi and blank_frac[j] >= thr:
                    j += 1
                if (j - i) >= minlen:
                    centers.append((i + j - 1) / 2.0)
                i = j
            else:
                i += 1
        return centers

    # 竖切线：看每个像素列的空白比例（忽略顶部标题带、底部页脚）。
    # 只在页面中部 12%~88% 找栏目间隙，避开左右页边造成的假间隙。
    r0 = int(h * 0.16)
    r1 = int(h * 0.93)
    if r1 <= r0 + 10:
        r0, r1 = 0, h
    box = detect_content_box(doc, pno, tol=10)
    cx = ((box[0] + box[2]) / 2.0) if box else pr.width / 2.0
    cy = ((box[1] + box[3]) / 2.0) if box else pr.height / 2.0
    pw, ph = pr.width, pr.height

    # 竖向候选：栏目间隙（忽略标题/页脚，避开左右页边）
    mid = ink[r0:r1, :]
    col_blank = 1.0 - mid.mean(axis=0)
    vruns = runs_of_blank(col_blank, int(w * 0.12), int(w * 0.88), 0.97, max(3, int(w * 0.008)))
    v_pt = [c * sx for c in vruns]

    # 横向候选：整行空白带（避开左右页边）
    c0 = int(w * 0.06)
    c1 = int(w * 0.94)
    row_blank = 1.0 - ink[:, c0:c1].mean(axis=1)
    hruns = runs_of_blank(row_blank, int(h * 0.08), int(h * 0.92), 0.985, max(3, int(h * 0.008)))
    h_pt = [c * sy for c in hruns]

    def best_near(cands, center):
        return min(cands, key=lambda c: abs(c - center)) if cands else None

    vbest = best_near(v_pt, cx)
    hbest = best_near(h_pt, cy)
    dv = (abs(vbest - cx) / pw) if vbest is not None else 9.9
    dh = (abs(hbest - cy) / ph) if hbest is not None else 9.9

    # 优先横线：出现「整行空白带」本身就是很强的分节信号（如 Unit7/Unit8 上下分界），
    # 只要它大致居中（偏差 < 25%）就采用横切；否则再比较竖线。
    v_lines, h_lines = [], []
    if hbest is not None and dh <= 0.25:
        h_lines = [round(max(1.0, min(ph - 1.0, hbest)), 1)]
    elif vbest is not None and dv <= dh:
        v_lines = [round(max(1.0, min(pw - 1.0, vbest)), 1)]
    elif hbest is not None:
        h_lines = [round(max(1.0, min(ph - 1.0, hbest)), 1)]
    elif vbest is not None:
        v_lines = [round(max(1.0, min(pw - 1.0, vbest)), 1)]
    else:
        v_lines = [round(cx, 1)]  # 都没有：切内容正中（竖）

    # 同时给出内容边界（去白边），自动切 = 先去白边 + 一刀两半
    crop = [round(box[0], 1), round(box[1], 1), round(box[2], 1), round(box[3], 1)] if box else None
    return {"v": v_lines, "h": h_lines, "crop": crop}


def a4_place(r, fill):
    """计算剪裁块在 A4 页上的目标矩形、放大倍数、旋转角度与页面尺寸。
    content 始终正立，靠切换「纸张方向」来最大化，而不是把内容转 90°（避免字横过来）。
    fill='a4'      固定 A4 竖版，等比居中（可能留白）；
    fill='a4rot'   自动在 A4 竖版/横版里选放大更多的一种（随纸最大化，内容仍正立）；
    fill='a4crop'  固定 A4 竖版撑满，允许超出由页面裁剪。
    返回 (target, sc, rot, page_w, page_h)，rot 恒为 0。"""
    if fill == "a4crop":
        sc, pw, ph = max(A4_W / r.width, A4_H / r.height), A4_W, A4_H
    elif fill == "a4rot":
        sc_p = min(A4_W / r.width, A4_H / r.height)      # 竖版
        sc_l = min(A4_H / r.width, A4_W / r.height)      # 横版（宽高互换的纸）
        if sc_l > sc_p + 1e-4:
            sc, pw, ph = sc_l, A4_H, A4_W
        else:
            sc, pw, ph = sc_p, A4_W, A4_H
    else:  # "a4"
        sc, pw, ph = min(A4_W / r.width, A4_H / r.height), A4_W, A4_H
    dw, dh = r.width * sc, r.height * sc
    target = Rect(
        (pw - dw) / 2, (ph - dh) / 2,
        (pw + dw) / 2, (ph + dh) / 2,
    )
    return target, sc, 0, pw, ph


def clean_watermark_rgb(img, mode):
    """纯离线去水印 / 打印漂白（输入输出均为 PIL RGB Image）。
    mode:
      - light / medium / strong: 平滑漂白浅灰水印与扫描灰底，保留深色文字抗锯齿边缘
      - color: 过滤浅红/浅蓝/浅绿等彩色水印与印章，保留黑色正文
    """
    if mode not in ("light", "medium", "strong", "color"):
        return img
    try:
        import numpy as np
        from PIL import Image
    except Exception:  # noqa: BLE001
        return img

    arr = np.asarray(img, dtype=np.float32)
    r = arr[:, :, 0]
    g = arr[:, :, 1]
    b = arr[:, :, 2]
    lum = 0.299 * r + 0.587 * g + 0.114 * b

    if mode == "color":
        cmax = np.maximum(np.maximum(r, g), b)
        cmin = np.minimum(np.minimum(r, g), b)
        sat = cmax - cmin
        # 彩色水印/红蓝印章：饱和度明显且不是极深黑色
        sat_w = np.clip((sat - 20.0) / 28.0, 0.0, 1.0)
        not_black = np.clip((cmin - 25.0) / 35.0 + (lum - 70.0) / 45.0, 0.0, 1.0)
        color_mask = sat_w * not_black
        # 同时清理轻微灰底
        gray_mask = np.clip((lum - 208.0) / 28.0, 0.0, 1.0)
        whiten = np.maximum(color_mask, gray_mask)
        whiten = whiten * whiten * (3.0 - 2.0 * whiten)  # smoothstep
        out = arr + (255.0 - arr) * whiten[:, :, None]
        # 略微加深黑色正文
        ink = np.clip((110.0 - lum) / 110.0, 0.0, 1.0) * (1.0 - color_mask)
        out = out * (1.0 - 0.15 * ink[:, :, None])
        return Image.fromarray(np.clip(out, 0, 255).astype(np.uint8), "RGB")

    # 浅灰水印 / 扫描底色平滑漂白
    presets = {
        "light": (165.0, 205.0, 0.08),
        "medium": (135.0, 186.0, 0.16),
        "strong": (102.0, 152.0, 0.24),
    }
    lo, hi, darken = presets[mode]
    t = np.clip((lum - lo) / max(1.0, hi - lo), 0.0, 1.0)
    whiten = t * t * (3.0 - 2.0 * t)  # smoothstep 保留抗锯齿
    out = arr + (255.0 - arr) * whiten[:, :, None]
    if darken > 0:
        ink = np.clip((lo - lum) / max(1.0, lo), 0.0, 1.0)
        out = out * (1.0 - darken * ink[:, :, None])
    return Image.fromarray(np.clip(out, 0, 255).astype(np.uint8), "RGB")


_WM_ARTIFACT_RE = re.compile(
    rb"/Artifact\s*<<[^>]*?/Subtype\s*/Watermark[^>]*?>>\s*BDC[\s\S]*?EMC",
    re.IGNORECASE,
)


def clone_cleaned_pdf(doc):
    """返回一份清理过 PDF 原生水印注释、水印图层与 Watermark Artifact 的 DocWrapper 副本（保持矢量无损）。"""
    if doc.is_image or not doc.pdf_bytes:
        return doc
    try:
        reader = PdfReader(io.BytesIO(doc.pdf_bytes))
        writer = PdfWriter()
        writer.append(reader)

        # 1. 关闭名称包含 watermark / 水印 的可选图层（OCG）
        try:
            root = writer._root_object
            oc_props = root.get("/OCProperties")
            if oc_props and hasattr(oc_props, "get_object"):
                oc_props = oc_props.get_object()
            if isinstance(oc_props, dict):
                ocgs = oc_props.get("/OCGs")
                if ocgs and hasattr(ocgs, "get_object"):
                    ocgs = ocgs.get_object()
                d_dict = oc_props.get("/D")
                if d_dict and hasattr(d_dict, "get_object"):
                    d_dict = d_dict.get_object()
                if isinstance(ocgs, list) and isinstance(d_dict, dict):
                    off_arr = d_dict.get("/OFF")
                    if off_arr is None or not isinstance(off_arr, list):
                        off_arr = pypdf.generic.ArrayObject()
                        d_dict[pypdf.generic.NameObject("/OFF")] = off_arr
                    for ocg_ref in ocgs:
                        ocg_obj = ocg_ref.get_object() if hasattr(ocg_ref, "get_object") else ocg_ref
                        name = str((ocg_obj or {}).get("/Name") or "").lower()
                        if any(k in name for k in ("watermark", "水印", "浮水印", "background", "底纹")):
                            if ocg_ref not in off_arr:
                                off_arr.append(ocg_ref)
        except Exception:  # noqa: BLE001
            pass

        # 2. 清理每页的水印/印章注释与标准 /Subtype /Watermark Artifact 流
        for page in writer.pages:
            try:
                annots = page.get("/Annots")
                if annots and hasattr(annots, "get_object"):
                    annots = annots.get_object()
                if isinstance(annots, list):
                    kept = pypdf.generic.ArrayObject()
                    for aref in annots:
                        aobj = aref.get_object() if hasattr(aref, "get_object") else aref
                        if not isinstance(aobj, dict):
                            kept.append(aref)
                            continue
                        subtype = str(aobj.get("/Subtype") or "").lower()
                        meta = " ".join(
                            str(aobj.get(k) or "") for k in ("/Contents", "/Subj", "/T")
                        ).lower()
                        if subtype in ("/watermark", "/stamp") or any(
                            k in meta for k in ("watermark", "水印", "浮水印")
                        ):
                            continue
                        kept.append(aref)
                    if len(kept) != len(annots):
                        if kept:
                            page[pypdf.generic.NameObject("/Annots")] = kept
                        else:
                            page.pop("/Annots", None)
            except Exception:  # noqa: BLE001
                pass

            try:
                contents = page.get_contents()
                if contents is not None:
                    raw_stream = contents.get_data()
                    if raw_stream and b"/Watermark" in raw_stream:
                        patched = _WM_ARTIFACT_RE.sub(b"", raw_stream)
                        if patched != raw_stream:
                            new_stream = pypdf.generic.DecodedStreamObject()
                            new_stream.set_data(patched)
                            page[pypdf.generic.NameObject("/Contents")] = writer._add_object(new_stream)
            except Exception:  # noqa: BLE001
                pass

        buf = io.BytesIO()
        writer.write(buf)
        cleaned_bytes = buf.getvalue()
        return DocWrapper(False, pdf_bytes=cleaned_bytes, pdf_reader=PdfReader(io.BytesIO(cleaned_bytes)))
    except Exception:  # noqa: BLE001
        return doc


def insert_pil_on_pdf_page(out_page, pw, ph, pil_img, target):
    """把 PIL RGB 图片贴到 pypdf 目标页的 target（左上角坐标）区域。"""
    buf = io.BytesIO()
    pil_img.save(buf, "PDF", resolution=72.0)
    buf.seek(0)
    img_pg = PdfReader(buf).pages[0]
    sx = target.width / max(1.0, float(pil_img.width))
    sy = target.height / max(1.0, float(pil_img.height))
    tx = target.x0
    ty = ph - target.y1
    out_page.merge_transformed_page(img_pg, Transformation().scale(sx, sy).translate(tx, ty))


def render_cell_bitmap(doc, pno, out_page, pw, ph, r, target, sc, rot=0, render_dpi=350, watermark="off"):
    """把扫描件（或开启像素去水印）的单元格按目标尺寸光栅化、可选去水印 + 旋转 + 锐化后插入目标页。"""
    zoom = sc * render_dpi / 72.0
    if doc.is_image:
        zoom = min(zoom, 4.0)
    max_zoom = 12000.0 / max(r.width, r.height)
    if zoom > max_zoom:
        zoom = max_zoom
    img = doc.render_rgb(pno, zoom=zoom, clip=r)
    if watermark in ("light", "medium", "strong", "color"):
        img = clean_watermark_rgb(img, watermark)
    if rot % 360 != 0:
        img = img.rotate(-rot, expand=True)
    if sc > 1.0:
        img = img.filter(ImageFilter.UnsharpMask(radius=2, percent=125, threshold=2))
    insert_pil_on_pdf_page(out_page, pw, ph, img, target)


def place_vector_cell(src_page, out_page, pw_out, ph_out, r, target, sc):
    """无损矢量裁切：把源 PDF 页面的矩形 r（左上角坐标）等比放到目标页 target。"""
    cb = src_page.cropbox
    bx0 = float(cb.left)
    by0 = float(cb.bottom)
    src_h = float(cb.top) - float(cb.bottom)

    pdf_x0 = bx0 + r.x0
    pdf_x1 = bx0 + r.x1
    pdf_y1 = by0 + (src_h - r.y0)
    pdf_y0 = by0 + (src_h - r.y1)

    src_page.cropbox = RectangleObject((pdf_x0, pdf_y0, pdf_x1, pdf_y1))
    tx = target.x0
    ty = ph_out - target.y1
    trans = Transformation().translate(-pdf_x0, -pdf_y0).scale(sc, sc).translate(tx, ty)
    out_page.merge_transformed_page(src_page, trans)


def stamp_page_number(out_page, pw, ph, n):
    """在页面右下角盖页码（纯数字，加粗 Helvetica-Bold）。"""
    try:
        txt = str(n)
        fs = 11
        tw = len(txt) * fs * 0.56
        x = max(8.0, pw - tw - 24.0)
        y = 18.0
        w = PdfWriter()
        pg = w.add_blank_page(width=pw, height=ph)
        font_dict = pypdf.generic.DictionaryObject({
            pypdf.generic.NameObject("/Type"): pypdf.generic.NameObject("/Font"),
            pypdf.generic.NameObject("/Subtype"): pypdf.generic.NameObject("/Type1"),
            pypdf.generic.NameObject("/BaseFont"): pypdf.generic.NameObject("/Helvetica-Bold"),
        })
        res = pypdf.generic.DictionaryObject({
            pypdf.generic.NameObject("/Font"): pypdf.generic.DictionaryObject({
                pypdf.generic.NameObject("/F1"): w._add_object(font_dict)
            })
        })
        pg[pypdf.generic.NameObject("/Resources")] = res
        stream = pypdf.generic.DecodedStreamObject()
        stream.set_data(f"q 0 0 0 rg BT /F1 {fs} Tf {x:.2f} {y:.2f} Td ({txt}) Tj ET Q".encode("ascii"))
        pg[pypdf.generic.NameObject("/Contents")] = w._add_object(stream)
        out_page.merge_page(pg)
    except Exception:  # noqa: BLE001
        pass


def build_export(payload):
    """按前端给定的矩形列表裁切，返回 (bytes, filename, content_type)"""
    rec = get_doc(payload.get("doc"))
    if not rec:
        raise ValueError("文档已失效，请重新打开文件")

    doc = rec["doc"]
    fmt = payload.get("format", "pdf")
    # fill: 'keep' 原始尺寸 | 'a4' 等比放大到整张 A4（含留白） | 'a4rot' 随纸最大化（自动旋转 90°）| 'a4crop' 撑满 A4 并裁掉溢出
    fill = payload.get("fill")
    if fill not in ("keep", "a4", "a4rot", "a4crop"):
        fill = "a4" if payload.get("fitA4") else "keep"
    dpi = max(72, min(600, int(payload.get("dpi", 300))))
    # 内嵌位图渲染分辨率（导出默认 350dpi；预览可调低以加速）
    render_dpi = max(96, min(600, int(payload.get("renderDpi", 350))))
    pages = payload.get("pages") or []
    base = os.path.splitext(rec["name"])[0] or "output"
    lang = payload.get("lang") or load_prefs().get("lang") or "zh-CN"
    cut_suffix = "_cut" if lang == "en" else "_切割"
    is_image = rec["is_image"]
    page_num = bool(payload.get("pageNum"))
    wm = payload.get("watermark") or "off"
    if wm not in WATERMARK_MODES:
        wm = "off"
    if wm == "pdf_layer" and is_image:
        wm = "light"
    pixel_wm = wm in ("light", "medium", "strong", "color")

    with DOCS_LOCK:
        work_doc = doc
        if wm == "pdf_layer":
            if rec.get("cleaned_doc") is None:
                rec["cleaned_doc"] = clone_cleaned_pdf(doc)
            work_doc = rec["cleaned_doc"]

        if fmt == "pdf":
            writer = PdfWriter()
            count = 0
            # 为矢量裁剪准备独立的 PdfReader（防止修改 cropbox 互相污染）
            vec_reader = PdfReader(io.BytesIO(work_doc.pdf_bytes)) if (not work_doc.is_image and work_doc.pdf_bytes) else None
            for item in pages:
                pno = int(item.get("page", 0))
                if pno < 0 or pno >= work_doc.page_count:
                    continue
                prect = work_doc.rect(pno)
                bitmap = work_doc.page_is_bitmap(pno)
                for cell in item.get("cells") or []:
                    if len(cell) != 4:
                        continue
                    r = Rect(*[float(v) for v in cell]) & prect
                    if r.width < 1 or r.height < 1:
                        continue
                    if fill == "keep":
                        pw, ph = r.width, r.height
                        np = writer.add_blank_page(width=pw, height=ph)
                        if pixel_wm or work_doc.is_image:
                            render_cell_bitmap(work_doc, pno, np, pw, ph, r, Rect(0, 0, pw, ph), 1.0, 0, render_dpi, watermark=wm)
                        else:
                            # 每次重新读取页面对象或恢复 cropbox，避免同页多次裁剪冲突
                            src_pg = PdfReader(io.BytesIO(work_doc.pdf_bytes)).pages[pno]
                            place_vector_cell(src_pg, np, pw, ph, r, Rect(0, 0, pw, ph), 1.0)
                    else:
                        target, sc, rot, pw, ph = a4_place(r, fill)
                        np = writer.add_blank_page(width=pw, height=ph)
                        if bitmap or pixel_wm:
                            render_cell_bitmap(work_doc, pno, np, pw, ph, r, target, sc, rot, render_dpi, watermark=wm)
                        else:
                            src_pg = PdfReader(io.BytesIO(work_doc.pdf_bytes)).pages[pno]
                            place_vector_cell(src_pg, np, pw, ph, r, target, sc)
                    if page_num:
                        stamp_page_number(np, pw, ph, count + 1)
                    count += 1
            if count == 0:
                raise ValueError("没有可导出的区域，请先添加切割线")
            buf = io.BytesIO()
            writer.write(buf)
            return buf.getvalue(), base + cut_suffix + ".pdf", "application/pdf"

        # ---- PNG
        items = []
        for item in pages:
            pno = int(item.get("page", 0))
            if pno < 0 or pno >= work_doc.page_count:
                continue
            prect = work_doc.rect(pno)
            bitmap = work_doc.page_is_bitmap(pno)
            idx = 0
            for cell in item.get("cells") or []:
                if len(cell) != 4:
                    continue
                r = Rect(*[float(v) for v in cell]) & prect
                if r.width < 1 or r.height < 1:
                    continue
                idx += 1
                if fill == "keep":
                    zoom = 1.0 if is_image else dpi / 72.0
                    sc, rot = 1.0, 0
                else:
                    _, sc, rot, _pw, _ph = a4_place(r, fill)
                    zoom = sc * dpi / 72.0
                img = work_doc.render_rgb(pno, zoom=zoom, clip=r)
                if pixel_wm:
                    img = clean_watermark_rgb(img, wm)
                if rot % 360 != 0:
                    img = img.rotate(-rot, expand=True)
                if bitmap and sc > 1.0:
                    img = img.filter(ImageFilter.UnsharpMask(radius=2, percent=125, threshold=2))
                buf = io.BytesIO()
                img.save(buf, "PNG")
                items.append((f"p{pno + 1:03d}_{idx:02d}.png", buf.getvalue()))

        if not items:
            raise ValueError("没有可导出的区域，请先添加切割线")
        if len(items) == 1:
            return items[0][1], base + cut_suffix + ".png", "image/png"

        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
            for name, data in items:
                zf.writestr(name, data)
        return buf.getvalue(), base + cut_suffix + ".zip", "application/zip"


# ---------------------------------------------------------------- HTTP 处理
class Handler(http.server.BaseHTTPRequestHandler):
    server_version = "PDFCutter/1.0"

    def log_message(self, fmt, *args):
        pass

    # ---------- 响应助手
    def send_bytes(self, data, ctype, status=200, filename=None):
        self.send_response(status)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        if filename:
            quoted = urllib.parse.quote(filename)
            self.send_header(
                "Content-Disposition",
                "attachment; filename=\"output\"; filename*=UTF-8''" + quoted,
            )
        self.end_headers()
        try:
            self.wfile.write(data)
        except (BrokenPipeError, ConnectionResetError):
            pass

    def send_json(self, obj, status=200):
        self.send_bytes(
            json.dumps(obj, ensure_ascii=False).encode("utf-8"),
            "application/json; charset=utf-8",
            status,
        )

    def fail(self, msg, status=400):
        self.send_json({"ok": False, "error": str(msg)}, status)

    # ---------- GET
    def do_GET(self):
        parsed = urllib.parse.urlparse(self.path)
        path = parsed.path
        qs = urllib.parse.parse_qs(parsed.query)

        try:
            if path == "/":
                return self.serve_static("index.html")
            if path == "/favicon.ico":
                return self.serve_static("icon.png")
            if path.startswith("/static/"):
                return self.serve_static(path[len("/static/"):])
            if path == "/api/preview":
                return self.api_preview(qs)
            if path == "/api/prefs":
                return self.send_json({"ok": True, **load_prefs()})
            return self.fail("未知路径", 404)
        except Exception as exc:  # noqa: BLE001
            return self.fail("服务端错误: %s" % exc, 500)

    def serve_static(self, rel):
        rel = rel.replace("\\", "/").lstrip("/")
        if ".." in rel.split("/"):
            return self.fail("非法路径", 403)
        full = os.path.join(WEB, rel)
        if not os.path.isfile(full):
            return self.fail("文件不存在", 404)
        with open(full, "rb") as fh:
            data = fh.read()
        return self.send_bytes(data, guess_ctype(full))

    def api_preview(self, qs):
        rec = get_doc((qs.get("doc") or [""])[0])
        if not rec:
            return self.fail("文档已失效，请重新打开文件", 404)

        try:
            pno = int(float((qs.get("page") or ["0"])[0]))
        except (TypeError, ValueError):
            pno = 0
        try:
            want_w = int(float((qs.get("w") or ["1500"])[0]))
        except (TypeError, ValueError):
            want_w = 1500
        want_w = max(200, min(2600, want_w))
        wm = (qs.get("wm") or ["off"])[0]
        if wm not in WATERMARK_MODES:
            wm = "off"
        if wm == "pdf_layer" and rec.get("is_image"):
            wm = "light"

        doc = rec["doc"]
        if pno < 0 or pno >= doc.page_count:
            return self.fail("页码超范围", 400)
        with DOCS_LOCK:
            work_doc = doc
            if wm == "pdf_layer":
                if rec.get("cleaned_doc") is None:
                    rec["cleaned_doc"] = clone_cleaned_pdf(doc)
                work_doc = rec["cleaned_doc"]
            zoom = want_w / max(1.0, work_doc.rect(pno).width)
            img = work_doc.render_rgb(pno, zoom=zoom)
        if wm in ("light", "medium", "strong", "color"):
            img = clean_watermark_rgb(img, wm)
        buf = io.BytesIO()
        img.save(buf, "PNG")
        return self.send_bytes(buf.getvalue(), "image/png")

    # ---------- POST
    def do_POST(self):
        parsed = urllib.parse.urlparse(self.path)
        path = parsed.path
        qs = urllib.parse.parse_qs(parsed.query)

        try:
            if path == "/api/open":
                return self.api_open(qs)
            if path == "/api/autocrop":
                return self.api_autocrop()
            if path == "/api/export":
                return self.api_export()
            if path == "/api/previewcrop":
                return self.api_previewcrop()
            if path == "/api/autocut":
                return self.api_autocut()
            if path == "/api/prefs":
                return self.api_prefs()
            if path == "/api/close":
                return self.api_close()
            return self.fail("未知路径", 404)
        except ValueError as exc:
            return self.fail(exc, 400)
        except Exception as exc:  # noqa: BLE001
            return self.fail("处理失败: %s" % exc, 500)

    def api_open(self, qs):
        length = int(self.headers.get("Content-Length") or 0)
        if length <= 0:
            return self.fail("没有收到文件内容")
        if length > MAX_UPLOAD:
            return self.fail("文件过大（上限 600MB）", 413)

        name = urllib.parse.unquote((qs.get("name") or ["file.pdf"])[0])
        name = os.path.basename(name) or "file.pdf"
        ext = os.path.splitext(name)[1].lower() or ".pdf"

        chunks = []
        remaining = length
        while remaining > 0:
            chunk = self.rfile.read(min(1 << 20, remaining))
            if not chunk:
                break
            chunks.append(chunk)
            remaining -= len(chunk)
        data = b"".join(chunks)

        doc_id, tmp_path = save_upload(data, name, ext)

        try:
            doc, is_image = open_document(tmp_path)
        except Exception as exc:  # noqa: BLE001
            return self.fail("无法打开该文件：%s" % exc)

        if doc.page_count == 0:
            doc.close()
            return self.fail("文件里没有页面")

        pages = []
        for pno in range(doc.page_count):
            r = doc.rect(pno)
            pages.append({"w": round(r.width, 2), "h": round(r.height, 2)})

        DOCS[doc_id] = {
            "doc": doc,
            "name": name,
            "is_image": is_image,
            "path": tmp_path,
        }

        return self.send_json({
            "ok": True,
            "doc": doc_id,
            "name": name,
            "isImage": is_image,
            "pageCount": doc.page_count,
            "pages": pages,
        })

    def api_autocrop(self):
        length = int(self.headers.get("Content-Length") or 0)
        raw = self.rfile.read(length) if length else b"{}"
        try:
            payload = json.loads(raw.decode("utf-8"))
        except Exception:
            return self.fail("请求格式错误")

        rec = get_doc(payload.get("doc"))
        if not rec:
            return self.fail("文档已失效，请重新打开文件", 404)

        doc = rec["doc"]
        try:
            tol = int(payload.get("tol", 10))
        except (TypeError, ValueError):
            tol = 10

        idxs = payload.get("pages")
        if not idxs:
            idxs = list(range(doc.page_count))

        boxes = {}
        failed = []
        with DOCS_LOCK:
            for raw_i in idxs:
                try:
                    pno = int(raw_i)
                except (TypeError, ValueError):
                    continue
                if pno < 0 or pno >= doc.page_count:
                    continue
                try:
                    box = detect_content_box(doc, pno, tol=tol)
                except Exception:  # noqa: BLE001
                    box = None
                if box:
                    boxes[str(pno)] = list(box)
                else:
                    failed.append(pno)

        return self.send_json({"ok": True, "boxes": boxes, "failed": failed})

    def api_export(self):
        length = int(self.headers.get("Content-Length") or 0)
        raw = self.rfile.read(length) if length else b"{}"
        try:
            payload = json.loads(raw.decode("utf-8"))
        except Exception:
            return self.fail("请求格式错误")

        data, filename, ctype = build_export(payload)
        return self.send_bytes(data, ctype, 200, filename)

    def api_previewcrop(self):
        """切割结果预览：按与导出一致的规则生成 PDF，再把每页渲染成缩略图返回。"""
        length = int(self.headers.get("Content-Length") or 0)
        raw = self.rfile.read(length) if length else b"{}"
        try:
            payload = json.loads(raw.decode("utf-8"))
        except Exception:
            return self.fail("请求格式错误")

        rec = get_doc(payload.get("doc"))
        if not rec:
            return self.fail("文档已失效，请重新打开文件", 404)

        export_payload = dict(payload)
        export_payload["format"] = "pdf"
        export_payload["renderDpi"] = 140  # 预览用低分辨率内嵌位图，加快生成
        try:
            data, _name, _ct = build_export(export_payload)
        except ValueError as exc:
            return self.fail(str(exc), 400)

        src = pdfium.PdfDocument(data)
        total = len(src)
        max_pages = 80
        zoom = 100 / 72.0  # 约 100dpi 预览
        pages = []
        for i in range(total):
            if i >= max_pages:
                break
            pg = src[i]
            pw_pt, ph_pt = pg.get_size()
            bmp = pg.render(scale=zoom)
            try:
                im = bmp.to_pil().convert("RGB")
            finally:
                try:
                    bmp.close()
                except Exception:  # noqa: BLE001
                    pass
            buf = io.BytesIO()
            im.save(buf, "PNG")
            b64 = base64.b64encode(buf.getvalue()).decode("ascii")
            pages.append({
                "i": i,
                "w_mm": round(pw_pt / 72 * 25.4, 1),
                "h_mm": round(ph_pt / 72 * 25.4, 1),
                "img": "data:image/png;base64," + b64,
            })
        src.close()
        return self.send_json({
            "ok": True,
            "count": total,
            "shown": len(pages),
            "pages": pages,
        })

    def api_autocut(self):
        """自动识别每页的切割位置（栏目空白带），返回每页建议的竖线/横线。"""
        length = int(self.headers.get("Content-Length") or 0)
        raw = self.rfile.read(length) if length else b"{}"
        try:
            payload = json.loads(raw.decode("utf-8"))
        except Exception:
            return self.fail("请求格式错误")

        rec = get_doc(payload.get("doc"))
        if not rec:
            return self.fail("文档已失效，请重新打开文件", 404)
        doc = rec["doc"]

        idxs = payload.get("pages")
        if not idxs:
            idxs = list(range(doc.page_count))
        out = {}
        with DOCS_LOCK:
            for raw_i in idxs:
                try:
                    pno = int(raw_i)
                except (TypeError, ValueError):
                    continue
                if pno < 0 or pno >= doc.page_count:
                    continue
                try:
                    out[str(pno)] = detect_cut_lines(doc, pno)
                except Exception:  # noqa: BLE001
                    out[str(pno)] = {"v": [], "h": []}
        return self.send_json({"ok": True, "pages": out})

    def api_prefs(self):
        length = int(self.headers.get("Content-Length") or 0)
        raw = self.rfile.read(length) if length else b"{}"
        try:
            payload = json.loads(raw.decode("utf-8"))
        except Exception:
            return self.fail("请求格式错误")
        updates = {}
        lang = payload.get("lang")
        if lang in SUPPORTED_LANGS:
            updates["lang"] = lang
        saved = save_prefs(updates) if updates else load_prefs()
        return self.send_json({"ok": True, **saved})

    def api_close(self):
        length = int(self.headers.get("Content-Length") or 0)
        raw = self.rfile.read(length) if length else b"{}"
        try:
            payload = json.loads(raw.decode("utf-8"))
        except Exception:
            payload = {}
        doc_id = payload.get("doc")
        if doc_id:
            with DOCS_LOCK:
                rec = DOCS.pop(doc_id, None)
                if rec:
                    for key in ("doc", "cleaned_doc"):
                        d = rec.get(key)
                        if d is not None:
                            try:
                                d.close()
                            except Exception:  # noqa: BLE001
                                pass
        return self.send_json({"ok": True})


class Server(http.server.ThreadingHTTPServer):
    daemon_threads = True
    # Windows 上 SO_REUSEADDR 允许两个进程同时占用同一端口（会静默劫持），
    # 所以只在非 Windows 平台启用
    allow_reuse_address = (os.name != "nt")


def port_in_use(port):
    """真正判断端口是否已被监听：能连上就是被占用"""
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.settimeout(0.25)
        return s.connect_ex(("127.0.0.1", port)) == 0


def find_port(start=8765, tries=15):
    for port in range(start, start + tries):
        if port_in_use(port):
            continue
        try:
            with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
                s.bind(("127.0.0.1", port))
                return port
        except OSError:
            continue
    return None


_DESKTOP_WINDOW = None


class DesktopApi:
    """提供给桌面窗口前端调用的原生能力（如文件另存为对话框）。
    注意：不要在 js_api 实例上挂载 webview.Window 作为公开属性，
    否则 pywebview 会递归扫描 Window.native (.NET WinForms 对象) 导致卡死。"""

    def save_file(self, filename, b64_data, lang=None):
        import webview

        win = _DESKTOP_WINDOW or (webview.windows[0] if webview.windows else None)
        if not win:
            return {"ok": False, "error": "Window not ready"}

        lang = lang or load_prefs().get("lang") or "zh-CN"
        labels = {
            "zh-CN": ("PDF 文件 (*.pdf)", "PNG 图片 (*.png)", "ZIP 压缩包 (*.zip)", "所有文件 (*.*)"),
            "zh-TW": ("PDF 檔案 (*.pdf)", "PNG 圖片 (*.png)", "ZIP 壓縮檔 (*.zip)", "所有檔案 (*.*)"),
            "en": ("PDF Files (*.pdf)", "PNG Images (*.png)", "ZIP Archives (*.zip)", "All Files (*.*)"),
        }.get(lang, ("PDF 文件 (*.pdf)", "PNG 图片 (*.png)", "ZIP 压缩包 (*.zip)", "所有文件 (*.*)"))

        ext = os.path.splitext(filename)[1].lower()
        file_types = []
        if ext == ".pdf":
            file_types.append(labels[0])
        elif ext == ".png":
            file_types.append(labels[1])
        elif ext == ".zip":
            file_types.append(labels[2])
        file_types.append(labels[3])

        downloads = os.path.join(os.path.expanduser("~"), "Downloads")
        init_dir = downloads if os.path.isdir(downloads) else os.path.expanduser("~")
        dialog_type = getattr(getattr(webview, "FileDialog", None), "SAVE", None)
        if dialog_type is None:
            dialog_type = webview.SAVE_DIALOG

        chosen = win.create_file_dialog(
            dialog_type,
            directory=init_dir,
            save_filename=filename,
            file_types=tuple(file_types),
        )
        if not chosen:
            return {"ok": False, "cancelled": True}
        target = chosen[0] if isinstance(chosen, (list, tuple)) else chosen
        if not target:
            return {"ok": False, "cancelled": True}

        raw = base64.b64decode(b64_data)
        with open(target, "wb") as fh:
            fh.write(raw)
        return {"ok": True, "path": target}


def run_desktop_window(url):
    """使用 pywebview（Windows 原生 WebView2）打开独立桌面窗口。"""
    global _DESKTOP_WINDOW
    import webview

    api = DesktopApi()
    icon_path = os.path.join(ROOT, "icon.ico")
    _DESKTOP_WINDOW = webview.create_window(
        "PPCut",
        url,
        js_api=api,
        width=1280,
        height=820,
        min_size=(920, 620),
        background_color="#f5f6f8",
    )
    try:
        webview.start(icon=icon_path if os.path.isfile(icon_path) else None)
    finally:
        _DESKTOP_WINDOW = None


def main():
    cleanup_old_uploads()
    port = find_port(PORT)
    if port is None:
        msg = "找不到可用端口，请关闭其他程序后重试。"
        try:
            print(msg)
        except Exception:
            pass
        if sys.stdin is not None and not os.environ.get("PDFCUT_NO_BROWSER"):
            try:
                input("按回车退出...")
            except Exception:
                pass
        return

    url = "http://127.0.0.1:%d/" % port
    httpd = Server(("127.0.0.1", port), Handler)

    if os.environ.get("PDFCUT_NO_BROWSER"):
        try:
            httpd.serve_forever()
        except KeyboardInterrupt:
            pass
        finally:
            httpd.server_close()
        return

    use_browser = bool(os.environ.get("PDFCUT_BROWSER")) or ("--browser" in sys.argv)
    if not use_browser:
        srv_thread = threading.Thread(target=httpd.serve_forever, daemon=True)
        srv_thread.start()
        try:
            run_desktop_window(url)
            return
        except Exception:
            # 极少数缺少 WebView2 Runtime 的旧系统自动回退到默认浏览器模式
            pass
        finally:
            try:
                httpd.shutdown()
            except Exception:
                pass
            httpd.server_close()
        httpd = Server(("127.0.0.1", port), Handler)

    print("=" * 52)
    print("  PPCut  已启动")
    print("=" * 52)
    print("  浏览器地址 : %s" % url)
    print("  文件不会上传到任何服务器，全部在本机处理。")
    print()
    print("  ※ 关闭这个黑色窗口即可退出程序")
    print("=" * 52)

    threading.Timer(0.8, lambda: webbrowser.open(url)).start()
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        httpd.server_close()


if __name__ == "__main__":
    main()
