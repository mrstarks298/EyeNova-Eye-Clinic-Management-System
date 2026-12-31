# Feature Specification: Tenant Staff Login

**Feature Branch**: `001-auth-login` (documentation identifier; no Git branch created)

**Created**: 2026-12-24

**Status**: Draft for senior review

**Input**: B2B tenant login rendered through metadata, governed by constitution v1.0.0.

## Use Case

| Attribute | Definition |
| --- | --- |
| Use Case ID | UC-AUTH-001 |
| Name | Sign in to a tenant workspace |
| Primary actor | Existing global user with an active tenant membership |
| Supported roles | Receptionist, doctor, clinic administrator, pharmacist |
| Screen | `scr_auth_login` |
| Route | `/login` |
| Trigger | User opens login or is redirected from a protected route |
| Preconditions | Account, tenant, membership, and subscription were provisioned previously; browser can reach the service; login metadata is published |
| Success postconditions | A fresh tenant-bound session exists; credentials are cleared; an authorized destination is offered |
| Failure postconditions | No authenticated session is issued; no tenant business data changes; user receives an actionable, non-enumerating error |

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Enter the correct tenant workspace (Priority: P1)

As tenant staff, I enter my organization code, email, and password to access only the
organization in which I hold an active membership.

**Why this priority**: Every clinic action depends on correct identity and tenant context.

**Independent Test**: Given pre-provisioned memberships in two organizations, sign in to
one and verify the resulting session cannot access the other organization's records.

**Acceptance Scenarios**:

1. **Given** valid credentials and an active membership/subscription, **When** I sign in,
   **Then** I receive a fresh session bound to that membership and tenant.
2. **Given** I belong to tenant A only, **When** I enter tenant B's code with my credentials,
   **Then** login fails without revealing tenant or membership existence.
3. **Given** I already hold a session, **When** I sign in again, **Then** the old browser
   session is revoked after successful replacement; failed login does not replace it.

### User Story 2 - Recover from validation and access failures (Priority: P1)

As staff, I see clear input errors and can retry without exposing credentials or account existence.

**Independent Test**: Exercise each error path below and verify field errors, generic
credential failures, throttling, and failure recovery without a patient-data request.

**Acceptance Scenarios**:

1. **Given** missing input, **When** I submit, **Then** the missing field is identified.
2. **Given** an unknown user, incorrect password, inactive user, inactive membership,
   unknown/inactive tenant, or unentitled subscription, **When** I submit syntactically
   valid inputs, **Then** I receive the same public authentication failure.
3. **Given** a temporary service failure, **When** I retry later, **Then** no previous
   password has been retained in persistent browser storage.

## End-to-End Happy Path

1. User opens `/login`; an existing session is checked without taking tenant context from the URL.
2. The screen loads its published metadata and establishes a short-lived pre-auth session.
3. Renderer creates organization-code, email, and Password inputs plus the Sign in button.
4. User enters organization code, email, and password. Blur checks format only; it does
   not test whether an account or organization exists.
5. User clicks Sign in or presses Enter; one submission starts and the button becomes busy.
6. Server validates request shape, origin/CSRF context, and rate limit.
7. Server resolves the organization, verifies the credential, then checks membership,
   tenant status, and subscription entitlement.
8. Server creates a new authenticated session, revokes the pre-auth session and any old
   authenticated session from this browser, records success, and rotates the cookie.
9. Browser clears the password and obtains the authenticated CSRF context.
10. Users with patient-create/read and doctor-lookup permissions navigate to `/patients/new`.
    Authenticated users without those permissions remain on `/login` in a signed-in,
    no-authorized-destination state; the patient screen is not loaded.

## End-to-End Error Paths

| ID | Condition | Expected behavior / recovery |
| --- | --- | --- |
| AUTH-E01 | Blank or malformed organization/email; missing or overlength password | Inline field error; focus first invalid field; no credential lookup until shape is valid |
| AUTH-E02 | Unknown organization/user, wrong password, inactive identity/membership/tenant, or invalid subscription | Same authentication message and public status; clear password; permit retry |
| AUTH-E03 | Excessive attempts | Temporary rate-limit message and retry interval; no session issued |
| AUTH-E04 | Missing/expired pre-auth context or failed origin/CSRF check | Reject; obtain fresh context; require explicit resubmission |
| AUTH-E05 | Master database/auth service unavailable | Service-unavailable message; fail closed; never route to a default tenant |
| AUTH-E06 | Login metadata missing, malformed, disabled, or incompatible | Unavailable state from generic shell; no hardcoded fallback form |
| AUTH-E07 | Connection drops after submission | Outcome is uncertain; check current session before resubmitting; do not silently replay password |
| AUTH-E08 | User tampers with redirect/tenant fields | Reject unsupported body fields; never honor arbitrary redirect destinations |
| AUTH-E09 | Authenticated role lacks patient permissions | Keep authenticated state but show no-access message; no patient or lookup data fetched |
| AUTH-E10 | Existing session expires or membership changes | Protected navigation rejects session and returns to login; retain only an allowlisted route name, never a PHI-filled form |

### Edge Cases

- Email is normalized according to the explicitly documented application policy; password
  whitespace and Unicode MUST NOT be silently trimmed or case-folded.
- Users may have several tenant memberships; organization code selects the requested
  membership, never grants one. Tenant switching requires a new authenticated login here.
- Repeated Enter/clicks cannot create overlapping client submissions.
- Inactive subscription reasons are not disclosed to unauthenticated callers.

## Requirements *(mandatory)*

### Functional Requirements

- **FR-A01**: Render login inputs/actions only from published metadata.
- **FR-A02**: Authenticate organization code, email, and password against provisioned identities.
- **FR-A03**: Issue sessions only for active users, memberships, tenants, and entitled subscriptions.
- **FR-A04**: Bind every session to one membership; never accept caller-selected database routing.
- **FR-A05**: Apply role permissions to destinations and enforce them again at protected APIs.
- **FR-A06**: Give generic public credential failures and bounded retry behavior.
- **FR-A07**: Preserve secrets only transiently; use protected session and CSRF contexts.
- **FR-A08**: Record successful and failed authentication events without credentials or raw tokens.
- **FR-A09**: Rotate successful login sessions and reject revoked/expired sessions.
- **FR-A10**: Provide keyboard operation, accessible labels, focus management, and busy/error states.
- **FR-A11**: Do not implement sign-up, tenant provisioning, SSO, password reset, MFA, or role editing
  as part of this feature. This scope boundary is not a claim that MFA is unnecessary.

### Key Entities

- **Tenant and subscription**: organization identity, status, entitlement, and trusted routing.
- **Global user**: sign-in identity and stored credential verifier.
- **Membership**: user's role and access within one tenant.
- **Session**: revocable, expiring browser access bound to one membership.
- **Screen/control metadata**: declarative login presentation and actions.

## Cross-Screen / Foreign Key Navigation

| Source | Target | Relationship / guard | Scope |
| --- | --- | --- | --- |
| `/login`, `scr_auth_login` success | `/patients/new`, `scr_clinic_patients_create` | Selected membership grants all required patient-screen permissions | Feature 002 dependency |
| Protected patient route without valid session | `/login`, `scr_auth_login` | Session guard; allowlisted return target only | Shared contract |
| Organization code input | No navigation | Resolves a master tenant internally; not a public tenant lookup | In scope |
| Session membership | `auth_memberships.id` | Physical `membership_id` FK; no raw ID field exposed | In scope |

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-A01**: Every listed happy/error path has an observable acceptance result.
- **SC-A02**: All cross-tenant login/access scenarios deny unauthorized access with zero
  tenant business-record disclosure.
- **SC-A03**: No credential/token value appears in persisted browser state or application logs.
- **SC-A04**: Every valid supported-role login reaches its permitted destination/state;
  no unsupported role reaches patient creation.
- **SC-A05**: Under the plan's stated load, successful login completes within 2 seconds at p95,
  measured from submission to response, excluding client network transit.

## Assumptions

- This is an existing-account flow; provisioning is an external dependency.
- Organization code is entered explicitly on a shared application host.
- Receptionist, doctor, and clinic administrator receive `patients.create`, `patients.read`,
  and `doctors.lookup`; pharmacist receives none of these in this release.
- Password login is the review baseline. Senior review may require an additional authentication
  factor; that change must update this spec before implementation.
- These are target behaviors, not implemented or tested capabilities.
