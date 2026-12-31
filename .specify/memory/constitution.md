<!-- Sync Impact Report
Version: none -> 1.0.0 (initial constitution, draft for senior review).
Principles established: I. Tenant Isolation and Metadata; II. Table Names;
III. Primary Keys; IV. Foreign Keys and Lookups; V. Screen Names; VI. Control Names.
Added: Security and Architecture Constraints; Documentation Workflow; Governance.
Removed: none. Deferred placeholders: none.
Feature specifications and plans were reviewed against this version.
This comment records amendment impact, not private reasoning.
-->
# EyeNova B2B SaaS Constitution

## Core Principles

### I. Tenant Isolation and Metadata-Driven Rendering

- The control-plane database MUST be named `saas_master`. It owns tenants,
  subscriptions, global users, memberships, sessions, and trusted tenant routing.
- These two feature plans MUST use database-per-tenant isolation with database names
  `db_tenant_<tenant_slug>`. The tenant slug MUST be immutable, lowercase ASCII,
  3–40 characters, start with a letter, and contain only letters, digits, and underscores.
- Only a validated server-side tenant registry entry may resolve a connection. A client
  database name, tenant header, query parameter, or patient identifier MUST NOT select it.
- A shared database is an allowed architectural alternative ONLY when every business
  table has `tenant_id`, database row-level isolation, tenant-qualified unique constraints
  and relationships, and a reviewed migration plan. It is not the selected design here.
- `app_screens` and `app_controls` MUST drive screen composition, fields, lookups,
  validation descriptors, and actions. Application forms MUST NOT be hardcoded per screen.
- A reusable component registry and server action registry are permitted. Metadata MUST
  select reviewed components/actions, never execute arbitrary JavaScript, SQL, or URLs.
- Master metadata defines login; tenant metadata defines clinic screens. Tenant metadata
  MUST be independently authorized and versioned, even if its initial definitions are identical.

Rationale: tenant routing is a security boundary; metadata reuse must not bypass it.

### II. Table Names

- Every application table MUST be plural, lowercase `snake_case`, with a module prefix:
  `auth_users`, `saas_tenants`, `clinic_patients`, `clinic_doctors`, `app_screens`.
- Module prefixes form part of the physical table name. Singular table names and
  unprefixed business tables MUST NOT be introduced.
- Metadata and server registries MUST reference exact physical names. Renames require
  coordinated metadata, API, and migration review.

### III. Primary Keys

- Every table MUST have a primary key column named `id`.
- These plans use UUID primary keys; human-facing patient numbers are separate unique values.
- Join tables MUST retain `id`; their natural combinations are additional UNIQUE constraints.
- Server-generated keys, routing columns, and audit fields MUST NOT be mass assignable.

### IV. Foreign Keys and Searchable Lookups

- Foreign-key columns MUST be `<singular_table_name>_id`, where the singular entity name
  excludes the module prefix: `patient_id -> clinic_patients.id`,
  `doctor_id -> clinic_doctors.id`, `user_id -> auth_users.id`,
  `membership_id -> auth_memberships.id`, `screen_id -> app_screens.id`.
- A foreign-key naming registry MUST map each singular entity within its database/module
  context to exactly one physical table. Ambiguous mappings MUST fail metadata publication;
  pluralization guesses MUST NOT determine access to a table.
- An editable FK MUST automatically render as an authorized searchable lookup dropdown.
  Display columns, lookup endpoint, and navigation target are metadata; FK UUIDs remain values.
- Every physical FK MUST have a database constraint. Lookup eligibility rules such as active
  doctor status MUST also be revalidated on save; a successful lookup is not authorization.
- PostgreSQL databases in this design do not share SQL FK constraints. Global actor references
  in tenant records use explicitly documented `actor_subject` UUID values, not pretend FKs.
  The backend resolves those logical references through the master identity boundary.

### V. Screen Names

- Data screens MUST be `scr_<table_name>_<action>`, for example
  `scr_clinic_patients_list` and `scr_clinic_patients_create`.
- `scr_auth_login` is the explicitly required authentication action-screen name. It is
  the sole named exception to the data-table screen pattern in this constitution.
- Every screen MUST have a unique name, canonical route, metadata version, database scope,
  and permission policy. Route guards and APIs MUST enforce authorization independently.
- Naming a future navigation target does not implement or authorize that target.

### VI. UI Control Names and Column Bindings

- Inputs MUST be `ctrl_<column_name>` and map to exactly one declared database column.
  Buttons MUST be `btn_<action_name>` and have no fabricated column binding.
- `ctrl_phone_number` binds to `clinic_patients.phone_number`;
  `ctrl_doctor_id` binds to `clinic_patients.doctor_id` and uses its FK lookup.
- Bindings MUST include their table context. Names are unique within a screen, not globally.
- A transport DTO may use a different field name or transform a value server-side. Secret
  inputs MUST declare a write-only transform/verification policy and MUST NOT expose stored
  values. Here, `ctrl_password_hash` names the storage target `auth_users.password_hash`,
  displays a Password input, and sends a transient `password` credential for verification.
  It MUST never display, transmit, or accept an existing database password hash as a credential.
- Client-side validation supports usability; the server MUST apply the same business checks
  independently. Read-only, derived, and hidden properties MUST NOT grant write access.

## Security and Architecture Constraints

- All protected requests require an active session, active user/membership, active tenant,
  an entitled subscription, and the required permission. Authorization failure is fail-closed.
- Use server-managed opaque sessions in Secure, HttpOnly, host-only cookies. Unsafe requests
  require CSRF protection and origin checks. Never put sessions or patient records in localStorage.
- Password verification MUST use a maintained library and a reviewed password-hashing policy.
  Passwords, session tokens, database credentials, and full patient payloads MUST NOT be logged.
- Auth and patient request bodies MUST use explicit allowlists. Client metadata is never an
  authority for database names, permissions, arbitrary filters, or writable columns.
- Tenant database credentials are server-only, least-privileged, tenant-specific, and retrieved
  via a secret reference. Pools MUST NOT reuse a connection for a different tenant.
- Patient insertion, patient-number assignment, idempotency outcome, and its business audit
  event MUST commit together. A stock, visit, diagnosis, or prescription write is outside these features.
- Exact metadata rows, REST contracts, constraints, and every input/button's four-layer mapping
  MUST be documented before any application implementation.

## Documentation Workflow

1. Constitution first; then one `spec.md` per isolated feature under `specs/`.
2. Each feature MUST document use-case identity, roles, preconditions, E2E happy/error paths,
   navigation, measurable outcomes, assumptions, and dependencies.
3. Each feature MUST have `plan.md` and `data-model.md`. Plans contain decisions, alternatives,
   API contracts, validation scenarios, four-layer mappings, and constitution checks. Data models
   contain exact metadata definitions and database constraints.
4. For this documentation-only request, research decisions, contracts, and validation guides are
   embedded in those files rather than creating separate research/contract/quickstart artifacts.
5. `tasks.md`, application source, migrations, seed scripts, tests, infrastructure changes,
   provisioning, and deployment MUST wait for a subsequent explicit request.
6. The vendored `spec-kit/` repository supplies the reviewed templates. No installed slash-command
   execution or CLI initialization is implied by manually authoring these artifacts.

## Governance

This constitution governs every later specification, plan, metadata publication, and code review.
The initial version is a draft submitted for senior review; it is not evidence of senior approval.
Changes require a documented rationale, affected-feature analysis, and reviewer approval before
implementation. Major versions change existing obligations; minor versions add obligations;
patch versions clarify wording without changing behavior. Every feature must include a pre-design
and post-design constitution check. Any exception must identify the affected rule and its approval;
silent deviations are prohibited. Approval of documentation does not itself authorize deployment.

**Version**: 1.0.0 | **Ratified**: 2026-12-24 (initial authoring; review pending) | **Last Amended**: 2026-12-24
