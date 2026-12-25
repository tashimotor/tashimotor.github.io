# tashimotor.github.io

Static GitHub Pages site published at `https://tashimotor.github.io`. The site generates HTML from `README.md` and copies `certificates/` (plus `assets/` and `images/` when present) from the public `tashimotor/tashimotor` repository, keeping the profile README as the single source of truth.

## Deployment

The workflow in `.github/workflows/deploy.yml` runs on pushes to `main`, daily at `04:00 UTC`, and on manual `workflow_dispatch`. It checks out `tashimotor/tashimotor`, runs the unit tests, builds `dist/` with Python 3 standard library code, and deploys the artifact through GitHub Pages.

## Local build and preview

Build the site against a sibling checkout of `tashimotor`:

```bash
python3 scripts/build.py --source ../tashimotor --output dist
python3 -m http.server --directory dist 8000
```

Run the test suite:

```bash
python3 -m unittest discover -s tests -v
```

## Layout

- `scripts/build.py`: Markdown-to-HTML generator using only the Python 3 standard library.
- `site/template.html`: HTML5 page shell with top navigation and footer.
- `site/styles.css`: Responsive stylesheet with light and dark color schemes.
- `tests/test_build.py`: Unit and integration tests for parsing, escaping, and asset copying.
- `.github/workflows/deploy.yml`: GitHub Actions build and GitHub Pages deployment workflow.
