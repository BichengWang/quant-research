# /// script
# requires-python = ">=3.10"
# dependencies = ["markdown-it-py==4.0.0", "mdurl==0.1.2"]
# ///
"""Render the Markdown spikes into the checked-in Pages site."""

import argparse
from html import escape
from os.path import relpath
from pathlib import Path
import re
from urllib.parse import quote, unquote, urlsplit

from markdown_it import MarkdownIt


ROOT = Path(__file__).resolve().parents[1]
PAGES = ROOT / "pages"
REPOSITORY = "https://github.com/BichengWang/strategy-backtesting"
MARKDOWN = MarkdownIt("commonmark", {"html": False}).enable("table")


def article_html(source, target, articles):
    tokens = MARKDOWN.parse(source.read_text(encoding="utf-8"))
    if not tokens or tokens[0].tag != "h1":
        raise ValueError(f"{source}: start the article with a level-one heading")
    title = escape(tokens[1].content)
    body = tokens[3:]
    sections = {}
    for index, token in enumerate(body):
        if token.type == "heading_open" and token.tag == "h2":
            label = body[index + 1].content
            anchor = re.sub(r"[^\w-]", "", label.lower().replace(" ", "-"))
            if anchor in sections:
                raise ValueError(f"{source}: duplicate section anchor #{anchor}")
            sections[anchor] = escape(label)
            token.attrSet("id", anchor)
        if token.type == "th_open":
            token.attrSet("scope", "col")
        for child in token.children or ():
            attr = {"link_open": "href", "image": "src"}.get(child.type)
            if attr is None:
                continue
            url = urlsplit(child.attrGet(attr))
            if url.scheme or url.netloc or not url.path:
                continue
            destination = (source.parent / unquote(url.path)).resolve()
            if destination in articles:
                destination = articles[destination]
            elif not destination.exists():
                raise ValueError(f"{source}: missing link target {url.path}")
            if destination.is_relative_to(PAGES):
                href = quote(relpath(destination, target.parent))
                if attr == "href" and destination.suffix == ".csv":
                    child.attrSet("download", "")
            else:
                href = f"{REPOSITORY}/blob/main/{quote(destination.relative_to(ROOT).as_posix())}"
            child.attrSet(attr, url._replace(path=href).geturl())

    def render(tokens):
        return MARKDOWN.renderer.render(tokens, MARKDOWN.options, {})

    # Keep the opening paragraph above the contents, with the research conclusion up front.
    lead_end = 3 if body and body[0].type == "paragraph_open" else 0
    toc = "\n".join(f'          <li><a href="#{anchor}">{label}</a></li>'
                    for anchor, label in sections.items())
    contents = f'''      <nav aria-label="On this page">
        <strong>On this page</strong>
        <ul>
{toc}
        </ul>
      </nav>
''' if toc else ""
    parts = []
    start = lead_end
    # Tables and code can scroll on narrow screens without making the article wider.
    for index, token in enumerate(body):
        if token.type == "table_open":
            parts.append(render(body[start:index]))
            start = index
        elif token.type == "table_close":
            table = render(body[start:index + 1])
            parts.append(f'<div class="table-scroll" role="region" '
                         f'aria-label="Research table" tabindex="0">\n{table}</div>\n')
            start = index + 1
    parts.append(render(body[start:]))
    prose = render(body[:lead_end]) + contents + "".join(parts)
    return f'''<!doctype html>
<!-- Generated from {source.relative_to(ROOT)} by scripts/build_spike_pages.py. -->
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>{title} · Strategy Backtesting</title>
  <link rel="stylesheet" href="../../style.css">
</head>
<body>
  <a class="skip" href="#main">Skip to content</a>
  <header class="site-bar wrap">
    <a class="wordmark" href="../../index.html">Research index</a>
    <a href="{REPOSITORY}">Repository</a>
  </header>
  <main id="main" class="wrap">
    <article class="spike">
      <header>
        <p class="kicker">Research spike</p>
        <h1>{title}</h1>
      </header>
{prose}      <footer>
        <p class="meta"><a href="{REPOSITORY}/blob/main/{quote(source.relative_to(ROOT).as_posix())}">Markdown source</a></p>
      </footer>
    </article>
  </main>
</body>
</html>
'''


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="fail if any checked-in page is stale")
    args = parser.parse_args()
    articles = {source: PAGES / "research" / source.stem / "index.html"
                for source in sorted((ROOT / "docs/spikes").glob("*.md"))}
    stale = []
    for source, target in articles.items():
        page = article_html(source, target, articles)
        if args.check:
            if not target.is_file() or target.read_text(encoding="utf-8") != page:
                stale.append(str(target.relative_to(ROOT)))
        else:
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(page, encoding="utf-8")
    if stale:
        parser.exit(1, f"Stale articles: {', '.join(stale)}\nRun uv run scripts/build_spike_pages.py\n")
    print(f"{'Checked' if args.check else 'Rendered'} {len(articles)} spike articles.")


if __name__ == "__main__":
    main()
