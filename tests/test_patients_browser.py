"""Real staff frontend with mocked APIs: direct registration and save-time duplicate check."""

import os, sys, time, subprocess, urllib.request
from pathlib import Path
from urllib.parse import urlparse, parse_qs
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
BASE = 'http://127.0.0.1:8026'
env = dict(
    os.environ,
    SUPABASE_URL='https://example.supabase.co',
    SUPABASE_PUBLISHABLE_KEY='placeholder',
    SUPABASE_SECRET_KEY='placeholder',
)
server = subprocess.Popen(
    [sys.executable, '-m', 'uvicorn', 'backend.main:app', '--host', '127.0.0.1', '--port', '8026'],
    cwd=ROOT,
    env=env,
    stdout=subprocess.DEVNULL,
    stderr=subprocess.DEVNULL,
)
try:
    for _ in range(60):
        try:
            urllib.request.urlopen(BASE + '/staff/login', timeout=1).close()
            break
        except Exception:
            time.sleep(0.2)
    else:
        raise AssertionError('Server unavailable')
    with sync_playwright() as p:
        browser = p.chromium.launch(
            executable_path='/usr/bin/google-chrome', headless=True, args=['--no-sandbox']
        )
        page = browser.new_page(viewport={'width': 1440, 'height': 1000})
        errors = []
        calls = []
        mode = {'conflict': False, 'forbidden': False, 'race': False}
        page.on('pageerror', lambda e: errors.append(str(e)))
        account = {
            'user': {'id': 'test-user', 'full_name': 'Test Staff', 'login_id': 'staff1'},
            'role': 'staff',
            'clinic': {'id': 'test-clinic', 'tenant_name': 'Test Clinic'},
        }
        original = {
            'id': '00000000-0000-4000-8000-000000000031',
            'patient_number': 'P-EXISTING',
            'first_name': 'Priya',
            'surname': 'Sharma',
            'date_of_birth': '1990-01-01',
            'estimated_birth_year': None,
            'phone_number': '9876543210',
            'address': 'Test Road',
            'gender': 'female',
            'village': 'Test Village',
            'version': 1,
        }
        patients = {original['id']: original}
        keys = {}

        def api(route):
            request = route.request
            path = urlparse(request.url).path
            body = request.post_data_json if request.method in ('POST', 'PUT') else None
            calls.append((request.method, path, body))
            if path == '/api/auth/login':
                return route.fulfill(json={'access_token': 'mock-test-token', 'expires_in': 3600})
            if path == '/api/auth/me':
                return route.fulfill(json=account)
            if path == '/api/clinic/logo':
                return route.fulfill(json={'logo_base64': None})
            # The staff dashboard reads today's queue.
            if path == '/api/visits/queue':
                return route.fulfill(
                    json={'queue': [], 'queue_date': '2026-12-31', 'has_more': False}
                )
            # Earlier visits under the patient's details.
            if path.endswith('/history'):
                return route.fulfill(json={'visits': [], 'prescriptions': []})
            assert path.startswith('/api/patients'), path
            assert request.headers['authorization'] == 'Bearer mock-test-token'
            if mode['forbidden']:
                return route.fulfill(status=403, json={'detail': 'Patient access denied.'})
            if request.method == 'GET':
                if path == '/api/patients':
                    q = parse_qs(urlparse(request.url).query)
                    rows = [
                        x for x in patients.values() if q['q'][0].lower() in x['first_name'].lower()
                    ]
                    return route.fulfill(
                        json={'patients': rows, 'page': int(q['page'][0]), 'has_more': False}
                    )
                return route.fulfill(json={'patient': patients[path.rsplit('/', 1)[-1]]})
            assert not any(k in body for k in ('tenant_id', 'patient_number', 'created_by_user_id'))
            if request.method == 'POST':
                key = body['registration_request_id']
                if mode['race'] and not body['allow_possible_duplicate']:
                    return route.fulfill(
                        status=409,
                        json={
                            'detail': 'A patient with the same name and matching birth details or phone may already exist. Select the existing patient, or confirm this is a separate person.'
                        },
                    )
                if key not in keys:
                    person = {**original, **{k: v for k, v in body.items() if k in original}}
                    person['id'] = f'00000000-0000-4000-8000-{32 + len(keys):012d}'
                    person['patient_number'] = 'P-NEW' + str(len(keys) + 1)
                    keys[key] = person
                    patients[person['id']] = person
                return route.fulfill(status=201, json={'patient': keys[key], 'queue_number': 7})
            if mode['conflict']:
                return route.fulfill(
                    status=409,
                    json={
                        'detail': 'This patient was changed by another staff member. Reopen the record before saving.'
                    },
                )
            person = patients[path.rsplit('/', 1)[-1]]
            assert body['expected_version'] == person['version']
            person.update({k: v for k, v in body.items() if k in person})
            person['version'] += 1
            return route.fulfill(json={'patient': person})

        page.route('**/api/**', api)

        def login():
            page.locator('#ctrl_login_id').fill('staff1')
            page.locator('#ctrl_password').fill('Example123')
            page.locator('#btn_login').click()
            page.locator('#staff-workspace').wait_for()

        def nav(section):
            if not page.locator('#btn_staff_nav_' + section).is_visible():
                page.locator('#btn_staff_dashboard').click()
            page.locator('#btn_staff_nav_' + section).click()

        def fill(name='Priya', surname='Sharma', dob='1990-01-01', phone='9876543210'):
            page.locator('#ctrl_first_name').fill(name)
            page.locator('#ctrl_surname').fill(surname)
            page.locator('#ctrl_village').fill('Test Village')
            page.locator('#ctrl_gender').select_option('male')
            page.locator('#ctrl_date_of_birth').fill(dob)
            page.locator('#ctrl_phone_number').fill(phone)

        def posts():
            return [
                body for method, path, body in calls if method == 'POST' and path == '/api/patients'
            ]

        page.goto(BASE + '/staff/login')
        login()
        assert page.locator('#staff-section-title').inner_text() == 'Today’s queue'
        nav('patients')
        assert page.locator('#btn_new_patient').is_visible()
        # One box: results appear while typing, and go when the box is emptied.
        assert page.locator('#ctrl_patient_search_by').count() == 0
        page.locator('#ctrl_patient_search').fill('Priya')
        page.locator('#patient-results tr').first.wait_for()
        page.locator('#ctrl_patient_search').fill('')
        page.locator('#patient-results-wrap').wait_for(state='hidden')
        calls.clear()
        nav('register')
        assert page.locator('#patient-form').is_visible()
        assert not any(
            method == 'GET' and path == '/api/patients' for method, path, body in calls
        ), 'Registration must not require a search'
        # Typing sends nothing: there is no search while registering.
        before_typing = len(calls)
        fill(phone='9876543210')
        page.wait_for_timeout(600)
        assert len(calls) == before_typing
        # The check happens on Save, and a separate person must be confirmed.
        mode['race'] = True
        page.locator('#btn_save_patient').click()
        page.get_by_role('alert').filter(has_text='same name and matching').wait_for()
        page.locator('#ctrl_first_name').fill('Priya ')
        assert page.locator('#patient-duplicate-confirmation').is_hidden()
        page.locator('#ctrl_first_name').fill('Priya')
        page.locator('#btn_save_patient').click()
        page.locator('#ctrl_allow_possible_duplicate').check()
        before = posts()[-1]
        page.locator('#btn_save_patient').click()
        page.get_by_role('status').filter(has_text='queue as number 7').wait_for()
        assert posts()[-1]['allow_possible_duplicate'] and len(keys) == 1
        assert (
            posts()[-1]['village'] == 'Test Village'
            and posts()[-1]['gender'] == 'male'
            and posts()[-1]['aadhaar_last4'] is None
        )
        assert before['registration_request_id'] == posts()[-1]['registration_request_id']
        mode['race'] = False
        assert page.locator('#patient-results tr td').nth(2).inner_text() == 'Test Village'
        # Edit conflict still preserves typed details; reopening gets a fresh row/version.
        page.get_by_role('button', name='View / edit').click()
        page.locator('#ctrl_address').fill('Corrected Road')
        mode['conflict'] = True
        page.locator('#btn_save_patient').click()
        page.get_by_role('alert').filter(has_text='changed by another').wait_for()
        assert page.locator('#ctrl_address').input_value() == 'Corrected Road'
        mode['conflict'] = False
        page.locator('#btn_patient_back_search').click()
        page.get_by_role('button', name='View / edit').click()
        page.locator('#ctrl_address').fill('Updated Road')
        page.locator('#btn_save_patient').click()
        page.get_by_role('status').filter(has_text='Patient updated').wait_for()
        # Mobile navigation and direct registration remain usable, including Escape.
        page.set_viewport_size({'width': 390, 'height': 844})
        nav('register')
        assert page.locator('#btn_new_patient').count() == 1
        fill('New Mobile Person', phone='9876543210')
        assert page.evaluate('document.documentElement.scrollWidth <= innerWidth')
        page.screenshot(path='/tmp/eyenova-patient-matches/register-mobile.png', full_page=True)
        # Logout clears typed private data.
        page.locator('#btn_logout').click()
        page.locator('#scr_auth_staff_login').wait_for()
        assert page.locator('#ctrl_first_name').count() == 0  # Nothing left after sign out.
        login()
        mode['forbidden'] = True
        nav('patients')
        page.locator('#ctrl_patient_search').fill('Priya')
        page.locator('#btn_search_patients').click()
        page.get_by_role('alert').filter(has_text='Your clinic access changed').wait_for()
        assert not errors, errors
        context = browser.new_context(java_script_enabled=False)
        static = context.new_page()
        static.goto(BASE + '/staff')
        assert static.locator('#patient-form').count() == 1
        assert static.locator('#btn_staff_nav_register').count() == 1
        browser.close()
        print(
            'PASS direct registration, no search while typing, explicit separate-person confirmation, retry keys, save-time conflict, edit/version flow, mobile, logout and static HTML. APIs mocked.'
        )
finally:
    server.terminate()
    server.wait(timeout=10)
