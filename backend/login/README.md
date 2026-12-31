# Login and Account Management — Design Notes and LLD Draft

**Project:** EyeNova B2B SaaS  
**Location:** backend/login  
**Updated:** 2026-12-26, Asia/Kolkata  
**Status:** Running LLD; user-reported local database, login, and authenticated account checks have passed. Production and negative-path verification remain pending.

**Current tenancy rule:** One account belongs to exactly one clinic. A clinic is one SaaS customer with its own doctor, staff and facilities. Clinic choice is resolved by the backend, never selected in the browser. Section 23 supersedes earlier multi-clinic account examples.

## 1. Purpose and Working Agreement

Keep the agreed requirements, explanations, SQL, and developing low-level design together so
the user can understand the system while writing the backend themselves.

- Initial backend code was supplied in chat for the user to copy. Later frontend requests explicitly authorized project file changes, recorded in sections 20–21.
- The initial documentation request changed only this README. Later authorized implementation changes are recorded below.
- SQL shown here is reference code for the Supabase SQL Editor, not a migration already executed.
- Continue updating this document when login decisions change; distinguish confirmed requirements
  from proposed implementation details and review items.

## 2. Confirmed Requirements

1. The visible login fields are **User ID and password**, not email and password.
2. There are two initial application roles: doctor and staff.
3. A doctor can create staff accounts for their clinic.
4. A doctor can change their own password.
5. A doctor can reset a staff member's password only when authorized in that staff member's clinic.
6. Staff cannot create accounts, assign roles, or reset another user's password.
7. Supabase is the selected provider for this login prototype.
8. Start with tables and database verification, then implement the local backend one step at a time.
9. Passwords must not be stored in plaintext or exposed to doctors/staff as readable values.

Staff changing their own password has not been decided. Do not interpret silence as a restriction
that Supabase's standard self-service Auth API automatically enforces.

## 3. Latest Direction Versus Earlier Spec Kit Documents

Earlier files in specs/001-auth-login and the original constitution describe organization-code/email
login, a custom password_hash field, opaque application sessions, and additional roles. Those files
are historical draft context; they have not been rewritten by this documentation request.

This running draft records the user's newer User ID/Supabase direction. Before implementation is
treated as constitution-compliant, reconcile the earlier artifacts, especially:

| Earlier assumption | Current direction / review item |
| --- | --- |
| User enters organization code and email | User enters login_id and password; clinic context comes from authorized memberships |
| Application stores password_hash | Supabase Auth owns credential storage; public.auth_users has no password column |
| Custom opaque session design | Supabase session lifecycle is the new dependency; browser cookie/token delivery still needs a design decision |
| Receptionist/doctor/clinic_admin/pharmacist roles | Doctor/staff only for this increment |
| ctrl_password_hash names custom persistence target | Proposed ctrl_password is a transient credential input; record this explicit binding exception before metadata publication |
| Database-per-tenant provisioning/routing already planned | Only the identity tables in one Supabase project are addressed here; no clinic database or routing infrastructure is provisioned |

The canonical SQL below uses the original constitution's 3–40 character tenant slug limit.
The earlier chat example allowed up to 50; the narrower limit is recorded here to remove that drift.
Subscription enforcement remains a production requirement in the original constitution but is outside
this initial login database smoke test. Passing the smoke test does not establish production readiness.

## 4. What Supabase Auth Does

Supabase Auth already owns the managed **auth.users** table and credential/session handling.
Our **public.auth_users** is a separate application-profile table with a similar name.

```text
auth.users                   Supabase-managed identity and credentials
public.auth_users            Our login ID and display profile
public.auth_memberships      Our clinic-specific role assignment
public.saas_tenants          Our clinic/organization registry
```

Do not create, overwrite, or manually insert password fields into Supabase's managed Auth tables.
Use supported Auth/Admin APIs to create accounts or change credentials.

Supabase password sign-in accepts email or phone, not an arbitrary username. To present User ID login:

```text
User types login_id + password
    -> Backend resolves public.auth_users.login_id
    -> Backend obtains the linked managed Auth identity using its UUID
    -> Backend uses that Auth identity's internal email with password sign-in
    -> Supabase verifies the password
    -> Backend verifies active profile, clinic, and membership
```

The person does not type an email. A Supabase Auth account still needs an internal email identity for
this chosen adapter. Whether provisioning uses a real recovery email or a generated internal alias
is not finalized. Generated aliases would not provide ordinary email-delivered recovery.
The first doctor's Dashboard setup can use an administrator-supplied email while their visible User ID
remains doctor01. Do not expose a public login-ID-to-email lookup endpoint.

## 5. Identifiers Explained

| Name | Example | Meaning |
| --- | --- | --- |
| id | UUID generated by Supabase Auth | Internal account identity; used for relationships |
| login_id | doctor01 | Human-readable User ID entered at login |
| full_name | Example Doctor | Display name; not an identifier |
| tenant_id | Clinic UUID | Organization to which a membership belongs |
| user_id | Account UUID | Account to which a membership belongs |
| role | doctor or staff | Permissions inside that organization |

UUID primary keys stay stable if a login ID or display name later changes. Rename behavior has not
yet been approved; do not implement it merely because the database permits an update.

Login IDs are globally unique in this draft, lowercase, 3–30 characters, starting with a letter and
containing letters, numbers, or underscores. The backend trims/lowercases login_id before lookup.
It does not trim or lowercase a password. Two clinics cannot both create staff01 under this policy.

## 6. Tables and Relationships

### 6.1 public.saas_tenants

One row represents a clinic or organization.

| Column | Type | Meaning / constraint |
| --- | --- | --- |
| id | UUID | Primary key, generated automatically |
| tenant_name | VARCHAR(150) | Required nonblank display name |
| tenant_slug | VARCHAR(40) | Required unique organization code; 3–40 lowercase characters |
| is_active | BOOLEAN | Defaults to true; inactive clinic cannot use protected application features |
| created_at | TIMESTAMPTZ | Automatic creation timestamp |

### 6.2 public.auth_users

One row represents an application profile for an existing Supabase Auth identity.

| Column | Type | Meaning / constraint |
| --- | --- | --- |
| id | UUID | Primary key AND foreign key to auth.users.id; deliberately the same value |
| login_id | VARCHAR(30) | Required globally unique visible User ID |
| full_name | VARCHAR(150) | Required nonblank display name |
| is_active | BOOLEAN | Defaults to true; checked by application authorization |
| created_at | TIMESTAMPTZ | Automatic creation timestamp |

There is no email or password column in this public profile. The linked managed identity supplies
the internal email and password verification through supported Auth APIs.

### 6.3 public.auth_memberships

One row gives a user a role in a clinic.

| Column | Type | Meaning / constraint |
| --- | --- | --- |
| id | UUID | Primary key, generated automatically |
| tenant_id | UUID | Foreign key to public.saas_tenants.id |
| user_id | UUID | Foreign key to public.auth_users.id |
| role | VARCHAR(20) | doctor or staff only |
| is_active | BOOLEAN | Defaults to true |
| created_at | TIMESTAMPTZ | Automatic creation timestamp |

Each user_id is unique across auth_memberships: one account has one clinic and one role. Many different accounts can belong to the same clinic. For existing databases, apply the reviewed migration in section 23; adding this reference rule to the document does not apply it remotely.

```text
auth.users.id
    -> public.auth_users.id
        -> public.auth_memberships.user_id

public.saas_tenants.id
    -> public.auth_memberships.tenant_id
```

Example using shortened IDs only for explanation:

| Tenant | User | Login ID | Membership role |
| --- | --- | --- | --- |
| T001 / EyeNova | U001 | doctor01 | doctor |
| T001 / EyeNova | U002 | staff01 | staff |
| T002 / Another clinic | U003 | doctor02 | doctor |

doctor01 may manage staff01 in T001. doctor02 does not gain that permission by being a doctor in T002.

## 7. Canonical Fresh-Database SQL

Run once in Supabase SQL Editor only when these public application tables do not already exist.
The managed auth.users table must already be present, as it is in a Supabase project.
Do not run this CREATE script over existing application tables or drop them to force a rerun.

```sql
BEGIN;

CREATE TABLE public.saas_tenants (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    tenant_name VARCHAR(150) NOT NULL
        CHECK (length(trim(tenant_name)) > 0),
    tenant_slug VARCHAR(40) NOT NULL UNIQUE
        CHECK (tenant_slug ~ '^[a-z][a-z0-9_]{2,39}$'),
    is_active BOOLEAN NOT NULL DEFAULT TRUE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE public.auth_users (
    id UUID PRIMARY KEY
        REFERENCES auth.users(id) ON DELETE CASCADE,
    login_id VARCHAR(30) NOT NULL UNIQUE
        CHECK (login_id ~ '^[a-z][a-z0-9_]{2,29}$'),
    full_name VARCHAR(150) NOT NULL
        CHECK (length(trim(full_name)) > 0),
    is_active BOOLEAN NOT NULL DEFAULT TRUE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE public.auth_memberships (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    tenant_id UUID NOT NULL
        REFERENCES public.saas_tenants(id) ON DELETE RESTRICT,
    user_id UUID NOT NULL
        REFERENCES public.auth_users(id) ON DELETE CASCADE,
    role VARCHAR(20) NOT NULL CHECK (role IN ('doctor', 'staff')),
    is_active BOOLEAN NOT NULL DEFAULT TRUE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT auth_memberships_tenant_user_unique
        UNIQUE (tenant_id, user_id),
    CONSTRAINT auth_memberships_one_clinic_per_user
        UNIQUE (user_id)
);

CREATE INDEX auth_memberships_user_id_idx
    ON public.auth_memberships(user_id);

ALTER TABLE public.saas_tenants ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.auth_users ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.auth_memberships ENABLE ROW LEVEL SECURITY;

REVOKE ALL ON TABLE
    public.saas_tenants, public.auth_users, public.auth_memberships
FROM PUBLIC, anon, authenticated;

GRANT SELECT ON TABLE
    public.saas_tenants, public.auth_users, public.auth_memberships
TO authenticated;

GRANT SELECT, INSERT, UPDATE, DELETE ON TABLE
    public.saas_tenants, public.auth_users, public.auth_memberships
TO service_role;

CREATE POLICY auth_users_read_own
ON public.auth_users FOR SELECT TO authenticated
USING (
    id = (SELECT auth.uid())
    AND is_active = TRUE
);

CREATE POLICY auth_memberships_read_own
ON public.auth_memberships FOR SELECT TO authenticated
USING (
    user_id = (SELECT auth.uid())
    AND is_active = TRUE
    AND EXISTS (
        SELECT 1 FROM public.auth_users AS u
        WHERE u.id = (SELECT auth.uid())
          AND u.is_active = TRUE
    )
);

CREATE POLICY saas_tenants_read_own
ON public.saas_tenants FOR SELECT TO authenticated
USING (
    is_active = TRUE
    AND EXISTS (
        SELECT 1 FROM public.auth_memberships AS m
        WHERE m.tenant_id = saas_tenants.id
          AND m.user_id = (SELECT auth.uid())
          AND m.is_active = TRUE
    )
);

COMMIT;
```

The SQL intentionally allows signed-in clients to read only their active profile, memberships,
and permitted clinics. There are no client INSERT/UPDATE/DELETE grants or policies for these tables.
The trusted backend uses elevated access for account management and must authorize each caller
before using it. Elevated access bypasses RLS; the policies do not perform that backend check for us.

These policies do not disable the Supabase Auth account itself when is_active becomes false.
They restrict these application-table reads; the backend must also enforce active status and
handle Auth sessions according to the later revocation design.

## 8. First Doctor and Clinic Setup

The first doctor is provisioned by the operator. There is no unrestricted create-doctor endpoint.

1. Run the fresh-database SQL above.
2. Insert a clinic and copy its returned id:

```sql
INSERT INTO public.saas_tenants (tenant_name, tenant_slug)
VALUES ('EyeNova Clinic', 'eyenova')
RETURNING id, tenant_name, tenant_slug;
```

3. In Supabase Authentication -> Users -> Add user, create the doctor's Auth account and copy its UID.
   Set the account up so it is eligible to sign in under the project's confirmation policy.
4. Replace both placeholders below with real UUIDs, then create the profile and membership:

```sql
BEGIN;

INSERT INTO public.auth_users (id, login_id, full_name)
VALUES (
    '<DOCTOR_AUTH_USER_UUID>'::UUID,
    'doctor01',
    'Doctor Name'
);

INSERT INTO public.auth_memberships (tenant_id, user_id, role)
VALUES (
    '<CLINIC_UUID>'::UUID,
    '<DOCTOR_AUTH_USER_UUID>'::UUID,
    'doctor'
);

COMMIT;
```

The public profile's id is copied from Auth, not independently generated. The membership's id
is independently generated because it identifies a different row: a user-clinic relationship.

## 9. If the Earlier Profile Table Already Exists Without login_id

Use this path only instead of the fresh CREATE path, after inspecting the existing table.
Do not execute it against a table that already has login_id.

```sql
ALTER TABLE public.auth_users
ADD COLUMN login_id VARCHAR(30);
```

Backfill every existing account with a distinct permitted login ID. Example for the first doctor:

```sql
UPDATE public.auth_users
SET login_id = 'doctor01'
WHERE id = '<DOCTOR_AUTH_USER_UUID>'::UUID;

SELECT id, full_name
FROM public.auth_users
WHERE login_id IS NULL;
```

Only after all accounts are populated and the final SELECT returns zero rows:

```sql
BEGIN;

ALTER TABLE public.auth_users
ALTER COLUMN login_id SET NOT NULL;

ALTER TABLE public.auth_users
ADD CONSTRAINT auth_users_login_id_unique UNIQUE (login_id);

ALTER TABLE public.auth_users
ADD CONSTRAINT auth_users_login_id_format
CHECK (login_id ~ '^[a-z][a-z0-9_]{2,29}$');

COMMIT;
```

This is a reference alteration path, not proof it matches an unknown live schema. Inspect actual
columns/constraints first. Existing tenant_slug VARCHAR(50) is a separate drift item to reconcile;
do not truncate stored values blindly.

## 10. Permission Rules

| Operation | Doctor | Staff |
| --- | --- | --- |
| Sign in as themselves | Yes | Yes |
| Create staff in their active clinic | Yes | No |
| Assign doctor role or create another doctor | Not included; operator-controlled provisioning | No |
| Change own password | Yes | Product decision pending |
| Reset a staff password | Only an authorized staff account in the same clinic | No |
| Read an existing password | No | No |
| Manage accounts in another clinic | No, unless separately authorized there | No |

Reset is not read: the doctor sets a new credential through a supported server API; an existing
password cannot be retrieved. For a global user with memberships in multiple clinics, resetting
their password affects all those memberships. The initial doctor-reset workflow must reject
multi-clinic staff identities until an explicit account-wide recovery policy is approved.

## 11. Low-Level Login Flow — Proposed

The local backend language is Python because backend/login/login.py exists. No Python web framework
or SDK version has been selected or installed by this documentation work.

1. Receive login_id and password. Enforce request size, input format, and rate limits before lookups.
2. Normalize login_id, not the password.
3. A server-only account resolver finds public.auth_users by globally unique login_id.
4. Retrieve its linked Auth account using supported Admin getUserById behavior; obtain the internal
   email without returning it through a lookup API.
5. Use a separate request-scoped Auth client to verify email/password. Never mutate a shared admin
   client's authorization state by signing a user into it.
6. Verify authenticated Auth UID equals the profile id; reject inactive/missing application profile.
7. Load active memberships joined to active tenants using server-owned checks.
8. No active membership: deny application access and do not establish a usable application session.
9. Exactly one: establish that clinic context. More than one: require explicit selection from the
   authorized membership set; never silently choose the first or trust an arbitrary tenant header.
10. Return the caller's application identity and allowed membership context. Session storage,
    cookies, CSRF, refresh and revocation behavior must be finalized before implementing this step.
11. Check current account/membership/clinic status again on protected account-management requests.

Unknown login ID, wrong password, disabled account, or no authorized membership must not reveal
which condition failed in the public login message. No password, secret key, raw session token,
or internal credential-verifier value is logged. Supabase errors are mapped to sanitized errors.

## 12. Other Account Flows — Proposed

### Doctor creates staff

```text
Verify caller's Auth identity
    -> Verify active doctor membership in selected clinic
    -> Validate full_name, login_id, and initial password
    -> Create managed Auth identity through server Admin API
    -> Insert public.auth_users profile
    -> Insert role=staff membership in caller's clinic
    -> Return minimal account confirmation, not a password or server key
```

The server fixes role=staff and derives clinic authorization. A request cannot choose a privileged
role or arbitrary clinic. Auth account creation and application-table inserts are not one ordinary
PostgreSQL transaction: define cleanup/retry handling for a partially provisioned identity.
The unique login_id constraint remains authoritative when simultaneous requests race.

### Doctor changes own password

Verify the caller, require appropriate recent authentication/current-credential verification,
then use supported authenticated Auth password-change behavior. A caller-supplied user UUID cannot
redirect this operation to another person. Reauthentication/session rotation policy needs final review.

### Doctor resets staff password

Verify caller's active doctor membership; resolve the target using its internal UUID; verify the
target is active staff in that same clinic; reject doctor targets and the unresolved multi-clinic
case; use server-only Auth Admin password update. Decide credential handover and session revocation
before rollout. Never claim resetting a password automatically logs out every existing session.

## 13. Proposed API Boundaries — Not Implemented

| Endpoint | Purpose | Authorization |
| --- | --- | --- |
| POST /api/v1/auth/login | Verify login_id/password | Unauthenticated entry; throttled |
| POST /api/v1/auth/select-tenant | Select one already-authorized membership | Verified identity with pending clinic selection |
| GET /api/v1/auth/me | Read current application identity/context | Authenticated, current active membership |
| POST /api/v1/auth/staff | Create staff in selected clinic | Active doctor membership |
| POST /api/v1/auth/change-password | Change own credential | Authenticated self; doctor confirmed, staff behavior pending |
| POST /api/v1/auth/staff/{user_id}/reset-password | Reset authorized staff credential | Doctor plus target clinic/role checks |
| POST /api/v1/auth/logout | End current application session | Current session; invalidation behavior pending |

Proposed login input:

```json
{
  "login_id": "doctor01",
  "password": "user-entered-secret"
}
```

Proposed application identity after successful single-clinic login, excluding session transport:

```json
{
  "data": {
    "user": {
      "id": "10000000-0000-4000-8000-000000000001",
      "login_id": "doctor01",
      "full_name": "Example Doctor"
    },
    "clinic": {
      "id": "20000000-0000-4000-8000-000000000001",
      "tenant_name": "EyeNova Clinic"
    },
    "role": "doctor"
  }
}
```

Error example:

```json
{
  "error": {
    "code": "INVALID_CREDENTIALS",
    "message": "User ID or password is incorrect."
  }
}
```

The examples define intended payload names, not complete implemented response/session contracts.
HTTP status mapping, rate-limit values, cookie/CSRF behavior, account creation idempotency, and error
handling for provider outages must be specified as the LLD develops.

## 14. Proposed Login Controls and Four-Layer Mapping

Screen: scr_auth_login. Route: /login. This section is a proposal for reconciling older metadata.

| UI element | Business logic | Action | Database/provider effect |
| --- | --- | --- | --- |
| ctrl_login_id: text, label User ID | Required; trim/lowercase; validate 3–30 character policy | Local blur validation; submit login_id to POST /api/v1/auth/login | Read public.auth_users.login_id VARCHAR(30) UNIQUE, then linked id UUID |
| ctrl_password: password, label Password | Required; no normalization; transient, never hydrated or logged | Submit password to same login endpoint over protected transport | Verify through Supabase Auth; no public plaintext/password_hash column |
| btn_login: button, label Login | Validate, prevent repeat clicks, apply throttling | Submit both fields, then handle allowed clinic/role context | Read active public.auth_users/auth_memberships/saas_tenants; provider owns credential/session operations |

ctrl_password is an explicitly proposed transient-provider-credential exception to strict
input-to-local-column mapping. Its name must not imply a public.password column. Do not create fake
password storage just to satisfy a naming convention. Full app_screens/app_controls replacement
rows are not generated here; the earlier published-model draft requires reconciliation first.

## 15. Verification Sequence and Expected Outcomes

### A. SQL Editor record inspection

```sql
SELECT
    u.id AS user_id,
    u.login_id,
    u.full_name,
    t.id AS tenant_id,
    t.tenant_name,
    m.role,
    u.is_active AS user_active,
    m.is_active AS membership_active,
    t.is_active AS clinic_active
FROM public.auth_users AS u
JOIN public.auth_memberships AS m ON m.user_id = u.id
JOIN public.saas_tenants AS t ON t.id = m.tenant_id;
```

Expected: doctor01 is linked to the intended clinic with role doctor. The Dashboard SQL Editor
is privileged; seeing rows here does not prove client permissions, RLS, or backend login works.

### B. Local backend connection test, when code is requested

Load Supabase URL and server credentials from backend environment variables, never source control.
Perform a deliberate minimal query against public.auth_users. A successful read establishes that
credentials, project URL, network, and table access work; it is not a successful user login.
Do not print secret keys or all user records as a connectivity check.

### C. Auth and permission tests, after implementation

- Correct User ID/password permits an active authorized user.
- Unknown ID and wrong password return the same public credential failure.
- Inactive profile, membership, or clinic denies application access.
- Staff cannot call create-staff or another-user password-reset endpoints.
- Doctor cannot create/reset staff in another clinic or change a doctor target's password.
- Changing client user_metadata cannot elevate a role; database memberships are authoritative.
- Normal signed-in clients cannot directly insert/update their role or profile login_id.
- Multiple memberships require authorized clinic selection.
- Partial staff provisioning and duplicate login-ID races are recoverable without privileged orphans.
- Password changes and account disabling follow the reviewed session-revocation behavior.

The initial documentation pass did not access the live project. Subsequent user-provided local results establish successful database health, password login, and authenticated account retrieval; see section 19. The assistant has not independently tested the live project or comprehensively verified RLS.

## 16. Open LLD Decisions and Next Step

| Decision | Current state |
| --- | --- |
| Has the earlier SQL already been executed? | User reports creating tables; successful endpoint results support the required login path, but full live schema inspection remains pending |
| First doctor/clinic created in Supabase? | User-reported login and /me results confirm doctor01 in active EyeNova Clinic |
| Internal Auth email / recovery strategy | Needs explicit choice |
| Framework, SDK and supported versions | FastAPI, Uvicorn, Supabase Python 2.x and python-dotenv selected for local prototype; exact deployment lockfile pending |
| Application session/cookie/CSRF handling | Local prototype returns access token and uses HTTP Bearer; frontend storage, refresh, logout and production transport remain pending |
| Staff self-service password change | Not decided |
| Multi-clinic staff account password-reset authority | Initially reject; policy pending |
| Password policy, rate limits, recovery, audit records | To specify; no production completeness claimed |
| Reconciliation with constitution/001 specs and metadata | Required before claiming design compliance |
| Supabase deployment versus master/tenant database routing | Login prototype only; business isolation still to reconcile |

Next: verify negative authentication and authorization cases, then design the login frontend and session lifecycle. Doctor-created staff accounts, password management and tenant-specific business endpoints remain separate implementation steps.

## 17. References

- [Supabase: managing user data](https://supabase.com/docs/guides/auth/managing-user-data)
- [Supabase: password sign-in](https://supabase.com/docs/reference/javascript/auth-signinwithpassword)
- [Supabase: server-side createUser](https://supabase.com/docs/reference/javascript/auth-admin-createuser)
- [Supabase: server-side getUserById](https://supabase.com/docs/reference/javascript/auth-admin-getuserbyid)
- [Supabase: server-side updateUserById](https://supabase.com/docs/reference/javascript/auth-admin-updateuserbyid)
- [Supabase: authenticated updateUser](https://supabase.com/docs/reference/javascript/auth-updateuser)

## 18. Change Record

| Date | Recorded change |
| --- | --- |
| 2026-12-26 | Consolidated chat explanations into this running design draft; User ID login replaces visible email input; Supabase-managed credentials retained; no application code changed |


## 19. Local Backend Implementation and Verification Update

### 19.1 Scope and evidence

Application code was supplied in chat for the user to copy into backend/login/login.py.
The user ran the local server and supplied successful results for all three endpoints below.
This update records those observations; it does not claim an independent live database audit.
No passwords, API keys, access tokens, or refresh tokens are stored in this document.

| Endpoint | Purpose | Current evidence |
| --- | --- | --- |
| GET /health/db | Read at most one ID from each of the three login tables using the backend key | User screenshot shows HTTP 200; table access check passed |
| POST /api/auth/login | Verify User ID/password and active application membership | User supplied access-token response for doctor01 and active EyeNova Clinic doctor membership |
| GET /api/auth/me | Validate supplied bearer token and read current account/memberships | User explicitly confirmed success and supplied account/membership response |

The observed account is doctor01, display name Doctor, with role doctor in EyeNova Clinic.
This does not imply that arbitrary doctors, staff permissions, negative paths, or all tenant-isolation cases have been tested.

### 19.2 Local files and environment

- login.py: FastAPI application, credential model, Supabase client factory and endpoints.
- .env beside login.py: SUPABASE_URL, SUPABASE_PUBLISHABLE_KEY, SUPABASE_SECRET_KEY.
- .env must be ignored by Git. Never copy actual secrets into documentation or frontend code.
- Dependencies: fastapi, uvicorn[standard], supabase>=2.18,<3, python-dotenv.
- Supabase 2.x error import compatibility: supabase_auth.errors.AuthApiError with fallback to gotrue.errors.AuthApiError on older installed SDK versions.
- Local command from the project root:

```bash
python -m uvicorn login:app --app-dir backend/login --reload --host 127.0.0.1 --port 8000
```

ClientOptions disables session persistence and automatic refresh. Each call creates its own client;
the privileged lookup client is separate from the password-sign-in client.
This prototype returns only an access token, its type and lifetime; no refresh endpoint exists yet.

### 19.3 First-doctor provisioning

1. Operator creates the initial password account through Supabase Authentication > Users.
2. Operator creates the clinic in public.saas_tenants.
3. Operator inserts public.auth_users using exactly the managed Auth account UUID and visible login_id.
4. Operator links user_id and tenant_id in public.auth_memberships with role doctor.

Table creation alone does not create a login identity. Run bootstrap inserts once; inspect existing rows before rerunning. Passwords belong to Supabase Auth, never a public profile table.
Internal email was used for this initial Auth account; the user's login screen still accepts login_id.

### 19.4 Password-login execution

```text
POST /api/auth/login {login_id, password}
  -> Pydantic checks required types and bounds
  -> Trim/lowercase login_id; preserve password exactly
  -> Backend key looks up public.auth_users by login_id
  -> Reject missing/inactive profile with generic 401
  -> Auth admin API obtains internal identity by profile UUID
  -> Separate publishable-key client calls sign_in_with_password
  -> Check returned Auth UUID matches profile UUID
  -> Read active memberships joined to active tenants
  -> Deny no active membership with 403
  -> Return access_token, token_type, expires_in, user, memberships
```

Successful response includes Cache-Control: no-store. Credentials remain request-only.
Account-not-found and incorrect credentials share a public error message; timing-enumeration hardening and endpoint rate limiting remain pending.
A clinic is not selected implicitly: response lists allowed memberships. Future endpoints must validate the selected clinic against those memberships.

### 19.5 Protected-account execution

```text
GET /api/auth/me
Authorization: Bearer <access_token>
  -> HTTPBearer extracts credentials; missing credentials produce 401
  -> get_current_user dependency calls Supabase Auth get_user(token)
  -> Derive user_id only from the validated Auth result
  -> Publishable-key client's PostgREST authorization uses the user token
  -> Query own active profile under existing RLS policies
  -> Query own active memberships joined to active clinics under RLS
  -> Return user and memberships; Cache-Control: no-store
```

The /me path does not use the backend secret for database queries. Its authenticated database
requests rely on the earlier SELECT grants and RLS policies. Merely decoding a JWT locally is not the verification mechanism.
This endpoint establishes authenticated identity and available memberships; it does not grant blanket doctor permissions to other endpoints.

### 19.6 API outcomes

| Status | Meaning |
| --- | --- |
| 200 | Health check, login or authenticated account lookup succeeded |
| 401 | Missing/invalid/expired bearer token, or login credential failure |
| 403 | No permitted active account/membership; exact handling differs between login and /me as recorded above |
| 422 | Request validation failed, such as a missing password |
| 429 | Supabase Auth rate limit surfaced; our own login throttling still needs implementation |
| 503 | Dependency, configuration or database operation failed; internal details are not returned |

### 19.7 Swagger and common local errors

- / has no route: GET / returns 404; open /docs or /health/db instead.
- Entering /api/auth/login in the address bar sends GET and returns 405. Use POST through /docs.
- Could not import module login: run from backend/login or specify --app-dir backend/login from project root.
- Attribute app not found: save complete application code, including app = FastAPI(...), in login.py.
- /docs Authorize appears when the saved protected route uses Depends with HTTPBearer.
  Save the new imports and full endpoint, verify server reload, then refresh /docs.
- To test /me: sign in, copy the token privately, paste the token alone into Swagger Authorize,
  then execute GET /api/auth/me. Swagger adds the Bearer prefix.
- Do not paste passwords or bearer tokens into screenshots, chat, source files or the LLD.

### 19.8 Remaining work

- Test missing, altered and expired tokens; inactive profile, clinic and membership; unauthorized tenant selection and staff/doctor role boundaries.
- Design frontend session storage and transport, expiry handling, refresh and logout behavior.
- Add reusable tenant/role authorization for each protected clinic action.
- Implement doctor-created staff provisioning and password management with rollback/retry policy.
- Add application login throttling, appropriate audit events, recovery and deployment configuration.
- Reconcile prototype decisions with the constitution and metadata-driven screen specifications.
- UI login screen remains unimplemented in this increment; proposed controls are ctrl_login_id, ctrl_password and btn_login.

### 19.9 Python SDK references

- [Initialize a client](https://supabase.com/docs/reference/python/initializing)
- [Password sign-in](https://supabase.com/docs/reference/python/auth-signinwithpassword)
- [Admin identity lookup](https://supabase.com/docs/reference/python/auth-admin-getuserbyid)
- [Validate token through get_user](https://supabase.com/docs/reference/python/auth-getuser)
- [API keys](https://supabase.com/docs/guides/getting-started/api-keys)

Change record, 2026-12-26: Added local FastAPI implementation decisions, first-doctor bootstrap,
user-reported successful health/login/me checks, bearer-token flow, troubleshooting and remaining work.


## 20. Initial Frontend and Staff Provisioning (UI Rendering Superseded by Section 21)

### 20.1 Implemented scope

Both eyenova_prescription_main.html and eyenova_prescription_printonlynotes.html are now entry
points for the same doctor login and team-access frontend. The EyeNova logo is extracted from
the original main HTML; the navy/teal palette follows the existing notes application shell.
Each original body is preserved inside an inactive legacy-prescription-template. Its scripts do
not execute, so the old browser-only credential system and seeded accounts do not grant access.
The original prescription workflows are not exposed in this login-only increment. Pre-change
files are saved under .backups/doctor-portal-* before installation.

### 20.2 Files and serving

| File | Responsibility |
| --- | --- |
| Both original HTML entry files | Original styling/clinical markup retained, inactive legacy body, active auth-portal mount and shared asset references |
| frontend/auth/portal.js | Metadata-driven forms, same-origin API calls, doctor membership selection, staff creation/listing, loading/errors and session expiry |
| frontend/auth/portal.css | Responsive login and doctor team-access appearance |
| frontend/auth/screens.json | Local app_screens/app_controls registry used by the form renderer |
| frontend/auth/logo.png | Existing EyeNova logo, reused without an external image service |
| backend/login/login.py | Existing authentication plus doctor-authorized staff endpoints and allowlisted frontend serving |
| backend/login/requirements.txt | Local backend dependencies |
| tests/test_accounts.py | Mocked backend permission, validation and partial-failure checks |
| tests/test_portal_browser.py | Real browser/HTTP checks with fake account APIs and dummy configuration |

FastAPI serves /, /login, /doctor and the main HTML filename through the main entry file.
The notes HTML filename has its own allowlisted route. /assets/auth serves only the dedicated
public asset directory. The project root, backend files and .env are not mounted as static files.
Frontend requests use the same origin as FastAPI; no wildcard CORS rule or browser secret is needed.
Open http://127.0.0.1:8000/login through the running server rather than opening HTML with file://.

### 20.3 Screen/control mapping

The JSON registry uses the names app_screens and app_controls for the prototype, but these are
local metadata collections, not database tables. Moving metadata into the database engine and
reconciling the original constitution remains pending. No app_screens/app_controls migration
was executed by this change.

| Screen/control | Business rule | Action | Persistence |
| --- | --- | --- | --- |
| scr_auth_login / ctrl_login_id | Required; normalize on backend | POST /api/auth/login with login_id/password | Lookup public.auth_users.login_id |
| scr_auth_login / ctrl_password | Required; preserve exact password | Same POST, then GET /api/auth/me | Transient; Supabase Auth verifies credential |
| btn_login | Block duplicate submissions; require doctor membership before showing workspace | Submit metadata-rendered login form | No direct DB write |
| scr_auth_users_create / ctrl_full_name | Nonblank; at most 150 characters | POST /api/staff | public.auth_users.full_name |
| scr_auth_users_create / ctrl_login_id | Globally unique; lowercase 3–30 characters with existing naming pattern | Same POST | public.auth_users.login_id; unique constraint handles races |
| scr_auth_users_create / ctrl_password | 8–128 characters; include a letter and a number; Supabase policy also applies | Same POST | Supabase Auth API only; no public password field |
| ctrl_password_confirmation | Must match initial password | Client-only check; excluded from request | No DB column; transient UI exception |
| ctrl_tenant_id | Show only validated doctor memberships | Select clinic; GET /api/staff?tenant_id=<uuid> | public.auth_memberships.tenant_id; backend rechecks permission |
| btn_create_staff | Staff role fixed on server; verify clinic doctor before privileged operations | POST /api/staff | Auth identity, public.auth_users, public.auth_memberships |
| scr_auth_users_list / btn_refresh_staff | List only staff belonging to authorized clinic | GET /api/staff?tenant_id=<uuid> | Read auth_memberships joined to auth_users |
| btn_logout | Clear in-memory token, account and expiry timer | Show login screen | No browser persistence; does not revoke already issued bearer tokens |

### 20.4 Session and doctor-only UI

Login submits credentials to the existing backend, then calls /api/auth/me. Only memberships with
role doctor are shown in the clinic selector. A single doctor clinic is selected immediately;
multiple doctor memberships allow switching the target clinic explicitly. A staff account can
authenticate through the existing API but is rejected by this doctor-only frontend; a separate
staff workspace is not part of this increment.

Access token stays in JavaScript memory only. No token, password or account session is written
to localStorage, sessionStorage or IndexedDB by the new frontend. Reload requires signing in
again. The UI returns to login shortly before the supplied token lifetime elapses and on a 401
from a protected request. Back/forward cache restoration also returns to login. Requests and
sensitive responses use no-store. Sign-out clears the local application state; server-side token
revocation, refresh and production session transport remain future work.

### 20.5 Staff list API

GET /api/staff?tenant_id=<uuid> requires bearer authentication through get_current_user.
require_clinic_doctor verifies a current doctor membership for that exact tenant before using
an admin client. Query filters auth_memberships by tenant_id and role=staff and joins auth_users.
Response is {staff: [{id, login_id, full_name, is_active, created_at}]}; no email, password or token
is returned. is_active combines profile and membership activity. Staff and other-clinic doctors
receive 403; missing credentials receive 401.

### 20.6 Staff create API

POST /api/staff accepts {tenant_id, full_name, login_id, password}. Extra fields, including role,
are rejected. Role is always staff. tenant_id must be a UUID and must match a verified doctor
membership. Required fields and password shape are validated on the server, independently of UI.

```text
Authenticated request
  -> get_current_user verifies token/profile/active clinic memberships
  -> require_clinic_doctor authorizes the specified clinic
  -> Check globally unique login_id in public.auth_users
  -> Auth admin create_user using initial password and unique internal email alias
  -> Insert public.auth_users using the new Auth UUID
  -> Insert public.auth_memberships for selected clinic with role staff
  -> Return 201 with new profile, tenant_id and role; never password or alias
  -> Refresh the visible staff list
```

The internal alias is staff-<random uuid>@accounts.eyenova.invalid and email_confirm is true.
This is a deliberate username-only provisioning decision for this increment. No real recovery
email is collected; email recovery for these aliases is unavailable. Password-management and
recovery endpoints remain unimplemented and must be designed before operational rollout.
No database migration is needed when the earlier three-table schema and Auth cascade foreign
keys are present. The implementation uses supported Supabase Auth admin APIs, not Auth-table SQL.

Duplicate login IDs return 409, including unique-constraint races. If a profile or membership
write fails after identity creation, the backend attempts to delete only that newly created Auth
identity; the designed cascade foreign keys remove its associated profile/membership. If cleanup
fails, it logs the identity UUID for operator reconciliation and attempts to deactivate the
incomplete profile. Cross-service operations are not one transaction: process crashes, ambiguous
network outcomes and failed compensation still require reconciliation. A durable provisioning
workflow is a production follow-up, not a guarantee supplied by this prototype.

Validation failures return 422 without reflecting rejected input/password values. Supabase rate
limits return 429; dependency failures return sanitized 503. Browser double-submit protection
reduces accidental repeats but is not a durable idempotency mechanism. After a timeout, refresh
the staff list before retrying creation.

### 20.7 Verification and limits

Completed locally against staged files:

- 12 mocked backend tests: same-clinic doctor authorization, staff/other-clinic denial, fixed-role
  request shape, field/password validation, duplicate prevention, successful provisioning shape,
  failure cleanup, cleanup fallback, tenant-scoped listing, missing-token denial, sanitized errors.
- Actual local HTTP checks: both HTML routes and assets load; unauthenticated protected routes
  deny access; requests cannot retrieve backend .env through frontend/static routes.
- Headless Chrome desktop/mobile tests: both HTML entries, inactive old auth scripts, empty and
  incorrect login, doctor-only role gate, staff password mismatch, creation/list refresh, duplicate
  IDs, user-supplied names rendered as text, expiry/401, sign-out and refresh-to-login.
- Inspected rendered desktop screenshots and checked mobile document width for overflow.

Account APIs were mocked for browser tests. No live staff account was created by the assistant.
User's earlier live doctor login and /me successes remain the live evidence. The new provisioning
path requires a deliberate manual test through the user's Supabase project. External SMTP or
recovery has not been tested. This is a local login/team-access increment, not a completed SaaS
or clinical-record tenant-isolation implementation.

Restart the existing server after installation, then use /login. There is no additional frontend
build command. Existing doctor credentials continue to be entered privately by the user.

Change record, 2026-12-26: Added the two-file frontend integration, shared local metadata, same-origin
serving, doctor-only staff list/create APIs, local session behavior, validation/compensation logic,
test evidence and remaining production limitations. Application code changes are now explicitly
authorized by the user's frontend request; the earlier documentation-only agreement describes
the prior phase and no longer limits this implementation increment.


## 21. Direct HTML Forms and Essential JavaScript — Current Frontend

User direction, 2026-12-26: put the forms directly in HTML and keep JavaScript only for API calls
and essential interactions. This explicitly supersedes the runtime metadata/form-renderer choice
in section 20 for this frontend increment. The earlier constitution's metadata-driven UI rule
requires reconciliation; the current requested UI is static HTML, not database-driven rendering.

### 21.1 File responsibilities

- Both eyenova_prescription_main.html and eyenova_prescription_printonlynotes.html now contain the
  actual login and staff forms, labels, inputs, buttons, clinic selector, message containers,
  table headings, empty/loading states and a staff-row HTML template.
- frontend/auth/portal.css continues to own the same responsive appearance.
- frontend/auth/portal.js binds existing forms to API requests, switches visible views, displays
  returned account/staff data safely using textContent, checks password confirmation, toggles
  password visibility and handles expiry/sign-out. It does not generate form or page markup.
- frontend/auth/screens.json is removed because it is no longer used. There is no metadata fetch
  or runtime form renderer. No new framework, build step, or database schema change was added.
- Existing backend endpoints, role/tenant checks and staff-provisioning behavior are unchanged.

### 21.2 HTML controls and submission

login-form submits login_id and password to POST /api/auth/login through the existing JavaScript
handler. staff-form submits full_name, login_id, password and the authorized selected tenant_id
to POST /api/staff. Password confirmation stays client-only. HTML required, minlength, maxlength
and pattern attributes perform basic browser validation; backend validation remains authoritative.
JavaScript is still required to send JSON and attach the bearer token. Merely having visible HTML
forms does not provide a no-JavaScript authentication flow.

Both forms remain in the DOM, with the doctor workspace hidden before verified doctor login.
Therefore their IDs must be unique: the login inputs retain ctrl_login_id/ctrl_password while
staff inputs use ctrl_staff_login_id/ctrl_staff_password. The staff controls retain name=login_id
and name=password and data-control-name=ctrl_login_id/ctrl_password to document column/control
bindings. Other controls retain their earlier names. Visibility is presentation only; backend
get_current_user and require_clinic_doctor enforce actual access.

### 21.3 Session and async behavior

The token remains in memory only; reload requires login. Sign-out clears both forms, password
reveal state, staff rows and displayed account/clinic details. Clinic changes clear the staff form
and reload the list. Version counters prevent late responses from an older session or list request
from overwriting the current view. Existing expiry/401 handling and password-creation checks remain.

### 21.4 Verification

- JavaScript syntax check passed.
- Existing 12 mocked backend checks passed unchanged.
- Browser checks passed for desktop/mobile, both entry HTML files, successful/error login,
  password mismatch, staff creation and duplicate IDs, safe text display, doctor-only access,
  session expiry/401, sign-out and reload-to-login.
- With JavaScript disabled, each HTML file still contains a visible login form and a real staff
  form inside the hidden workspace. This specifically verifies direct HTML rather than JS generation.
- The removed screens.json returns 404, and the frontend no longer requests it.
- Live Supabase mutations were not performed by these tests; API responses were mocked.

Pre-change frontend/doc/test files are backed up under .backups/html-forms-* before installation.
Use the same running backend and /login URL; refresh the browser after the update.

Change record, 2026-12-26: Replaced runtime form/page generation with direct HTML in both requested
files, reduced JavaScript to API/data/session interactions, removed unused metadata JSON and updated
the browser tests and this LLD. Backend and CSS are unchanged in this simplification.


## 22. Staff Login (Earlier Clinic Selector Superseded by Section 23)

User direction, 2026-12-26: implement staff login after the user successfully created an active
staff account through the doctor portal. This increment adds staff sign-in and an account
workspace only; patient registration, visit creation and queue management remain future features.

### 22.1 Files and routes

| Item | Responsibility |
| --- | --- |
| staff_login.html | Direct HTML staff login form and hidden staff account dashboard; no doctor create-account form or legacy prescription scripts |
| GET /staff/login and GET /staff | Allowlisted FileResponse for staff_login.html, with Cache-Control: no-store |
| Both existing doctor HTML files | Added a visible link to the staff login; retain existing doctor forms/workflows |
| frontend/auth/portal.js | Shared essential interactions; selects staff or doctor UI according to the page's data-portal-role attribute and validated memberships |
| frontend/auth/portal.css | Shared responsive look plus account details and upcoming-workflow labels |
| Existing POST /api/auth/login and GET /api/auth/me | Authenticate either user type and verify active profile/clinic memberships; no new credential table or SQL needed |

The page's data-portal-role is presentation configuration, not an authorization authority.
The server's role/tenant checks continue to protect staff-management endpoints. Public HTML
contains no account data until authenticated requests complete. The staff file contains no
Supabase secret or account-management controls.

### 22.2 Staff login use case

Use Case ID: UC-AUTH-STAFF-LOGIN. Actor: active staff user provisioned by their clinic doctor.
Preconditions: backend running, linked Supabase Auth identity and public profile exist, and at
least one active staff membership belongs to an active clinic.

```text
Open /staff/login (or use Staff sign in link on doctor page)
  -> Enter the assigned User ID and password
  -> POST /api/auth/login verifies credentials
  -> GET /api/auth/me verifies the returned token and current memberships
  -> Filter memberships to role staff
  -> If none remain, clear token and show staff-only login error
  -> Show account details and staff clinic selector
```

The doctor page still accepts only doctor memberships. A doctor-only account cannot open the staff
workspace. A user with both roles may use either page where they hold the corresponding role.
The staff dashboard never calls GET or POST /api/staff; those remain doctor-only management APIs.

### 22.3 Staff screens and controls

| Screen/control | UI purpose | Action / data source |
| --- | --- | --- |
| scr_auth_staff_login / ctrl_login_id | Visible staff User ID, required | login-form name=login_id, POST /api/auth/login |
| scr_auth_staff_login / ctrl_password | Password, required and transient | login-form name=password, same POST; verified by Supabase Auth |
| btn_login | Submit credentials | Login then /api/auth/me; opens staff-workspace only for validated staff memberships |
| ctrl_staff_tenant_id | Select an active staff clinic | Options come from verified /me memberships; updates displayed clinic only |
| btn_verify_staff_session | Refresh account and membership validity | GET /api/auth/me; rechecks selected staff clinic and updates account details |
| btn_logout | Local sign-out | Clear in-memory credentials/account state and sensitive displayed fields; show staff login |
| Doctor sign in / Staff sign in links | Navigate between public login entry points | /login and /staff/login; no token is persisted across navigation |

Staff workspace displays the actual profile full name, login_id, selected clinic name and staff
role. For one clinic, the sole permitted option is selected. For multiple clinics, switching only
changes account-context display; it does not access clinical records. Future business endpoints
must independently validate the requested tenant and role.

### 22.4 Error and session behavior

- Missing fields use native HTML validation; incorrect credentials show the backend's generic error.
- Doctor-only credentials on staff page show a staff-account requirement; staff-only credentials
  on doctor page show the existing doctor-account requirement.
- Invalid/expired tokens during account refresh return to staff sign-in.
- A 403 on account refresh, or a selected clinic that no longer has a staff membership, clears
  the workspace and requests sign-in again rather than silently selecting another clinic.
- Transient service failures show an error and allow account refresh to be retried.
- Access token remains in JavaScript memory; reload/navigation requires sign-in. Local logout
  does not revoke already issued tokens, consistent with section 21's prototype session design.
- Version checks prevent a late refresh from writing account details after logout or session change.

No staff-facing patient API or data table was added. Patient registration and Visits & queue are
static descriptions explicitly marked Coming next, with no fake counts or working links implied.

### 22.5 Verification

- JavaScript/Python syntax checks and all 12 existing mocked backend checks passed.
- Headless Chrome checked real /staff/login and /staff routes with mocked account APIs.
- Staff cases covered: invalid password, valid login, account data display, no doctor controls or
  doctor account API calls, multiple staff clinics and switching, refresh preserving selected
  clinic, doctor-role rejection, revoked access, removed membership, 401, token lifetime expiry,
  logout clearing account details and reload-to-login.
- Existing doctor sign-in and staff create/list tests passed as regressions.
- Desktop/mobile screenshots were inspected and mobile width checked for overflow.
- JavaScript-disabled checks confirm the staff login is actual HTML and the dashboard starts hidden.
- Tests used dummy Supabase configuration and API interception; no live accounts were created or
  modified by the assistant. The user's existing staff account is ready for a manual sign-in test.

Restart the local backend after saving, then open http://127.0.0.1:8000/staff/login and use the
staff User ID/password assigned in the doctor portal. No extra SQL, frontend build or new package
is required for this increment. Files are backed up under .backups/staff-login-* before installation.

Change record, 2026-12-26: Added separate direct-HTML staff login and basic account dashboard,
shared role-specific session handling, doctor-to-staff navigation, static serving routes, tests
and documentation. Preserved existing doctor permissions and account-provisioning behavior.


## 23. One Clinic per Account — Corrected SaaS Model

Confirmed user direction, 2026-12-26: multiple independent clinics use the SaaS. Each clinic has
its own doctor, staff, facilities and future clinical data. Each account belongs to one clinic.
A facility is part of that clinic, not an additional tenant membership for the same account.
Earlier UI dropdowns and multi-clinic account examples are superseded by this section.

### 23.1 Intended onboarding and current scope

```text
SaaS platform
  -> Clinic A: doctor account -> staff accounts, facilities and clinic records
  -> Clinic B: another doctor account -> separate staff, facilities and clinic records

Intended onboarding:
Doctor signs up -> enters clinic profile -> clinic + doctor membership created
Doctor signs in -> manages only that clinic -> creates staff inside the same clinic
Staff signs in -> accesses only the clinic assigned by the doctor
```

This increment corrects the existing authentication, staff-provisioning and frontend model.
Public doctor signup and clinic-profile onboarding (name/logo/address/contact), facility tables
and business-data APIs are still unimplemented. Current clinic names come from saas_tenants;
the existing EyeNova image remains application branding, not a claimed uploaded clinic logo.
No clinical tenant-isolation implementation is implied by this account-level change.

### 23.2 Backend-derived clinic

resolve_account_clinic(user_id) queries all auth_memberships rows for the server-verified account
UUID using the backend client. It counts inactive rows too. Exactly one membership must exist,
its role must be doctor or staff, and both membership and clinic must be active. Ambiguous,
unassigned, inactive or inconsistent membership configuration denies application access with 403.
This check is used on login and every get_current_user call; an inactive second membership cannot
be hidden by an active-only query. Browser input is not used to resolve the clinic.

Successful login and /me now expose:

```json
{
  "user": {"id": "account UUID", "login_id": "assigned User ID", "full_name": "Display name"},
  "clinic": {"id": "clinic UUID", "tenant_name": "Clinic name"},
  "role": "doctor or staff",
  "memberships": ["exactly one verified membership, retained for earlier API consumers"]
}
```

The example is schematic: memberships contains the existing membership object, not a literal
string, and login also returns its token fields. New frontend code uses clinic and role directly.

### 23.3 Staff management contract

| Action | New request | Server behavior |
| --- | --- | --- |
| List staff | GET /api/staff with bearer token | Resolve caller's clinic; require doctor; filter rows to that clinic |
| Create staff | POST /api/staff with full_name, login_id, password | Resolve caller's clinic; require doctor; insert new staff membership in that clinic |
| Caller supplies tenant_id in create JSON | Rejected with 422 | Extra-field validation rejects clinic selection and role overrides |
| Caller supplies tenant_id in list query | Rejected with 400 after doctor authorization | No query-selected clinic is used |
| Staff attempts account management | Rejected with 403 | No privileged query or write is performed |

New staff inherit the doctor's one assigned clinic automatically. The response may include the
server-derived tenant_id for confirmation, but the client neither chooses nor submits it.
The existing global login-ID uniqueness and partial-provisioning cleanup behavior are unchanged.

### 23.4 Direct HTML changes

Both doctor HTML files and staff_login.html now display a read-only Your clinic panel containing
account-clinic-name. The former ctrl_tenant_id/ctrl_staff_tenant_id select elements, option-building
logic and change events are removed. Staff creation/list requests no longer send a tenant_id.
Forms remain directly in HTML and JavaScript retains only essential API/session/data interactions.
On refresh, staff role and clinic UUID must match the session's assigned clinic; changed or revoked
access returns to login. No other clinic is silently selected.

### 23.5 Database migration

File: db/migrations/001_one_clinic_per_account.sql.

- Adds UNIQUE(user_id) to public.auth_memberships. The old tenant_id/user_id uniqueness remains valid.
- Enforces at most one membership per account, including inactive memberships; many users may share
  one clinic. Backend checks enforce the additional requirement of exactly one active assignment.
- Locks membership writes while checking for existing duplicate user_id rows and adding the rule.
- Refuses conflicting data without deleting or reassigning any account.
- Can be rerun safely when the single-column unique constraint already exists.
- The fresh-install SQL in section 7 is updated to include the same rule.

**Live application status:** The assistant saved and tested this SQL but did not execute it against
Supabase. The user must run it through the project's Supabase SQL Editor. If it reports conflicts,
review those accounts explicitly; do not automatically delete or pick a membership. Existing normal
one-clinic doctor/staff records need no recreation. Until the migration is applied, the backend
rejects ambiguous accounts, while the database itself still needs the new uniqueness constraint.

### 23.6 Verification

- 19 mocked backend tests passed, including verified one-clinic login/me, inactive extra membership
  rejection, missing/inactive/invalid membership denial, inherited clinic provisioning, caller tenant
  override rejection, doctor-only staff management and tenant-scoped listing.
- Doctor/staff browser regression suite passed with no clinic selectors, correct read-only names,
  no tenant_id in staff requests, correct role gates, refreshed/revoked access, expiry and sign-out.
- PostgreSQL 16 temporary-cluster tests passed: duplicate/inactive-membership preflight aborts without
  data loss; clean migration and rerun succeed; a second account in one clinic is allowed; assigning
  an existing account to another clinic is rejected.
- JavaScript/Python syntax checks passed. Live Supabase mutation was not performed by these tests.

Tests are tests/test_accounts.py, tests/test_portal_browser.py and tests/test_one_clinic_migration.py.
The SQL test requires local PostgreSQL 16 binaries and runs only in a disposable cluster under /tmp.
Pre-change files are backed up under .backups/single-clinic-* before installation.

Change record, 2026-12-26: Corrected the tenancy model to one clinic per account, removed clinic
selectors, derived staff tenancy on the server, added guarded membership uniqueness SQL and updated
tests/LLD. Doctor signup, clinic profile/logo onboarding and facility/business workflows remain next
features rather than being represented as completed.


## 24. Bounded Base64 Clinic Logo Storage

User direction, 2026-12-26: save each clinic's logo as Base64 in the database for later reuse, with
an upload/storage limit. This adds a doctor-managed logo form and saved logo display; public
signup and other clinic-profile fields remain a separate feature.

### 24.1 Storage and limits

| Layer | Rule |
| --- | --- |
| Original upload | At most 1 MiB (1,048,576 bytes); PNG, JPEG or WebP; non-animated |
| Request body | At most 1,450,000 bytes, checked while streaming as well as from Content-Length |
| Source dimensions | At most 4,000,000 pixels and 4096 pixels on either side before decoding/resizing |
| Normalization | Pillow validates actual format, corrects EXIF orientation, preserves transparency, resizes within 512 x 512 maintaining aspect ratio, and re-encodes WebP at quality 85 |
| Stored image bytes | At most 256 KiB (262,144 bytes), checked after conversion |
| Stored Base64 data URL | At most 349,551 ASCII bytes including data:image/webp;base64, prefix; roughly 342 KB |
| Database | public.saas_tenants.logo_base64 TEXT NULL with CHECK constraint on prefix, Base64 format, encoded length and decoded byte length |

Base64 is not a password or encryption. It is an image representation. The size rule applies to
both incoming original bytes and the stored normalized image; storing raw original Base64 without
normalization is not this implementation. No original filename, EXIF, password or uploaded source
file is stored. A clinic has one logo value, and a new successful upload replaces it.

Migration: db/migrations/002_clinic_logo_base64.sql. It adds the nullable column without changing
existing clinic/account records, installs an idempotent constraint and notifies PostgREST to refresh
its schema cache. It is saved and tested locally but has not been applied to live Supabase.
Run it in Supabase SQL Editor before saving a logo. Existing users do not need to be recreated.

### 24.2 API and authorization

| Endpoint | Actor | Behavior |
| --- | --- | --- |
| GET /api/clinic/logo | Authenticated active doctor or staff | Return {logo_base64: data URL or null} for the account's assigned clinic only |
| PUT /api/clinic/logo | Doctor only | Accept {logo_base64: original image data URL}, validate/normalize, update the caller's assigned clinic and return the normalized value |

Both endpoints derive the clinic UUID from get_current_user; no caller-selected tenant is used.
The PUT model rejects additional fields, including tenant_id. Staff cannot read/process an upload
body through the write handler or change clinic logos. Existing service-key calls are server-only.
Responses use Cache-Control: no-store. No Base64 is added to every login/me response: the frontend
fetches it separately after login/account refresh, avoiding repeated image payloads for ordinary
permission checks and future API calls.

PUT reads bounded request chunks before parsing JSON. Pillow checks the decoded content rather
than trusting the browser's MIME string and rejects SVG, GIF, unsupported/corrupt content, excessive
dimensions and animated files. Image processing/DB writes run in a worker thread rather than the
async request loop. Limits are independently enforced by UI, backend and database constraints.

- 403: staff write attempt or unavailable clinic.
- 413: oversized request, original bytes or normalized output.
- 415: unsupported request content type (JSON is required).
- 422: invalid request fields, image content/encoding or dimensions.
- 503: storage unavailable or logo migration not yet applied; no database internals are returned.

### 24.3 HTML controls and reuse

Both doctor HTML files contain scr_saas_tenants_logo_update and the direct HTML clinic-logo-form.
ctrl_logo_base64 is a file input; JavaScript checks file size/type, reads it as a data URL and sends
PUT JSON. btn_save_clinic_logo shows in-progress state and prevents accidental double submission.
No JavaScript generates the form markup. It remains inside the authenticated doctor workspace.

Every workspace contains a data-clinic-logo image slot and a placeholder alongside the clinic name.
The slot displays only the bounded normalized WebP data URL returned by the API. Doctor upload
updates the displayed logo after the successful database response. Staff see the saved value on
sign-in or Refresh account, with no upload controls. Application EyeNova branding remains separate.
Logout clears the displayed logo and upload form. Session/version checks prevent a stale logo read
from replacing a newer upload or restoring an image after sign-out. A missing migration or logo does
not prevent ordinary login; the doctor gets an actionable storage message and the placeholder stays.
The same authenticated GET endpoint can later supply the clinic image for future screens/reports;
those clinical/report features were not added here.

### 24.4 Dependencies and tests

Pillow>=10.4,<14 is added to backend/login/requirements.txt. Install into the project's active .venv
before starting the backend. Pillow must have WebP support, as supplied by the installed wheel.

- 12 new mocked logo tests passed: normalized allowed formats and aspect ratio, alpha preservation,
  original/encoded size bounds, MIME/content mismatch, unsupported/corrupt/animated images, pixel
  bounds, staff denial, bounded streamed requests, tenant override rejection, upload dispatch,
  clinic-scoped read/write and missing-schema error handling.
- All 19 existing authentication/one-clinic/provisioning tests passed.
- Chrome regression tests passed for file-size/type rejection before upload, schema-error retry,
  successful upload/data URL display, staff retrieval of the saved logo, logout clearing, doctor
  and staff role/session flows, desktop/mobile and direct-HTML forms.
- PostgreSQL 16 tests passed in a disposable local cluster: migration and rerun, existing null logo,
  exact decoded 256 KiB boundary (including equal encoded lengths for different padding), valid
  roundtrip, oversized/malformed data rejection and preservation of existing clinic data.
- No live Supabase logo was written by these tests. Browser storage responses were mocked.

Tests: tests/test_clinic_logo.py and tests/test_clinic_logo_migration.py, plus updated browser suite.
Pre-change files are backed up under .backups/clinic-logo-* before installation.

References: [Pillow image formats](https://pillow.readthedocs.io/en/stable/handbook/image-file-formats.html#webp),
[PostgreSQL text types](https://www.postgresql.org/docs/current/datatype-character.html).

Change record, 2026-12-26: Added bounded Base64 logo storage, doctor upload/static form, clinic-local
read/reuse by doctor and staff, image normalization, migration, dependency and test/LLD updates.
Live SQL application remains a user action, distinct from saving the implementation files.


## 25. Backend Split by Responsibility

User direction, 2026-12-26: split the growing login.py into maintainable modules while sharing
login between doctor and staff. This is a structural refactor: API contracts, role/clinic rules,
logo limits, frontend behavior and existing database schemas are unchanged.

### 25.1 Current files

```text
backend/
  __init__.py              Python package marker
  main.py                  FastAPI setup, routers, validation errors, health and page routes
  auth.py                  Shared password login and /api/auth/me
  staff.py                 Doctor-only staff list/create and partial-provisioning cleanup
  clinic.py                Clinic logo read/upload, image validation, normalization and limits
  dependencies.py          Bearer verification, one-clinic resolution and doctor permission checks
  supabase_client.py       Existing environment configuration, SDK error compatibility and client factory
  README.md                Short startup/file guide
  login/
    login.py               Compatibility entry point exposing backend.main.app only
    .env                   Existing private configuration; unchanged, not copied into new modules
    requirements.txt       Existing backend dependency list
    README.md              This running LLD
```

### 25.2 Request flow

```text
Uvicorn -> backend.main.app
  -> auth.router      /api/auth/login and /api/auth/me
  -> staff.router     GET/POST /api/staff
  -> clinic.router    GET/PUT /api/clinic/logo
  -> main routes      /health/db and allowlisted public HTML/assets

Protected request
  -> dependencies.get_current_user
  -> Supabase Auth verification and own profile check
  -> dependencies.resolve_account_clinic
  -> feature handler + doctor check where needed
  -> supabase_client.new_client for the required scoped operation
```

All modules use the same supabase_client module, preserving the fresh-client behavior and avoiding
shared mutable Auth sessions. Dependencies do not import routers or main; feature routers depend
on shared checks/configuration; main composes the application. Doctor/staff login logic is not
duplicated. Pydantic request models stay beside their owning feature, so field rules remain easy
to locate. Image conversion and Base64 helpers stay in clinic.py rather than the authentication file.

### 25.3 Startup and configuration

Recommended from the project root:

```bash
python -m uvicorn backend.main:app --reload --host 127.0.0.1 --port 8000
```

The prior command remains supported:

```bash
python -m uvicorn login:app --app-dir backend/login --reload --host 127.0.0.1 --port 8000
```

The small compatibility file adds the project root to the import path when needed and imports
backend.main.app. It does not contain authentication or account-management logic. Both entry points
expose the same application. Configuration still loads backend/login/.env using a path derived
from supabase_client.py, independent of the terminal working directory. No key or password is
hardcoded, printed or moved. Existing process environment values retain their prior precedence.

### 25.4 API compatibility

Public OpenAPI before/after refactoring was compared and is exactly equal, including paths,
methods, request/response declarations, model validation and HTTPBearer security configuration.
Public page and asset paths are unchanged. The validation handler still strips rejected inputs
so passwords/Base64 cannot be echoed in Pydantic validation failures. No SQL, live account changes,
frontend rewrite or new dependency was needed.

### 25.5 Verification

- 19 account tests passed against auth/staff/dependencies/main and the shared client factory.
- 12 logo tests passed against clinic.py in the project's virtual environment.
- 2 actual HTTP startup tests passed for new and legacy entry points launched outside the project
  directory: docs/page/static routes, protected-route denial, error sanitization and OpenAPI paths.
- Existing Chrome desktop/mobile regression suite passed through the legacy entry point, covering
  doctor/staff login, role gates, one-clinic behavior, staff provisioning/listing, logo upload/reuse,
  session expiry/logout and direct HTML forms.
- Python compile checks passed. API/storage tests use dummy configuration and mocks, not live
  Supabase mutations. Database migrations were unchanged, so database tests were not rerun.

Account tests now patch backend.supabase_client.new_client rather than the removed monolithic
login module. Logo tests import backend.clinic for the feature functions. The new HTTP smoke suite
is tests/test_backend_startup.py. Pre-change files are saved under .backups/backend-split-*.

Change record, 2026-12-26: Extracted backend modules and APIRouters, retained existing startup through
an app-only compatibility file, preserved environment loading and API behavior, updated tests and
this LLD. All previous implementation descriptions refer to these new owning modules where code
was formerly described as residing in login.py.


## 26. Logo presentation correction and living LLD (26 December 2026)

The fixed `/assets/auth/logo.png` references were removed from the active doctor, notes and staff portal forms. Public sign-in pages show application text only. After authentication, existing `/api/clinic/logo` loading populates both the workspace header and clinic-summary images from the own-clinic `saas_tenants.logo_base64` value. Missing logos remain hidden; no sample-logo fallback is used. Logout clears both image locations. No additional JavaScript or database schema changes were needed. Legacy prescription templates remain inactive.

The current senior-review report is `lld_documnet/EyeNova_Low_Level_Design_Draft_0.2.docx`, with PDF/Markdown companions. It records the user-authorized deletion of the test clinic and doctor01/staff1; these accounts no longer exist. Doctor registration remains a planned feature.


## 27. Doctor create-account page and onboarding (27 December 2026)

Current LLD: `lld_documnet/EyeNova_Low_Level_Design_Draft_0.3.docx`. Earlier statements that signup is unimplemented are historical.

### Setup and flow

1. Run `db/migrations/003_clinic_registration_details.sql` in Supabase SQL Editor. It adds nullable address VARCHAR(1000) and phone_number VARCHAR(25), then reloads the API schema. Both columns were confirmed missing remotely; the assistant did not execute this SQL. Migration 002 already supplies logo_base64.
2. Start/restart the usual FastAPI server. Open `http://127.0.0.1:8000/register`, or use Create doctor account on doctor login.
3. Supply full name, clinic name, optional clinic address/phone, unique User ID, password/confirmation and optional hospital logo. No fixed image is shown.
4. POST /api/auth/register validates a bounded JSON body, profile/clinic fields and optional actual image. It checks schema readiness before Auth creation. Role and tenant overrides are forbidden.
5. Server creates managed Auth identity with a unique internal doctor alias, generated clinic UUID/slug, public.auth_users profile and one doctor membership. The optional logo uses existing bounded WebP/Base64 normalization.
6. On 201, the form/passwords clear and a sign-in link appears. No session token is returned. Sign in normally to manage staff and show the saved logo.

### Contracts and recovery

Request: {full_name,clinic_name,clinic_address?,clinic_phone_number?,login_id,password,logo_base64?}. Confirmation/file-name values are not sent. Response: {message,user:{id,login_id,full_name},clinic:{id,tenant_name},role:doctor}. 409 duplicate; 422 validation; 413 oversized; 415 wrong content type; 429 provider throttle; 503 missing schema/dependency error. No password/provider internals echoed.

A later provisioning failure compensates only that attempt's new Auth identity/clinic. If cleanup fails, log generated identifiers and attempt deactivation. These operations are not one database transaction. Durable idempotency/reconciliation, public-registration abuse controls and recovery contact/password-reset features remain pending before production. On uncertain network completion, try signing in before creating another account.

### Verification

Eight registration backend tests, 19 existing account tests, 12 logo tests and both startup entry-point tests passed. Chrome registration checks covered public navigation, static HTML forms with JavaScript disabled, confirmation mismatch, duplicate retry, success clearing and desktop/mobile layout; APIs mocked. Existing doctor/staff browser regressions passed. No live account creation or SQL migration was performed.


## 28. Backend feature folders and current LLD (27 December 2026)

Current report: `lld_documnet/EyeNova_Low_Level_Design_Draft_0.4.docx` with PDF/Markdown companions. It is a standalone EyeNova report covering registration/login and the current incremental design. Historical paths in earlier entries are superseded by this layout:

- app/main.py: application setup, routers, errors, health and pages.
- auth/routes.py: shared doctor/staff login and account verification.
- registration/routes.py: new clinic and doctor account.
- staff/routes.py: doctor-managed staff accounts.
- clinic/routes.py: saved hospital-logo validation and retrieval.
- core/dependencies.py: verified identity, clinic scope and role permissions.
- core/supabase_client.py: environment loading and fresh SDK clients.

Every feature folder includes a README and __init__.py. backend/main.py is only a stable entry-point wrapper; backend/login/login.py retains the earlier startup command. Environment settings and requirements remain in backend/login/. Both startup commands and the complete OpenAPI contract were preserved. No schema change or remote write was needed for this organisation.

Verification: 19 account, 12 logo, 8 registration and 2 startup checks passed. Doctor/staff and registration browser flows passed using mocked APIs. Migration 003 application and live registration remain to be confirmed; no replacement test accounts were created automatically.


## 29. Staff patient search, registration and editing (27 December 2026)

Current LLD: `lld_documnet/EyeNova_Low_Level_Design_Draft_0.5.docx`, with PDF/Markdown companions. Module: `backend/patients/routes.py` plus `schemas.py`. Direct forms: `staff_login.html`; essential interactions: `frontend/patients/patients.js` with responsive CSS.

### Setup and use

Run `db/migrations/004_clinic_patients.sql` in Supabase SQL Editor. It creates the clinic-owned patient table, staff access helper, RLS, restricted column grants, audit trigger and create RPC. The script is rerunnable for its own schema and safely rejects an older table without tenant ownership. It never backfills, deletes or reassigns existing patient data. No live migration was executed by the assistant.

Sign in as staff, choose Open patients, search by name/phone/patient number, then View / edit an existing row or Register a new patient after checking search results. Enter exact DOB or approximate age, not both; approximate age maps to an estimated birth year in Asia/Kolkata. Phone is optional and shared family numbers are allowed. Patient registration does not create a visit or queue entry.

### API and persistence

- GET /api/patients: q (2–100), search_by (name/phone/patient_number), page (0–400); returns {patients,page,has_more}, 25/page. Literal ILIKE terms; no raw OR interpolation.
- POST /api/patients: {first_name,surname?,date_of_birth,estimated_birth_year,phone_number?,address?,registration_request_id,allow_possible_duplicate?}; returns 201 {patient}.
- GET /api/patients/{UUID}: own-clinic patient or 404.
- PUT /api/patients/{UUID}: full editable fields + expected_version; returns saved patient, 409 for a stale version or 404 for missing/foreign. No delete endpoint.

Patient identity/tenant/audit/number fields cannot be supplied. A verified user-token client, explicit tenant filters, active staff membership and RLS enforce clinic scope. The insert RPC authorizes its caller and locks retry keys and exact name/birth candidates. Matching candidates warn with 409; a deliberately confirmed separate person can still register. Same retry key/clinic returns its original record without creating another, even if input changes before retry. Start a new registration for a genuinely new person.

SQL stamps created/updated actor and timestamps, protects immutable fields and increments version on edits. Actor FKs restrict deletion of referenced users; no audit-history table is included. New patient storage is pending live setup; 503 includes migration guidance. 401/403 return the UI to login and clear private patient state.

### Verification

Ten patient API tests passed. A temporary PostgreSQL 16 suite passed real tenant RLS, staff-only and inactive/ambiguous access denial, safe migration rerun/preflight, concurrent duplicate/retry locking, family phones, audit, immutable fields and stale updates. Patient Chrome checks passed search/create/duplicate confirmation, retry-key reuse, edit conflict/reopen, approximate age, XSS-safe text rendering, mobile scrolling, logout/private-data reset and denied access. APIs were mocked; no remote patients were read or written. Existing 41 backend/startup checks and doctor/staff/registration browser flows also passed.

Next: tenant-safe clinic_visits and clinic_queue_entries design and implementation.


## 30. Doctor left-menu layout (27 December 2026)

Current LLD: `lld_documnet/EyeNova_Low_Level_Design_Draft_0.6.docx`. Both doctor HTML entry pages now expose Clinic staff, Create staff account and Clinic settings as separate left-navigation buttons. Only the selected panel is visible; Clinic staff is the default after login. Headings/breadcrumbs and the active item match the selection. Clinic name/logo and Sign out remain visible in the header/context area. Settings currently contains the hospital-logo form; no new clinic-detail editing API was added.

The mobile Menu button toggles the inline navigation; selecting an item or pressing Escape closes it. Standard aria-current/expanded/controls state and heading focus support keyboard use. Forms remain directly in HTML; shared portal.js contains only essential menu/panel interactions in addition to existing API/session logic. No backend or SQL changes were needed.

All three browser suites passed using mocked APIs: existing doctor/staff actions and logo upload, patient workflows, and doctor registration. Both doctor entry pages, mobile selection/Escape, exactly one visible panel and active-item reset were checked. Legacy inactive prescription content remains unchanged.


## 31. Staff workspace structure (27 December 2026)

Current LLD: `lld_documnet/EyeNova_Low_Level_Design_Draft_0.7.docx`. Staff now opens on Patients rather than Overview. The left menu contains Patients and My account, one panel visible at a time. The patient editor replaces the search/results view, with explicit Back to patient search/Cancel. Menu selection, page heading and contextual breadcrumbs stay synchronized. My account owns staff identity details, account refresh and access messages. Duplicate overview/coming-next cards were removed.

Frontend files: staff_login.html owns all forms/panels; frontend/staff/workspace.js and workspace.css own navigation/presentation; frontend/patients/ owns patient API/form behavior. FastAPI only adds an allowlisted /assets/staff static mount. No business endpoint, permission or database migration changed. Patient drafts persist across menu sections in the same authenticated session; logout/expiry/denied access clears them and resets the next login to Patients. Mobile Menu closes on selection or Escape and exposes appropriate aria attributes.

Patient and doctor/staff browser suites passed with mocked APIs, including single-panel layout, default Patients, My account refresh/access checks, retained draft, search/editor separation, mobile and logout clearing. Both startup commands passed. No live records were modified.


## 32. Direct patient registration and live advisory matches (27 December 2026)

Current LLD: `lld_documnet/EyeNova_Low_Level_Design_Draft_0.8.docx`. Earlier statements that registration requires a successful search are superseded. Staff now has Search patients, Register patient and My account. Register patient opens immediately; the new-patient button on search is also always available.

### Typing matches

POST /api/patients/matches accepts partial first_name, surname, date_of_birth or estimated_birth_year, and phone_number. Unknown/tenant fields are rejected. At least two first-name characters or seven phone digits are needed; otherwise no database query occurs. Requests use JSON, not identifying details in URL query parameters. All reads use the staff token and explicit clinic filter with RLS.

At most three queries (nine-row limit each) check name+birth, partial name and exact normalized phone. Results are deduplicated, bounded to eight and ordered using deterministic priorities, not probabilities. Returned cards show identifying fields and reasons, without address/actor data. Name/birth ranks above phone, then name-only matches. Same family phone is advisory. No automatic merge occurs.

The frontend waits 350ms after input, clears stale choices when details change, and ignores out-of-order/editor/session responses. Use existing patient loads GET /api/patients/{id} and creates nothing. Explicit different-person confirmation is required by the UI when candidates are shown. Matching failure is stated clearly; Save remains authoritative. Logout/denied access clears all candidates and private form state.

### Save-time check / SQL 005

Run `db/migrations/005_patient_duplicate_checks.sql` after 004. It replaces only clinic_register_patient and its grants, then reloads the API schema. The exact trimmed case-insensitive full name combined with either identical birth details or the same nonblank normalized phone triggers P0002/HTTP 409 unless staff explicitly confirms a separate person. Name locks now serialize these checks even when birth details differ. Retry-key, clinic authorization and audit behavior are retained. No table/column changes or patient deletion/backfill/merge are performed. The assistant did not run this script against live Supabase.

### Validation evidence

Thirteen patient API tests and both startup tests passed. A temporary PostgreSQL suite verified upgrade reruns, save-time name+phone with differing DOB, concurrent name/phone candidates, retry keys, RLS and existing constraints. Chrome checks passed direct registration without prior search, typing suggestions, existing selection without POST create, explicit separate-person choice, save conflict/retry, stale-response rejection, approximate age, family phone, safe text, mobile and logout clearing. Existing doctor/staff portal regressions passed. APIs were mocked; no remote patient records were created.


## 33. Staff Create visit and Today’s queue (27 December 2026)

Current LLD: `lld_documnet/EyeNova_Low_Level_Design_Draft_0.9.docx`, PDF and Markdown companions. Source stays in small FastAPI route functions and Pydantic models under `backend/visits/`, shared verification/date helpers under `backend/core/`, and essential interactions under `frontend/visits/`. Forms remain direct HTML in `staff_login.html`.

Apply SQL `006_clinic_visits_and_queue.sql` after 004/005 in Supabase SQL Editor. It adds `clinic_visits` and `clinic_queue_entries`, scoped SELECT RLS, narrow atomic RPCs, same-clinic/date composite FKs, unique daily tokens and retry keys. Existing incompatible unscoped tables abort without deleting/reassigning data. The assistant did not run this against live Supabase. Missing schema returns actionable HTTP 503.

Create visit appears on saved patient results and the existing-patient editor; registration Save alone creates no attendance. Context loads the patient, today’s visit if present and the latest completed visit before today. New consultation is always the default. Only an earlier completed visit enables Follow-up, and staff still chooses. One non-cancelled visit per patient/clinic/day includes completed visits. Duplicate clicks return the persisted visit/token instead of inserting again. The same retry UUID/payload returns its original visit even if cancelled; a replacement after cancellation needs a fresh UUID and receives a higher token.

Today’s queue is a separate left-menu section with status filter, refresh and 25-row pagination. Waiting -> Called/Cancelled; Called -> Waiting/Completed/Cancelled. Completed/Cancelled are closed. Staff confirms actual consultation completion; this state alone is not a clinical note. Status RPC checks expected version and current clinic date, locks the row and updates both visit and queue states/audit/version. No automatic retry of uncertain PATCH responses; refresh to inspect saved state. Tokens are clinic-wide daily numbers, allocated under a clinic/day advisory lock. Date is fixed Asia/Kolkata; facility/doctor assignment, multiple same-day consultations and doctor intake remain later work.

All clinical calls use a fresh publishable client with the verified staff bearer token and explicit tenant filters; RLS remains effective. Tenant/actor/date/token fields cannot be selected by the caller. Logout/expiry/403 clears patient/visit/queue data and ignores late responses. No browser storage persists tokens or private patient state.

Validation: 8 visit API checks; real temporary PostgreSQL checks for migration/rerun/preflight, RLS/FKs, follow-up, atomic rollback, concurrent creation/token allocation, retry payloads, replacement and stale versions; real Chrome UI with mocked APIs for create/retry/existing visit, follow-up, statuses/conflicts/filter, mobile and access-loss cleanup. Existing 19 account, 13 patient, 2 startup and patient/doctor/staff browser regressions passed. No live clinical integration is claimed.
