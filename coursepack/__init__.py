"""coursepack: Markdown/PDF to zero-external-link single-file interactive lecture compiler."""

from .bundler import BuildStats, build_coursepack
from .qc import QCIssue, QCReport, run_qc, slugify_heading
from .renderer import RenderResult, TocItem, render_markdown

__all__ = [
    "BuildStats",
    "QCIssue",
    "QCReport",
    "RenderResult",
    "TocItem",
    "build_coursepack",
    "render_markdown",
    "run_qc",
    "slugify_heading",
]
