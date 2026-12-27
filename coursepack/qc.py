"""Pre-compile academic quality checker (QC) for Markdown courseware."""

from __future__ import annotations

from dataclasses import dataclass
import os
import re
from typing import Any

HEADING_RE = re.compile(r"^(#{1,6})\s*(.*)$")
IMAGE_RE = re.compile(r"!\[([^\]]*)\]\(([^)\s]+)(?:\s+\"[^\"]*\")?\)")
DANGEROUS_HTML_RE = re.compile(
    r"<\s*(script|iframe|object|embed|form)\b|on[a-z]+\s*=\s*['\"]",
    flags=re.IGNORECASE,
)


@dataclass(frozen=True)
class QCIssue:
    line_no: int
    code: str
    severity: str  # "error" | "warning"
    message: str

    def to_dict(self) -> dict[str, Any]:
        return {
            "line_no": self.line_no,
            "code": self.code,
            "severity": self.severity,
            "message": self.message,
        }


@dataclass(frozen=True)
class QCReport:
    source_path: str
    issues: tuple[QCIssue, ...]

    @property
    def error_count(self) -> int:
        return sum(1 for i in self.issues if i.severity == "error")

    @property
    def warning_count(self) -> int:
        return sum(1 for i in self.issues if i.severity == "warning")

    @property
    def passed_strict(self) -> bool:
        return self.error_count == 0

    def to_dict(self) -> dict[str, Any]:
        return {
            "source_path": self.source_path,
            "passed_strict": self.passed_strict,
            "error_count": self.error_count,
            "warning_count": self.warning_count,
            "issues": [i.to_dict() for i in self.issues],
        }

    def format_text(self) -> str:
        if not self.issues:
            return f"QC PASS: 0 errors, 0 warnings ({self.source_path})"
        lines = [
            f"QC REPORT ({self.source_path}): {self.error_count} error(s), {self.warning_count} warning(s)"
        ]
        for iss in self.issues:
            lines.append(f"  L{iss.line_no:03d} [{iss.severity.upper():7s}] {iss.code}: {iss.message}")
        return "\n".join(lines)


def slugify_heading(title: str) -> str:
    clean = re.sub(r"[^\w\u4e00-\u9fff\- ]+", "", title.strip().lower())
    clean = re.sub(r"\s+", "-", clean).strip("-")
    return clean or "section"


def run_qc(markdown_text: str, base_dir: str = ".", source_path: str = "<memory>") -> QCReport:
    """Runs academic quality checks on Markdown text and returns line-accurate QCReport."""
    issues: list[QCIssue] = []
    lines = (markdown_text or "").splitlines()

    in_code_fence = False
    in_display_math = False
    display_math_start = 0
    seen_anchors: dict[str, int] = {}
    table_expected_cols: int | None = None

    for idx, line in enumerate(lines, start=1):
        stripped = line.strip()

        # Fenced code toggle
        if stripped.startswith("```"):
            in_code_fence = not in_code_fence
            table_expected_cols = None
            continue
        if in_code_fence:
            continue

        # 1. Suspicious raw HTML / script tags
        if DANGEROUS_HTML_RE.search(line):
            issues.append(QCIssue(idx, "SUSPICIOUS_HTML", "error", "检测到可疑内联 HTML/脚本标签或事件处理器"))

        # 2. Display math $$ tracking
        dd_count = len(re.findall(r"(?<!\\)\$\$", line))
        if dd_count % 2 == 1:
            if not in_display_math:
                in_display_math = True
                display_math_start = idx
            else:
                in_display_math = False
                display_math_start = 0

        # 3. Inline single-$ parity (only when not inside multi-line $$ block)
        if not in_display_math:
            # Strip inline code spans and $$...$$ pairs first
            no_code = re.sub(r"`[^`]*`", "", line)
            no_dd = re.sub(r"(?<!\\)\$\$[\s\S]*?(?<!\\)\$\$", "", no_code)
            single_dollars = re.findall(r"(?<!\\)\$", no_dd)
            if len(single_dollars) % 2 == 1:
                issues.append(QCIssue(idx, "UNCLOSED_INLINE_MATH", "error", "行内数学定界符 '$' 未闭合"))

        # 4. Unpaired \left / \right on single line (outside multi-line math blocks, check per-line; inside blocks accumulate)
        if not in_display_math:
            n_left = len(re.findall(r"\\left\b", line))
            n_right = len(re.findall(r"\\right\b", line))
            if n_left != n_right:
                issues.append(
                    QCIssue(idx, "UNPAIRED_LEFT_RIGHT", "error", f"\\left ({n_left}) 与 \\right ({n_right}) 数量不配对")
                )

        # 5. Headings: empty heading or duplicate anchor
        hm = HEADING_RE.match(stripped)
        if hm and not in_display_math:
            title = hm.group(2).strip()
            if not title:
                issues.append(QCIssue(idx, "EMPTY_HEADING", "error", "存在空标题"))
            else:
                slug = slugify_heading(title)
                if slug in seen_anchors:
                    issues.append(
                        QCIssue(idx, "DUPLICATE_ANCHOR", "warning", f"标题锚点 '{slug}' 与第 {seen_anchors[slug]} 行重复")
                    )
                else:
                    seen_anchors[slug] = idx

        # 6. Local image link integrity
        for m in IMAGE_RE.finditer(line):
            target = m.group(2).strip()
            if target.startswith(("http://", "https://")):
                issues.append(
                    QCIssue(idx, "EXTERNAL_IMAGE_URL", "warning", f"外链图片 '{target}' 将破坏零外链离线保证")
                )
            elif not target.startswith("data:"):
                resolved = os.path.normpath(os.path.join(base_dir, target))
                if not os.path.isfile(resolved):
                    issues.append(QCIssue(idx, "BROKEN_IMAGE", "error", f"本地图片路径不存在：{target}"))

        # 7. Markdown table column consistency
        if stripped.startswith("|") and stripped.endswith("|") and stripped.count("|") >= 2:
            cols = len([c for c in stripped.strip("|").split("|")])
            if table_expected_cols is None:
                table_expected_cols = cols
            elif cols != table_expected_cols:
                issues.append(
                    QCIssue(
                        idx,
                        "TABLE_COLUMN_MISMATCH",
                        "warning",
                        f"表格列数异常：期望 {table_expected_cols} 列，实际 {cols} 列",
                    )
                )
        else:
            table_expected_cols = None

    if in_display_math:
        issues.append(
            QCIssue(display_math_start, "UNCLOSED_DISPLAY_MATH", "error", "块级数学定界符 '$$' 未闭合")
        )

    # Whole-document \left / \right balance check (catches multi-line $$ imbalances)
    body_no_code = re.sub(r"```[\s\S]*?```", "", markdown_text or "")
    tot_left = len(re.findall(r"\\left\b", body_no_code))
    tot_right = len(re.findall(r"\\right\b", body_no_code))
    if tot_left != tot_right and not any(i.code == "UNPAIRED_LEFT_RIGHT" for i in issues):
        issues.append(
            QCIssue(1, "UNPAIRED_LEFT_RIGHT", "error", f"全文 \\left ({tot_left}) 与 \\right ({tot_right}) 不配对")
        )

    return QCReport(source_path=source_path, issues=tuple(issues))
