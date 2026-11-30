#!/usr/bin/env python3
"""render_html.py - Render README.md into a formatted HTML site for GitHub Pages.

Why a purpose-built parser instead of a generic markdown library?
  * The README produced by main.py is a very regular, machine-generated format:
    a ``## keyword`` heading followed by one markdown table per section.
  * The table cells already contain raw HTML ``<details>`` wrappers around the
    abstracts. Generic markdown renderers tend to escape or mangle raw HTML
    inside table cells, which would destroy the collapsible abstracts.
  * Parsing straight into a small internal structure gives full control over
    the final formatting (one HTML page per ``##`` subheading, paper cards,
    collapsible abstracts, ...) without adding a third-party dependency.

Usage:
    python render_html.py [--readme README.md] [--output site]

Output layout:
    site/
      index.html             hub / landing page
      pages/<keyword>.html   one page per ``## `` subheading
      assets/style.css       shared stylesheet

The generated ``site/`` directory is git-ignored (see .gitignore) and is NOT
committed: the GitHub Actions workflow builds and deploys it *after* the
"commit & push" step via the GitHub Pages artifact.
"""

import argparse
import html
import os
import re
import sys

# ---------------------------------------------------------------------------
# Parsing
# ---------------------------------------------------------------------------

TITLE_LINK_RE = re.compile(r"\[([^\]]+)\]\(([^)]+)\)")
DETAILS_RE = re.compile(r"<summary>(.*?)</summary>\s*<p>(.*?)</p>", re.S)
SEPARATOR_RE = re.compile(r":?-{3,}:?")


def slugify(text):
    """Turn a keyword into a URL/filename-safe slug."""
    slug = re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")
    return slug or "section"


def parse_title_link(cell):
    """Cell 0 is ``**[Title](https://...)**`` -> (title, link)."""
    m = TITLE_LINK_RE.search(cell)
    if m:
        return m.group(1).strip(), m.group(2).strip()
    return cell.replace("**", "").strip(), ""


def extract_details(cell):
    """Unwrap a ``<details><summary>..</summary><p>..</p></details>`` cell.

    Returns (summary, inner_text). Plain cells return ("", cell)."""
    cell = cell.strip()
    if not cell:
        return "", ""
    m = DETAILS_RE.search(cell)
    if m:
        return m.group(1).strip(), m.group(2).strip()
    return "", cell


def parse_section_table(lines):
    """Parse the markdown table inside one ``## `` section.

    Column order is detected from the header row so that any reordering in
    main.py keeps working.
    """
    papers = []
    header = []
    for raw in lines:
        s = raw.strip()
        if not s.startswith("|"):
            continue
        cells = [c.strip() for c in s.strip().strip("|").split("|")]
        if not cells:
            continue
        if not header:
            header = [c.replace("**", "").strip().lower() for c in cells]
            continue
        # skip the alignment/separator row: | --- | --- | ... |
        if all(SEPARATOR_RE.fullmatch(c) for c in cells):
            continue

        paper = {}
        for i, col in enumerate(header):
            if i >= len(cells):
                continue
            col = col.strip()
            if col == "title":
                paper["title"], paper["link"] = parse_title_link(cells[i])
            elif col == "link":
                paper["link"] = cells[i].replace("**", "").strip()
            elif col == "date":
                paper["date"] = cells[i].replace("**", "").strip()
            elif col in ("abstract", "comment"):
                _, text = extract_details(cells[i])
                paper[col] = text
        if paper.get("title"):
            papers.append(paper)
    return papers


def parse_readme(path):
    with open(path, encoding="utf-8") as f:
        lines = f.read().splitlines()

    title = "Daily Papers"
    intro = []
    last_update = ""
    sections = []
    current = None

    for line in lines:
        if line.startswith("## "):
            current = {"keyword": line[3:].strip(), "raw_lines": []}
            sections.append(current)
        elif current is not None:
            current["raw_lines"].append(line)
        elif line.startswith("# "):
            title = line[2:].strip()
        elif line.startswith("Last update:"):
            last_update = line.split(":", 1)[1].strip()
        elif line.strip():
            intro.append(line.strip())

    if not sections:
        raise SystemExit("error: no '## ' subheadings found in %s" % path)

    total = 0
    used_slugs = {}
    for sec in sections:
        sec["papers"] = parse_section_table(sec["raw_lines"])
        del sec["raw_lines"]
        sec["count"] = len(sec["papers"])
        total += sec["count"]
        # make slugs unique in case two keywords slugify to the same name
        base = slugify(sec["keyword"])
        used_slugs[base] = used_slugs.get(base, 0) + 1
        sec["slug"] = base if used_slugs[base] == 1 else "%s-%d" % (base, used_slugs[base])
        sec["page_file"] = sec["slug"] + ".html"

    return {
        "title": title,
        "intro": intro,
        "last_update": last_update,
        "sections": sections,
        "total": total,
    }


# ---------------------------------------------------------------------------
# Rendering
# ---------------------------------------------------------------------------

STYLE_CSS = """
:root {
  --bg: #f6f7f9;
  --card: #ffffff;
  --text: #1c2733;
  --muted: #64748b;
  --accent: #2563eb;
  --accent-2: #7c3aed;
  --border: #e2e8f0;
  --shadow: 0 1px 2px rgba(16, 24, 40, .06), 0 2px 6px rgba(16, 24, 40, .06);
}
@media (prefers-color-scheme: dark) {
  :root {
    --bg: #0b1220;
    --card: #111a2a;
    --text: #e6ecf5;
    --muted: #8fa1b8;
    --border: #223049;
    --accent: #60a5fa;
    --accent-2: #a78bfa;
    --shadow: 0 1px 2px rgba(0, 0, 0, .45);
  }
}
* { box-sizing: border-box; }
body {
  margin: 0;
  font-family: system-ui, -apple-system, "Segoe UI", Roboto, "PingFang SC", "Hiragino Sans GB", "Microsoft YaHei", sans-serif;
  background: var(--bg);
  color: var(--text);
  line-height: 1.55;
}
a { color: var(--accent); text-decoration: none; }
a:hover { text-decoration: underline; }

.site-header {
  position: sticky;
  top: 0;
  z-index: 10;
  background: linear-gradient(135deg, var(--accent), var(--accent-2));
  color: #fff;
  box-shadow: var(--shadow);
}
.header-inner { max-width: 980px; margin: 0 auto; padding: 10px 20px 0; }
.brand { color: #fff; font-weight: 700; font-size: 1.12rem; line-height: 1.2; }
.header-updated { color: rgba(255, 255, 255, .82); font-size: .8rem; margin-left: 8px; }
.tabs { display: flex; flex-wrap: wrap; gap: 6px; padding: 6px 0 12px; }
.tab {
  color: rgba(255, 255, 255, .88);
  background: rgba(255, 255, 255, .14);
  border: 1px solid rgba(255, 255, 255, .28);
  padding: 4px 12px;
  border-radius: 999px;
  font-size: .85rem;
}
.tab.active { background: #fff; color: var(--accent); font-weight: 650; }
.tab:hover { text-decoration: none; background: rgba(255, 255, 255, .26); }

.container { max-width: 980px; margin: 0 auto; padding: 0 20px; }

.hero { padding: 34px 0 6px; }
.hero h1 { margin: 0 0 8px; font-size: 1.9rem; line-height: 1.25; }
.hero p { max-width: 72ch; margin: 0 0 10px; color: var(--muted); }
.hero .updated { color: var(--muted); font-size: .9rem; }
.updated b { color: var(--text); }

.kw-grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(235px, 1fr)); gap: 14px; padding: 22px 0 44px; }
.kw-card {
  display: block;
  background: var(--card);
  border: 1px solid var(--border);
  border-radius: 14px;
  padding: 16px 18px;
  box-shadow: var(--shadow);
  color: var(--text);
  transition: transform .12s ease, box-shadow .12s ease;
}
.kw-card:hover { transform: translateY(-2px); box-shadow: 0 8px 20px rgba(16, 24, 40, .14); text-decoration: none; }
.kw-card h2 { margin: 0 0 6px; font-size: 1.05rem; }
.kw-count { color: var(--muted); margin: 0 0 10px; font-size: .85rem; }
.kw-go { color: var(--accent); font-size: .85rem; font-weight: 650; }

.section-head { padding: 28px 0 14px; }
.section-head h1 { margin: 0 0 6px; font-size: 1.7rem; }
.section-head .sub { color: var(--muted); font-size: .9rem; }

.controls { display: flex; gap: 8px; margin: 0 0 18px; }
.controls button {
  font: inherit;
  font-size: .85rem;
  cursor: pointer;
  color: var(--accent);
  background: var(--card);
  border: 1px solid var(--border);
  border-radius: 8px;
  padding: 6px 12px;
}
.controls button:hover { border-color: var(--accent); }

.papers { padding: 0 0 30px; }
.paper-card {
  background: var(--card);
  border: 1px solid var(--border);
  border-radius: 14px;
  padding: 16px 18px;
  box-shadow: var(--shadow);
  margin: 0 0 14px;
}
.paper-title { margin: 0 0 8px; font-size: 1.08rem; line-height: 1.4; }
.paper-title a { font-weight: 650; }
.paper-meta { display: flex; flex-wrap: wrap; align-items: center; gap: 10px; margin-bottom: 12px; font-size: .85rem; color: var(--muted); }
.badge {
  background: rgba(37, 99, 235, .12);
  color: var(--accent);
  border-radius: 999px;
  padding: 2px 10px;
  font-weight: 650;
  font-variant-numeric: tabular-nums;
  white-space: nowrap;
}

details.abstract-details { border: 1px dashed var(--border); border-radius: 10px; }
details.abstract-details summary { cursor: pointer; padding: 8px 12px; font-weight: 650; color: var(--accent); user-select: none; }
details.abstract-details summary::-webkit-details-marker { display: none; }
details.abstract-details summary::before { content: "\\25B8  "; transition: transform .12s ease; }
details[open].abstract-details summary::before { content: "\\25BE  "; }
.abstract-body { padding: 0 12px 12px; }

.site-footer { color: var(--muted); font-size: .85rem; margin-top: 34px; border-top: 1px solid var(--border); padding: 20px 0 28px; }
.site-footer code { background: var(--card); border: 1px solid var(--border); padding: 1px 6px; border-radius: 6px; }
"""

EXPAND_JS = """
function setAll(open) {
  document.querySelectorAll('details.abstract-details').forEach(function (d) {
    d.open = open;
  });
}
"""


def esc(text):
    return html.escape(text or "", quote=True)


def render_header(nav, current_slug, last_update, prefix=""):
    """Top header + tab bar. nav: list of section dicts.

    ``prefix`` prefixes the navigation links: "" for pages at the site root,
    "../" for pages inside the pages/ subdirectory.
    """
    tabs = []
    for s in nav:
        active = " active" if s["slug"] == current_slug else ""
        tabs.append('<a class="tab%s" href="%spages/%s">%s</a>' % (active, prefix, esc(s["page_file"]), esc(s["keyword"])))
    return (
        '<header class="site-header"><div class="header-inner">'
        '<div><a class="brand" href="%sindex.html">Daily Papers</a>'
        '<span class="header-updated">last update: %s</span></div>'
        '<div class="tabs">%s</div>'
        "</div></header>" % (prefix, esc(last_update), "".join(tabs))
    )


def render_paper_card(paper, idx):
    title = esc(paper.get("title", ""))
    link = paper.get("link", "")
    date = esc(paper.get("date", ""))
    comment = esc(paper.get("comment", ""))
    abstract = esc(paper.get("abstract", ""))

    title_html = title
    if link:
        title_html = '<a href="%s" target="_blank" rel="noopener noreferrer">%s</a>' % (esc(link), title)

    meta_parts = []
    if date:
        meta_parts.append('<span class="badge">%s</span>' % date)
    if comment:
        meta_parts.append("<span>%s</span>" % comment)
    meta_html = '<div class="paper-meta">%s</div>' % "".join(meta_parts) if meta_parts else ""

    abstract_html = ""
    if abstract:
        abstract_html = (
            '<details class="abstract-details" data-idx="%d">'
            "<summary>Abstract</summary>"
            '<div class="abstract-body">%s</div></details>' % (idx, abstract)
        )

    return (
        '<article class="paper-card">\n'
        '  <h3 class="paper-title">%s</h3>\n'
        "  %s\n"
        "  %s\n"
        "</article>" % (title_html, meta_html, abstract_html)
    )


def page_shell(title, description, css_href, body, last_update):
    return """<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>%s</title>
<meta name="description" content="%s">
<link rel="stylesheet" href="%s">
</head>
<body>
%s
<footer class="site-footer"><div class="container">
<p>Generated from <code>README.md</code> &middot; last update: %s</p>
</div></footer>
<script>%s</script>
</body>
</html>
""" % (esc(title), esc(description), css_href, body, esc(last_update), EXPAND_JS)


def render_index(data):
    nav = data["sections"]

    hero = '<div class="hero"><div class="container"><h1>%s</h1>' % esc(data["title"])
    for para in data["intro"]:
        hero += "<p>%s</p>" % esc(para)
    hero += '<p class="updated">Last update: <b>%s</b> &middot; %d papers across %d keywords</p>' % (
        esc(data["last_update"]), data["total"], len(nav))
    hero += "</div></div>"

    cards = []
    for s in nav:
        cards.append(
            '<a class="kw-card" href="pages/%s">'
            "<h2>%s</h2>"
            '<p class="kw-count">%d papers</p>'
            '<span class="kw-go">View papers &rarr;</span>'
            "</a>" % (esc(s["page_file"]), esc(s["keyword"]), s["count"])
        )
    grid = '<div class="kw-grid">%s</div>' % "".join(cards)

    body = render_header(nav, "", data["last_update"], prefix="") + hero + '<main class="container">' + grid + "</main>"
    return page_shell(data["title"] + " | arXiv daily feed", data["title"], "assets/style.css", body, data["last_update"])


def render_section(data, sec):
    nav = data["sections"]

    head = (
        '<div class="section-head"><div class="container">'
        '<h1>%s</h1>'
        '<p class="sub">%d papers &middot; last update: %s</p>'
        "</div></div>" % (esc(sec["keyword"]), sec["count"], esc(data["last_update"]))
    )
    buttons = (
        '<div class="controls">'
        '<button type="button" onclick="setAll(true)">Expand all abstracts</button>'
        '<button type="button" onclick="setAll(false)">Collapse all</button>'
        "</div>"
    )
    cards = "".join(render_paper_card(p, i) for i, p in enumerate(sec["papers"]))
    papers = '<div class="papers">' + cards + "</div>"

    body = (
        render_header(nav, sec["slug"], data["last_update"], prefix="../")
        + head
        + '<main class="container">'
        + buttons
        + papers
        + "</main>"
    )
    return page_shell(
        sec["keyword"] + " | " + data["title"],
        "%s - %d papers" % (sec["keyword"], sec["count"]),
        "../assets/style.css",
        body,
        data["last_update"],
    )


def render_site(data, output_dir):
    pages_dir = os.path.join(output_dir, "pages")
    assets_dir = os.path.join(output_dir, "assets")
    os.makedirs(pages_dir, exist_ok=True)
    os.makedirs(assets_dir, exist_ok=True)

    with open(os.path.join(assets_dir, "style.css"), "w", encoding="utf-8") as f:
        f.write(STYLE_CSS)

    with open(os.path.join(output_dir, "index.html"), "w", encoding="utf-8") as f:
        f.write(render_index(data))

    for sec in data["sections"]:
        with open(os.path.join(pages_dir, sec["page_file"]), "w", encoding="utf-8") as f:
            f.write(render_section(data, sec))


# ---------------------------------------------------------------------------

def main():
    ap = argparse.ArgumentParser(description="Render README.md into a formatted HTML site.")
    ap.add_argument("--readme", default="README.md", help="input markdown file (default: README.md)")
    ap.add_argument("--output", default="site", help="output directory (default: site)")
    args = ap.parse_args()

    if not os.path.isfile(args.readme):
        raise SystemExit("error: %s not found" % args.readme)

    data = parse_readme(args.readme)
    render_site(data, args.output)

    print("Rendered '%s' -> %s/" % (args.readme, args.output))
    print("  sections: %d" % len(data["sections"]))
    for s in data["sections"]:
        print("    %-28s %3d papers  ->  pages/%s" % (s["keyword"], s["count"], s["page_file"]))
    print("  total papers: %d" % data["total"])


if __name__ == "__main__":
    sys.exit(main())
