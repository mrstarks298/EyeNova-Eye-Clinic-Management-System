"""Builds the code walkthrough (Markdown and PDF) from guide_source.md.

{{path::text}} becomes the number of the first line of that file containing the text,
so line numbers are correct each time this is run. In the text, \\n means a new line.
"""

import re
from pathlib import Path

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.platypus import Image, Paragraph, Preformatted, SimpleDocTemplate, Spacer, Table

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
MARK = re.compile(r'\{\{(.+?)::(.+?)\}\}')


def line_of(path, needle):
    text = (ROOT / path).read_text()
    position = text.find(needle.replace('\\n', '\n'))
    if position < 0:
        raise SystemExit(f'Not found in {path}: {needle}')
    return text.count('\n', 0, position) + 1


def link(match):
    path, line = match[1], line_of(match[1], match[2])
    return f'[{path}:{line}](../{path}#L{line})'


def column_tables():
    """The column tables of the built database, copied from the design document."""
    text = (ROOT / 'lld_documnet/EyeNova_Low_Level_Design_Final_Draft.md').read_text()
    section = text[text.index('\n## 7. '):text.index('\n### 7.2 ')]
    tables = re.findall(r'(?:^\|.*\n)+', section, re.M)
    names = ['saas_tenants', 'auth_users', 'auth_memberships', 'clinic_patients', 'clinic_visits',
             'clinic_queue_entries', 'clinic_consultations', 'clinic_paper_formats',
             'clinic_rule_files', 'clinic_daily_counters', 'clinic_dispensings', 'clinic_bills',
             'clinic_recovery_codes', 'clinic_phrases', 'Database functions']
    if len(tables) != len(names):
        raise SystemExit('The database tables of the design document have changed')
    return '\n'.join(f'#### {name}\n\n{table}' for name, table in zip(names, tables))


def cells(row):
    return [c.strip() for c in row.strip().strip('|').split('|')]


def pdf(markdown, target):
    styles = getSampleStyleSheet()
    small = styles['BodyText'].clone('small', fontSize=8, leading=10)
    text = lambda s, style: Paragraph(
        re.sub(r'\[([^\]]+)\]\([^)]+\)', r'\1', s).replace('**', '').replace('→', '->').replace('&', '&amp;').replace('<', '&lt;'), style)
    # A heading or caption stays on the same page as what follows it.
    for name in ('Heading2', 'Heading3', 'Heading4'):
        styles[name].keepWithNext = 1
    caption = styles['Italic'].clone('caption', keepWithNext=1, spaceBefore=6, spaceAfter=4)
    story, rows = [], []
    width = A4[0] - 72

    def table():
        if not rows:
            return
        count = len(rows[0])
        share = {4: [0.07, 0.36, 0.22, 0.35], 3: [0.22, 0.38, 0.40], 2: [0.45, 0.55]}[count]
        data = [[text(c, small) for c in r] for r in rows]
        story.append(Table(data, colWidths=[width * s for s in share], repeatRows=1, style=[
            ('GRID', (0, 0), (-1, -1), 0.4, colors.grey),
            ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor('#dbe9f0')),
            ('VALIGN', (0, 0), (-1, -1), 'TOP')]))
        story.append(Spacer(1, 8))
        rows.clear()

    block = None
    for line in markdown.split('\n'):
        if line.startswith('```'):
            table()
            if block is None:
                block, kind = [], line[3:]
            else:
                # Diagrams are drawn only in the HTML page.
                if kind != 'mermaid':
                    story.append(Preformatted('\n'.join(block).replace('→', '->'), styles['Code']))
                    story.append(Spacer(1, 6))
                block = None
            continue
        if block is not None:
            block.append(line)
            continue
        if line.startswith('|'):
            if not set(line) <= set('|- '):
                rows.append(cells(line))
            continue
        table()
        picture = re.match(r'!\[.*?\]\((.+?)\)', line)
        if picture:
            # Fitted inside the page width and a third of its height, keeping its shape.
            story.append(Image(str(HERE / picture[1]), width, 260, kind='proportional'))
        elif line.startswith('#'):
            level = len(line) - len(line.lstrip('#'))
            story.append(text(line.lstrip('# '), styles['Title' if level == 1 else f'Heading{level}']))
        elif line.startswith('*'):
            story.append(text(line.strip('*'), caption))
        elif line:
            story.append(text(line, styles['BodyText']))
    table()
    SimpleDocTemplate(str(target), pagesize=A4, leftMargin=36, rightMargin=36,
                      topMargin=36, bottomMargin=36, title='EyeNova Code Walkthrough').build(
        story, onLaterPages=page_number, onFirstPage=page_number)


def page_number(canvas, doc):
    canvas.setFont('Helvetica', 8)
    canvas.drawRightString(A4[0] - 36, 20, f'Page {doc.page}')


if __name__ == '__main__':
    source = (HERE / 'guide_source.md').read_text().replace('{{LLD_TABLES}}', column_tables())
    result = MARK.sub(link, source)
    (HERE / 'EyeNova_Code_Walkthrough.md').write_text(result)
    pdf(result, HERE / 'EyeNova_Code_Walkthrough.pdf')
    print('Built EyeNova_Code_Walkthrough.md and .pdf')
