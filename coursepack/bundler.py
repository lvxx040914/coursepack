"""Zero-external-link single-file interactive HTML bundler for coursepack."""

from __future__ import annotations

import base64
from dataclasses import dataclass
import html
import io
import mimetypes
import os
import re
import tempfile
from typing import Any

from .pdf_ingest import extract_pdf_to_markdown
from .qc import QCReport, run_qc
from .renderer import render_markdown

FONT_URL_RE = re.compile(r'url\((["\']?)([^)"\']+\.(?:woff2|woff|ttf))\1\)')


@dataclass(frozen=True)
class BuildStats:
    input_path: str
    output_path: str
    title: str
    output_bytes: int
    images_inlined: int
    images_raw_bytes: int
    images_inlined_bytes: int
    cloze_count: int
    math_count: int
    katex_inlined: bool
    qc: QCReport

    def to_dict(self) -> dict[str, Any]:
        return {
            "input_path": self.input_path,
            "output_path": self.output_path,
            "title": self.title,
            "output_bytes": self.output_bytes,
            "images_inlined": self.images_inlined,
            "images_raw_bytes": self.images_raw_bytes,
            "images_inlined_bytes": self.images_inlined_bytes,
            "cloze_count": self.cloze_count,
            "math_count": self.math_count,
            "katex_inlined": self.katex_inlined,
            "qc": self.qc.to_dict(),
        }


def _inline_image(path: str, max_width: int = 1200, quality: int = 82) -> tuple[str, int, int]:
    """Reads a local image, optionally resizes/compresses via Pillow, and returns (data_uri, raw_bytes, out_bytes)."""
    with open(path, "rb") as fh:
        raw = fh.read()
    raw_len = len(raw)
    ext = os.path.splitext(path)[1].lower()

    if ext == ".svg":
        b64 = base64.b64encode(raw).decode("ascii")
        return f"data:image/svg+xml;base64,{b64}", raw_len, len(raw)

    # Attempt optional Pillow resize & WebP/PNG compression
    if ext in (".png", ".jpg", ".jpeg", ".webp", ".bmp"):
        try:
            from PIL import Image  # type: ignore

            im = Image.open(io.BytesIO(raw))
            if im.width > max_width:
                ratio = max_width / float(im.width)
                im = im.resize((max_width, max(1, int(im.height * ratio))), Image.Resampling.LANCZOS)
            buf = io.BytesIO()
            fmt = "WEBP"
            mime = "image/webp"
            try:
                im.save(buf, format=fmt, quality=quality, method=4)
            except Exception:
                buf = io.BytesIO()
                fmt = "PNG"
                mime = "image/png"
                im.save(buf, format=fmt, optimize=True)
            out_bytes = buf.getvalue()
            if len(out_bytes) < raw_len or im.width <= max_width:
                b64 = base64.b64encode(out_bytes).decode("ascii")
                return f"data:{mime};base64,{b64}", raw_len, len(out_bytes)
        except Exception:
            pass

    mime = mimetypes.guess_type(path)[0] or "application/octet-stream"
    b64 = base64.b64encode(raw).decode("ascii")
    return f"data:{mime};base64,{b64}", raw_len, raw_len


def _load_offline_katex(katex_dir: str | None) -> tuple[str, str, str, bool]:
    """Inlines offline KaTeX CSS (with base64 WOFF2 fonts only) + JS + auto-render JS."""
    candidate = katex_dir or os.environ.get("COURSEPACK_KATEX_DIR") or ""
    if not candidate or not os.path.isdir(candidate):
        return "", "", "", False

    css_path = os.path.join(candidate, "katex.min.css")
    js_path = os.path.join(candidate, "katex.min.js")
    ar_path = os.path.join(candidate, "auto-render.min.js")
    if not os.path.isfile(ar_path):
        ar_path = os.path.join(candidate, "contrib", "auto-render.min.js")

    if not (os.path.isfile(css_path) and os.path.isfile(js_path)):
        return "", "", "", False

    css_txt = open(css_path, "r", encoding="utf-8", errors="ignore").read()
    # Keep only woff2 font entries (modern browsers) and inline them as base64 data URIs!
    # Strip legacy woff/ttf fallbacks to keep single-file HTML compact & 100% zero external requests.
    def _font_repl(m: re.Match) -> str:
        rel = m.group(2)
        if not rel.endswith(".woff2"):
            return "url(data:font/woff2;base64,)"
        fp = os.path.normpath(os.path.join(candidate, rel))
        if os.path.isfile(fp):
            b64 = base64.b64encode(open(fp, "rb").read()).decode("ascii")
            return f"url(data:font/woff2;base64,{b64})"
        return "url(data:font/woff2;base64,)"

    css_inlined = FONT_URL_RE.sub(_font_repl, css_txt)
    js_txt = open(js_path, "r", encoding="utf-8", errors="ignore").read()
    ar_txt = open(ar_path, "r", encoding="utf-8", errors="ignore").read() if os.path.isfile(ar_path) else ""
    return css_inlined, js_txt, ar_txt, True


BASE_CSS = """
:root {
  --bg: #F5F5F7; --surface: #FFFFFF; --surface-alt: #FBFBFD; --glass: rgba(255,255,255,0.82);
  --border: rgba(0,0,0,0.08); --border-hover: rgba(0,0,0,0.16);
  --text: #1D1D1F; --text-2: #59595E; --accent: #2F5D8C; --accent-soft: rgba(47,93,140,0.10);
  --btn-primary-fg: #FFFFFF; --ok: #1E7E34; --ok-soft: rgba(30,126,52,0.10);
  --warn: #A65E00; --warn-soft: rgba(166,94,0,0.10);
  --shadow: 0 1px 2px rgba(0,0,0,.03), 0 8px 24px rgba(0,0,0,.04);
  --font-serif: "Songti SC","STSong","Noto Serif SC",Georgia,serif;
  --font-sans: -apple-system,BlinkMacSystemFont,"SF Pro Display","PingFang SC",sans-serif;
  --font-mono: ui-monospace,SFMono-Regular,Menlo,Monaco,Consolas,monospace;
}
@media (prefers-color-scheme: dark) {
  :root:not([data-theme="light"]) {
    --bg: #000000; --surface: #161618; --surface-alt: #1C1C1F; --glass: rgba(22,22,24,0.82);
    --border: rgba(255,255,255,0.09); --border-hover: rgba(255,255,255,0.18);
    --text: #F5F5F7; --text-2: #A1A1A6; --accent: #64A8FF; --accent-soft: rgba(100,168,255,0.15);
    --btn-primary-fg: #061322; --ok: #30D158; --ok-soft: rgba(48,209,88,0.14);
    --warn: #FFB340; --warn-soft: rgba(255,179,64,0.14);
    --shadow: inset 0 1px 0 rgba(255,255,255,0.08), 0 10px 30px rgba(0,0,0,0.55);
  }
}
:root[data-theme="dark"] {
  --bg: #000000; --surface: #161618; --surface-alt: #1C1C1F; --glass: rgba(22,22,24,0.82);
  --border: rgba(255,255,255,0.09); --border-hover: rgba(255,255,255,0.18);
  --text: #F5F5F7; --text-2: #A1A1A6; --accent: #64A8FF; --accent-soft: rgba(100,168,255,0.15);
  --btn-primary-fg: #061322; --ok: #30D158; --ok-soft: rgba(48,209,88,0.14);
  --warn: #FFB340; --warn-soft: rgba(255,179,64,0.14);
  --shadow: inset 0 1px 0 rgba(255,255,255,0.08), 0 10px 30px rgba(0,0,0,0.55);
}
*, *::before, *::after { box-sizing: border-box; margin: 0; padding: 0; }
html, body { background: var(--bg); color: var(--text); font-family: var(--font-sans); line-height: 1.72; overflow-x: hidden; -webkit-font-smoothing: antialiased; }
.cp-progress { position: fixed; top: 0; left: 0; height: 3px; width: 0%; background: var(--accent); z-index: 90; transition: width .1s linear; }
.cp-topbar { position: sticky; top: 0; z-index: 50; height: 48px; background: var(--glass); backdrop-filter: saturate(180%) blur(18px); -webkit-backdrop-filter: saturate(180%) blur(18px); border-bottom: 1px solid var(--border); }
.cp-topbar-in { max-width: 1120px; height: 100%; margin: 0 auto; padding: 0 18px; display: flex; align-items: center; justify-content: space-between; gap: 10px; }
.cp-brand { font-family: var(--font-serif); font-size: 14px; font-weight: 600; letter-spacing: 0.08em; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
.cp-tools { display: inline-flex; align-items: center; gap: 8px; flex-shrink: 0; }
.cp-btn { height: 30px; padding: 0 12px; border-radius: 999px; border: 1px solid var(--border-hover); background: var(--surface); color: var(--text); font-family: inherit; font-size: 12px; font-weight: 500; cursor: pointer; white-space: nowrap; }
.cp-btn:hover { border-color: var(--accent); color: var(--accent); }
.cp-btn-primary { background: var(--accent); border-color: var(--accent); color: var(--btn-primary-fg); font-weight: 600; }
.cp-layout { max-width: 1120px; margin: 0 auto; padding: 26px 18px 64px; display: grid; grid-template-columns: 230px minmax(0, 1fr); gap: 28px; align-items: start; }
.cp-toc { position: sticky; top: 68px; background: var(--surface); border: 1px solid var(--border); border-radius: 18px; padding: 16px; box-shadow: var(--shadow); max-height: calc(100vh - 90px); overflow-y: auto; }
.cp-toc-title { font-size: 11.5px; font-weight: 600; color: var(--text-2); letter-spacing: 0.14em; text-transform: uppercase; margin-bottom: 10px; }
.cp-toc a { display: block; font-size: 12.5px; color: var(--text-2); text-decoration: none; padding: 4px 8px; border-radius: 8px; line-height: 1.4; }
.cp-toc a:hover { background: var(--accent-soft); color: var(--accent); }
.cp-toc a.lvl-2 { padding-left: 14px; }
.cp-toc a.lvl-3 { padding-left: 24px; font-size: 12px; }
.cp-article { background: var(--surface); border: 1px solid var(--border); border-radius: 22px; padding: 34px 38px; box-shadow: var(--shadow); min-width: 0; }
.cp-article h1 { font-family: var(--font-serif); font-size: clamp(24px, 4vw, 32px); font-weight: 500; letter-spacing: 0.06em; margin-bottom: 18px; line-height: 1.3; }
.cp-article h2 { font-size: 20px; font-weight: 600; margin: 28px 0 12px; padding-bottom: 6px; border-bottom: 1px solid var(--border); }
.cp-article h3 { font-size: 16.5px; font-weight: 600; margin: 20px 0 8px; }
.cp-article p { margin: 10px 0; font-size: 15px; }
.cp-article ul, .cp-article ol { margin: 10px 0 10px 22px; font-size: 15px; }
.cp-article li { margin: 4px 0; }
.cp-article blockquote { margin: 14px 0; padding: 10px 16px; border-left: 3px solid var(--accent); background: var(--accent-soft); border-radius: 0 12px 12px 0; color: var(--text-2); }
.cp-article hr { border: none; border-top: 1px solid var(--border); margin: 24px 0; }
.cp-article code { font-family: var(--font-mono); font-size: 0.88em; background: var(--accent-soft); color: var(--accent); padding: 1px 6px; border-radius: 6px; }
.cp-code { background: var(--surface-alt); border: 1px solid var(--border); border-radius: 14px; padding: 14px 16px; overflow-x: auto; margin: 14px 0; font-size: 13px; line-height: 1.55; }
.cp-code code { background: none; color: var(--text); padding: 0; }
.cp-math-block { margin: 16px 0; padding: 12px 14px; overflow-x: auto; text-align: center; background: var(--surface-alt); border-radius: 12px; border: 1px solid var(--border); }
.cp-table-wrap { overflow-x: auto; margin: 16px 0; }
.cp-article table { width: 100%; border-collapse: collapse; font-size: 14px; }
.cp-article th, .cp-article td { padding: 9px 12px; border: 1px solid var(--border); text-align: left; }
.cp-article th { background: var(--surface-alt); font-weight: 600; }
.cp-fig { margin: 18px 0; text-align: center; }
.cp-fig img { max-width: 100%; height: auto; border-radius: 14px; border: 1px solid var(--border); }
.cp-fig figcaption { margin-top: 6px; font-size: 12.5px; color: var(--text-2); }
.cp-block { margin: 16px 0; border-radius: 16px; border: 1px solid var(--border); padding: 14px 18px; background: var(--surface-alt); break-inside: avoid; }
.cp-theorem { border-left: 3.5px solid var(--accent); }
.cp-tip { border-left: 3.5px solid var(--ok); }
.cp-warning { border-left: 3.5px solid var(--warn); }
.cp-proof { border-left: 3.5px solid var(--text-2); }
.cp-block-title { font-weight: 600; font-size: 14px; color: var(--accent); margin-bottom: 6px; }
.cp-tip .cp-block-title { color: var(--ok); }
.cp-warning .cp-block-title { color: var(--warn); }
.cp-proof > summary { cursor: pointer; list-style: none; display: flex; align-items: center; justify-content: space-between; margin-bottom: 0; color: var(--text); }
.cp-proof > summary::after { content: "展开证明 ▸"; font-size: 12px; color: var(--accent); font-weight: 500; }
.cp-proof[open] > summary::after { content: "收起证明 ▾"; }
.cp-proof[open] > .cp-block-body { margin-top: 10px; padding-top: 10px; border-top: 1px dashed var(--border); }
.cp-cloze { display: inline-flex; align-items: center; vertical-align: baseline; border: 1px dashed var(--accent); background: var(--accent-soft); color: transparent; border-radius: 7px; padding: 1px 8px; margin: 0 2px; font-family: inherit; font-size: inherit; cursor: pointer; transition: color .2s, background .2s; user-select: none; }
.cp-cloze .cp-cloze-val { opacity: 0; transition: opacity .2s; }
.cp-cloze.is-revealed { color: var(--text); background: var(--ok-soft); border-style: solid; border-color: var(--ok); }
.cp-cloze.is-revealed .cp-cloze-val { opacity: 1; }
@media (max-width: 860px) {
  .cp-layout { grid-template-columns: 1fr; padding: 16px 12px 48px; }
  .cp-toc { position: static; max-height: none; }
  .cp-article { padding: 20px 16px; border-radius: 16px; }
}
@media print {
  .cp-progress, .cp-topbar, .cp-toc { display: none !important; }
  .cp-layout { display: block !important; padding: 0 !important; max-width: 100% !important; }
  .cp-article { border: none !important; box-shadow: none !important; padding: 0 !important; background: #FFFFFF !important; color: #000000 !important; }
  .cp-block, .cp-math-block, .cp-fig { break-inside: avoid; page-break-inside: avoid; }
  .cp-cloze { background: transparent !important; border: none !important; border-bottom: 1px solid #333 !important; color: #000000 !important; padding: 0 2px !important; }
  .cp-cloze .cp-cloze-val { opacity: 1 !important; }
  details.cp-proof > .cp-block-body { display: block !important; }
}
"""

RUNTIME_JS = r"""
(function () {
  "use strict";
  var bar = document.getElementById("cpProgress");
  window.addEventListener("scroll", function () {
    var h = document.documentElement.scrollHeight - window.innerHeight;
    var pct = h > 0 ? Math.min(100, Math.max(0, (window.scrollY / h) * 100)) : 0;
    if (bar) bar.style.width = pct.toFixed(1) + "%";
  }, { passive: true });

  // Theme toggle
  var tBtn = document.getElementById("cpThemeBtn");
  if (tBtn) {
    tBtn.addEventListener("click", function () {
      var cur = document.documentElement.getAttribute("data-theme");
      var dark = cur === "dark" || (!cur && window.matchMedia && window.matchMedia("(prefers-color-scheme: dark)").matches);
      var next = dark ? "light" : "dark";
      document.documentElement.setAttribute("data-theme", next);
      try { localStorage.setItem("yinxue_daily_theme_v1", next); } catch (_) {}
    });
  }

  // Active-recall Cloze toggle (click single + C hotkey global)
  var allRevealed = false;
  var clozeBtn = document.getElementById("cpClozeBtn");
  var clozes = Array.from(document.querySelectorAll(".cp-cloze"));
  function setAllCloze(show) {
    allRevealed = !!show;
    clozes.forEach(function (el) {
      el.classList.toggle("is-revealed", allRevealed);
      el.setAttribute("aria-expanded", String(allRevealed));
    });
    if (clozeBtn) clozeBtn.textContent = allRevealed ? "隐藏挖空 (C)" : "显示挖空 (C)";
  }
  clozes.forEach(function (el) {
    el.addEventListener("click", function () {
      var on = !el.classList.contains("is-revealed");
      el.classList.toggle("is-revealed", on);
      el.setAttribute("aria-expanded", String(on));
    });
  });
  if (clozeBtn) clozeBtn.addEventListener("click", function () { setAllCloze(!allRevealed); });
  document.addEventListener("keydown", function (ev) {
    var tag = (ev.target && ev.target.tagName || "").toUpperCase();
    if (tag === "INPUT" || tag === "TEXTAREA") return;
    if ((ev.key === "c" || ev.key === "C") && !ev.metaKey && !ev.ctrlKey && !ev.altKey) {
      ev.preventDefault();
      setAllCloze(!allRevealed);
    }
  });

  // Expand all proofs before printing so A4 print output is complete
  window.addEventListener("beforeprint", function () {
    document.querySelectorAll("details.cp-proof").forEach(function (d) { d.open = true; });
    setAllCloze(true);
  });

  // Render KaTeX offline
  if (typeof window.renderMathInElement === "function") {
    try {
      window.renderMathInElement(document.getElementById("cpArticle"), {
        delimiters: [
          { left: "$$", right: "$$", display: true },
          { left: "$", right: "$", display: false },
          { left: "\\(", right: "\\)", display: false },
          { left: "\\[", right: "\\]", display: true }
        ],
        throwOnError: false,
        strict: false
      });
    } catch (_) {}
  }
})();
"""


def build_coursepack(
    input_path: str,
    output_path: str,
    *,
    strict: bool = False,
    katex_dir: str | None = None,
    max_image_width: int = 1200,
    image_quality: int = 82,
) -> BuildStats:
    """Compiles a Markdown or PDF lecture into a zero-external-link single-file HTML bundle."""
    temp_dir_obj = None
    try:
        if input_path.lower().endswith(".pdf"):
            temp_dir_obj = tempfile.TemporaryDirectory()
            md_text = extract_pdf_to_markdown(input_path, temp_dir_obj.name)
            base_dir = temp_dir_obj.name
        else:
            with open(input_path, "r", encoding="utf-8") as fh:
                md_text = fh.read()
            base_dir = os.path.dirname(os.path.abspath(input_path))

        qc_rep = run_qc(md_text, base_dir=base_dir, source_path=os.path.basename(input_path))
        if strict and not qc_rep.passed_strict:
            raise ValueError(f"Strict QC failed with {qc_rep.error_count} error(s):\n{qc_rep.format_text()}")

        img_stats = {"count": 0, "raw": 0, "out": 0}

        def resolve_img(rel_src: str) -> str:
            if rel_src.startswith("data:"):
                return rel_src
            if rel_src.startswith(("http://", "https://")):
                return ""  # Strip external image URLs to guarantee zero external network requests
            full = os.path.normpath(os.path.join(base_dir, rel_src))
            if os.path.isfile(full):
                uri, rlen, olen = _inline_image(full, max_width=max_image_width, quality=image_quality)
                img_stats["count"] += 1
                img_stats["raw"] += rlen
                img_stats["out"] += olen
                return uri
            return ""

        rendered = render_markdown(md_text, image_resolver=resolve_img)
        katex_css, katex_js, katex_ar, has_katex = _load_offline_katex(katex_dir)

        toc_html = "".join(
            f'<a class="lvl-{item.level}" href="#{item.anchor}">{html.escape(item.title)}</a>'
            for item in rendered.toc
        )

        # Safe inline script closing escape
        def _safe_script(js: str) -> str:
            return js.replace("</script>", "<\\/script>")

        katex_style_block = f"<style>{katex_css}</style>" if has_katex else ""
        katex_js_block = (
            f"<script>{_safe_script(katex_js)}</script>\n<script>{_safe_script(katex_ar)}</script>"
            if has_katex
            else ""
        )

        doc_html = f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0, viewport-fit=cover">
<meta name="color-scheme" content="light dark">
<title>{html.escape(rendered.title)}</title>
<script>(function(){{try{{var t=localStorage.getItem("yinxue_daily_theme_v1");if(t==="light"||t==="dark")document.documentElement.setAttribute("data-theme",t);}}catch(_){{}}}})();</script>
{katex_style_block}
<style>{BASE_CSS}</style>
</head>
<body>
<div class="cp-progress" id="cpProgress" aria-hidden="true"></div>
<header class="cp-topbar">
  <div class="cp-topbar-in">
    <div class="cp-brand">{html.escape(rendered.title)}</div>
    <div class="cp-tools">
      <button type="button" class="cp-btn cp-btn-primary" id="cpClozeBtn">显示挖空 (C)</button>
      <button type="button" class="cp-btn" id="cpThemeBtn">明暗</button>
      <button type="button" class="cp-btn" onclick="window.print()">打印 A4</button>
    </div>
  </div>
</header>
<div class="cp-layout">
  <nav class="cp-toc" aria-label="目录大纲">
    <div class="cp-toc-title">目录大纲</div>
    {toc_html}
  </nav>
  <article class="cp-article" id="cpArticle">
    {rendered.body_html}
  </article>
</div>
{katex_js_block}
<script>{_safe_script(RUNTIME_JS)}</script>
</body>
</html>
"""
        out_dir = os.path.dirname(os.path.abspath(output_path))
        if out_dir:
            os.makedirs(out_dir, exist_ok=True)
        with open(output_path, "w", encoding="utf-8") as fh:
            fh.write(doc_html)

        return BuildStats(
            input_path=input_path,
            output_path=output_path,
            title=rendered.title,
            output_bytes=os.path.getsize(output_path),
            images_inlined=img_stats["count"],
            images_raw_bytes=img_stats["raw"],
            images_inlined_bytes=img_stats["out"],
            cloze_count=rendered.cloze_count,
            math_count=rendered.math_count,
            katex_inlined=has_katex,
            qc=qc_rep,
        )
    finally:
        if temp_dir_obj is not None:
            temp_dir_obj.cleanup()
