"""Downloads the Indian English speech model once and packs it the way the browser reads it."""

import hashlib
import io
import tarfile
import urllib.request
import zipfile
from pathlib import Path

URL = 'https://alphacephei.com/vosk/models/vosk-model-small-en-in-0.4.zip'
# The checksum of the file this was built with; another file is refused.
SHA256 = '20663dcac4d5cb783a579c54d98339344a688e4ec6e1b4a4b059fd1235454cc7'
TARGET = Path(__file__).resolve().parents[1] / 'frontend/vendor/vosk/model-en-in.tar.gz'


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


if __name__ == '__main__':
    TARGET.parent.mkdir(parents=True, exist_ok=True)
    pack(download())
    print(f'Speech model ready: {TARGET} ({TARGET.stat().st_size // 1_000_000} MB)')
