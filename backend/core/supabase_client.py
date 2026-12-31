"""Supabase configuration and fresh clients shared by all backend modules."""

import os
from http.cookiejar import CookieJar, DefaultCookiePolicy
from pathlib import Path
import httpx
from dotenv import load_dotenv
from supabase import create_client
from supabase.client import ClientOptions

try:
    from supabase_auth.errors import AuthApiError
except ImportError:
    from gotrue.errors import AuthApiError

# Preserve the existing configuration file; never move/copy its credentials.
load_dotenv(Path(__file__).resolve().parents[1] / "login" / ".env")


# Reads a required value from the .env file.
def setting(name):
    value = os.getenv(name)

    if not value:
        raise RuntimeError(f"Missing environment variable: {name}")

    return value


SUPABASE_URL = setting("SUPABASE_URL")
PUBLISHABLE_KEY = setting("SUPABASE_PUBLISHABLE_KEY")
SECRET_KEY = setting("SUPABASE_SECRET_KEY")


# One pool of network connections for all requests. Opening a new connection to Supabase
# costs time, so an open one is used again for up to a minute.
# Only the connection is shared: every client below sends its own key and user token with
# each request. No cookies are kept, so nothing passes from one request to the next.
CONNECTIONS = httpx.Client(
    timeout=30,
    follow_redirects=True,
    limits=httpx.Limits(max_keepalive_connections=20, keepalive_expiry=60),
    cookies=CookieJar(DefaultCookiePolicy(allowed_domains=[])),
)


# Makes a fresh Supabase client with the given key.
def new_client(key):
    return create_client(
        SUPABASE_URL,
        key,
        options=ClientOptions(
            persist_session=False,
            auto_refresh_token=False,
            httpx_client=CONNECTIONS,
        ),
    )


# A client that acts as the signed-in user, so that the database rules apply to them.
def user_client(token):
    client = new_client(PUBLISHABLE_KEY)
    client.postgrest.auth(token)
    return client
