# Data Model: Create a Tenant Patient

**Feature**: `002-patient-create` | **Date**: 2026-12-24 | **Status**: Design only

## Database Boundary

All clinic tables and patient-screen metadata below live in **`db_tenant_<tenant_slug>`**,
schema **`public`**. For the example slug `eye_clinic`, the exact database is
**`db_tenant_eye_clinic`**. This example does not provision an organization or database.
The backend derives the slug and database from `saas_master` through the current membership;
the caller cannot supply either to patient APIs.

This selected isolation mode does not add redundant tenant_id columns to tenant business tables.
Every database has tenant-specific credentials and its own patient-number sequence. Shared-table
deployment is a separate constitutional alternative requiring tenant_id/RLS and constraint redesign.

## Entity Definitions

Every table has `id uuid` as its primary key, generated server-side. `NN` means NOT NULL.
Timestamps are `timestamptz`; dates are `date`. Actor subjects refer logically to global users,
not through invalid cross-database SQL FKs. They are never client-writable.

### `clinic_doctors`

| Column | Type / nullability | Constraint / meaning |
| --- | --- | --- |
| id | uuid NN | PK |
| display_name | varchar(160) NN | Nonempty label; not UNIQUE because names may repeat |
| registration_number | varchar(80) nullable | Optional catalogue identifier; UNIQUE when non-NULL |
| status | varchar(16) NN | active, inactive |
| created_at | timestamptz NN | Server timestamp |

Doctor catalogue maintenance is outside this feature. Lookup returns active doctors only.
Referenced doctors cannot be hard deleted; archive/inactivate them to preserve patient history.

### `clinic_patients`

| Column | Type / nullability | Constraint / meaning |
| --- | --- | --- |
| id | uuid NN | PK; immutable UUID |
| patient_number | varchar(16) NN | UNIQUE; immutable, server-assigned `PAT-` plus 9-digit sequence; example PAT-000000001 |
| first_name | varchar(100) NN | Trimmed NFC Unicode; nonempty |
| surname | varchar(100) nullable | Trimmed NFC Unicode; blank -> NULL |
| date_of_birth | date nullable | Exact date, not a guessed date |
| estimated_birth_year | smallint nullable | Approximate alternative; fixed DB bound 1800–9999 |
| phone_number | varchar(16) nullable | Canonical international form: + followed by 2–15 digits, first digit nonzero; NOT UNIQUE |
| address_line1 | varchar(250) nullable | Blank -> NULL |
| city | varchar(100) nullable | Blank -> NULL |
| postal_code | varchar(20) nullable | Text, preserving leading zeroes; blank -> NULL |
| doctor_id | uuid nullable | FK -> clinic_doctors.id ON DELETE RESTRICT |
| actor_subject | uuid NN | Creating auth_users.id as logical master reference; no SQL FK |
| created_at | timestamptz NN | Server time |
| updated_at | timestamptz NN | Initially same as created_at; reserved for later edit feature |

Database constraints:

- Exactly one of date_of_birth and estimated_birth_year is non-NULL (exclusive OR).
- date_of_birth >= 1800-01-01 when present; first_name contains non-whitespace text.
- phone_number matches its canonical shape when present; patient_number matches its format.
- The patient-number sequence `seq_clinic_patients_number` is tenant-local, starts at 1, does
  not cycle, and fails explicitly at 999999999. Sequence gaps after rollback are valid.
- Index doctor_id, phone_number; expression index normalized first_name/surname/date_of_birth
  for duplicate checks. Name normalization uses trim, NFC, and documented Unicode-aware case
  folding in the service; index representation must use exactly the same normalization policy.

Dynamic registration rules are enforced server-side using the configured tenant-local current date:
date_of_birth is not future and is no earlier than 130 years before today (calendar-aware);
estimated_birth_year is between current year minus 130 and current year, inclusive.
These are registration plausibility rules, not continually reevaluated patient-lifetime constraints.
No age column is stored. Derived age from an estimated year must be labelled approximate.

No foreign key is created to auth_users across databases. Master identity is verified before
opening the tenant transaction; actor_subject is copied from trusted server session context.

### `clinic_duplicate_reviews`

| Column | Type / nullability | Constraint / meaning |
| --- | --- | --- |
| id | uuid NN | PK |
| token_hash | bytea NN | UNIQUE; hash of opaque review token; raw token returned once |
| session_subject | uuid NN | Logical master auth_sessions.id; no SQL FK |
| actor_subject | uuid NN | Logical master auth_users.id |
| payload_digest | bytea NN | Digest of canonical validated patient payload |
| candidate_snapshot | jsonb NN | IDs and minimal summaries actually reviewed; immutable evidence snapshot, not FK relationships |
| created_at | timestamptz NN | Server timestamp |
| expires_at | timestamptz NN | created_at + 5 minutes |
| consumed_at | timestamptz nullable | Set atomically on confirmed patient creation |
| patient_id | uuid nullable | FK -> clinic_patients.id ON DELETE RESTRICT; set when consumed |

CHECK expires_at > created_at. CHECK consumed_at and patient_id are either both NULL or both NN.
Token is bound to this database, authenticated session, actor, exact normalized payload, and reviewed
candidate set. A new candidate discovered before confirmation requires a fresh review.
A replay of an already committed request is handled by request-key recovery before token reuse checks.

### `clinic_request_keys`

| Column | Type / nullability | Constraint / meaning |
| --- | --- | --- |
| id | uuid NN | PK |
| actor_subject | uuid NN | Logical master user identity |
| key_hash | bytea NN | Digest of Idempotency-Key |
| request_digest | bytea NN | Canonical normalized body including confirmation token digest, never raw token |
| patient_id | uuid NN | FK -> clinic_patients.id ON DELETE RESTRICT |
| response_snapshot | jsonb NN | Original successful response, including original request_id; minimal fields |
| response_status | smallint NN | Must equal 201 for stored create outcomes |
| created_at | timestamptz NN | Commit timestamp |
| expires_at | timestamptz NN | created_at + 24 hours; purge only after expiry |

UNIQUE(actor_subject, key_hash). Database scope already isolates keys by tenant. No incomplete
reservation row is committed: the key outcome is inserted in the same transaction as the patient.
Different body with an unexpired existing key returns 409. A matching replay returns the original
201 body with `Idempotency-Replayed: true`; authorization is rechecked before accessing it.
After 24 hours, retries are new operations and normal duplicate review applies.

### `clinic_audit_events`

| Column | Type / nullability | Constraint / meaning |
| --- | --- | --- |
| id | uuid NN | PK |
| patient_id | uuid NN | FK -> clinic_patients.id ON DELETE RESTRICT |
| actor_subject | uuid NN | Logical master user identity |
| event_type | varchar(48) NN | patient_created |
| request_id | uuid NN | Correlation |
| context | jsonb NN | changed column names, duplicate override Boolean and reviewed review ID; no raw secret/complete patient payload |
| created_at | timestamptz NN | Server timestamp |

One patient_created audit event is inserted per successful create transaction. Duplicate confirmation
is context on that event, not a second patient creation. Audit writes are append-only for the app role.

## Shared Metadata Engine Schema

These are tenant-local copies of the exact engine schema in feature 001, not links to master rows.

| Table | Column definitions |
| --- | --- |
| app_screens | id uuid PK; name varchar(120) NN UNIQUE; route varchar(180) NN UNIQUE; title varchar(160) NN; database_scope varchar(16) NN; table_name varchar(120) nullable; action_name varchar(64) NN; version integer NN CHECK positive; required_permissions jsonb NN; config jsonb NN; enabled boolean NN |
| app_controls | id uuid PK; screen_id uuid NN FK -> app_screens.id; name varchar(120) NN; binding_table varchar(120) nullable; column_name varchar(120) nullable; component_type varchar(32) NN; label varchar(120) NN; placeholder varchar(160) nullable; sort_order integer NN; required boolean NN; validation jsonb NN; events jsonb NN; lookup jsonb nullable; config jsonb NN |

UNIQUE(screen_id,name), UNIQUE(screen_id,sort_order). Every input must have a real column;
every button has NULL binding_table/column_name. Metadata publication validates the exact schema,
allowlisted operators/actions, same-screen references, and lookup mappings. Metadata version 1
must be published as one consistent screen snapshot; partial control lists are not served.

## Exact Patient Screen Metadata Rows

The following JSON supplies all conceptual columns for one app_screens row and twelve app_controls
rows: **nine inputs and three buttons**. It is not an executed seed. Hidden duplicate-confirmation
button is still a metadata control and is fully mapped in plan.md.

```json
{
  "app_screens": [
    {
      "id": "10000000-0000-4000-8000-000000000002",
      "name": "scr_clinic_patients_create",
      "route": "/patients/new",
      "title": "New patient",
      "database_scope": "tenant",
      "table_name": "clinic_patients",
      "action_name": "clinic.patients.create",
      "version": 1,
      "required_permissions": [
        "patients.create",
        "patients.read",
        "doctors.lookup"
      ],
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
      },
      "enabled": true
    }
  ],
  "app_controls": [
    {
      "id": "10000000-0000-4000-8000-000000000201",
      "screen_id": "10000000-0000-4000-8000-000000000002",
      "name": "ctrl_first_name",
      "binding_table": "clinic_patients",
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
      "id": "10000000-0000-4000-8000-000000000202",
      "screen_id": "10000000-0000-4000-8000-000000000002",
      "name": "ctrl_surname",
      "binding_table": "clinic_patients",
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
      "id": "10000000-0000-4000-8000-000000000203",
      "screen_id": "10000000-0000-4000-8000-000000000002",
      "name": "ctrl_date_of_birth",
      "binding_table": "clinic_patients",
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
      "id": "10000000-0000-4000-8000-000000000204",
      "screen_id": "10000000-0000-4000-8000-000000000002",
      "name": "ctrl_estimated_birth_year",
      "binding_table": "clinic_patients",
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
      "id": "10000000-0000-4000-8000-000000000205",
      "screen_id": "10000000-0000-4000-8000-000000000002",
      "name": "ctrl_phone_number",
      "binding_table": "clinic_patients",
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
      "id": "10000000-0000-4000-8000-000000000206",
      "screen_id": "10000000-0000-4000-8000-000000000002",
      "name": "ctrl_address_line1",
      "binding_table": "clinic_patients",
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
      "id": "10000000-0000-4000-8000-000000000207",
      "screen_id": "10000000-0000-4000-8000-000000000002",
      "name": "ctrl_city",
      "binding_table": "clinic_patients",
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
      "id": "10000000-0000-4000-8000-000000000208",
      "screen_id": "10000000-0000-4000-8000-000000000002",
      "name": "ctrl_postal_code",
      "binding_table": "clinic_patients",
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
      "id": "10000000-0000-4000-8000-000000000209",
      "screen_id": "10000000-0000-4000-8000-000000000002",
      "name": "ctrl_doctor_id",
      "binding_table": "clinic_patients",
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
      "id": "10000000-0000-4000-8000-000000000210",
      "screen_id": "10000000-0000-4000-8000-000000000002",
      "name": "btn_save_patient",
      "binding_table": null,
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
      "id": "10000000-0000-4000-8000-000000000211",
      "screen_id": "10000000-0000-4000-8000-000000000002",
      "name": "btn_confirm_create",
      "binding_table": null,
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
      "id": "10000000-0000-4000-8000-000000000212",
      "screen_id": "10000000-0000-4000-8000-000000000002",
      "name": "btn_cancel",
      "binding_table": null,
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
}
```

`required=false` for birth fields does not make both optional as a pair: validation contains an
exactly-one-of group checked by both renderer and server. Buttons with no placeholder explicitly use NULL.
Country code is not inferred from the browser; phone placeholder is an example of international format.

### FK lookup convention resolution

- Input name: ctrl_doctor_id; column: clinic_patients.doctor_id.
- FK-name registry in clinic module: doctor -> clinic_doctors, patient -> clinic_patients.
- Component chosen by FK convention: searchable_lookup, not free-text doctor storage.
- Server-registered lookup: `clinic.doctors.lookup`, GET /api/v1/lookups/clinic_doctors.
- Value: id uuid; label: display_name; filtering: status=active in the current tenant only.
- Optional detail route is disabled until `scr_clinic_doctors_detail` exists and permission is held.
- No user-supplied table name, SQL where clause, database name, or metadata endpoint override is accepted.

## Duplicate Matching and Normalization

A candidate is any current tenant patient with either (a) equal non-NULL canonical phone_number,
or (b) equal normalized first_name and surname plus equal non-NULL date_of_birth. NULL surnames
compare as empty for this check only. Estimated-year-only matches do not count as exact birth-date
matches. Shared phones create a warning, never a uniqueness constraint. No cross-tenant matching.

Return at most 5 summaries, a has_more Boolean, and a short-lived review token. If more than 5
candidates exist, creation is not confirmable until the separate patient-search workflow narrows
the identity; a truncated list is not a sufficient review. That dependency must be delivered before
go-live. No fuzzy score or automatic merge is introduced.

## Transaction and Concurrency Invariants

1. Resolve/authorize membership against master, then use only its tenant connection.
2. Resolve an existing matching idempotency result before any duplicate-token consumption check.
3. Serialize create attempts by actor+request key and acquire transaction-scoped duplicate locks
   for canonical phone and exact normalized name/date keys in stable order. All patient identity
   writers, including future edit/import features, must honor this same locking protocol.
4. Recheck doctor eligibility under row lock and run duplicate queries after acquiring locks.
5. Return duplicate review without inserting a patient if confirmation is missing/invalid.
6. With valid confirmation, lock and consume the review row; validate payload, session, expiry,
   and current candidate set. Never trust a client-provided `allow_duplicate` Boolean.
7. Insert clinic_patients, clinic_audit_events, clinic_request_keys; update review consumption
   when applicable. Commit as a single tenant transaction.
8. On any error, roll back patient/audit/key/consumption together. A consumed patient-number sequence
   value is not rolled back or reused. Retry after transient failure with the same request key.

Transaction-scoped database locks and unique constraints are server implementation requirements,
not scripts supplied here. Parameterized queries and reviewed driver APIs must be used.

## Relationships

```mermaid
erDiagram
    clinic_doctors o|--o{ clinic_patients : refers
    clinic_patients ||--o{ clinic_audit_events : records
    clinic_patients ||--o{ clinic_request_keys : identifies_retry
    clinic_patients o|--o{ clinic_duplicate_reviews : results_in
    app_screens ||--|{ app_controls : renders
```

The master user/session relationship is logical and checked by the backend. The same patient UUID
or doctor UUID presented under another tenant context must not resolve a record in the first tenant.

## Indexes, Retention, and Access

- Add FK indexes to doctor_id and child patient_id columns; unique indexes back patient_number,
  review token hash, request-key scope, and metadata keys.
- Index duplicate phone/name-date expressions and active doctor display_name search.
- Review tokens expire after 5 minutes; successful retry results after 24 hours. Expired records
  are cleaned by an operational retention job; that job is not generated here.
- Patient/audit retention, archival, and legal deletion policy require clinic jurisdiction review
  before production. No invented universal retention duration is imposed.
- Metadata readers cannot publish metadata; patient writers cannot read master password hashes;
  runtime tenant roles cannot open other tenant databases. Audit append permission is separated
  from destructive administrative access.
- [PostgreSQL constraint reference](https://www.postgresql.org/docs/current/ddl-constraints.html)
  supports the PK/FK/unique/check model; cross-database references are service boundaries here.
