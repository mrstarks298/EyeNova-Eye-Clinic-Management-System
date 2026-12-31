"""Reading a request that carries a picture, without accepting more than the limit."""

from fastapi import HTTPException


# Returns the JSON body as bytes. Refuses another content type, and stops reading at the limit.
async def read_json_body(request, max_bytes, wrong_type, too_large):
    if request.headers.get('content-type', '').split(';')[0].strip().lower() != 'application/json':
        raise HTTPException(415, wrong_type)
    length = request.headers.get('content-length')
    if length and (not length.isdecimal() or int(length) > max_bytes):
        raise HTTPException(413, too_large)
    body = bytearray()
    async for chunk in request.stream():
        if len(body) + len(chunk) > max_bytes:
            raise HTTPException(413, too_large)
        body.extend(chunk)
    return bytes(body)
