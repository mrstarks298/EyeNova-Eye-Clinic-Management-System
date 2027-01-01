"""Real staff HTML with mocked APIs; no live accounts/patient records."""

import os, sys, time, subprocess, urllib.request
from pathlib import Path
from urllib.parse import urlparse, parse_qs
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
BASE = 'http://127.0.0.1:8027'
env = dict(
    os.environ,
    SUPABASE_URL='https://example.supabase.co',
    SUPABASE_PUBLISHABLE_KEY='placeholder',
    SUPABASE_SECRET_KEY='placeholder',
)
server = subprocess.Popen(
    [sys.executable, '-m', 'uvicorn', 'backend.main:app', '--host', '127.0.0.1', '--port', '8027'],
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
        posts = []
        given = []
        visits = []
        page.on('pageerror', lambda e: errors.append(str(e)))
        account = {
            'user': {'id': 'test-user', 'full_name': 'Test Staff', 'login_id': 'staff1'},
            'role': 'staff',
            'clinic': {'id': 'test-clinic', 'tenant_name': 'Test Clinic'},
        }
        person = {
            'id': '00000000-0000-4000-8000-000000000031',
            'patient_number': 'P-EXISTING',
            'first_name': 'Priya',
            'surname': 'Sharma',
            'date_of_birth': '1990-01-01',
            'estimated_birth_year': None,
            'phone_number': '9876543210',
            'address': 'Test Road',
            'version': 1,
        }
        mode = {'history': False, 'uncertain': False, 'conflict': False, 'forbidden': False}
        day = '2026-12-27'

        def api(route):
            req = route.request
            url = urlparse(req.url)
            path = url.path
            body = req.post_data_json if req.method in ('POST', 'PATCH') else None
            if path == '/api/auth/login':
                return route.fulfill(json={'access_token': 'mock-token', 'expires_in': 3600})
            if path == '/api/auth/me':
                return route.fulfill(json=account)
            if path == '/api/clinic/logo':
                return route.fulfill(json={'logo_base64': None})
            assert req.headers['authorization'] == 'Bearer mock-token'
            if path == '/api/patients':
                return route.fulfill(json={'patients': [person], 'page': 0, 'has_more': False})
            if path.startswith('/api/dispensing'):
                if req.method == 'POST':
                    given.append(body)
                    return route.fulfill(status=201, json={'dispensed': len(body['items'])})
                done = {'quantity': 2, 'dispensed_at': '2026-12-31T10:00:00+05:30', 'by': 'Test Staff'}
                lines = [
                    {'medicine': 'Ed. Alpha', 'dose': 'BD', 'given': done if given else None},
                    {'medicine': 'Ed. Beta', 'dose': '', 'given': None},
                ]
                history = [done | {'medicine': 'Ed. Alpha', 'dose': 'BD'}] if given else []
                return route.fulfill(
                    json={
                        'patient': {'name': 'Priya Sharma', 'patient_number': 'P-EXISTING'},
                        'prescriptions': [{'visit_id': 'visit1', 'visit_date': day, 'lines': lines}],
                        'history': history,
                    }
                )
            assert path.startswith('/api/visits'), path
            if mode['forbidden']:
                return route.fulfill(status=403, json={'detail': 'Access changed'})
            if path.endswith('/context'):
                existing = next(
                    (x for x in visits if x['queue_entry']['status'] != 'cancelled'), None
                )
                return route.fulfill(
                    json={
                        'patient': person,
                        'visit_date': day,
                        'has_previous_visits': mode['history'],
                        'last_completed_visit': {'visit_date': '2026-12-20'}
                        if mode['history']
                        else None,
                        'today_visit': existing,
                        'default_visit_type': 'follow_up',
                    }
                )
            if path == '/api/visits' and req.method == 'POST':
                assert set(body) == {'patient_id', 'visit_type', 'creation_request_id'}
                posts.append(body)
                existing = next(
                    (x for x in visits if x['queue_entry']['status'] != 'cancelled'), None
                )
                if not existing:
                    n = len(visits) + 1
                    existing = {
                        'visit': {
                            'id': f'visit{n}',
                            'patient_id': person['id'],
                            'visit_date': day,
                            'visit_type': body['visit_type'],
                            'status': 'registered',
                            'version': 1,
                        },
                        'queue_entry': {
                            'id': f'queue{n}',
                            'queue_date': day,
                            'queue_number': n,
                            'status': 'waiting',
                            'version': 1,
                        },
                    }
                    visits.append(existing)
                    created = True
                else:
                    created = False
                if mode['uncertain']:
                    mode['uncertain'] = False
                    return route.fulfill(
                        status=503, json={'detail': 'Response unavailable; check today’s queue.'}
                    )
                return route.fulfill(status=201, json={'created': created, **existing})
            if path == '/api/visits/queue':
                status = parse_qs(url.query)['status'][0]
                return route.fulfill(
                    json={
                        'queue': [
                            dict(x, patient=person)
                            for x in visits
                            if status == 'all' or x['queue_entry']['status'] == status
                        ],
                        'queue_date': day,
                        'page': 0,
                        'has_more': False,
                    }
                )
            if req.method == 'PATCH':
                if mode['conflict']:
                    mode['conflict'] = False
                    return route.fulfill(
                        status=409, json={'detail': 'Queue entry changed. Refresh.'}
                    )
                entry = next(x for x in visits if x['queue_entry']['id'] == path.split('/')[-2])
                assert body['expected_version'] == entry['queue_entry']['version']
                entry['queue_entry']['status'] = body['status']
                entry['queue_entry']['version'] += 1
                entry['visit']['status'] = {
                    'waiting': 'registered',
                    'called': 'in_consultation',
                }.get(body['status'], body['status'])
                return route.fulfill(json={'created': False, **entry})
            raise AssertionError(path)

        page.route('**/api/**', api)

        def nav(section):
            if not page.locator('#btn_staff_nav_' + section).is_visible():
                page.locator('#btn_staff_dashboard').click()
            page.locator('#btn_staff_nav_' + section).click()

        def search():
            nav('patients')
            page.locator('#ctrl_patient_search').fill('Priya')
            page.locator('#btn_search_patients').click()
            page.get_by_role('button', name='Add to queue', exact=True).wait_for()

        page.goto(BASE + '/staff/login')
        page.locator('#ctrl_login_id').fill('staff1')
        page.locator('#ctrl_password').fill('Example123')
        page.locator('#btn_login').click()
        page.locator('#staff-workspace').wait_for()
        search()
        page.get_by_role('button', name='Add to queue', exact=True).click()
        page.locator('#visit-form').wait_for()
        # A registered patient found in search is offered as a follow-up.
        assert page.locator('#ctrl_visit_type').input_value() == 'follow_up'
        page.locator('#ctrl_visit_type').select_option('new')
        assert not page.locator('#ctrl_visit_type option[value="follow_up"]').is_disabled()
        mode['uncertain'] = True
        page.locator('#btn_create_visit').click()
        page.get_by_role('alert').filter(has_text='Response unavailable').wait_for()
        page.locator('#btn_create_visit').click()
        # Adding returns to Today's queue, with the number in a pop-up.
        rows = page.locator('#home-rows')
        rows.get_by_text('Waiting', exact=True).wait_for()
        assert (
            len(visits) == 1 and posts[0]['creation_request_id'] == posts[1]['creation_request_id']
        )
        page.get_by_text('number 1.', exact=False).wait_for()

        def count(name):
            return page.locator(f'[data-filter={name}] b').text_content()

        # One screen: counts are filter buttons; staff cannot change a status.
        assert page.locator('#staff-section-title').text_content() == 'Today’s queue'
        assert (count('all'), count('waiting'), count('completed')) == ('1', '1', '0')
        assert page.locator('#home-rows button').count() == 0
        assert page.locator('#btn_staff_nav_queue').count() == 0
        page.screenshot(path=os.environ.get('HOME_SHOT', '/tmp/eyenova-visits/home.png'))
        page.locator('[data-filter=completed]').click()
        page.get_by_text('No patients here now.').wait_for()
        page.locator('[data-filter=all]').click()
        search()
        page.get_by_role('button', name='Add to queue', exact=True).click()
        page.get_by_role('status').filter(has_text='already in today').wait_for()
        # Back on the queue, with that patient's row pointed out.
        assert page.locator('#staff-dashboard').is_visible()
        page.locator('#home-rows tr[data-marked]').wait_for()
        assert not page.locator('#visit-form').is_visible()
        # Finding a patient from the queue fills the search and runs it.
        page.locator('#btn_staff_dashboard').click()
        page.locator('#ctrl_home_search').fill('9876543210')
        page.locator('#home-search button').click()
        page.get_by_role('button', name='Add to queue', exact=True).wait_for()
        assert page.locator('#ctrl_patient_search_by').input_value() == 'phone'
        # A second returning patient is added as a follow-up.
        visits.clear()
        mode['history'] = True
        search()
        page.get_by_role('button', name='Add to queue', exact=True).click()
        page.locator('#visit-form').wait_for()
        assert page.locator('#ctrl_visit_type').input_value() == 'follow_up'
        page.locator('#btn_create_visit').click()
        rows.get_by_text('Follow-up', exact=True).wait_for()
        # The doctor cancels this visit (done here in the mocked data): it leaves "All".
        visits[0]['queue_entry']['status'] = visits[0]['visit']['status'] = 'cancelled'
        page.locator('#btn_refresh_home').click()
        page.get_by_text('No patients yet today.').wait_for()
        assert count('cancelled') == '1'
        search()
        page.get_by_role('button', name='Add to queue', exact=True).click()
        page.locator('#visit-form').wait_for()
        page.locator('#btn_create_visit').click()
        rows.get_by_text('Waiting', exact=True).wait_for()
        # Dispense medicine: from a search result, tick a line and give a quantity.
        search()
        page.get_by_role('button', name='Dispense', exact=True).click()
        page.locator('#dispense-patient').filter(has_text='P-EXISTING').wait_for()
        page.locator('#btn_dispense').click()
        page.get_by_text('Tick the medicines being given.').wait_for()
        page.get_by_role('checkbox', name='Give Ed. Alpha').check()
        page.locator('#btn_dispense').click()
        page.get_by_text('Enter the quantity for Ed. Alpha.').wait_for()
        page.get_by_role('spinbutton', name='Quantity of Ed. Alpha').fill('2')
        page.locator('#btn_dispense').click()
        page.get_by_text('Dispensed 1 medicine.').wait_for()
        assert given == [
            {'visit_id': 'visit1', 'items': [{'medicine': 'Ed. Alpha', 'dose': 'BD', 'quantity': 2}]}
        ]
        page.get_by_text('Dispensed 31-12-2026 by Test Staff').wait_for()
        assert page.locator('#dispense-history tr').count() == 1
        assert page.get_by_role('checkbox', name='Give Ed. Alpha').is_disabled()
        page.screenshot(path=os.environ.get('DISPENSE_SHOT', '/tmp/eyenova-visits/dispense.png'), full_page=True)
        page.locator('#btn_dispense_back').click()
        assert page.locator('#dispense-rows tr').count() == 0
        # After the doctor completes, the queue row offers Dispense, and Back returns to the queue.
        visits[0]['queue_entry']['status'] = visits[0]['visit']['status'] = 'completed'
        page.locator('#btn_staff_dashboard').click()
        page.locator('#home-rows').get_by_role('button', name='Dispense').click()
        page.locator('#dispense-patient').filter(has_text='P-EXISTING').wait_for()
        page.locator('#btn_dispense_back').click()
        assert page.locator('#staff-dashboard').is_visible()
        visits[0]['queue_entry']['status'] = 'waiting'
        visits[0]['visit']['status'] = 'registered'
        page.set_viewport_size({'width': 390, 'height': 844})
        nav('account')
        page.locator('#btn_staff_dashboard').click()
        rows.locator('tr').first.wait_for()
        assert page.evaluate('document.documentElement.scrollWidth <= innerWidth + 1')
        page.screenshot(path='/tmp/eyenova-visits/queue-mobile.png', full_page=True)
        mode['forbidden'] = True
        page.locator('#btn_refresh_home').click()
        page.locator('#login-form').wait_for()
        # The login page holds no patient data.
        assert page.locator('#home-rows').count() == 0
        assert page.locator('#visit-patient-summary').count() == 0
        assert not errors, errors
        browser.close()
        print(
            'PASS visits browser: creation, uncertain retry, existing visit, follow-up choice, staff see the queue without action buttons, filters, dashboard, access loss and private-state cleanup. Mocked APIs only.'
        )
finally:
    server.terminate()
    try:
        server.wait(timeout=5)
    except subprocess.TimeoutExpired:
        server.kill()
        server.wait(timeout=5)
