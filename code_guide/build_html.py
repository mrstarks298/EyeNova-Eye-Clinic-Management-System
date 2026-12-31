"""Builds the one-file HTML study page from EyeNova_Code_Walkthrough.md.

Run build_guide.py first. Uses the system Python (packages: markdown, beautifulsoup4).
Pictures and the diagram library are put inside the page, so it works without internet.
"""

import base64
import html
import re
from pathlib import Path

import markdown
from bs4 import BeautifulSoup

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent

soup = BeautifulSoup(
    markdown.markdown((HERE / 'EyeNova_Code_Walkthrough.md').read_text(),
                      extensions=['tables', 'fenced_code', 'toc', 'sane_lists']),
    'html.parser')
soup.find('h1').extract()
headings = soup.find_all('h2')
nav = ''
for number, heading in enumerate(headings, 1):
    label = re.sub(r'^\d+\.\s*', '', heading.get_text())
    nav += (f'<a href="#{heading["id"]}" data-title="{html.escape(label.lower(), quote=True)}">'
            f'<span>{number:02d}</span>{html.escape(label)}</a>')

for image in soup.find_all('img'):
    data = base64.b64encode((HERE / image['src']).read_bytes()).decode()
    image['src'] = 'data:image/png;base64,' + data

# A file:line link opens VS Code at that line.
for anchor in soup.find_all('a', href=re.compile(r'^\.\./')):
    path, line = anchor['href'][3:].split('#L')
    anchor['href'] = f'vscode://file{ROOT}/{path}:{line}'

for pre in soup.find_all('pre'):
    code = pre.find('code')
    if 'language-mermaid' in code.get('class', []):
        figure = BeautifulSoup(
            '<figure class="diagram"><div class="diagram-top"><strong>Diagram</strong>'
            '<div class="diagram-tools"><button type="button" class="zoom-out">−</button>'
            '<button type="button" class="zoom-reset">Reset</button>'
            '<button type="button" class="zoom-in">+</button>'
            '<button type="button" class="expand-diagram">Expand</button></div></div>'
            '<div class="diagram-scroll"><pre class="mermaid"></pre></div></figure>',
            'html.parser').figure
        figure.select_one('.mermaid').string = code.get_text()
        pre.replace_with(figure)
    else:
        shell = pre.wrap(soup.new_tag('div', attrs={'class': 'code-block'}))
        button = soup.new_tag('button', attrs={'type': 'button', 'class': 'copy-code'})
        button.string = 'Copy'
        shell.insert(0, button)
for table in soup.find_all('table'):
    # Each cell knows its column name, shown on phones where a row becomes a card.
    labels = [cell.get_text() for cell in table.find_all('th')]
    for row in table.find_all('tr'):
        for label, cell in zip(labels, row.find_all('td')):
            cell['data-label'] = label
    table.wrap(soup.new_tag('div', attrs={'class': 'table-scroll'}))

library = re.sub(r'</script', r'<\\/script', (HERE / 'mermaid.min.js').read_text(), flags=re.I)
page = f'''<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>EyeNova: Code Walkthrough</title><style>{(HERE / 'page.css').read_text()}</style></head><body>
<div class="progress"></div>
<header class="topbar"><div class="brand">EyeNova <small>Code walkthrough</small></div>
<div class="top-actions"><button class="mobile-nav" aria-expanded="false">Contents</button><button class="print">Print / Save PDF</button></div></header>
<aside class="sidebar"><h2>Contents</h2><input id="section-search" type="search" placeholder="e.g. queue, login, database"><nav>{nav}</nav>
<p class="empty" hidden>No matching sections.</p><p class="hint">Use Ctrl + F to search the whole guide.</p></aside>
<main id="top"><div class="hero"><div class="eyebrow">From button to saved record</div><h1>EyeNova:<br>workflows, code and database</h1>
<p>From doctor registration to the printed prescription. Every step has its function, file and line; click a line to open it in VS Code.</p></div>
<article class="content">{soup}</article>
<footer><p id="diagram-status">Preparing diagrams…</p><details><summary>Diagram library licence (Mermaid)</summary>
<pre style="white-space:pre-wrap">{html.escape((HERE / 'mermaid-LICENSE.txt').read_text())}</pre></details></footer></main>
<button class="jump-top">↑ Top</button>
<dialog><div class="dialog-header"><strong id="dialog-title">Diagram</strong><button id="close-diagram">Close</button></div><div class="dialog-body"></div></dialog>
<script>{library}</script><script>{(HERE / 'page.js').read_text()}</script></body></html>'''
(HERE / 'EyeNova_Code_Walkthrough.html').write_text(page)
print(f'Built EyeNova_Code_Walkthrough.html: {len(headings)} sections')
