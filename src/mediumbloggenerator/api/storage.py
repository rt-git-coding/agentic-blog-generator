"""Saving generated articles."""

from __future__ import annotations

from pathlib import Path

from mediumbloggenerator.api.settings import OUTPUTS_DIR


def save_final_markdown(
    run_id: str,
    markdown: str,
) -> Path:
    """
    Save a predictable copy of the generated Markdown.

    This does not change backend.py. The backend can continue
    saving its original title-based Markdown file.
    """

    run_directory = OUTPUTS_DIR / run_id
    run_directory.mkdir(
        parents=True,
        exist_ok=True,
    )

    output_file = run_directory / "blog.md"

    output_file.write_text(
        markdown,
        encoding="utf-8",
    )

    return output_file
