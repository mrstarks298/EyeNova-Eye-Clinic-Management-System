# Feature Specification: Create a Tenant Patient

**Feature Branch**: `002-patient-create` (documentation identifier; no Git branch created)

**Created**: 2026-12-24

**Status**: Draft for senior review

**Input**: Metadata-driven patient registration with duplicate review, tenant isolation,
foreign-key lookup, audit history, and retry-safe creation.

## Use Case

| Attribute | Definition |
| --- | --- |
| Use Case ID | UC-CLINIC-PATIENT-001 |
| Name | Register a new patient in the current tenant |
| Actor/Role | Receptionist, doctor, or clinic administrator with `patients.create`, `patients.read`, and `doctors.lookup` |
| Screen | `scr_clinic_patients_create` |
| Route | `/patients/new` |
| Trigger | Authorized staff open registration after searching for an existing patient |
| Preconditions | Active tenant-bound session and entitlement; published metadata; tenant database available; staff completed an existing-patient search |
| Success postconditions | One patient, one create audit event, and one committed retry record exist in the current tenant; generated patient number is visible |
| Failure postconditions | No partial patient/audit write; entered non-secret data remains in page memory for correction unless session ends |

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Register a new patient (Priority: P1)

As clinic staff, I record a patient's identity and contact details and receive a permanent
patient number without creating a duplicate accidentally.

**Why this priority**: Registration establishes the identity used by later clinic visits.

**Independent Test**: With one provisioned tenant and authorized session, create a patient
and verify the generated identifier, saved fields, and audit record in that tenant only.

**Acceptance Scenarios**:

1. **Given** valid details and no likely match, **When** I save, **Then** exactly one patient
   is created and its generated patient number is shown.
2. **Given** only an approximate birth year is known, **When** I provide it instead of birth
   date, **Then** the record preserves that distinction and does not invent an exact date.
3. **Given** a family shares a phone number, **When** staff confirm a distinct patient after
   duplicate review, **Then** both records may retain that phone number.

### User Story 2 - Review likely duplicates (Priority: P1)

As staff, I review matching patient identities before intentionally creating another record.

**Independent Test**: Submit a matching phone or exact name/date combination; verify no insert
occurs until a valid, current review confirmation is supplied.

**Acceptance Scenarios**:

1. **Given** a likely existing patient, **When** I save, **Then** matching authorized records
   are offered and no new patient exists yet.
2. **Given** I confirm this is a different person, **When** I confirm creation, **Then** the
   reviewed payload is created and the override is audited.
3. **Given** I select an existing patient, **When** I leave registration, **Then** I navigate
   to that patient's detail route without creating a new record.

### User Story 3 - Select an optional referring doctor (Priority: P2)

As staff, I search active doctors within my clinic to associate a referring doctor.

**Independent Test**: Search, select, and save an active doctor; reject a doctor ID belonging
to another tenant or one that becomes inactive before saving.

## End-to-End Happy Path

1. Staff search for an existing patient in the patient-list workflow. If none is appropriate,
   they open `/patients/new`. The list workflow is a documented external screen dependency.
2. The route guard checks the session, current tenant, subscription, and required permissions.
3. The client requests published screen/control metadata; no tenant/database selector is sent.
4. The renderer builds name, birth-date/year, contact/address, referring-doctor inputs and actions.
5. Staff enter first name, optional surname, either exact birth date or estimated birth year,
   optional international phone, and optional address details.
6. If a referring doctor is needed, typing into the FK control requests active doctors in the
   current tenant. Selection stores the doctor ID and displays its label.
7. Staff save. Local validation runs, a request key is created, and the UI prevents repeat clicks.
8. Server repeats validation and authorization, resolves the tenant connection, validates
   doctor eligibility, and performs the authoritative duplicate check.
9. With no likely match, the server atomically creates patient ID/number, audit event, and
   retry result. It returns the saved record's identifier and patient number.
10. The screen shows success, clears the draft, and does not create a visit automatically.
    Patient-detail navigation is offered only when its dependency route is installed.

## End-to-End Error Paths

| ID | Condition | Expected behavior / recovery |
| --- | --- | --- |
| PAT-E01 | Missing first name; neither/both birth inputs; future date; implausible year; malformed phone; excessive field lengths | Inline errors; preserve other entered fields; no write |
| PAT-E02 | Likely duplicate by normalized phone or exact normalized name plus birth date | Show authorized candidate summary and conditional Confirm new patient button; no patient inserted |
| PAT-E03 | Duplicate-review token expired, altered, reused with a different payload, or issued to another session | Reject confirmation and repeat review; no bypass via a client Boolean |
| PAT-E04 | Doctor missing, foreign-tenant, deleted, or inactive | Generic doctor-selection error without revealing external records; ask user to select again |
| PAT-E05 | Missing/expired session | Reject; clear rendered patient information on logout/expiry; return to login without embedding draft data in URL/storage |
| PAT-E06 | Permission, membership, tenant, or subscription revoked | Reject before business write; show access-denied state |
| PAT-E07 | Metadata unavailable or incompatible | Show generic unavailable state; no fallback hardcoded registration form |
| PAT-E08 | Repeated click or network retry after committed save | Same request key and same payload return the original patient; never insert a second one |
| PAT-E09 | Same request key reused with a different payload | Conflict; require a new key for the new operation |
| PAT-E10 | Tenant database/audit write fails | Roll back all create writes; show retryable error; never use another database |
| PAT-E11 | Connection drops after save | Mark result uncertain; retry with the same key to recover the committed outcome |
| PAT-E12 | Unsaved draft and Cancel/navigation | Ask to discard; canceling discard keeps the draft; confirmed discard clears it and returns to the configured list screen |
| PAT-E13 | Concurrent registrations with matching identities | Serialize duplicate-decision checks; the later conflicting registration must undergo review |
| PAT-E14 | Submitted patient number, actor, tenant/database name, or unknown property | Reject unsupported write fields; server-owned values cannot be overridden |

### Edge Cases

- Names accept Unicode and single-name patients; surname is optional.
- Shared phone numbers are not a uniqueness violation.
- Entered birth date and estimated birth year are mutually exclusive; age is derived, never
  stored as a continuously changing independent integer.
- A doctor becoming inactive after lookup must be detected during save.
- Clearing a doctor selection stores NULL; an arbitrary empty string is not a valid UUID.
- Dates and age checks use the tenant's configured timezone, not the browser clock.
- Patient-number gaps are allowed; numbers are never reused.

## Requirements *(mandatory)*

### Functional Requirements

- **FR-P01**: Render the form, validations, FK lookup, and actions from published metadata.
- **FR-P02**: Enforce the three required permissions and trusted tenant routing on every request.
- **FR-P03**: Capture first name, optional surname, birth date or approximate birth year,
  optional phone/address, and optional referring doctor.
- **FR-P04**: Generate immutable internal ID and tenant-unique human-facing patient number server-side.
- **FR-P05**: Search only active tenant doctors and enforce the relationship on save.
- **FR-P06**: Detect likely duplicates; show only permitted summaries and require bound confirmation
  before intentionally creating a matching record.
- **FR-P07**: Permit shared phones; never merge patients automatically.
- **FR-P08**: Make retries idempotent and keep patient, audit, and successful request result atomic.
- **FR-P09**: Record authenticated actor, timestamp, request correlation, and duplicate override.
- **FR-P10**: Support keyboard interaction, accessible errors, busy state, and discard confirmation.
- **FR-P11**: Do not create visits, queues, prescriptions, stock records, or OCR uploads here.

### Key Entities

- **Patient**: permanent tenant identity and demographics.
- **Doctor**: tenant-specific referring-doctor catalogue.
- **Duplicate review**: short-lived authorization to create a reviewed matching identity.
- **Retry record**: associates one create operation with its committed outcome.
- **Audit event**: actor and creation/override evidence.
- **Screen/control metadata**: registration layout, validations, and actions.

## Cross-Screen / Foreign Key Navigation

| Source | Target | Relationship / guard | Delivery status |
| --- | --- | --- | --- |
| Login success | `/patients/new`, `scr_clinic_patients_create` | Authorized session from feature 001 | Included across these two features |
| Patient list: New patient | `/patients/new`, `scr_clinic_patients_create` | Patient-create/read permissions | List screen is a separate dependency |
| `btn_cancel` after discard confirmation | `/patients`, `scr_clinic_patients_list` | Same tenant; patients.read | Future dependency; if absent, discard draft and reset current screen |
| Existing duplicate candidate or successful registration | `/patients/{id}`, `scr_clinic_patients_detail` | Tenant lookup and patients.read; never trust UUID alone | Future dependency; registration success stays on current screen until installed |
| `ctrl_doctor_id` | Tenant doctor lookup | `doctor_id -> clinic_doctors.id`; doctors.lookup | Lookup API included |
| Optional doctor details navigation | `/doctors/{id}`, `scr_clinic_doctors_detail` | Additional doctors.read permission | Future dependency; navigation disabled in this release |

The referring doctor is not an appointment assignment. Navigating to an existing patient is
available only if the destination screen has been delivered; otherwise show its authorized summary
without a clickable dead link. Existing-patient search is a go-live dependency for the full staff journey.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-P01**: Every valid registration creates exactly one patient and one create audit event.
- **SC-P02**: Retrying the same successful request never creates another patient during the
  documented retry-retention period.
- **SC-P03**: Cross-tenant requests and foreign doctor selections disclose/change zero foreign records.
- **SC-P04**: Every likely match requires valid confirmation; shared phone numbers remain supported.
- **SC-P05**: At the plan's reference load, save latency is below 1 second at p95 excluding client
  transit; doctor lookup below 500 ms at p95.
- **SC-P06**: All inputs/actions have metadata definitions and complete four-layer mappings.

## Assumptions

- Feature 001 supplies identity, tenant context, permissions, and CSRF protection.
- Each tenant already has a doctor catalogue and configured timezone.
- Tenant patient IDs/numbers are not globally searchable across organizations.
- Address, phone, surname, and referring doctor are optional; first name and one birth representation
  are required in this review baseline.
- Patient-list/detail screens and doctor administration are separate features, not generated here.
- No real patient records are used in design examples. These documents do not represent deployed behavior.
