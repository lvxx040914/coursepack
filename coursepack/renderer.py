"""Pure-Python Markdown + LaTeX + Teaching Block + Cloze Deletion HTML renderer."""

from __future__ import annotations

from dataclasses import dataclass
import html
import re
from typing import Callable

from .qc import slugify_heading

BLOCK_START_RE = re.compile(r"^:::\s*(theorem|proof|tip|warning)(?:\s+(.*))?$", flags=re.IGNORECASE)
HEADING_RE = re.compile(r"^(#{1,6})\s+(.*)$")
UL_RE = re.compile(r"^[-*+]\s+(.*)$")
OL_RE = re.compile(r"^\d+\.\s+(.*)$")

BLOCK_TITLES = {
    "theorem": "定理",
    "proof": "证明",
    "tip": "要点提示",
    "warning": "易错警示",
}


@dataclass(frozen=True)
class TocItem:
    level: int
    title: str
    anchor: str


@dataclass(frozen=True)
class RenderResult:
    title: str
    body_html: str
    toc: tuple[TocItem, ...]
    cloze_count: int
    math_count: int


def render_markdown(
    markdown_text: str,
    image_resolver: Callable[[str], str] | None = None,
) -> RenderResult:
    """Converts Markdown with LaTeX, teaching blocks, and Cloze deletions into safe HTML."""
    lines = (markdown_text or "").splitlines()
    toc: list[TocItem] = []
    used_anchors: dict[str, int] = {}
    doc_title = ""
    cloze_counter = [0]
    math_counter = [0]

    def next_anchor(raw_title: str) -> str:
        base = slugify_heading(raw_title)
        cnt = used_anchors.get(base, 0)
        used_anchors[base] = cnt + 1
        return base if cnt == 0 else f"{base}-{cnt + 1}"

    def render_inline(text: str) -> str:
        # Step 1: Protect math spans ($...$, $$...$$, \(...\), \[...\]) & inline code `...` from formatting
        placeholders: list[str] = []

        def stash(rendered: str) -> str:
            key = f"\x00PH{len(placeholders)}\x00"
            placeholders.append(rendered)
            return key

        # Inline code
        def _code_repl(m: re.Match) -> str:
            return stash(f"<code>{html.escape(m.group(1))}</code>")

        s = re.sub(r"`([^`]+)`", _code_repl, text)

        # Display & inline LaTeX math
        def _math_repl(m: re.Match) -> str:
            math_counter[0] += 1
            return stash(f'<span class="cp-math">{html.escape(m.group(0))}</span>')

        s = re.sub(
            r"(?<!\\)\$\$[\s\S]*?(?<!\\)\$\$|(?<!\\)\$[^$\n]+?(?<!\\)\$|\\\([\s\S]*?\\\)|\\\[[\s\S]*?\\\]",
            _math_repl,
            s,
        )

        # Escape all remaining raw HTML (eliminates XSS / raw <script>)
        s = html.escape(s)

        # Images ![alt](src)
        def _img_repl(m: re.Match) -> str:
            alt = m.group(1)
            src = html.unescape(m.group(2))
            if image_resolver:
                src = image_resolver(src)
            return stash(
                f'<figure class="cp-fig"><img src="{html.escape(src, quote=True)}" alt="{alt}" loading="lazy">'
                + (f"<figcaption>{alt}</figcaption>" if alt else "")
                + "</figure>"
            )

        s = re.sub(r"!\[([^\]]*)\]\(([^)\s]+)\)", _img_repl, s)

        # Links [label](href) (allow safe relative, anchor, http/https)
        def _link_repl(m: re.Match) -> str:
            lbl = m.group(1)
            href = html.unescape(m.group(2)).strip()
            if not href.startswith(("#", "/", "./", "../", "http://", "https://")):
                href = "#"
            return stash(f'<a href="{html.escape(href, quote=True)}">{lbl}</a>')

        s = re.sub(r"\[([^\]]+)\]\(([^)\s]+)\)", _link_repl, s)

        # Cloze deletion: {{c1::answer}} or ==answer==
        def _cloze_repl(m: re.Match) -> str:
            cloze_counter[0] += 1
            inner = m.group(1)
            return stash(
                f'<button type="button" class="cp-cloze" data-cloze-id="{cloze_counter[0]}" '
                f'aria-expanded="false" title="点击显示/隐藏（或按 C 键切换全部）">'
                f'<span class="cp-cloze-val">{inner}</span></button>'
            )

        s = re.sub(r"\{\{c\d+::([\s\S]+?)\}\}", _cloze_repl, s)
        s = re.sub(r"==([^=\n]+?)==", _cloze_repl, s)

        # Bold & italic
        s = re.sub(r"\*\*([^*]+)\*\*", r"<strong>\1</strong>", s)
        s = re.sub(r"\*([^*\n]+)\*", r"<em>\1</em>", s)

        # Restore placeholders (recursively in case cloze wrapped math!)
        for _ in range(3):
            if "\x00PH" not in s:
                break
            s = re.sub(r"\x00PH(\d+)\x00", lambda m: placeholders[int(m.group(1))], s)
        return s

    out: list[str] = []
    i = 0
    n = len(lines)

    while i < n:
        line = lines[i]
        stripped = line.strip()

        if not stripped:
            i += 1
            continue

        # 1. Fenced code block
        if stripped.startswith("```"):
            lang = html.escape(stripped[3:].strip())
            code_lines: list[str] = []
            i += 1
            while i < n and not lines[i].strip().startswith("```"):
                code_lines.append(lines[i])
                i += 1
            i += 1
            out.append(f'<pre class="cp-code"><code class="lang-{lang}">{html.escape(chr(10).join(code_lines))}</code></pre>')
            continue

        # 2. Display math block $$ ... $$
        if stripped.startswith("$$"):
            math_counter[0] += 1
            if stripped.endswith("$$") and len(stripped) > 4:
                out.append(f'<div class="cp-math-block">{html.escape(stripped)}</div>')
                i += 1
                continue
            m_lines = [line]
            i += 1
            while i < n:
                m_lines.append(lines[i])
                if lines[i].strip().endswith("$$"):
                    i += 1
                    break
                i += 1
            out.append(f'<div class="cp-math-block">{html.escape(chr(10).join(m_lines))}</div>')
            continue

        # 3. Teaching block :::theorem / :::proof / :::tip / :::warning
        bm = BLOCK_START_RE.match(stripped)
        if bm:
            btype = bm.group(1).lower()
            btitle = (bm.group(2) or "").strip() or BLOCK_TITLES.get(btype, btype.title())
            inner_lines: list[str] = []
            i += 1
            while i < n and lines[i].strip() != ":::":
                inner_lines.append(lines[i])
                i += 1
            i += 1
            inner_res = render_markdown("\n".join(inner_lines), image_resolver=image_resolver)
            cloze_counter[0] += inner_res.cloze_count
            math_counter[0] += inner_res.math_count
            if btype == "proof":
                out.append(
                    f'<details class="cp-block cp-proof"><summary class="cp-block-title">{html.escape(btitle)}</summary>'
                    f'<div class="cp-block-body">{inner_res.body_html}</div></details>'
                )
            else:
                out.append(
                    f'<section class="cp-block cp-{btype}"><div class="cp-block-title">{html.escape(btitle)}</div>'
                    f'<div class="cp-block-body">{inner_res.body_html}</div></section>'
                )
            continue

        # 4. Heading
        hm = HEADING_RE.match(stripped)
        if hm:
            lvl = len(hm.group(1))
            raw_t = hm.group(2).strip()
            if lvl == 1 and not doc_title:
                doc_title = raw_t
            anchor = next_anchor(raw_t)
            if lvl <= 3:
                toc.append(TocItem(level=lvl, title=raw_t, anchor=anchor))
            out.append(f'<h{lvl} id="{anchor}">{render_inline(raw_t)}</h{lvl}>')
            i += 1
            continue

        # 5. Horizontal rule
        if stripped in ("---", "***", "___"):
            out.append("<hr>")
            i += 1
            continue

        # 6. Markdown Table
        if stripped.startswith("|") and stripped.endswith("|") and i + 1 < n and re.match(r"^\|[\s:\-|]+\|$", lines[i + 1].strip()):
            headers = [c.strip() for c in stripped.strip("|").split("|")]
            i += 2
            rows: list[list[str]] = []
            while i < n and lines[i].strip().startswith("|") and lines[i].strip().endswith("|"):
                rows.append([c.strip() for c in lines[i].strip().strip("|").split("|")])
                i += 1
            th_html = "".join(f"<th>{render_inline(c)}</th>" for c in headers)
            tb_html = "".join(
                "<tr>" + "".join(f"<td>{render_inline(c)}</td>" for c in r) + "</tr>"
                for r in rows
            )
            out.append(f'<div class="cp-table-wrap"><table><thead><tr>{th_html}</tr></thead><tbody>{tb_html}</tbody></table></div>')
            continue

        # 7. Blockquote
        if stripped.startswith(">"):
            q_lines: list[str] = []
            while i < n and lines[i].strip().startswith(">"):
                q_lines.append(lines[i].strip()[1:].strip())
                i += 1
            out.append(f"<blockquote>{render_inline(' '.join(q_lines))}</blockquote>")
            continue

        # 8. Unordered list
        if UL_RE.match(stripped):
            items: list[str] = []
            while i < n and UL_RE.match(lines[i].strip()):
                items.append(f"<li>{render_inline(UL_RE.match(lines[i].strip()).group(1))}</li>")  # type: ignore[union-attr]
                i += 1
            out.append("<ul>" + "".join(items) + "</ul>")
            continue

        # 9. Ordered list
        if OL_RE.match(stripped):
            items = []
            while i < n and OL_RE.match(lines[i].strip()):
                items.append(f"<li>{render_inline(OL_RE.match(lines[i].strip()).group(1))}</li>")  # type: ignore[union-attr]
                i += 1
            out.append("<ol>" + "".join(items) + "</ol>")
            continue

        # 10. Paragraph
        p_lines: list[str] = []
        while i < n:
            cur = lines[i].strip()
            if (
                not cur
                or cur.startswith(("```", "$$", ":::", "#", ">", "|"))
                or cur in ("---", "***", "___")
                or UL_RE.match(cur)
                or OL_RE.match(cur)
            ):
                break
            p_lines.append(cur)
            i += 1
        out.append(f"<p>{render_inline(' '.join(p_lines))}</p>")

    return RenderResult(
        title=doc_title or "Interactive Lecture",
        body_html="\n".join(out),
        toc=tuple(toc),
        cloze_count=cloze_counter[0],
        math_count=math_counter[0],
    )
