"""Build the public handbook from an explicit list of repository documents."""
from html import escape
from html.parser import HTMLParser
from pathlib import Path
from shutil import copyfile, copytree, rmtree
from string import Template
import subprocess
from urllib.parse import urlsplit

DOCS = Path(__file__).resolve().parent
ROOT = DOCS.parent
OUT = DOCS / '_site'
PAGES = {
    'README.md': ('index.html', 'Overview'),
    'USER.md': ('user.html', 'User manual'),
    'SERVER.md': ('server.html', 'Server guide'),
    'AGENTS.MD': ('agents.html', 'Agents'),
    'SKILLS.md': ('skills.html', 'Skills'),
    'MCP.md': ('mcp.html', 'MCP reference'),
    'docs/README.md': ('publishing.html', 'Publishing'),
}


class Links(HTMLParser):
    def handle_starttag(self, tag, attrs):
        for key, value in attrs:
            if key not in ('href', 'src') or not value:
                continue
            url = urlsplit(value)
            if not url.scheme and not url.netloc and url.path:
                assert not url.path.startswith('/') and (OUT / url.path).is_file(), value


def build():
    rmtree(OUT, ignore_errors=True)
    copytree(DOCS / 'assets', OUT / 'assets')
    copyfile(ROOT / 'blacktree/static/BackTree-on-black.svg', OUT / 'assets/logo.svg')
    copyfile(ROOT / 'deploy/blacktree.service', OUT / 'blacktree.service')
    layout = Template((DOCS / 'layout.html').read_text())
    for source, (filename, title) in PAGES.items():
        body = subprocess.check_output(['pandoc', '--from=markdown-implicit_figures', '--to=html5', '--wrap=none',
                                        '--no-highlight', str(ROOT / source)], text=True)
        for md, (html, _) in PAGES.items():
            body = body.replace(f'href="{md}"', f'href="{html}"')
        body = body.replace('src="docs/assets/', 'src="assets/').replace(
            'href="deploy/blacktree.service"', 'href="blacktree.service"')
        nav = []
        for target, label in PAGES.values():
            active = ' aria-current="page"' if filename == target else ''
            nav.append(f'<a href="{target}"{active}>{escape(label)}</a>')
        (OUT / filename).write_text(layout.substitute(title=title, nav=' '.join(nav), body=body))
    for page in OUT.glob('*.html'):
        Links().feed(page.read_text())
    print(f'Built and checked {len(PAGES)} pages in {OUT}')


if __name__ == '__main__':
    build()