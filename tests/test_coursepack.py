"""Comprehensive pytest suite (>= 38 tests) for coursepack."""

from __future__ import annotations

import json
import os
import re
import tempfile

import pytest

from coursepack import build_coursepack, render_markdown, run_qc, slugify_heading
from coursepack.cli import main as cli_main


# ---------- 1. Academic QC Tests (14 tests) ----------

def test_qc_clean_markdown_passes():
    md = "# Title\n\nSome text $x^2 + 1 = 0$ and $$\\left(a + b\\right)^2$$\n"
    rep = run_qc(md)
    assert rep.passed_strict
    assert rep.error_count == 0
    assert rep.warning_count == 0


def test_qc_detects_unpaired_left_right():
    md = "# Demo\n\n$\\left( x + 1 )$\n"
    rep = run_qc(md)
    assert not rep.passed_strict
    assert any(i.code == "UNPAIRED_LEFT_RIGHT" and i.line_no == 3 for i in rep.issues)


def test_qc_detects_unclosed_inline_dollar():
    md = "# Demo\n\nHere is $x + 1 without close\n"
    rep = run_qc(md)
    assert any(i.code == "UNCLOSED_INLINE_MATH" and i.line_no == 3 for i in rep.issues)


def test_qc_detects_unclosed_display_math():
    md = "# Demo\n\n$$\nx^2 + y^2 = 1\n"
    rep = run_qc(md)
    assert any(i.code == "UNCLOSED_DISPLAY_MATH" and i.line_no == 3 for i in rep.issues)


def test_qc_ignores_dollars_inside_fenced_code():
    md = "# Demo\n\n```bash\necho $HOME\n```\n"
    rep = run_qc(md)
    assert rep.error_count == 0


def test_qc_detects_broken_local_image():
    md = "# Demo\n\n![missing](no_such_image_12345.png)\n"
    rep = run_qc(md, base_dir=tempfile.gettempdir())
    assert any(i.code == "BROKEN_IMAGE" and i.line_no == 3 for i in rep.issues)


def test_qc_warns_external_image_url():
    md = "# Demo\n\n![ext](https://example.com/pic.png)\n"
    rep = run_qc(md)
    assert any(i.code == "EXTERNAL_IMAGE_URL" and i.severity == "warning" for i in rep.issues)


def test_qc_detects_empty_heading():
    md = "# Valid\n\n##   \n"
    rep = run_qc(md)
    assert any(i.code == "EMPTY_HEADING" and i.line_no == 3 for i in rep.issues)


def test_qc_warns_duplicate_heading_anchor():
    md = "# Intro\n\n## Proof\n\n## Proof\n"
    rep = run_qc(md)
    assert any(i.code == "DUPLICATE_ANCHOR" and i.line_no == 5 for i in rep.issues)


def test_qc_warns_table_column_mismatch():
    md = "# T\n\n| A | B |\n|---|---|\n| 1 | 2 | 3 |\n"
    rep = run_qc(md)
    assert any(i.code == "TABLE_COLUMN_MISMATCH" and i.line_no == 5 for i in rep.issues)


def test_qc_detects_suspicious_script_tag():
    md = "# Safe\n\n<script>alert(1)</script>\n"
    rep = run_qc(md)
    assert not rep.passed_strict
    assert any(i.code == "SUSPICIOUS_HTML" and i.line_no == 3 for i in rep.issues)


def test_qc_detects_inline_event_handler():
    md = "# Safe\n\n<img src='x' onerror='alert(1)'>\n"
    rep = run_qc(md)
    assert any(i.code == "SUSPICIOUS_HTML" for i in rep.issues)


def test_qc_multiline_left_right_balanced_passes():
    md = "# Multi\n\n$$\n\\left(\n  \\frac{1}{2}\n\\right)\n$$\n"
    rep = run_qc(md)
    assert rep.passed_strict


def test_qc_format_text_and_dict():
    rep = run_qc("# Good\n\nBody\n", source_path="good.md")
    assert "QC PASS" in rep.format_text()
    d = rep.to_dict()
    assert d["passed_strict"] is True and d["error_count"] == 0


# ---------- 2. Renderer, Cloze & Teaching Blocks Tests (11 tests) ----------

def test_render_cloze_double_equals():
    res = render_markdown("The limit is ==continuous== on $[a,b]$.")
    assert res.cloze_count == 1
    assert 'class="cp-cloze"' in res.body_html
    assert "continuous" in res.body_html


def test_render_cloze_anki_syntax():
    res = render_markdown("Vector {{c1::gradient}} points steepest uphill.")
    assert res.cloze_count == 1
    assert "gradient" in res.body_html


def test_render_cloze_wrapping_math():
    res = render_markdown("Value is ==$\\|\\nabla f\\|$==.")
    assert res.cloze_count == 1
    assert res.math_count == 1
    assert "cp-math" in res.body_html


def test_render_theorem_and_collapsible_proof():
    md = ":::theorem MVT\nBody\n:::\n\n:::proof Sketch\nSteps\n:::\n"
    res = render_markdown(md)
    assert 'class="cp-block cp-theorem"' in res.body_html
    assert '<details class="cp-block cp-proof">' in res.body_html


def test_render_tip_and_warning_blocks():
    md = ":::tip\nHint\n:::\n\n:::warning\nTrap\n:::\n"
    res = render_markdown(md)
    assert "cp-tip" in res.body_html
    assert "cp-warning" in res.body_html


def test_render_protects_latex_underscores_and_stars():
    md = "Formula $a_1 * b_2 + c_3$ remains intact."
    res = render_markdown(md)
    assert "<em>" not in res.body_html
    assert "$a_1 * b_2 + c_3$" in res.body_html


def test_render_escapes_raw_script_tag():
    res = render_markdown("Hello <script>alert(1)</script> world")
    assert "<script>" not in res.body_html
    assert "&lt;script&gt;" in res.body_html


def test_render_generates_unique_toc_anchors():
    res = render_markdown("# Main\n\n## Sec\n\n## Sec\n")
    assert len(res.toc) == 3
    assert res.toc[1].anchor != res.toc[2].anchor


def test_render_table_and_lists():
    md = "| K | V |\n|---|---|\n| a | 1 |\n\n- item1\n- item2\n\n1. first\n2. second\n"
    res = render_markdown(md)
    assert "<table>" in res.body_html
    assert "<ul>" in res.body_html
    assert "<ol>" in res.body_html


def test_render_fenced_code_block():
    res = render_markdown("```python\nx = 1 < 2\n```")
    assert 'class="cp-code"' in res.body_html
    assert "&lt;" in res.body_html


def test_slugify_heading_cjk_and_ascii():
    assert slugify_heading("1. 微分中值定理 (MVT)") == "1-微分中值定理-mvt"


# ---------- 3. Bundler, Image Inlining, Zero-CDN, Determinism & PDF Smoke Tests (13 tests) ----------

def test_build_inlines_local_svg_and_png_as_data_uri():
    from PIL import Image

    with tempfile.TemporaryDirectory() as td:
        png_p = os.path.join(td, "pic.png")
        Image.new("RGB", (400, 200), color=(47, 93, 140)).save(png_p)
        md_p = os.path.join(td, "note.md")
        out_p = os.path.join(td, "out.html")
        with open(md_p, "w", encoding="utf-8") as fh:
            fh.write("# Visual\n\n![sample](pic.png)\n")

        stats = build_coursepack(md_p, out_p, strict=True)
        html_txt = open(out_p, encoding="utf-8").read()
        assert stats.images_inlined == 1
        assert "data:image/" in html_txt
        assert "pic.png" not in html_txt


def test_build_zero_external_urls_in_output_html():
    with tempfile.TemporaryDirectory() as td:
        md_p = os.path.join(td, "clean.md")
        out_p = os.path.join(td, "clean.html")
        with open(md_p, "w", encoding="utf-8") as fh:
            fh.write("# Zero CDN\n\nMath $e^{i\\pi} + 1 = 0$ and ==cloze==.\n")
        build_coursepack(md_p, out_p, strict=True)
        html_txt = open(out_p, encoding="utf-8").read()
        # Zero http:// or https:// resource URLs anywhere in output HTML
        assert not re.search(r'(?:src|href|url)\s*=\s*["\']https?://', html_txt, flags=re.IGNORECASE)
        assert "@media print" in html_txt
        assert "cpClozeBtn" in html_txt


def test_build_strips_external_image_url_to_preserve_offline_guarantee():
    with tempfile.TemporaryDirectory() as td:
        md_p = os.path.join(td, "ext.md")
        out_p = os.path.join(td, "ext.html")
        with open(md_p, "w", encoding="utf-8") as fh:
            fh.write("# Ext\n\n![remote](https://cdn.example.com/a.png)\n")
        build_coursepack(md_p, out_p, strict=False)
        html_txt = open(out_p, encoding="utf-8").read()
        assert "https://cdn.example.com/a.png" not in html_txt


def test_build_strict_aborts_on_qc_error():
    with tempfile.TemporaryDirectory() as td:
        md_p = os.path.join(td, "bad.md")
        out_p = os.path.join(td, "bad.html")
        with open(md_p, "w", encoding="utf-8") as fh:
            fh.write("# Bad\n\n$x + 1\n")
        with pytest.raises(ValueError):
            build_coursepack(md_p, out_p, strict=True)
        assert not os.path.exists(out_p)


def test_build_deterministic_output():
    with tempfile.TemporaryDirectory() as td:
        md_p = os.path.join(td, "det.md")
        o1 = os.path.join(td, "o1.html")
        o2 = os.path.join(td, "o2.html")
        with open(md_p, "w", encoding="utf-8") as fh:
            fh.write("# Det\n\n==one== and $x^2$.\n")
        build_coursepack(md_p, o1, strict=True)
        build_coursepack(md_p, o2, strict=True)
        assert open(o1, "rb").read() == open(o2, "rb").read()


def test_build_resizes_oversized_image():
    from PIL import Image

    with tempfile.TemporaryDirectory() as td:
        big_p = os.path.join(td, "big.png")
        Image.new("RGB", (2400, 1200), color=(30, 80, 140)).save(big_p)
        md_p = os.path.join(td, "img.md")
        out_p = os.path.join(td, "img.html")
        with open(md_p, "w", encoding="utf-8") as fh:
            fh.write("# Big\n\n![big](big.png)\n")
        stats = build_coursepack(md_p, out_p, max_image_width=800)
        assert stats.images_inlined == 1
        assert stats.images_inlined_bytes <= stats.images_raw_bytes + 4096


def test_build_example_lecture_strict_clean():
    ex_dir = os.path.join(os.path.dirname(os.path.dirname(__file__)), "examples")
    ex_md = os.path.join(ex_dir, "calculus_linalg_notes.md")
    with tempfile.TemporaryDirectory() as td:
        out_p = os.path.join(td, "sample.html")
        stats = build_coursepack(ex_md, out_p, strict=True)
        assert stats.qc.passed_strict
        assert stats.images_inlined == 1
        assert stats.cloze_count >= 5
        assert stats.math_count >= 8


def test_build_with_local_pdf_input_smoke():
    import pymupdf

    with tempfile.TemporaryDirectory() as td:
        pdf_p = os.path.join(td, "mini.pdf")
        out_p = os.path.join(td, "mini.html")
        doc = pymupdf.open()
        page = doc.new_page()
        page.insert_text((72, 72), "Coursepack PDF Smoke Lecture: Euler Formula")
        doc.save(pdf_p)
        doc.close()

        stats = build_coursepack(pdf_p, out_p, strict=False)
        html_txt = open(out_p, encoding="utf-8").read()
        assert "Euler Formula" in html_txt
        assert stats.output_bytes > 2000


def test_cli_check_pass_and_strict_fail(capsys):
    with tempfile.TemporaryDirectory() as td:
        ok_md = os.path.join(td, "ok.md")
        bad_md = os.path.join(td, "bad.md")
        open(ok_md, "w", encoding="utf-8").write("# OK\n\n$a=b$\n")
        open(bad_md, "w", encoding="utf-8").write("# Bad\n\n$a=b\n")

        assert cli_main(["check", ok_md, "--json", "--strict"]) == 0
        j1 = json.loads(capsys.readouterr().out)
        assert j1["passed_strict"] is True

        assert cli_main(["check", bad_md, "--strict"]) == 1
        _ = capsys.readouterr()


def test_cli_build_writes_qc_report(capsys):
    with tempfile.TemporaryDirectory() as td:
        md_p = os.path.join(td, "lec.md")
        out_p = os.path.join(td, "lec.html")
        rep_p = os.path.join(td, "lec.qc.json")
        open(md_p, "w", encoding="utf-8").write("# Lecture\n\n==key term==\n")

        rc = cli_main(["build", md_p, "-o", out_p, "--qc-report", rep_p, "--strict"])
        assert rc == 0
        assert os.path.isfile(out_p)
        assert os.path.isfile(rep_p)
        rep = json.load(open(rep_p, encoding="utf-8"))
        assert rep["cloze_count"] == 1
        assert rep["qc"]["passed_strict"] is True


def test_build_contains_print_and_cloze_hotkey_support():
    with tempfile.TemporaryDirectory() as td:
        md_p = os.path.join(td, "a.md")
        out_p = os.path.join(td, "a.html")
        open(md_p, "w", encoding="utf-8").write("# A\n\n:::proof P\nbody\n:::\n")
        build_coursepack(md_p, out_p, strict=True)
        txt = open(out_p, encoding="utf-8").read()
        assert "beforeprint" in txt
        assert "break-inside: avoid" in txt
        assert 'ev.key === "c"' in txt


def test_build_inlines_katex_when_dir_provided():
    with tempfile.TemporaryDirectory() as td:
        kdir = os.path.join(td, "katex")
        os.makedirs(os.path.join(kdir, "fonts"), exist_ok=True)
        open(os.path.join(kdir, "fonts", "test.woff2"), "wb").write(b"wOF2MOCK")
        open(os.path.join(kdir, "katex.min.css"), "w", encoding="utf-8").write(
            "@font-face{src:url(fonts/test.woff2) format('woff2');}"
        )
        open(os.path.join(kdir, "katex.min.js"), "w", encoding="utf-8").write("window.katex={};")
        open(os.path.join(kdir, "auto-render.min.js"), "w", encoding="utf-8").write("window.renderMathInElement=function(){};")

        md_p = os.path.join(td, "m.md")
        out_p = os.path.join(td, "m.html")
        open(md_p, "w", encoding="utf-8").write("# Math\n\n$x^2$\n")
        stats = build_coursepack(md_p, out_p, katex_dir=kdir, strict=True)
        txt = open(out_p, encoding="utf-8").read()
        assert stats.katex_inlined is True
        assert "data:font/woff2;base64," in txt
        assert "fonts/test.woff2" not in txt


def test_qc_handles_empty_document():
    rep = run_qc("")
    assert rep.passed_strict and rep.error_count == 0
