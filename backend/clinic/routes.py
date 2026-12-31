"""Clinic logo validation, bounded Base64 storage and clinic-scoped reads."""

import base64
import binascii
from io import BytesIO
import warnings
from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel, ConfigDict, Field, ValidationError
from postgrest.exceptions import APIError as DatabaseAPIError
from PIL import Image, ImageOps, UnidentifiedImageError
from starlette.concurrency import run_in_threadpool
from ..core import supabase_client as db
from ..core.requests import read_json_body
from ..core.dependencies import get_current_user, require_clinic_doctor

router = APIRouter(prefix="/api/clinic")

# Clinic images: uploaded file <= 1 MiB; stored image <= 256 KiB / 512 x 512.
MAX_LOGO_UPLOAD_BYTES = 1024 * 1024
MAX_LOGO_STORED_BYTES = 256 * 1024
MAX_LOGO_REQUEST_BYTES = 1_450_000
LOGO_PREFIX = "data:image/webp;base64,"
MAX_LOGO_STORED_CHARS = len(LOGO_PREFIX) + 4 * ((MAX_LOGO_STORED_BYTES + 2) // 3)


# Body of the logo upload request.
class ClinicLogoRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    logo_base64: str = Field(min_length=1, max_length=1_398_140)


# Checks the image, resizes it to at most 512x512 and returns it as Base64 WebP.
def normalize_clinic_logo(value):
    prefix, separator, encoded = value.partition(",")
    formats = {
        "data:image/png;base64": "PNG",
        "data:image/jpeg;base64": "JPEG",
        "data:image/webp;base64": "WEBP",
    }
    if not separator or prefix not in formats:
        raise HTTPException(422, "Choose a PNG, JPEG or WebP image.")
    if len(encoded) > 4 * ((MAX_LOGO_UPLOAD_BYTES + 2) // 3):
        raise HTTPException(413, "Logo file must be 1 MB or smaller.")
    try:
        raw = base64.b64decode(encoded, validate=True)
    except (ValueError, binascii.Error):
        raise HTTPException(422, "The image encoding is invalid.") from None
    if not raw or len(raw) > MAX_LOGO_UPLOAD_BYTES:
        raise HTTPException(413, "Logo file must be 1 MB or smaller.")
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("error", Image.DecompressionBombWarning)
            with Image.open(BytesIO(raw), formats=["PNG", "JPEG", "WEBP"]) as image:
                if image.format != formats[prefix] or getattr(image, "n_frames", 1) != 1:
                    raise HTTPException(
                        422, "Choose a valid, non-animated PNG, JPEG or WebP image."
                    )
                if max(image.size) > 4096 or image.width * image.height > 4_000_000:
                    raise HTTPException(
                        422,
                        "Logo dimensions are too large. Use an image up to 4 megapixels and 4096 pixels per side.",
                    )
                image.load()
                normalized = ImageOps.exif_transpose(image).convert("RGBA")
                normalized.thumbnail((512, 512), Image.Resampling.LANCZOS)
                output = BytesIO()
                normalized.save(output, format="WEBP", quality=85, method=4)
    except HTTPException:
        raise
    except (
        UnidentifiedImageError,
        OSError,
        ValueError,
        Image.DecompressionBombError,
        Image.DecompressionBombWarning,
    ):
        raise HTTPException(422, "The image is damaged or unsupported.") from None
    saved = output.getvalue()
    if len(saved) > MAX_LOGO_STORED_BYTES:
        raise HTTPException(413, "The optimized logo is still too large. Choose a simpler image.")
    return LOGO_PREFIX + base64.b64encode(saved).decode("ascii")


# Turns a database error into a message the user can act on.
def logo_database_error(exc):
    if isinstance(exc, DatabaseAPIError) and exc.code in ("42703", "PGRST204"):
        return HTTPException(
            503, "Logo storage is not ready. Apply the clinic-logo SQL migration first."
        )
    return HTTPException(503, "Clinic logo storage is unavailable. Please try again.")


# GET /api/clinic/logo: returns the signed-in user's clinic logo.
@router.get("/logo")
def get_clinic_logo(response: Response, current_user: dict = Depends(get_current_user)):
    response.headers["Cache-Control"] = "no-store"
    try:
        rows = (
            db.new_client(db.SECRET_KEY)
            .table("saas_tenants")
            .select("logo_base64")
            .eq("id", current_user["clinic"]["id"])
            .eq("is_active", True)
            .limit(1)
            .execute()
            .data
        )
        if not rows:
            raise HTTPException(403, "Your clinic is unavailable.")
        logo = rows[0].get("logo_base64")
        if logo and (not logo.startswith(LOGO_PREFIX) or len(logo) > MAX_LOGO_STORED_CHARS):
            raise HTTPException(503, "The saved clinic logo needs to be replaced by your doctor.")
        return {"logo_base64": logo}
    except HTTPException:
        raise
    except Exception as exc:
        raise logo_database_error(exc) from None


# Doctor only: checks the image and saves it on the clinic record.
def save_clinic_logo(current_user, value):
    clinic_id = require_clinic_doctor(current_user)
    logo = normalize_clinic_logo(value)
    try:
        rows = (
            db.new_client(db.SECRET_KEY)
            .table("saas_tenants")
            .update({"logo_base64": logo})
            .eq("id", clinic_id)
            .eq("is_active", True)
            .execute()
            .data
        )
        if not rows:
            raise HTTPException(403, "Your clinic is unavailable.")
        return {"logo_base64": logo}
    except HTTPException:
        raise
    except Exception as exc:
        raise logo_database_error(exc) from None


# PUT /api/clinic/logo: limits the request size, then saves the logo.
@router.put(
    "/logo",
    openapi_extra={
        "requestBody": {
            "required": True,
            "content": {"application/json": {"schema": ClinicLogoRequest.model_json_schema()}},
        }
    },
)
async def upload_clinic_logo(
    request: Request, response: Response, current_user: dict = Depends(get_current_user)
):
    require_clinic_doctor(current_user)
    response.headers["Cache-Control"] = "no-store"
    body = await read_json_body(
        request,
        MAX_LOGO_REQUEST_BYTES,
        "Send the logo as JSON.",
        "Logo request is too large. Choose a file no larger than 1 MB.",
    )
    try:
        payload = ClinicLogoRequest.model_validate_json(body)
    except ValidationError:
        raise HTTPException(
            422, "Provide one valid logo_base64 image; extra fields are not accepted."
        ) from None
    return await run_in_threadpool(save_clinic_logo, current_user, payload.logo_base64)
