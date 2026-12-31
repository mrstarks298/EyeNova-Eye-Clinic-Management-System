# Data Model: Tenant Staff Login

**Feature**: `001-auth-login` | **Date**: 2026-12-24 | **Status**: Design only

## Database Boundary and Ownership

All tables below live in PostgreSQL database **`saas_master`**, schema **`public`**.
Tenant clinical tables are never read during password verification. Registry rows point to
`db_tenant_<tenant_slug>` through a secret reference; no connection string is returned to a browser.
UUIDs below are illustrative metadata identifiers; no user or tenant is provisioned by this document.

## Entity Definitions

`NN` means NOT NULL; every table has the single primary key `id uuid` generated server-side.
All timestamps are `timestamptz`. Foreign-key deletion defaults to RESTRICT; history is retained.

### `saas_tenants`

| Column | Type / nullability | Constraint / meaning |
| --- | --- | --- |
| id | uuid NN | PK |
| tenant_slug | varchar(40) NN | UNIQUE; lowercase, 3–40 characters; first letter then letters/digits/underscores; immutable |
| display_name | varchar(160) NN | Tenant label |
| database_name | varchar(63) NN | UNIQUE; exactly `db_tenant_` plus tenant_slug; server-controlled |
| database_secret_ref | text NN | Secret-manager reference, never credential plaintext |
| time_zone | varchar(64) NN | Valid configured IANA timezone; example Asia/Kolkata |
| status | varchar(16) NN | active, suspended, closed |
| created_at | timestamptz NN | Server timestamp |

### `saas_subscriptions`

| Column | Type / nullability | Constraint / meaning |
| --- | --- | --- |
| id | uuid NN | PK |
| tenant_id | uuid NN | FK -> saas_tenants.id; UNIQUE: one current entitlement record per tenant |
| status | varchar(16) NN | trialing, active, past_due, suspended, cancelled |
| valid_until | timestamptz NN | Must exceed current server time for entitlement |
| updated_at | timestamptz NN | Server-controlled |

Billing history is a future table; current access is allowed only for active/trialing and
an unexpired valid_until. Other states deny login with the generic public failure.

### `auth_users`

| Column | Type / nullability | Constraint / meaning |
| --- | --- | --- |
| id | uuid NN | PK |
| email | varchar(254) NN | Canonical display/login email |
| email_normalized | varchar(254) NN | UNIQUE; application policy: trim surrounding whitespace, lowercase; no provider-specific dot/plus rewriting |
| password_hash | text NN | Encoded credential verifier from maintained Argon2id-capable library; never returned by any API |
| display_name | varchar(160) NN | Non-secret account label |
| status | varchar(16) NN | active, disabled |
| created_at | timestamptz NN | Server-generated |

The raw request property `password` is transient and is NOT a database column. The input
`ctrl_password_hash` targets verification against password_hash; it does not bind a readable value.

### `auth_memberships`

| Column | Type / nullability | Constraint / meaning |
| --- | --- | --- |
| id | uuid NN | PK |
| tenant_id | uuid NN | FK -> saas_tenants.id |
| user_id | uuid NN | FK -> auth_users.id |
| role | varchar(32) NN | receptionist, doctor, clinic_admin, pharmacist |
| status | varchar(16) NN | active, disabled |
| created_at | timestamptz NN | Server-generated |

UNIQUE(tenant_id, user_id). Index(user_id, status). Permission resolution is a server-owned,
versioned registry: receptionist/doctor/clinic_admin grant `patients.create`, `patients.read`,
`doctors.lookup`; pharmacist grants none of those three. UI metadata does not grant permissions.

### `auth_sessions`

| Column | Type / nullability | Constraint / meaning |
| --- | --- | --- |
| id | uuid NN | PK; internal identifier, not the cookie value |
| membership_id | uuid nullable | FK -> auth_memberships.id; required only for authenticated sessions |
| kind | varchar(16) NN | pre_auth or authenticated |
| token_hash | bytea NN | UNIQUE; digest of opaque cookie token; not raw token |
| csrf_token_hash | bytea NN | Digest of opaque CSRF token |
| issued_at | timestamptz NN | Server timestamp |
| last_seen_at | timestamptz NN | Throttled session activity update |
| expires_at | timestamptz NN | Absolute expiry |
| revoked_at | timestamptz nullable | Revocation timestamp |

CHECK: kind=pre_auth requires membership_id NULL; kind=authenticated requires membership_id NN.
CHECK expires_at > issued_at. Authenticated validity: not revoked, before absolute expiry, less
than 30 minutes idle; absolute lifetime 8 hours. Pre-auth lifetime 10 minutes. These are review
defaults, not deployed policy. Refresh of session context rotates CSRF; it does not extend absolute expiry.
The browser cookie contains only a library-generated opaque token. Token generation/verification
uses established libraries. Cookie name `__Host-eyenova_session`, Secure, HttpOnly, SameSite=Lax,
Path=/, no Domain. Pre-auth context uses separate `__Host-eyenova_pre_auth` cookie with same flags.

### `auth_login_attempts`

| Column | Type / nullability | Constraint / meaning |
| --- | --- | --- |
| id | uuid NN | PK |
| account_key | text NN | Server-keyed fingerprint of normalized organization+email; no raw credential |
| source_key | text NN | Server-keyed source/network fingerprint; trusted proxy handling required |
| result | varchar(16) NN | success, denied, throttled |
| request_id | uuid NN | Request correlation |
| occurred_at | timestamptz NN | Indexed with account_key and separately source_key |

No user FK is required for an attempt because the user may not exist. Counters and attempt insertion
are atomic across backend replicas. Limit: 5 failed attempts per account_key / rolling 15 minutes;
100 attempts per source_key / rolling 15 minutes. Success does not erase abuse history. Auth audit
retention and jurisdiction-specific patient retention require operational policy before go-live.

### `auth_audit_events`

| Column | Type / nullability | Constraint / meaning |
| --- | --- | --- |
| id | uuid NN | PK |
| user_id | uuid nullable | FK -> auth_users.id; NULL when identity is unknown |
| tenant_id | uuid nullable | FK -> saas_tenants.id; NULL when tenant is unknown |
| session_id | uuid nullable | FK -> auth_sessions.id |
| event_type | varchar(48) NN | login_succeeded, login_denied, session_revoked |
| request_id | uuid NN | Correlation |
| occurred_at | timestamptz NN | Server timestamp |
| context | jsonb NN | Default {}; allowlisted reason code only; no password/email/token/clinical payload |

Login success, new session creation, revocation, attempt result, and success audit commit in one
master transaction. If audit cannot commit, no new authenticated cookie is issued. Denial auditing
is best effort only when the master is unavailable; failure remains fail-closed.

## Shared Metadata Engine Schema

This schema is also used in each tenant database. No physical cross-database FK exists.
The login records below are stored ONLY in saas_master; feature 002 records are tenant-local.

### `app_screens`

| Column | Type / nullability | Constraint / meaning |
| --- | --- | --- |
| id | uuid NN | PK; stable metadata ID |
| name | varchar(120) NN | UNIQUE |
| route | varchar(180) NN | UNIQUE canonical route |
| title | varchar(160) NN | Screen title |
| database_scope | varchar(16) NN | master or tenant |
| table_name | varchar(120) nullable | Exact primary binding table; no arbitrary table access |
| action_name | varchar(64) NN | Registered screen action |
| version | integer NN | Positive published version; initially 1 |
| required_permissions | jsonb NN | Array; all listed permissions required; empty allowed only for reviewed public screen |
| config | jsonb NN | Declarative flags only |
| enabled | boolean NN | Publication gate |

### `app_controls`

| Column | Type / nullability | Constraint / meaning |
| --- | --- | --- |
| id | uuid NN | PK; stable control ID |
| screen_id | uuid NN | FK -> app_screens.id |
| name | varchar(120) NN | UNIQUE(screen_id, name); naming checked on publication |
| binding_table | varchar(120) nullable | Registry-approved table; NULL for buttons |
| column_name | varchar(120) nullable | Exact binding column; NULL for buttons |
| component_type | varchar(32) NN | Registered renderer component |
| label | varchar(120) NN | Accessible label |
| placeholder | varchar(160) nullable | NULL for actions |
| sort_order | integer NN | UNIQUE(screen_id, sort_order) |
| required | boolean NN | Basic required flag; group constraints in validation |
| validation | jsonb NN | Default {}; declarative rule descriptors |
| events | jsonb NN | Default {}; registered event/action descriptors |
| lookup | jsonb nullable | Authorized FK lookup descriptor |
| config | jsonb NN | Default {}; secret/transient/visibility and rendering flags |

Publication checks: button names use btn_ and both binding columns are NULL; inputs use ctrl_
plus column_name with binding_table NN. All named columns exist. screen_id and same-screen names
resolve. Lookup entity mapping is unambiguous; all components, actions, routes, transforms, and
validation operators are allowlisted. Publication is atomic per screen version; metadata schema
version 1 is separately validated. Unknown versions/components fail closed.

## Exact Login Metadata Rows

The following JSON describes full conceptual row values for every column above. JSON is design
data, not an executed seed. The runtime public projection omits internal binding-table and database
scope details as specified in plan.md. No additional input/button is required for this screen.

```json
{
  "app_screens": [
    {
      "id": "10000000-0000-4000-8000-000000000001",
      "name": "scr_auth_login",
      "route": "/login",
      "title": "Sign in",
      "database_scope": "master",
      "table_name": "auth_users",
      "action_name": "auth.login",
      "version": 1,
      "required_permissions": [],
      "config": {
        "submit_action": "auth.login",
        "allow_enter_submit": true
      },
      "enabled": true
    }
  ],
  "app_controls": [
    {
      "id": "10000000-0000-4000-8000-000000000101",
      "screen_id": "10000000-0000-4000-8000-000000000001",
      "name": "ctrl_tenant_slug",
      "binding_table": "saas_tenants",
      "column_name": "tenant_slug",
      "component_type": "text",
      "label": "Organization code",
      "placeholder": "e.g. eye_clinic",
      "sort_order": 10,
      "required": true,
      "validation": {
        "trim": true,
        "lowercase": true,
        "min_length": 3,
        "max_length": 40,
        "pattern": "^[a-z][a-z0-9_]{2,39}$"
      },
      "events": {
        "onBlur": {
          "action": "validate_field"
        }
      },
      "lookup": null,
      "config": {
        "autocomplete": "organization"
      }
    },
    {
      "id": "10000000-0000-4000-8000-000000000102",
      "screen_id": "10000000-0000-4000-8000-000000000001",
      "name": "ctrl_email",
      "binding_table": "auth_users",
      "column_name": "email",
      "component_type": "email",
      "label": "Email",
      "placeholder": "name@clinic.example",
      "sort_order": 20,
      "required": true,
      "validation": {
        "trim": true,
        "format": "email",
        "max_length": 254
      },
      "events": {
        "onBlur": {
          "action": "validate_field"
        }
      },
      "lookup": null,
      "config": {
        "autocomplete": "username"
      }
    },
    {
      "id": "10000000-0000-4000-8000-000000000103",
      "screen_id": "10000000-0000-4000-8000-000000000001",
      "name": "ctrl_password_hash",
      "binding_table": "auth_users",
      "column_name": "password_hash",
      "component_type": "password",
      "label": "Password",
      "placeholder": "Enter your password",
      "sort_order": 30,
      "required": true,
      "validation": {
        "min_utf8_bytes": 1,
        "max_utf8_bytes": 1024,
        "trim": false
      },
      "events": {
        "onBlur": {
          "action": "validate_field"
        }
      },
      "lookup": null,
      "config": {
        "binding_mode": "credential_verify",
        "request_field": "password",
        "hydrate": false,
        "persist_client": false,
        "autocomplete": "current-password",
        "allow_reveal": false
      }
    },
    {
      "id": "10000000-0000-4000-8000-000000000104",
      "screen_id": "10000000-0000-4000-8000-000000000001",
      "name": "btn_login",
      "binding_table": null,
      "column_name": null,
      "component_type": "button",
      "label": "Sign in",
      "placeholder": null,
      "sort_order": 40,
      "required": false,
      "validation": {},
      "events": {
        "onClick": {
          "action": "auth.login",
          "method": "POST",
          "endpoint": "/api/v1/auth/login",
          "request_contract": "AUTH-LOGIN"
        }
      },
      "lookup": null,
      "config": {
        "busy_guard": true,
        "submit": true
      }
    }
  ]
}
```

`ctrl_password_hash` uses component `password`, label Password, and `credential_verify` mode.
No existing verifier is hydrated. Its transport alias `password` is explicit metadata, not a
plaintext persistence column. The backend's login action—not a generic CRUD writer—owns verification.

## Relationships and States

```mermaid
erDiagram
    saas_tenants ||--|| saas_subscriptions : has_current_entitlement
    saas_tenants ||--o{ auth_memberships : grants
    auth_users ||--o{ auth_memberships : holds
    auth_memberships o|--o{ auth_sessions : binds
    app_screens ||--|{ app_controls : renders
```

Pre-auth session -> authenticated session means creating a fresh row/token and revoking the old
pre-auth row, never merely promoting an attacker-supplied token. Authenticated sessions transition
to revoked/expired; users/memberships/tenants are rechecked on protected requests.

## Data Integrity and Review Validation

- Repeated registration of a normalized email violates a global unique constraint; sign-up is out of scope.
- A session's tenant is derived through membership_id, never from a second mutable tenant column.
- Missing subscription/routing rows deny access; no implicit default tenant exists.
- Disabled metadata is not published; public metadata cannot contain secrets or embedded user data.
- Validate all metadata names, FK targets, and four controls against the plan before implementation.

## Sources

- [OWASP Authentication](https://cheatsheetseries.owasp.org/cheatsheets/Authentication_Cheat_Sheet.html)
  informs generic public credential failures; rate limits above are project review defaults.
- [OWASP Session Management](https://cheatsheetseries.owasp.org/cheatsheets/Session_Management_Cheat_Sheet.html)
  informs session rotation and cookie protection.
- [PostgreSQL constraints](https://www.postgresql.org/docs/current/ddl-constraints.html)
  informs primary, unique, check, and foreign-key constraints.
