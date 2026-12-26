"""Build standalone handbook pages from the canonical guides; no client-side router."""
from dataclasses import dataclass
from html import escape, unescape
from html.parser import HTMLParser
from pathlib import Path
import re
from shutil import copyfile, copytree, rmtree
from string import Template
import subprocess
from urllib.parse import urlsplit

DOCS = Path(__file__).resolve().parent
ROOT = DOCS.parent
OUT = DOCS / '_site'
SOURCES = {
    'USER.md': ('user', 'User manual'), 'SERVER.md': ('server', 'Server guide'),
    'AGENTS.MD': ('agents', 'Agent entry point'), 'SKILLS.md': ('skills', 'Agent skills'),
    'MCP.md': ('mcp', 'MCP reference'), 'docs/README.md': ('publishing', 'Publishing'),
}


@dataclass
class Page:
    file: str
    title: str
    body: str
    group: str


def render(source):
    return subprocess.check_output(['pandoc', '--from=markdown-implicit_figures', '--to=html5',
                                   '--wrap=none', '--no-highlight', str(ROOT / source)], text=True)


def chapters(body, stem, title):
    # Split rendered headings, not Markdown lines: a shell comment in a fenced
    # command example must never become a page boundary. Keep every body block.
    pattern = r'<h([23]) id="([^"]+)">(.*?)</h\1>' if stem == 'server' else r'<h(2) id="([^"]+)">(.*?)</h\1>'
    headings = list(re.finditer(pattern, body))
    overview = Page(stem+'.html', title, body[:headings[0].start()], title)
    pages = [overview]
    for i, heading in enumerate(headings):
        _, anchor, label = heading.groups()
        end = headings[i+1].start() if i+1 < len(headings) else len(body)
        content = f'<h1 id="{anchor}">{label}</h1>' + body[heading.end():end]
        pages.append(Page(f'{stem}-{anchor}.html', unescape(re.sub('<[^>]+>', '', label)), content, title))
    overview.body += '<h2>In this guide</h2><ul class="contents">' + ''.join(
        f'<li>{link(p)}</li>' for p in pages[1:]) + '</ul>'
    return pages


def link(page, current=None):
    active = ' aria-current="page"' if page == current else ''
    return f'<a href="{page.file}"{active}>{escape(page.title)}</a>'


def navigation(groups, current):
    result = []
    for name, items in groups.items():
        if len(items) == 1:
            result.append(link(items[0], current)); continue
        opened = ' open' if current in items else ''
        result.append(f'<details{opened}><summary>{escape(name)}</summary><ul>' + ''.join(
            f'<li>{link(p, current)}</li>' for p in items) + '</ul></details>')
    return ''.join(result)


class Links(HTMLParser):
    def handle_starttag(self, tag, attrs):
        for key, value in attrs:
            if key not in ('href', 'src') or not value:
                continue
            url = urlsplit(value)
            if url.scheme or url.netloc:
                if tag != 'a': raise ValueError(f'External resource: {value}')
            elif url.path and (url.path.startswith('/') or not (OUT / url.path).is_file()):
                raise ValueError(f'Missing local target: {value}')


def build():
    rmtree(OUT, ignore_errors=True)
    copytree(DOCS / 'assets', OUT / 'assets')
    copyfile(ROOT / 'blacktree/static/BackTree-on-black.svg', OUT / 'assets/logo.svg')
    copyfile(ROOT / 'blacktree/static/BackTree-on-white.svg', OUT / 'assets/tree.svg')
    copyfile(ROOT / 'blacktree/static/app.css', OUT / 'assets/workspace.css')
    copyfile(ROOT / 'deploy/blacktree.service', OUT / 'blacktree.service')
    layout = Template((DOCS / 'layout.html').read_text())
    pages = [Page('index.html', 'Overview', (DOCS / 'home.html').read_text(), 'Project')]
    for source, (stem, title) in SOURCES.items():
        body = render(source)
        if stem in ('user', 'server'):
            pages.extend(chapters(body, stem, title))
        else:
            pages.append(Page(stem+'.html', title, body, 'Reference'))
    groups = {}
    for p in pages:
        groups.setdefault(p.group, []).append(p)
    for p in pages:
        if p.file == 'index.html':
            (OUT / p.file).write_text(p.body)
            continue
        body = p.body.replace('src="docs/assets/', 'src="assets/').replace(
            'href="deploy/blacktree.service"', 'href="blacktree.service"')
        for source, (stem, _) in SOURCES.items():
            body = body.replace(f'href="{source}"', f'href="{stem}.html"')
        body = body.replace('href="README.md"', 'href="index.html"')
        # Cross-guide heading references go to the corresponding chapter.
        body = re.sub(r'href="(USER|SERVER)\.md#(?:[0-9]+-)?([\w-]+)"',
                      lambda m: f'href="{m[1].lower()}-{m[2]}.html"', body)
        trail = ''
        if p.group in ('User manual', 'Server guide'):
            siblings = groups[p.group]; i = siblings.index(p)
            trail = '<nav class="turn" aria-label="Chapter navigation">'
            if i: trail += '← ' + link(siblings[i-1])
            if i+1 < len(siblings): trail += '<span>Next: ' + link(siblings[i+1]) + ' →</span>'
            trail += '</nav>'
        nav = navigation(groups, p)
        (OUT / p.file).write_text(layout.substitute(title=escape(p.title), section=escape(p.group),
                                                   nav=nav, body=body, trail=trail))
    for page in OUT.glob('*.html'):
        Links().feed(page.read_text())
    print(f'Built and checked {len(pages)} pages in {OUT}')


if __name__ == '__main__':
    build()
