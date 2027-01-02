"""FastAPI application setup, router registration, health check and public pages."""

from pathlib import Path
from typing import Awaitable, Callable
from fastapi import FastAPI, HTTPException, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from ..accounts import routes as accounts
from ..auth import routes as auth
from ..billing import routes as billing
from ..clinic import routes as clinic
from ..consultations import routes as consultations
from ..staff import routes as staff
from ..registration import routes as registration
from ..reports import routes as reports
from ..core import supabase_client as db
from ..dispensing import routes as dispensing
from ..patients import routes as patients
from ..phrases import routes as phrases
from ..prescription_paper import routes as prescription_paper
from ..rule_files import routes as rule_files
from ..visits import routes as visits
from ..visits import doctor_routes
from ..visits import history as visit_history

app = FastAPI(title="EyeNova Login API")
app.include_router(auth.router)
app.include_router(registration.router)
app.include_router(staff.router)
app.include_router(clinic.router)
app.include_router(patients.router)
app.include_router(visits.router)
app.include_router(doctor_routes.router)
app.include_router(consultations.router)
app.include_router(prescription_paper.router)
app.include_router(rule_files.router)
app.include_router(dispensing.router)
app.include_router(billing.router)
app.include_router(visit_history.router)
app.include_router(reports.router)
app.include_router(accounts.router)
app.include_router(phrases.router)

PROJECT_ROOT = Path(__file__).resolve().parents[2]
AUTH_ASSETS = PROJECT_ROOT / "frontend" / "auth"
PAGES = PROJECT_ROOT / "frontend" / "pages"
app.mount(
    "/assets/visits",
    StaticFiles(directory=PROJECT_ROOT / "frontend" / "visits"),
    name="visit-assets",
)
app.mount(
    "/assets/doctor",
    StaticFiles(directory=PROJECT_ROOT / "frontend" / "doctor"),
    name="doctor-assets",
)
app.mount(
    "/assets/staff", StaticFiles(directory=PROJECT_ROOT / "frontend" / "staff"), name="staff-assets"
)
app.mount(
    "/assets/patients",
    StaticFiles(directory=PROJECT_ROOT / "frontend" / "patients"),
    name="patient-assets",
)
app.mount("/assets/auth", StaticFiles(directory=AUTH_ASSETS), name="auth-assets")
# The speech library and model, used by the doctor's "Speak".
app.mount(
    "/assets/vendor",
    StaticFiles(directory=PROJECT_ROOT / "frontend" / "vendor"),
    name="vendor-assets",
)


# Makes the browser ask whether a style or script file has changed before using its saved copy.
# Without this, a browser can keep showing an old screen after the app is updated.
@app.middleware("http")
async def check_assets_for_updates(
    request: Request, call_next: Callable[[Request], Awaitable[Response]]
) -> Response:
    response = await call_next(request)
    if request.url.path.startswith("/assets/"):
        response.headers["Cache-Control"] = "no-cache"
    return response


# Returns input errors without echoing what the user typed (passwords, images).
@app.exception_handler(RequestValidationError)
async def safe_validation_error(request, exc):
    # Pydantic's default error can include a rejected password in its input field.
    return JSONResponse(
        status_code=422,
        content={
            "detail": [
                {"loc": list(error["loc"]), "msg": error["msg"], "type": error["type"]}
                for error in exc.errors()
            ]
        },
    )


# GET /health/db: checks that the backend can read the three login tables.
@app.get("/health/db")
def database_health():
    """Check connection and access to our three login tables."""

    try:
        admin = db.new_client(db.SECRET_KEY)

        for table in (
            "auth_users",
            "auth_memberships",
            "saas_tenants",
        ):
            admin.table(table).select("id").limit(1).execute()

    except Exception:
        raise HTTPException(
            status_code=503,
            detail="Database connection or schema check failed.",
        ) from None

    return {
        "status": "ok",
        "database": "connected",
    }


# Sends one HTML page. The pages are public; data needs a signed-in request to the API.
def page(name):
    return FileResponse(PAGES / name, headers={"Cache-Control": "no-store"})


# Doctor login page.
@app.get("/", include_in_schema=False)
@app.get("/login", include_in_schema=False)
@app.get("/eyenova_prescription_main.html", include_in_schema=False)
def doctor_login_page():
    return page("doctor_login.html")


# Doctor dashboard page.
@app.get("/doctor", include_in_schema=False)
def doctor_dashboard_page():
    return page("doctor_dashboard.html")


# Staff login page.
@app.get("/staff/login", include_in_schema=False)
def staff_login_page():
    return page("staff_login.html")


# Staff dashboard page.
@app.get("/staff", include_in_schema=False)
def staff_dashboard_page():
    return page("staff_dashboard.html")


# Serves the "create doctor account" page.
@app.get("/register", include_in_schema=False)
def doctor_registration_page():
    return FileResponse(PAGES / "doctor_register.html", headers={"Cache-Control": "no-store"})
