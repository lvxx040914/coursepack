"""Optional local PDF to Markdown source extractor powered by PyMuPDF (zero external APIs)."""

from __future__ import annotations

import os


def extract_pdf_to_markdown(pdf_path: str, assets_dir: str) -> str:
    """Extracts text and embedded images from a local PDF into Markdown."""
    try:
        import pymupdf  # type: ignore
    except ImportError:
        try:
            import fitz as pymupdf  # type: ignore
        except ImportError as exc:
            raise RuntimeError("PyMuPDF (pymupdf) is required for PDF input. Install with `pip install pymupdf`.") from exc

    os.makedirs(assets_dir, exist_ok=True)
    doc = pymupdf.open(pdf_path)
    title = os.path.splitext(os.path.basename(pdf_path))[0]
    md_parts = [f"# {title}\n"]

    try:
        for page_idx, page in enumerate(doc, start=1):
            md_parts.append(f"\n## 第 {page_idx} 页\n")
            text = (page.get_text("text") or "").strip()
            if text:
                md_parts.append(text + "\n")

            for img_idx, img_info in enumerate(page.get_images(full=True), start=1):
                xref = img_info[0]
                try:
                    pix = doc.extract_image(xref)
                    ext = pix.get("ext", "png")
                    fname = f"p{page_idx:02d}_img{img_idx:02d}.{ext}"
                    out_p = os.path.join(assets_dir, fname)
                    with open(out_p, "wb") as fh:
                        fh.write(pix["image"])
                    md_parts.append(f"\n![第 {page_idx} 页图 {img_idx}]({fname})\n")
                except Exception:
                    continue
    finally:
        doc.close()

    return "\n".join(md_parts)
