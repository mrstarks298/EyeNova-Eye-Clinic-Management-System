"""Downloads the Indian English speech model once and packs it the way the browser reads it."""

import hashlib
import io
import re
import struct
import tarfile
import urllib.request
import zipfile
from pathlib import Path

URL = 'https://alphacephei.com/vosk/models/vosk-model-small-en-in-0.4.zip'
# The checksum of the file this was built with; another file is refused.
SHA256 = '20663dcac4d5cb783a579c54d98339344a688e4ec6e1b4a4b059fd1235454cc7'
TARGET = Path(__file__).resolve().parents[1] / 'frontend/vendor/vosk/model-en-in.tar.gz'
# The words the model knows, one on each line. A word that is not here can never be heard.
WORDS = TARGET.with_name('words-en-in.txt')


# The downloaded zip as bytes, after its checksum is checked.
def download():
    with urllib.request.urlopen(URL, timeout=300) as answer:
        data = answer.read()
    if hashlib.sha256(data).hexdigest() != SHA256:
        raise SystemExit('The downloaded model is not the expected file. Nothing was written.')
    return data


# Writes the same files as a .tar.gz with one folder, "model". The folders are written as
# entries too: without them the browser cannot save the unpacked model.
def pack(data):
    with zipfile.ZipFile(io.BytesIO(data)) as source, tarfile.open(TARGET, 'w:gz') as target:
        for item in source.infolist():
            name = ('model/' + item.filename.split('/', 1)[1]).rstrip('/')
            member = tarfile.TarInfo(name)
            if item.is_dir():
                member.type, member.mode = tarfile.DIRTYPE, 0o755
                target.addfile(member)
                continue
            content = source.read(item)
            member.size, member.mode = len(content), 0o644
            target.addfile(member, io.BytesIO(content))


# The model's word list is a table inside graph/Gr.fst: the number of words, then for each
# word its length, its letters and its number.
def known_words(data):
    with zipfile.ZipFile(io.BytesIO(data)) as source:
        graph = next(source.read(n) for n in source.namelist() if n.endswith('graph/Gr.fst'))
    first = graph.index(struct.pack('<i', 5) + b'<eps>')
    count = struct.unpack_from('<q', graph, first - 8)[0]
    words, at = [], first
    for _ in range(count):
        length = struct.unpack_from('<i', graph, at)[0]
        words.append(graph[at + 4 : at + 4 + length].decode())
        at += 4 + length + 8
    return [word for word in words if re.fullmatch(r"[a-z']+", word)]


if __name__ == '__main__':
    TARGET.parent.mkdir(parents=True, exist_ok=True)
    data = download()
    pack(data)
    WORDS.write_text('\n'.join(known_words(data)) + '\n')
    print(f'Speech model ready: {TARGET} ({TARGET.stat().st_size // 1_000_000} MB)')
