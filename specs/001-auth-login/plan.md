# Implementation Plan: Tenant Staff Login

**Branch**: `001-auth-login` (logical feature only) | **Date**: 2026-12-24
**Spec**: [spec.md](./spec.md) | **Data model**: [data-model.md](./data-model.md)
**Status**: Documentation complete for review; implementation not authorized by this artifact.

## Summary

Render `scr_auth_login` at `/login` through master metadata; verify an existing global user's
credential and tenant membership; establish a fresh tenant-bound session. Permission checks
select an allowed destination. No tenant provisioning, business-data write, or application code
is part of this deliverable.

## Technical Context

| Topic | Design decision |
| --- | --- |
| Language/version | Proposed TypeScript in browser/backend; supported runtime versions must be pinned during later implementation planning, not invented as installed dependencies |
| Primary dependencies | Generic metadata renderer, component/action registries, maintained session/password library, PostgreSQL driver; no framework selected or installed |
| Storage | PostgreSQL database saas_master; tenant databases follow db_tenant_<tenant_slug> |
| Deployment | Same-origin HTTPS browser application and REST backend; tenant DB access is server-only |
| Testing | Future contract, database-isolation, authorization, metadata-rendering, keyboard/accessibility, and E2E validation; no tests generated now |
| Reference load | 50 concurrent login clients across 10 tenants, provisioned test users, warm master pool |
| Performance goal | Successful login below 2 seconds p95, excluding client transit; password-verification cost must not be reduced to satisfy this target |
| Scope | One public metadata screen, 3 inputs, 1 button, session bootstrap/read, login action |
| Existing application | Standalone HTML files are legacy context; their local browser accounts are not accepted as SaaS identities |

## Constitution Check

| Rule | Pre-design | Post-design evidence |
| --- | --- | --- |
| I. Isolation/metadata | PASS | Master-only login; membership-bound sessions; published app_screens/app_controls |
| II. Table names | PASS | All tables use saas_, auth_, app_ prefixes and plural nouns |
| III. PK id | PASS | Every table declares id uuid |
| IV. FK/lookup | PASS | tenant_id/user_id/membership_id/screen_id resolve exact targets; no public FK selector |
| V. Screen names | PASS | Explicit constitutional action-screen name scr_auth_login |
| VI. Controls | PASS | ctrl_tenant_slug, ctrl_email, ctrl_password_hash, btn_login; credential alias is declared |
| Documentation boundary | PASS | Contracts/research/validation embedded; no tasks, code, migrations, or seed execution |

## Project Structure

```text
.specify/memory/constitution.md
specs/001-auth-login/
  spec.md
  plan.md
  data-model.md
specs/002-patient-create/
  spec.md
  plan.md
  data-model.md
```

The vendored `spec-kit/` templates were inspected. No project CLI/skill invocation is claimed.
The project initially had no `.specify/` overrides, preset layers, or hooks; these seven artifacts
are the requested documentation bootstrap. No application source structure is created now.

## Phase 0: Research Decisions and Alternatives

1. **Decision:** select database-per-tenant. **Rationale:** explicit isolation boundary and supplied
   naming convention. **Alternative:** shared tables with strict tenant_id/RLS, deferred with a
   migration requirement; the two modes must not be mixed informally.
2. **Decision:** global identity plus tenant membership. **Rationale:** one person may work in more
   than one clinic. **Alternative:** copying passwords into each tenant would complicate revocation.
3. **Decision:** opaque server sessions. **Rationale:** membership revocation and one-tenant binding
   remain authoritative. **Alternative:** browser-stored bearer tokens, rejected for this baseline.
4. **Decision:** organization code is typed, not a public lookup. **Rationale:** no unauthenticated
   tenant catalogue. Use a uniform public failure for failed authentication/entitlement checks.
5. **Decision:** credential control names the stored verifier column but transports a transient
   password. **Rationale:** preserves the required column naming without storing plaintext or
   returning the verifier. A secret verification action is distinct from generic CRUD binding.
6. **Decision:** no framework dependency is selected by this architecture document. REST, metadata,
   and database contracts stand independently; runtime/toolchain choices require later review.

Sources: the [authentication guidance](https://cheatsheetseries.owasp.org/cheatsheets/Authentication_Cheat_Sheet.html)
supports generic errors; [session guidance](https://cheatsheetseries.owasp.org/cheatsheets/Session_Management_Cheat_Sheet.html)
supports cookie protection and rotation. Project-specific values are decisions, not source mandates.

## Phase 1: Screen Metadata and Rendering Contract

The **exact app_screens/app_controls rows** are in [data-model.md, Exact Login Metadata Rows](./data-model.md#exact-login-metadata-rows).
The screen has 4 controls, ordered organization code, email, password, Sign in.
Generic rendering flow: route registry -> metadata load -> schema/component/action validation ->
render -> client validation -> registered server action. No screen-specific form markup is allowed.

### Public metadata projection

`GET /api/v1/public/screens/scr_auth_login`, anonymous, request body absent.
Response 200 uses this exact envelope, with object values projected from the documented rows:

```json
{
  "data": {
    "screen": {
      "name": "scr_auth_login",
      "route": "/login",
      "title": "Sign in",
      "version": 1,
      "config": {
        "submit_action": "auth.login",
        "allow_enter_submit": true
      }
    },
    "controls": [
      {
        "name": "ctrl_tenant_slug",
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
        "name": "ctrl_email",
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
        "name": "ctrl_password_hash",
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
        "name": "btn_login",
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
  },
  "metadata_schema_version": 1
}
```

`controls` MUST contain the four documented rows projected to name, column_name,
component_type, label, placeholder, sort_order, required, validation, events, lookup, config.
An empty published control list is invalid.
Do not expose internal binding_table, secret references, user data, or database routing. Cache only
this non-personal public metadata by version. Unknown screen -> 404; disabled/invalid -> 503.

## Mandatory 4-Layer Technical Mapping Table

Payload IDs refer to complete contracts immediately below; no undeclared transport fields are implied.

| Layer 1: UI element / component / label / placeholder | Layer 2: Business logic | Layer 3: Event, exact API/method, request/response | Layer 4: Exact database, table, column, type and constraints |
| --- | --- | --- | --- |
| ctrl_tenant_slug / text / Organization code / e.g. eye_clinic | Required; trim/lowercase; 3–40 chars; first letter, then lowercase letters/digits/underscores; no existence request on blur | onBlur -> local validate_field, no HTTP; onClick btn_login -> AUTH-LOGIN POST /api/v1/auth/login; request tenant_slug; response AUTH-SUCCESS or common error | saas_master.public.saas_tenants.tenant_slug varchar(40) NN UNIQUE; resolve id uuid PK; status and saas_subscriptions entitlement checked; no tenant write |
| ctrl_email / email / Email / name@clinic.example | Required; valid email, max 254; normalize according to documented policy; membership required; no uniqueness/existence preflight | onBlur -> local validate_field, no HTTP; onClick btn_login -> AUTH-LOGIN POST /api/v1/auth/login; request email; response AUTH-SUCCESS or common error | saas_master.public.auth_users.email varchar(254) NN; lookup email_normalized varchar(254) NN UNIQUE; auth_memberships.user_id FK -> auth_users.id, tenant_id FK -> saas_tenants.id; UNIQUE(tenant_id,user_id) |
| ctrl_password_hash / password / Password / Enter your password | Required; 1–1024 UTF-8 bytes; no trim/case-fold; write-only transient value; server library verifies encoded verifier; never hydrates a stored value | onBlur -> local required/max-bytes check, no HTTP; onClick btn_login -> AUTH-LOGIN POST /api/v1/auth/login with password transport alias; no password/hash in response | saas_master.public.auth_users.password_hash text NN; verification read only, no credential write; no plaintext password column |
| btn_login / button / Sign in / none | All fields valid; rate limit; CSRF/origin; active tenant/user/membership/subscription; busy guard; no client permissions trusted | onClick or Enter -> AUTH-LOGIN POST /api/v1/auth/login, full payload below; 200 AUTH-SUCCESS; then authenticated session-context request; errors below | saas_master.public: SELECT saas_tenants/saas_subscriptions/auth_users/auth_memberships; INSERT auth_sessions (id uuid PK, membership_id uuid FK, token_hash/csrf_token_hash bytea NN, session times timestamptz); INSERT auth_login_attempts (id uuid PK, account_key/source_key text NN, result varchar(16), request_id uuid, occurred_at timestamptz); INSERT auth_audit_events (id uuid PK, user_id/tenant_id/session_id uuid FKs, event_type varchar(48), context jsonb, request_id uuid, occurred_at timestamptz); UPDATE old auth_sessions.revoked_at timestamptz; full constraints in data-model.md |

## REST Contracts

All JSON requests use Content-Type application/json. All sensitive responses use Cache-Control:
no-store. Unknown write fields return 422. Runtime values in examples are examples, not fixtures
created by this documentation. Error envelope:

```json
{"error":{"code":"AUTHENTICATION_FAILED","message":"Unable to sign in with these details.","fields":{}},"request_id":"40000000-0000-4000-8000-000000000001"}
```

### AUTH-CSRF: pre-auth bootstrap

- `GET /api/v1/auth/csrf`; no request body. Requires same-origin fetch context; response is not
  cross-origin readable and CORS does not allow arbitrary origins.
- With no authenticated session: create/refresh a 10-minute pre-auth auth_sessions row and set
  `__Host-eyenova_pre_auth`. With a valid authenticated session: rotate that session's CSRF token
  without replacing it or extending absolute lifetime.
- 200: `{"data":{"csrf_token":"opaque-runtime-value","expires_in_seconds":600}}` for pre-auth;
  authenticated response expires_in_seconds is min(600, remaining session lifetime).
- CSRF token stays in memory. No cached/shared token. Rate-limit bootstrap; 429 or 503 on failure.

### AUTH-LOGIN: submit

- `POST /api/v1/auth/login` with pre-auth cookie, `X-CSRF-Token`, and exact Origin check.
- Existing authenticated cookie may also be present; successful login replaces/revokes it.
- Request:

```json
{"tenant_slug":"eye_clinic","email":"staff@clinic.example","password":"transient-user-entered-secret"}
```

- Resolve tenant/user/membership internally; perform equivalent credential-verification work for
  unknown identities using the maintained library's dummy verifier path. Avoid publicly
  distinguishable failure messages/statuses for existence, status, or subscription failure.
- **AUTH-SUCCESS**, 200, sets `__Host-eyenova_session` and expires pre-auth cookie:

```json
{"data":{"user":{"id":"20000000-0000-4000-8000-000000000001","display_name":"Example Staff"},"tenant":{"id":"20000000-0000-4000-8000-000000000002","tenant_slug":"eye_clinic"},"role":"receptionist","permissions":["patients.create","patients.read","doctors.lookup"],"next_path":"/patients/new","expires_at":"2026-12-25T00:00:00Z"}}
```

- `next_path` is server-allowlisted, never an arbitrary input. If any of the three patient-screen
  permissions are missing, next_path is null and login shows its signed-in/no-destination state.
- No password, verifier, session cookie token, routing database, or database secret in JSON.

### AUTH-SESSION: route guard / uncertain login recovery

- `GET /api/v1/auth/session`, authenticated cookie, no body; 200 returns the AUTH-SUCCESS data
  shape with the current remaining expires_at and current permissions, not a new session.
- 401 `SESSION_REQUIRED` for expired/revoked/missing session; 403 `ACCESS_REVOKED` for an inactive
  membership/user/tenant or lost entitlement. Neither result permits patient API calls.
- After login, fetch AUTH-CSRF for the new session before an unsafe business request.

### Public error/status matrix

| HTTP | Code | Shape / behavior |
| --- | --- | --- |
| 401 | AUTHENTICATION_FAILED | Same envelope/message for all credential, membership, and entitlement failures |
| 422 | VALIDATION_FAILED | fields keyed tenant_slug, email, password; field arrays contain human-readable errors |
| 403 | CSRF_FAILED | No login write; obtain fresh pre-auth context and explicitly retry |
| 429 | RATE_LIMITED | Error envelope plus Retry-After header; generic public message |
| 503 | SERVICE_UNAVAILABLE | No new session; no fallback tenant |

### Server sequence and trust boundaries

1. Validate same-origin/CSRF, body allowlist/limits, and atomic account/source rate limits.
2. Resolve master tenant and normalized identity; verify password without logging it.
3. Check membership, role, tenant state, subscription state/expiry, and routing registry validity.
4. Commit session rotation, attempt result, and audit in one master transaction.
5. Issue cookie only after commit; clear credentials client-side on completion/failure.
6. Subsequent requests revalidate context. A session's tenant cannot be overridden by request data.

## Validation Guide (Future Execution)

Prerequisites: provision two test tenants and users; publish documented metadata; deploy the
future backend with HTTPS, reviewed secret/session libraries, and independent tenant credentials.
There is no runnable app command yet; supplying one would invent an implementation.

- Walk AUTH-E01 through AUTH-E10 and the happy path; inspect response/DB effects.
- Attempt login for an existing identity against another tenant, inactive membership, and expired
  subscription. Confirm identical public failure shape and absence of patient requests.
- Render from metadata only; disable metadata and verify no fallback login markup appears.
- Test rate limits across two backend replicas, session rotation, CSRF expiry/origin rejection,
  current-session recovery after an interrupted response, and password non-disclosure.
- Exercise supported roles; pharmacist authenticates but has null next_path.
- Measure p95 at the stated reference load; include password-verification latency.

**Design review result:** requirements, metadata, mappings, and error cases traced by inspection.
No runtime tests, load tests, security certification, or database operations have been performed.

## Dependencies, Risks, and Review Decisions

- Provisioning, subscription synchronization, production retention, and secret-manager choice are
  external dependencies; do not treat an existing local HTML login as a provisioned identity.
- Senior must approve password-only initial scope, role grants, session lifetimes, abuse limits,
  and the `ctrl_password_hash` transport convention before implementation tasks.
- Neon project linkage is not performed here. Database names are logical architecture contracts;
  capacity/limits and physical deployment mapping must be reviewed before provisioning.
- No unresolved naming exception is hidden; the constitution explicitly declares the login action
  screen and transformed secret verification binding.

## Complexity Tracking

No unapproved constitutional violation. One shared identity database plus tenant databases is
intentional; generic metadata rendering does not substitute for server authorization.
