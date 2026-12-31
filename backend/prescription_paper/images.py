"""Checks the uploaded picture of the prescription paper and makes a clean copy."""

import base64
import binascii
import warnings
from io import BytesIO

from fastapi import HTTPException
from PIL import Image, ImageOps, UnidentifiedImageError

MAX_UPLOAD_BYTES = 8 * 1024 * 1024
MAX_PIXELS = 30_000_000
# A Letter page at 300 dots per inch, enough for clear printing.
PRINT_SIZE = (2550, 3300)
FORMATS = {'data:image/png;base64': 'PNG', 'data:image/jpeg;base64': 'JPEG'}


# Turns the text sent by the browser back into file bytes.
def decode_data_url(value):
    prefix, separator, encoded = value.partition(',')
    if not separator or prefix not in FORMATS:
        raise HTTPException(422, 'Choose a JPG or PNG picture of the paper.')
    try:
        raw = base64.b64decode(encoded, validate=True)
    except (ValueError, binascii.Error):
        raise HTTPException(422, 'The picture could not be read.') from None
    if not raw or len(raw) > MAX_UPLOAD_BYTES:
        raise HTTPException(413, 'The picture must be 8 MB or smaller.')
    return raw, FORMATS[prefix]


# Returns the picture as a clean JPEG: real image, upright, without hidden camera details.
def clean_paper_image(value):
    raw, expected = decode_data_url(value)
    try:
        with warnings.catch_warnings():
            warnings.simplefilter('error', Image.DecompressionBombWarning)
            with Image.open(BytesIO(raw), formats=['PNG', 'JPEG']) as image:
                if image.format != expected or image.width * image.height > MAX_PIXELS:
                    raise HTTPException(422, 'Choose a JPG or PNG picture of up to 30 megapixels.')
                page = ImageOps.exif_transpose(image).convert('RGB')
    except HTTPException:
        raise
    except (
        UnidentifiedImageError,
        OSError,
        ValueError,
        Image.DecompressionBombError,
        Image.DecompressionBombWarning,
    ):
        message = 'This file is not a real JPG or PNG, or it is damaged. Save it again as PNG.'
        raise HTTPException(422, message) from None
    page.thumbnail(PRINT_SIZE, Image.Resampling.LANCZOS)
    output = BytesIO()
    page.save(output, format='JPEG', quality=90)
    return output.getvalue()
