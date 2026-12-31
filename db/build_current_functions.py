"""Writes current_functions.sql: the latest version of every function in the migrations.

The migrations are run in number order and a later one may replace a function, so reading
an early file can show old logic. Run again after adding a migration.
"""

import re
from pathlib import Path

HERE = Path(__file__).resolve().parent
# From CREATE FUNCTION to the ";" that follows the closing $$ of its body.
FUNCTION = re.compile(
    r'^CREATE (?:OR REPLACE )?FUNCTION public\.(\w+).*?AS \$\$.*?\$\$[^;]*;', re.M | re.S
)

latest = {}
for path in sorted((HERE / 'migrations').glob('*.sql')):
    for found in FUNCTION.finditer(path.read_text()):
        latest[found[1]] = (path.name, found[0])

parts = [
    '-- READ ONLY REFERENCE: do not run this file. To change the database, add a migration.\n'
    '-- Built by db/build_current_functions.py from db/migrations.\n'
]
for name, (file, code) in sorted(latest.items()):
    parts.append(f'-- ===== {name}  (from migrations/{file}) =====\n{code}\n')
(HERE / 'current_functions.sql').write_text('\n'.join(parts))
print(f'{len(latest)} functions written to current_functions.sql')
