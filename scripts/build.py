#!/usr/bin/env python3
"""Build a static GitHub Pages site from a profile README.md repository."""

from __future__ import annotations

import argparse
import html
import re
import shutil
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

SAFE_LINK_SCHEMES = {"http", "https", "mailto"}
SAFE_IMAGE_SCHEMES = {"http", "https"}

INLINE_CODE_RE = re.compile(r"`([^`]+)`")
LINKED_IMAGE_RE = re.compile(r"\[!\[([^\]]*)\]\(([^)\s]+)\)\]\(([^)\s]+)\)")
IMAGE_RE = re.compile(r"!\[([^\]]*)\]\(([^)\s]+)\)")
LINK_RE = re.compile(r"\[([^\]]+)\]\(([^)\s]+)\)")
BOLD_RE = re.compile(r"\*\*([^*]+?)\*\*")
ITALIC_RE = re.compile(r"(?<!\*)\*([^*]+?)\*(?!\*)")
HEADING_RE = re.compile(r"^(#{1,4})\s+(.+?)\s*$")
LIST_ITEM_RE = re.compile(r"^([ \t]*)[-*]\s+(.*)$")
FENCE_RE = re.compile(r"^```")
HR_RE = re.compile(r"^-{3,}\s*$")
ONLY_LINKED_IMAGES_RE = re.compile(r"^(?:\[!\[[^\]]*\]\([^)\s]+\)\]\([^)\s]+\)\s*)+$")

ASSET_DIRS = ("certificates", "assets", "images")


def _is_safe_url(raw_url: str, allowed_schemes: set[str]) -> bool:
    cleaned = "".join(ch for ch in raw_url.strip() if ord(ch) >= 32)
    if not cleaned:
        return False
    parsed = urlsplit(cleaned)
    if parsed.scheme:
        return parsed.scheme.lower() in allowed_schemes
    if cleaned.startswith("//"):
        return False
    return True


def _is_external_url(raw_url: str) -> bool:
    parsed = urlsplit(raw_url.strip())
    return parsed.scheme.lower() in {"http", "https"}


def _slugify(text: str, used: set[str]) -> str:
    base = re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-") or "section"
    slug = base
    counter = 2
    while slug in used:
        slug = f"{base}-{counter}"
        counter += 1
    used.add(slug)
    return slug


def _strip_markdown(text: str) -> str:
    text = LINKED_IMAGE_RE.sub(lambda m: m.group(1), text)
    text = IMAGE_RE.sub(lambda m: m.group(1), text)
    text = LINK_RE.sub(lambda m: m.group(1), text)
    text = INLINE_CODE_RE.sub(lambda m: m.group(1), text)
    text = BOLD_RE.sub(lambda m: m.group(1), text)
    text = ITALIC_RE.sub(lambda m: m.group(1), text)
    return " ".join(text.split())


def _truncate_description(text: str, limit: int = 160) -> str:
    normalized = " ".join(text.split())
    if len(normalized) <= limit:
        return normalized
    truncated = normalized[: limit - 3].rsplit(" ", 1)[0].rstrip(",;:")
    return f"{truncated}..."


def _format_emphasis(escaped_text: str) -> str:
    formatted = BOLD_RE.sub(r"<strong>\1</strong>", escaped_text)
    return ITALIC_RE.sub(r"<em>\1</em>", formatted)


def render_inline(text: str) -> str:
    placeholders: list[str] = []

    def store(value: str) -> str:
        token = f"\x00P{len(placeholders)}\x00"
        placeholders.append(value)
        return token

    def replace_code(match: re.Match[str]) -> str:
        return store(f"<code>{html.escape(match.group(1))}</code>")

    def replace_linked_image(match: re.Match[str]) -> str:
        alt, img_url, href = match.group(1), match.group(2), match.group(3)
        if not _is_safe_url(img_url, SAFE_IMAGE_SCHEMES) or not _is_safe_url(
            href, SAFE_LINK_SCHEMES
        ):
            return html.escape(match.group(0))
        img_tag = (
            f'<img src="{html.escape(img_url, quote=True)}" '
            f'alt="{html.escape(alt, quote=True)}" loading="lazy">'
        )
        href_attr = html.escape(href, quote=True)
        if _is_external_url(href):
            return store(
                f'<a href="{href_attr}" target="_blank" '
                f'rel="noopener noreferrer">{img_tag}</a>'
            )
        return store(f'<a href="{href_attr}">{img_tag}</a>')

    def replace_image(match: re.Match[str]) -> str:
        alt, img_url = match.group(1), match.group(2)
        if not _is_safe_url(img_url, SAFE_IMAGE_SCHEMES):
            return html.escape(match.group(0))
        return store(
            f'<img src="{html.escape(img_url, quote=True)}" '
            f'alt="{html.escape(alt, quote=True)}" loading="lazy">'
        )

    def replace_link(match: re.Match[str]) -> str:
        label, href = match.group(1), match.group(2)
        if not _is_safe_url(href, SAFE_LINK_SCHEMES):
            return html.escape(label)
        rendered_label = _format_emphasis(html.escape(label))
        href_attr = html.escape(href, quote=True)
        if _is_external_url(href):
            return store(
                f'<a href="{href_attr}" target="_blank" '
                f'rel="noopener noreferrer">{rendered_label}</a>'
            )
        return store(f'<a href="{href_attr}">{rendered_label}</a>')

    working = INLINE_CODE_RE.sub(replace_code, text)
    working = LINKED_IMAGE_RE.sub(replace_linked_image, working)
    working = IMAGE_RE.sub(replace_image, working)
    working = LINK_RE.sub(replace_link, working)
    escaped = _format_emphasis(html.escape(working))

    for index in range(len(placeholders) - 1, -1, -1):
        escaped = escaped.replace(f"\x00P{index}\x00", placeholders[index])
    return escaped


def parse_markdown(markdown_text: str) -> dict[str, Any]:
    lines = markdown_text.splitlines()
    hero_title = ""
    description = ""
    nav_items: list[tuple[str, str]] = []
    parts: list[str] = []
    used_slugs: set[str] = set()

    in_section = False
    list_stack: list[int] = []
    paragraph_lines: list[str] = []
    in_code_block = False
    code_lines: list[str] = []

    def close_lists() -> None:
        while list_stack:
            list_stack.pop()
            parts.append("</li></ul>")

    def flush_paragraph() -> None:
        nonlocal description
        if not paragraph_lines:
            return
        raw = " ".join(line.strip() for line in paragraph_lines)
        paragraph_lines.clear()
        if ONLY_LINKED_IMAGES_RE.match(raw):
            parts.append(f'<p class="skills-badge">{render_inline(raw)}</p>')
            return
        if not description:
            plain = _strip_markdown(raw)
            if plain:
                description = _truncate_description(plain)
        parts.append(f"<p>{render_inline(raw)}</p>")

    def close_code_block() -> None:
        escaped_code = html.escape("\n".join(code_lines))
        code_lines.clear()
        parts.append(f"<pre><code>{escaped_code}</code></pre>")

    for line in lines:
        if in_code_block:
            if FENCE_RE.match(line):
                in_code_block = False
                close_code_block()
            else:
                code_lines.append(line)
            continue

        if FENCE_RE.match(line):
            flush_paragraph()
            close_lists()
            in_code_block = True
            code_lines = []
            continue

        stripped = line.strip()
        if not stripped:
            flush_paragraph()
            close_lists()
            continue

        heading_match = HEADING_RE.match(line)
        if heading_match:
            flush_paragraph()
            close_lists()
            level = len(heading_match.group(1))
            raw_heading = heading_match.group(2).strip()
            plain_heading = _strip_markdown(raw_heading)
            if level == 1 and not hero_title:
                hero_title = plain_heading
                continue
            if level == 2:
                if in_section:
                    parts.append("</section>")
                slug = _slugify(plain_heading, used_slugs)
                nav_items.append((slug, plain_heading))
                parts.append(
                    f'<section aria-labelledby="{slug}">'
                    f'<h2 id="{slug}">{render_inline(raw_heading)}</h2>'
                )
                in_section = True
                continue
            slug = _slugify(plain_heading, used_slugs)
            parts.append(f'<h{level} id="{slug}">{render_inline(raw_heading)}</h{level}>')
            continue

        if HR_RE.match(line):
            flush_paragraph()
            close_lists()
            parts.append("<hr>")
            continue

        list_match = LIST_ITEM_RE.match(line)
        if list_match:
            flush_paragraph()
            indent = len(list_match.group(1).expandtabs(4))
            content = render_inline(list_match.group(2).strip())
            if not list_stack:
                list_stack.append(indent)
                parts.append(f"<ul><li>{content}")
            elif indent > list_stack[-1]:
                list_stack.append(indent)
                parts.append(f"<ul><li>{content}")
            elif indent == list_stack[-1]:
                parts.append(f"</li><li>{content}")
            else:
                while list_stack and indent < list_stack[-1]:
                    list_stack.pop()
                    parts.append("</li></ul>")
                if list_stack and indent == list_stack[-1]:
                    parts.append(f"</li><li>{content}")
                else:
                    list_stack.append(indent)
                    parts.append(f"<ul><li>{content}")
            continue

        if list_stack:
            close_lists()
        paragraph_lines.append(line)

    if in_code_block:
        close_code_block()
    flush_paragraph()
    close_lists()
    if in_section:
        parts.append("</section>")

    if not hero_title:
        hero_title = "Profile"
    if not description:
        description = hero_title

    return {
        "hero_title": hero_title,
        "description": description,
        "nav_items": nav_items,
        "content_html": "\n".join(parts),
    }


def _render_nav_links(nav_items: list[tuple[str, str]]) -> str:
    links = [
        f'<a href="#{html.escape(slug, quote=True)}">{html.escape(label)}</a>'
        for slug, label in nav_items
    ]
    links.append(
        '<a href="https://github.com/tashimotor" target="_blank" '
        'rel="noopener noreferrer">GitHub</a>'
    )
    return "\n        ".join(links)


def build_site(
    source_dir: Path,
    output_dir: Path,
    template_path: Path,
    styles_path: Path,
) -> None:
    readme_path = source_dir / "README.md"
    markdown_text = readme_path.read_text(encoding="utf-8")
    parsed = parse_markdown(markdown_text)

    template = template_path.read_text(encoding="utf-8")
    hero_title = html.escape(parsed["hero_title"])
    description = html.escape(parsed["description"], quote=True)
    rendered = (
        template.replace("{{hero_title}}", hero_title)
        .replace("{{description}}", description)
        .replace("{{nav_links}}", _render_nav_links(parsed["nav_items"]))
        .replace("{{content}}", parsed["content_html"])
    )

    if output_dir.exists():
        shutil.rmtree(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)

    (output_dir / "index.html").write_text(rendered, encoding="utf-8")
    shutil.copy2(styles_path, output_dir / "styles.css")
    (output_dir / ".nojekyll").write_text("", encoding="utf-8")

    for dir_name in ASSET_DIRS:
        src_dir = source_dir / dir_name
        if src_dir.is_dir():
            shutil.copytree(src_dir, output_dir / dir_name)


def main() -> None:
    parser = argparse.ArgumentParser(description="Build GitHub Pages site from README.md")
    parser.add_argument(
        "--source",
        type=Path,
        default=Path("../tashimotor"),
        help="Path to the source profile repository containing README.md",
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=Path("dist"),
        help="Output directory for generated static files",
    )
    parser.add_argument(
        "--template",
        type=Path,
        default=Path("site/template.html"),
        help="Path to the HTML page template",
    )
    parser.add_argument(
        "--styles",
        type=Path,
        default=Path("site/styles.css"),
        help="Path to the CSS stylesheet",
    )
    args = parser.parse_args()
    build_site(args.source, args.output, args.template, args.styles)


if __name__ == "__main__":
    main()
