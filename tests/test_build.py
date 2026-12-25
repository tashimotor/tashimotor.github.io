from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import build  # noqa: E402


class BuildSiteTests(unittest.TestCase):
    def test_headings_and_unique_slugs(self) -> None:
        md = "\n".join(
            [
                "# Engineer / Architect",
                "",
                "## Overview",
                "",
                "Lead paragraph for metadata.",
                "",
                "## Overview",
                "",
                "Second section.",
            ]
        )
        parsed = build.parse_markdown(md)
        self.assertEqual(parsed["hero_title"], "Engineer / Architect")
        self.assertEqual(parsed["description"], "Lead paragraph for metadata.")
        self.assertEqual(
            parsed["nav_items"],
            [("overview", "Overview"), ("overview-2", "Overview")],
        )
        self.assertEqual(parsed["content_html"].count("<section "), 2)
        self.assertEqual(parsed["content_html"].count("</section>"), 2)

    def test_nested_unordered_lists(self) -> None:
        md = "\n".join(
            [
                "# Title",
                "",
                "## Stack",
                "",
                "- **Languages**",
                "  - `Python`, `Rust`",
                "  - `Go`",
                "- **Data**",
                "  - `PostgreSQL`",
            ]
        )
        html_out = build.parse_markdown(md)["content_html"]
        self.assertIn("<ul><li><strong>Languages</strong>", html_out)
        self.assertIn("<ul><li><code>Python</code>, <code>Rust</code>", html_out)
        self.assertIn("</li><li><code>Go</code>", html_out)
        self.assertIn("</li></ul>\n</li><li><strong>Data</strong>", html_out)
        self.assertEqual(html_out.count("<ul>"), html_out.count("</ul>"))
        self.assertEqual(html_out.count("<li>"), html_out.count("</li>"))

    def test_inline_escaping_links_and_skill_badge(self) -> None:
        md = "\n".join(
            [
                "# Title",
                "",
                "## Links",
                "",
                "Text with `*not italic*` and `<script>alert(1)</script>` plus *emphasis* and **strong**.",
                "",
                "Read [Diploma](certificates/diploma.pdf), [Repo](https://github.com/tashimotor/taskmesh), and [Bad](javascript:alert(1)).",
                "",
                "[![My Skills](https://skillicons.dev/icons?i=ts,rust&perline=2)](https://skillicons.dev)",
            ]
        )
        html_out = build.parse_markdown(md)["content_html"]
        self.assertIn("<code>*not italic*</code>", html_out)
        self.assertIn("<code>&lt;script&gt;alert(1)&lt;/script&gt;</code>", html_out)
        self.assertNotIn("<script>", html_out)
        self.assertIn("<em>emphasis</em>", html_out)
        self.assertIn("<strong>strong</strong>", html_out)
        self.assertIn('<a href="certificates/diploma.pdf">Diploma</a>', html_out)
        self.assertIn(
            '<a href="https://github.com/tashimotor/taskmesh" target="_blank" rel="noopener noreferrer">Repo</a>',
            html_out,
        )
        self.assertNotIn("javascript:", html_out)
        self.assertIn('<p class="skills-badge">', html_out)
        self.assertIn(
            'src="https://skillicons.dev/icons?i=ts,rust&amp;perline=2"',
            html_out,
        )

    def test_build_site_outputs_files_and_assets(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            source = tmp_path / "src"
            output = tmp_path / "out"
            (source / "certificates").mkdir(parents=True)
            (source / "README.md").write_text(
                "# Architect\n\n## About\n\nHello world.\n",
                encoding="utf-8",
            )
            (source / "certificates" / "sample.pdf").write_bytes(b"%PDF-1.4\n")

            build.build_site(
                source,
                output,
                ROOT / "site" / "template.html",
                ROOT / "site" / "styles.css",
            )

            self.assertTrue((output / "index.html").is_file())
            self.assertTrue((output / "styles.css").is_file())
            self.assertTrue((output / ".nojekyll").is_file())
            self.assertEqual(
                (output / "certificates" / "sample.pdf").read_bytes(),
                b"%PDF-1.4\n",
            )

    def test_build_against_real_profile_repo_if_present(self) -> None:
        profile_repo = ROOT.parent / "tashimotor"
        if not (profile_repo / "README.md").is_file():
            self.skipTest("Sibling tashimotor repository is not present")
        with tempfile.TemporaryDirectory() as tmp:
            output = Path(tmp) / "dist"
            build.build_site(
                profile_repo,
                output,
                ROOT / "site" / "template.html",
                ROOT / "site" / "styles.css",
            )
            rendered = (output / "index.html").read_text(encoding="utf-8")
            self.assertIn("Software Architect / Tech Lead / Team Lead", rendered)
            self.assertIn('href="certificates/yandex-practicum-software-architect-2025.pdf"', rendered)
            self.assertIn("https://github.com/tashimotor/taskmesh", rendered)
            self.assertIn("https://github.com/tashimotor/MaterialXray", rendered)
            self.assertIn("https://github.com/tashimotor/PixelBoard", rendered)
            self.assertIn("https://skillicons.dev/icons?i=", rendered)
            self.assertTrue(
                (output / "certificates" / "yandex-practicum-software-architect-2025.pdf").is_file()
            )


if __name__ == "__main__":
    unittest.main()
