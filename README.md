# coursepack

**Markdown / PDF → Zero-External-Link Single-File Interactive Lecture Compiler** — pure-Python core with pre-compile academic QC, offline KaTeX & image Base64 bundling, active-recall Cloze deletion, collapsible proofs, and A4 print optimization.

## Key Features

1. **Pre-Compile Academic QC (`coursepack/qc.py`)**
   - Detects unpaired `\left`/`\right`, unclosed inline `$` or display `$$`, broken relative image paths, empty headings, duplicate heading anchors, abnormal table column counts, and suspicious inline `<script>` / event-handler HTML tags.
   - Emits line-accurate text or JSON reports; `--strict` blocks compilation if any error exists.
2. **Zero-External-Link Single-File Bundling (`coursepack/bundler.py`)**
   - Automatically resizes/compresses local images (PNG/JPG/WebP/SVG) via optional Pillow and inlines them as Base64 Data URIs.
   - Inlines offline KaTeX CSS, JS, `auto-render`, and WOFF2 fonts directly into the single `.html` artifact — opening via `file://` issues **0 external network requests**.
   - Optional local PDF ingestion (`coursepack/pdf_ingest.py`) via PyMuPDF (`pymupdf`) with zero external APIs or paid OCR.
3. **Interactive Learning & Print Craft (`coursepack/renderer.py`)**
   - Sticky Table of Contents + top reading progress bar + Light/Dark theme switcher.
   - **Active-Recall Cloze Deletion**: `==key term==` and `{{c1::key term}}` render as click-to-reveal pills with global **`C` key** toggle.
   - Semantic teaching blocks: `:::theorem`, collapsible `:::proof` (`<details>`), `:::tip`, `:::warning`.
   - **A4 `@media print`**: automatically expands all collapsed proofs and cloze answers, hides navigation chrome, and avoids mid-block page breaks (`break-inside: avoid`).

## Verification Metrics

- **38 / 38 `pytest` cases passing** (`1.98 s`): covers all QC rules, Cloze/block rendering, XSS escaping, Pillow image resizing/inlining, offline KaTeX WOFF2 font inlining, zero external URL assertions, deterministic builds, CLI, and local PDF ingestion.

## Quickstart

```bash
pip install -e ".[images,pdf]"
pytest -v

# Run pre-compile QC only
coursepack check examples/calculus_linalg_notes.md --strict --json

# Build zero-external-link single-file HTML lecture
coursepack build examples/calculus_linalg_notes.md \
  -o dist/sample_lecture.html \
  --qc-report dist/sample_lecture.qc.json \
  --katex-dir /path/to/local/katex \
  --strict
```

## License

MIT
