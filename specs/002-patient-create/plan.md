# Implementation Plan: Create a Tenant Patient

**Branch**: `002-patient-create` (logical feature only) | **Date**: 2026-12-24
**Spec**: [spec.md](./spec.md) | **Data model**: [data-model.md](./data-model.md)
**Status**: Documentation for senior review; no tasks or implementation generated.

## Summary

Render `scr_clinic_patients_create` at `/patients/new` from tenant-local metadata. Authorize
the session, validate nine inputs, resolve an optional doctor FK through a searchable lookup,
review likely duplicates, and atomically save one patient with its audit/retry outcome.
Patient registration does not create today's visit or doctor queue entry.

## Technical Context

| Topic | Design decision |
| --- | --- |
| Language/version | Proposed TypeScript browser/backend; exact framework/runtime versions remain later implementation choices |
| Primary dependencies | Shared metadata renderer/action registry, session middleware from 001, PostgreSQL driver, maintained date/Unicode/phone utilities |
| Storage | Master identity/routing in saas_master; clinical records and metadata in db_tenant_<tenant_slug> |
| Platform/project type | Same-origin HTTPS browser SaaS and REST backend; server-only database credentials |
| Testing | Future E2E, API contract, FK lookup, transaction/idempotency, concurrency, metadata, and tenant-isolation validation |
| Reference scale/load | 10 provisioned tenants, up to 100,000 patients each, 50 concurrent registrations overall; warm pools |
| Performance targets | Save below 1 second p95 excluding network; doctor lookup below 500 ms p95; duplicate checks must not be skipped to meet latency |
| Constraints | No offline patient storage; no hardcoded patient form; no cross-tenant fallback; no live database changes now |
| Scope | One screen, nine inputs, three buttons, one authorized doctor lookup, one create endpoint with review/idempotency |

## Constitution Check

| Rule | Pre-design | Post-design evidence |
| --- | --- | --- |
| I. Isolation/metadata | PASS | Trusted tenant DB routing; app_screens/app_controls are tenant-local; no client tenant selector |
| II. Table names | PASS | clinic_patients, clinic_doctors, clinic_duplicate_reviews, clinic_request_keys, clinic_audit_events |
| III. PK id | PASS | All tables use id uuid; patient_number is a separate UNIQUE business identifier |
| IV. FK/lookup | PASS | doctor_id -> clinic_doctors.id searchable dropdown; patient_id -> clinic_patients.id; actor_subject is an explicitly non-FK master identity reference |
| V. Screens | PASS | scr_clinic_patients_create; navigation targets use table-based screen names |
| VI. Controls | PASS | Nine ctrl_ names match actual columns; three btn_ controls have no column bindings |
| Documentation boundary | PASS | Seven requested artifacts only; no tasks, source, schema execution, seeds, or deployment |

## Project Structure

```text
.specify/memory/constitution.md
specs/001-auth-login/{spec.md,plan.md,data-model.md}
specs/002-patient-create/{spec.md,plan.md,data-model.md}
```

Templates came from vendored spec-kit/templates. No existing project .specify extension hooks or
template overrides were present. This plan does not claim an installed slash-command execution.
Research decisions, contracts, and validation guidance are embedded here under the user's
seven-file documentation boundary. Future source directories are intentionally not created.

## Phase 0: Research Decisions and Alternatives

1. **Decision:** tenant-local patient records. **Rationale:** IDs and all doctor FKs resolve only
   in the authenticated clinic database. **Alternative:** shared tables need separately reviewed
   tenant_id/RLS and composite relationships; not silently interchangeable.
2. **Decision:** immutable UUID plus readable patient_number. **Rationale:** safe internal linking
   and useful staff identifier. **Alternative:** user-entered patient numbers create avoidable collisions.
3. **Decision:** either exact date or approximate year. **Rationale:** preserve uncertainty;
   age changes over time. **Alternative:** storing age alone loses its reference date.
4. **Decision:** duplicates are reviewable matches, not phone uniqueness violations.
   **Rationale:** family phone sharing is valid. **Alternative:** automatic merge risks joining
   different people; no evidence supports a fuzzy confidence model in this feature.
5. **Decision:** separate transport confirmation and server-issued review token. **Rationale:** a
   client Boolean cannot prove staff reviewed the current matching payload/candidates.
6. **Decision:** idempotency and business audit share the patient transaction. **Rationale:** retries
   can recover uncertain network outcomes without duplicate inserts or unaudited patient writes.
7. **Decision:** logical master actor reference. **Rationale:** global user identities do not live
   in the tenant PostgreSQL database. **Alternative:** an impossible cross-database FK is not specified.

## Phase 1: Exact Metadata and Rendering

The complete one-screen/twelve-control row set is in
[data-model.md, Exact Patient Screen Metadata Rows](./data-model.md#exact-patient-screen-metadata-rows).

The generic renderer infers searchable_lookup from doctor_id's registered FK. Metadata supplies
its authorized lookup action/label and local validation. The server repeats all validations from
a trusted schema/action registry. Client-modified metadata cannot expand writable properties.

### Screen metadata API

- `GET /api/v1/screens/scr_clinic_patients_create`, authenticated cookie, no body or tenant header.
- Require patients.create, patients.read, doctors.lookup plus active tenant/subscription.
- Response 200 is the exact projection below. Internal routing/binding_table fields are
  omitted. All 12 controls are returned, including conditional hidden button definitions.

```json
{
  "data": {
    "screen": {
      "name": "scr_clinic_patients_create",
      "route": "/patients/new",
      "title": "New patient",
      "version": 1,
      "config": {
        "submit_action": "clinic.patients.create",
        "allow_enter_submit": true,
        "timezone_source": "session.tenant.time_zone",
        "persist_draft_client": false,
        "group_validation": [
          {
            "exactly_one_of": [
              "date_of_birth",
              "estimated_birth_year"
            ]
          }
        ]
      }
    },
    "controls": [
      {
        "name": "ctrl_first_name",
        "column_name": "first_name",
        "component_type": "text",
        "label": "First name",
        "placeholder": "Enter first name",
        "sort_order": 10,
        "required": true,
        "validation": {
          "trim": true,
          "unicode_normalization": "NFC",
          "min_length": 1,
          "max_length": 100
        },
        "events": {
          "onBlur": {
            "action": "validate_field"
          }
        },
        "lookup": null,
        "config": {}
      },
      {
        "name": "ctrl_surname",
        "column_name": "surname",
        "component_type": "text",
        "label": "Surname",
        "placeholder": "Enter surname (optional)",
        "sort_order": 20,
        "required": false,
        "validation": {
          "trim": true,
          "unicode_normalization": "NFC",
          "max_length": 100,
          "blank_to_null": true
        },
        "events": {
          "onBlur": {
            "action": "validate_field"
          }
        },
        "lookup": null,
        "config": {}
      },
      {
        "name": "ctrl_date_of_birth",
        "column_name": "date_of_birth",
        "component_type": "date",
        "label": "Date of birth",
        "placeholder": "YYYY-MM-DD",
        "sort_order": 30,
        "required": false,
        "validation": {
          "exactly_one_of": [
            "date_of_birth",
            "estimated_birth_year"
          ],
          "format": "iso_date",
          "not_future": true,
          "max_registration_age_years": 130,
          "timezone_source": "tenant"
        },
        "events": {
          "onBlur": {
            "action": "validate_field"
          },
          "onChange": {
            "action": "clear_field",
            "target": "ctrl_estimated_birth_year"
          }
        },
        "lookup": null,
        "config": {}
      },
      {
        "name": "ctrl_estimated_birth_year",
        "column_name": "estimated_birth_year",
        "component_type": "number",
        "label": "Estimated birth year",
        "placeholder": "e.g. 1985",
        "sort_order": 40,
        "required": false,
        "validation": {
          "exactly_one_of": [
            "date_of_birth",
            "estimated_birth_year"
          ],
          "integer": true,
          "year_offset_min": -130,
          "year_offset_max": 0,
          "timezone_source": "tenant"
        },
        "events": {
          "onBlur": {
            "action": "validate_field"
          },
          "onChange": {
            "action": "clear_field",
            "target": "ctrl_date_of_birth"
          }
        },
        "lookup": null,
        "config": {}
      },
      {
        "name": "ctrl_phone_number",
        "column_name": "phone_number",
        "component_type": "tel",
        "label": "Phone number",
        "placeholder": "e.g. +919876543210",
        "sort_order": 50,
        "required": false,
        "validation": {
          "blank_to_null": true,
          "normalizer": "international_phone",
          "max_length": 16,
          "pattern": "^\\+[1-9][0-9]{1,14}$"
        },
        "events": {
          "onBlur": {
            "action": "validate_field"
          }
        },
        "lookup": null,
        "config": {}
      },
      {
        "name": "ctrl_address_line1",
        "column_name": "address_line1",
        "component_type": "textarea",
        "label": "Address",
        "placeholder": "Enter street or locality",
        "sort_order": 60,
        "required": false,
        "validation": {
          "trim": true,
          "max_length": 250,
          "blank_to_null": true
        },
        "events": {
          "onBlur": {
            "action": "validate_field"
          }
        },
        "lookup": null,
        "config": {}
      },
      {
        "name": "ctrl_city",
        "column_name": "city",
        "component_type": "text",
        "label": "City",
        "placeholder": "Enter city",
        "sort_order": 70,
        "required": false,
        "validation": {
          "trim": true,
          "unicode_normalization": "NFC",
          "max_length": 100,
          "blank_to_null": true
        },
        "events": {
          "onBlur": {
            "action": "validate_field"
          }
        },
        "lookup": null,
        "config": {}
      },
      {
        "name": "ctrl_postal_code",
        "column_name": "postal_code",
        "component_type": "text",
        "label": "Postal code",
        "placeholder": "Enter postal code",
        "sort_order": 80,
        "required": false,
        "validation": {
          "trim": true,
          "max_length": 20,
          "blank_to_null": true
        },
        "events": {
          "onBlur": {
            "action": "validate_field"
          }
        },
        "lookup": null,
        "config": {}
      },
      {
        "name": "ctrl_doctor_id",
        "column_name": "doctor_id",
        "component_type": "searchable_lookup",
        "label": "Referring doctor",
        "placeholder": "Search active doctors",
        "sort_order": 90,
        "required": false,
        "validation": {
          "format": "uuid",
          "nullable": true,
          "server_check": "active_tenant_doctor"
        },
        "events": {
          "onSearch": {
            "action": "clinic.doctors.lookup",
            "method": "GET",
            "endpoint": "/api/v1/lookups/clinic_doctors",
            "debounce_ms": 300
          },
          "onSelect": {
            "action": "set_lookup_value"
          },
          "onBlur": {
            "action": "validate_field"
          }
        },
        "lookup": {
          "entity": "doctor",
          "table_name": "clinic_doctors",
          "value_column": "id",
          "label_column": "display_name",
          "action": "clinic.doctors.lookup",
          "required_permission": "doctors.lookup",
          "filter": {
            "status": "active"
          },
          "page_size": 20,
          "detail_screen": "scr_clinic_doctors_detail",
          "detail_route": "/doctors/{id}",
          "detail_navigation_enabled": false
        },
        "config": {}
      },
      {
        "name": "btn_save_patient",
        "column_name": null,
        "component_type": "button",
        "label": "Save patient",
        "placeholder": null,
        "sort_order": 100,
        "required": false,
        "validation": {},
        "events": {
          "onClick": {
            "action": "clinic.patients.create",
            "method": "POST",
            "endpoint": "/api/v1/patients",
            "request_contract": "CREATE"
          }
        },
        "lookup": null,
        "config": {
          "busy_guard": true,
          "submit": true
        }
      },
      {
        "name": "btn_confirm_create",
        "column_name": null,
        "component_type": "button",
        "label": "Confirm new patient",
        "placeholder": null,
        "sort_order": 110,
        "required": false,
        "validation": {},
        "events": {
          "onClick": {
            "action": "clinic.patients.confirm_create",
            "method": "POST",
            "endpoint": "/api/v1/patients",
            "request_contract": "CREATE",
            "include_state_field": "duplicate_review_token"
          }
        },
        "lookup": null,
        "config": {
          "busy_guard": true,
          "visible_when": {
            "all": [
              {
                "path": "state.duplicate_review.has_more",
                "equals": false
              },
              {
                "path": "state.duplicate_review.token_present",
                "equals": true
              }
            ]
          }
        }
      },
      {
        "name": "btn_cancel",
        "column_name": null,
        "component_type": "button",
        "label": "Cancel",
        "placeholder": null,
        "sort_order": 120,
        "required": false,
        "validation": {},
        "events": {
          "onClick": {
            "action": "cancel_create",
            "confirm_if_dirty": true,
            "target_screen": "scr_clinic_patients_list",
            "target_route": "/patients",
            "missing_target_action": "reset_current_screen"
          }
        },
        "lookup": null,
        "config": {
          "submit": false
        }
      }
    ]
  },
  "metadata_schema_version": 1
}
```
- 401 SESSION_REQUIRED; 403 ACCESS_DENIED/ACCESS_REVOKED; 404 SCREEN_NOT_FOUND;
  503 METADATA_UNAVAILABLE. No public metadata endpoint for clinic screens. Cache-Control: no-store.

## Mandatory 4-Layer Technical Mapping Table

`T` below means the exact database selected by the server: `db_tenant_<tenant_slug>`;
for the example tenant, `T = db_tenant_eye_clinic`. All columns are in schema public.
CREATE and LOOKUP payload contracts below are authoritative and complete. Every onBlur validation
is local unless an HTTP action is explicitly stated. There are no hidden patient-ID/tenant-ID inputs.

| Layer 1: UI element / component / label / placeholder | Layer 2: Business logic | Layer 3: Event, exact endpoint/method, JSON request/response | Layer 4: Database/table/column/type/constraints |
| --- | --- | --- | --- |
| ctrl_first_name / text / First name / Enter first name | Required; trim/NFC; 1–100 Unicode characters; names accept non-Latin characters; duplicate name matching is tenant-local | onBlur validate_field, no HTTP; btn_save_patient onClick -> CREATE POST /api/v1/patients, first_name string; 201 CREATED or errors | T.public.clinic_patients.first_name varchar(100) NN; nonblank CHECK; duplicate expression index, not UNIQUE |
| ctrl_surname / text / Surname / Enter surname (optional) | Optional; trim/NFC; max 100; blank -> null; contributes to duplicate matching when present | onBlur local; save -> CREATE POST /api/v1/patients, surname string/null; 201 CREATED | T.public.clinic_patients.surname varchar(100) nullable; not UNIQUE |
| ctrl_date_of_birth / date / Date of birth / YYYY-MM-DD | Exactly one of date/year; ISO valid date; no future; registration age at most 130 calendar years in tenant timezone | onChange clear_field estimated_birth_year locally; onBlur local; save -> CREATE POST /api/v1/patients, date_of_birth string/null | T.public.clinic_patients.date_of_birth date nullable; XOR CHECK with estimated_birth_year; minimum fixed DB date; dynamic age/future check on server |
| ctrl_estimated_birth_year / number / Estimated birth year / e.g. 1985 | Integer alternative when DOB unknown; current year−130 through current year; never turn into invented DOB | onChange clear_field date_of_birth locally; onBlur local; save -> CREATE POST /api/v1/patients, estimated_birth_year integer/null | T.public.clinic_patients.estimated_birth_year smallint nullable; fixed 1800–9999 CHECK; XOR CHECK with date_of_birth |
| ctrl_phone_number / tel / Phone number / e.g. +919876543210 | Optional canonical international phone; strip only formatting spaces/hyphens/parentheses; require + and valid digit shape; shared phones allowed; matching phone triggers duplicate review | onBlur local; save -> CREATE POST /api/v1/patients, phone_number string/null; 409 DUPLICATE_REVIEW_REQUIRED if matching | T.public.clinic_patients.phone_number varchar(16) nullable; indexed, format CHECK; deliberately no UNIQUE |
| ctrl_address_line1 / textarea / Address / Enter street or locality | Optional; trim; max 250 characters | onBlur local; save -> CREATE POST /api/v1/patients, address_line1 string/null | T.public.clinic_patients.address_line1 varchar(250) nullable |
| ctrl_city / text / City / Enter city | Optional; trim/NFC; max 100 | onBlur local; save -> CREATE POST /api/v1/patients, city string/null | T.public.clinic_patients.city varchar(100) nullable |
| ctrl_postal_code / text / Postal code / Enter postal code | Optional; trim; max 20; keep leading zeroes; no country-specific regex guessed | onBlur local; save -> CREATE POST /api/v1/patients, postal_code string/null | T.public.clinic_patients.postal_code varchar(20) nullable |
| ctrl_doctor_id / searchable_lookup / Referring doctor / Search active doctors | Optional UUID; doctors.lookup; active doctor must exist in current tenant; recheck on save; never accept free-text doctor label as ID | onSearch -> LOOKUP GET /api/v1/lookups/clinic_doctors?q=...&limit=20&cursor=...; onSelect stores id locally; save -> CREATE POST /api/v1/patients, doctor_id UUID/null | T.public.clinic_patients.doctor_id uuid nullable FK -> T.public.clinic_doctors.id uuid PK ON DELETE RESTRICT; reads display_name varchar(160), status varchar(16) |
| btn_save_patient / button / Save patient / none | All checks; three permissions; CSRF; duplicate review; key/busy guard; actor and number server-owned | onClick -> CREATE POST /api/v1/patients with full nine-field body, X-CSRF-Token and Idempotency-Key; 201 CREATED, 409 review/key conflict, or error | T.public: INSERT clinic_patients (nine typed input columns above; id uuid PK, patient_number varchar(16) NN UNIQUE, actor_subject uuid NN, created_at/updated_at timestamptz NN); INSERT clinic_audit_events (id uuid PK, patient_id uuid FK, actor_subject uuid, event_type varchar(48), request_id uuid, context jsonb, created_at timestamptz); INSERT clinic_request_keys (id uuid PK, patient_id uuid FK, key_hash/request_digest bytea, actor_subject uuid, response_snapshot jsonb, response_status smallint, times timestamptz; UNIQUE actor_subject/key_hash); SELECT/lock clinic_doctors; may INSERT typed review row from data-model.md without patient on warning |
| btn_confirm_create / button / Confirm new patient / none | Visible only after review with has_more=false; same valid payload; bound unexpired review token; explicit staff decision; new request key for confirmation | onClick -> CREATE POST /api/v1/patients with nine fields plus duplicate_review_token; 201 CREATED or 409 REVIEW_EXPIRED/REVIEW_CHANGED; subsequent retry uses same confirmation key | T.public: SELECT/lock clinic_duplicate_reviews.id uuid PK by token_hash bytea UNIQUE; UPDATE consumed_at timestamptz and patient_id uuid FK -> clinic_patients.id; same typed patient/audit/key INSERTs as btn_save_patient in one transaction; CHECK consumption timestamp and patient FK both present |
| btn_cancel / button / Cancel / none | If dirty, native discard confirmation; no patient write; only navigate to installed/authorized target | onClick cancel_create local action; no HTTP request/response; target /patients (scr_clinic_patients_list); if target absent, discard confirmed draft and stay /patients/new | No database read/write; no PK/FK affected |

All three protected API families use the session-derived tenant, not input. Tenant-scoped uniqueness
is enforced for generated patient_number and request-key scope. Other demographic fields intentionally
do not have hard unique constraints. Doctor eligibility is both service-checked and FK-constrained.

## REST Contracts

Headers: same-origin session cookie; unsafe POST requires X-CSRF-Token and exact Origin match.
All responses containing patient data: Cache-Control: no-store; no PHI in URL query parameters
except the doctor-catalogue search term, which is not a patient search. JSON bodies reject unknown
properties. Required endpoint permissions are the three screen permissions, except LOOKUP requires
doctors.lookup; all also require active identity, membership, tenant, and subscription.

### LOOKUP

`GET /api/v1/lookups/clinic_doctors?q=rao&limit=20&cursor=...`, no request body.
q: trim, 0–100 chars; empty q returns first active doctors; limit 1–20, default 20;
cursor optional, opaque, bound to tenant, query and sort. Debounce onSearch 300 ms and cancel
stale requests; selected UUID remains stable when result pages change.

```json
{"data":[{"id":"30000000-0000-4000-8000-000000000001","display_name":"Dr Example Rao"}],"page":{"next_cursor":null}}
```

Sort by normalized display_name then id. No results -> 200 empty data. Bad query/cursor -> 422;
missing session -> 401; missing permission -> 403; unavailable tenant DB -> 503. Client cannot
request inactive doctors, another table, or another tenant through extra parameters.

### CREATE

`POST /api/v1/patients`, Content-Type application/json, Idempotency-Key: client-generated UUID,
X-CSRF-Token: current session token. Body allowlist is exactly these nine fields plus optional
duplicate_review_token on reviewed confirmation. Optional fields may be absent or null; canonical
server normalization makes their equivalent forms compare identically for retries.

```json
{"first_name":"Example","surname":"Patient","date_of_birth":"1990-04-12","estimated_birth_year":null,"phone_number":"+919876543210","address_line1":"Example locality","city":"Example City","postal_code":"001234","doctor_id":"30000000-0000-4000-8000-000000000001"}
```

For approximate birth year: date_of_birth null, estimated_birth_year 1985. For confirmed duplicate,
send the same nine normalized values plus `"duplicate_review_token":"opaque-review-token"` and
a fresh Idempotency-Key. The initial 409 request does not consume a successful retry key.

**CREATED**, 201, Location: /api/v1/patients/30000000-0000-4000-8000-000000000002:

```json
{"data":{"id":"30000000-0000-4000-8000-000000000002","patient_number":"PAT-000000001","created_at":"2026-12-24T16:00:00Z","detail_path":"/patients/30000000-0000-4000-8000-000000000002"},"request_id":"40000000-0000-4000-8000-000000000002"}
```

detail_path is the intended UI route; navigate only when that screen is installed/authorized.
Until the separate detail API/route exists, the success state uses the returned identifiers on
the create screen. Location identifies the new resource contract; a GET detail implementation
is a documented dependency, not code delivered here. Idempotent replay returns the original body
and status plus Idempotency-Replayed: true. It never issues a second patient number or audit event.

### Duplicate review response

409 DUPLICATE_REVIEW_REQUIRED, no patient inserted:

```json
{"error":{"code":"DUPLICATE_REVIEW_REQUIRED","message":"Review possible existing patients before creating another record.","fields":{}},"data":{"candidates":[{"id":"30000000-0000-4000-8000-000000000003","patient_number":"PAT-000000009","display_name":"Example Patient","date_of_birth":"1990-04-12","phone_masked":"********3210"}],"has_more":false,"duplicate_review_token":"opaque-review-token","expires_in_seconds":300},"request_id":"40000000-0000-4000-8000-000000000003"}
```

Candidate summaries require patients.read; no unmasked full contact/address. If has_more=true,
duplicate_review_token is null and confirmation stays unavailable. Staff must return to patient search.
Only returned candidate IDs may become an existing-patient link, and its detail guard reauthorizes.

### Error envelope and statuses

```json
{"error":{"code":"VALIDATION_FAILED","message":"Correct the highlighted fields.","fields":{"first_name":["First name is required."]}},"request_id":"40000000-0000-4000-8000-000000000004"}
```

| HTTP | Code | Outcome / recovery |
| --- | --- | --- |
| 400 | IDEMPOTENCY_KEY_REQUIRED | Missing/malformed key; no write |
| 401 | SESSION_REQUIRED | Clear protected screen state; sign in again |
| 403 | ACCESS_DENIED / ACCESS_REVOKED / CSRF_FAILED | No write; distinguish authenticated access failure from CSRF refresh |
| 409 | DUPLICATE_REVIEW_REQUIRED | Above review envelope; no patient write |
| 409 | REVIEW_EXPIRED / REVIEW_CHANGED | Clear review token; repeat current duplicate review |
| 409 | IDEMPOTENCY_CONFLICT | Same key with different normalized body; use a new key for new intent |
| 422 | VALIDATION_FAILED | Field arrays keyed by exact request columns; unknown fields rejected |
| 422 | DOCTOR_UNAVAILABLE | fields.doctor_id; same message for unknown, foreign, inactive UUID |
| 503 | TENANT_UNAVAILABLE / SAVE_UNAVAILABLE | Rollback; retry same key; no tenant fallback |

Missing permissions are checked before doctor existence or duplicate matching. Unexpected internal
errors return sanitized 500 INTERNAL_ERROR with request_id, never SQL/connection details; uncertain
create results are recovered with the original key after authorization is restored.

## Server Sequence and Atomicity

1. Validate session and current authorization/entitlement against master; resolve registry connection.
2. Validate Origin/CSRF, key, body allowlist and basic types; normalize request deterministically.
3. Start tenant transaction, serialize same actor/key, and recover matching committed key if present.
4. Acquire ordered duplicate identity locks; revalidate doctor under row lock and duplicate candidates.
5. If review needed, persist only a review challenge and return 409 after its transaction commits.
6. If confirmation provided, validate its binding, expiry, payload and candidate set; lock its row.
7. Create patient/number, create audit, consume review if applicable, insert successful request result.
8. Commit all success effects; only then send 201. An interrupted response never triggers an automatic
   new-key retry. Different patient payloads invalidate the in-memory review token.

## Navigation and Dependency Behavior

- `/login` is implemented by feature 001's future implementation; a protected registration request
  never redirects with patient fields in query strings.
- `/patients` and `/patients/{id}` are separate feature dependencies. Missing routes are not silently
  invented; metadata destination registry reports availability to the renderer.
- Cancel always permits discarding the draft; when list is absent it resets the current screen.
- Success always shows patient_number; detail navigation is conditional on route availability.
- The doctor lookup has no create-doctor action. doctor detail navigation is disabled here.
- No patient document, OCR extraction, visit, diagnosis, prescription, or dispensing write occurs.

## Validation Guide (Future Execution)

Prerequisites: implement feature 001; provision two independent test tenants; publish exact metadata;
seed active/inactive doctors through an authorized external catalogue workflow; use synthetic patients.
No runnable application command exists yet and none is fabricated in this documentation.

1. Verify 9 inputs and 3 buttons from metadata; compare labels/placeholders/events to row definitions.
2. Execute happy path with exact date, approximate year, no surname, no phone, and optional doctor.
3. Execute PAT-E01 through PAT-E14, including CSRF rejection and readonly-field tampering.
4. Try another tenant's doctor/patient UUID and spoofed tenant/database body/header; verify denial
   with no foreign existence disclosure and no writes in either unintended database.
5. Create shared-phone patients through explicit review. Confirm old token, changed body, changed
   candidate set, another session's token, and has_more=true cannot bypass review.
6. Simulate dropped 201 response, repeated button clicks, two same-key requests, and different-body
   same-key requests. Check exactly one patient/audit and the same successful response on replay.
7. Race two matching creates and doctor inactivation; verify locking/rechecks preserve invariants.
8. Fail the audit insert; verify patient, key, and review consumption all roll back together.
9. Exercise dirty-cancel confirmation, missing destination fallback, keyboard focus and error messages.
10. Measure lookup/save p95 at reference load without disabling duplicate or permission checks.

**Design review result:** structural/name/contract inspection only. No runtime implementation,
database migration, real patient-data test, concurrency test, or load test has been executed.

## Risks, Dependencies, and Senior Review

- Approve demographic requiredness, 130-year plausibility window, doctor meaning, duplicate rules,
  role grants, idempotency duration, and review-token expiry before generating implementation tasks.
- Patient search/list/detail, doctor catalogue maintenance, tenant provisioning and retention policy
  are external dependencies. Full registration rollout requires an existing-patient search workflow.
- Future imports and patient edits must share the same duplicate locks and normalization contract.
- Decide Unicode normalization/index implementation and phone utility during implementation planning;
  no package/version is falsely recorded as installed.
- Database-per-tenant pool limits and Neon physical capacity must be reviewed before provisioning.
  This deliverable does not connect or migrate the earlier named Neon project.

## Complexity Tracking

No unapproved constitutional violation. Review tokens and request keys have different purposes:
staff consent to a matching identity versus recovery of one write operation. Neither is a substitute
for tenant authorization, a SQL FK, or a unique generated patient number.
