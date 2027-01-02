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
        bills = []
        changes = []
        changed_bill = {}
        changed = {}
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
            body = req.post_data_json if req.method in ('POST', 'PATCH', 'PUT') else None
            if path == '/api/auth/login':
                return route.fulfill(json={'access_token': 'mock-token', 'expires_in': 3600})
            if path == '/api/auth/me':
                return route.fulfill(json=account)
            if path == '/api/clinic/logo':
                return route.fulfill(json={'logo_base64': None})
            assert req.headers['authorization'] == 'Bearer mock-token'
            if path == '/api/patients':
                return route.fulfill(json={'patients': [person], 'page': 0, 'has_more': False})
            if path.startswith('/api/reports'):
                if '/excel' in path:
                    return route.fulfill(json={'file_name': 'bills.xlsx', 'file_base64': 'UEsDBA=='})
                row = {'at': '2026-12-31T10:00:00+05:30', 'patient_number': 'P-EXISTING',
                       'name': 'Priya Sharma', 'medicine': 'Ed. Alpha', 'dose': 'BD',
                       'quantity': 2, 'by': 'Test Staff'}
                bill = {'bill_number': 'BILL-1', 'created_at': row['at'], 'name': 'Priya Sharma',
                        'patient_number': 'P-EXISTING', 'consultation': 500, 'procedure': 0,
                        'medicine': 0, 'total': 500, 'by': 'Test Staff', 'edits': [],
                        'deleted_at': None}
                gone = dict(bill, bill_number='BILL-2', deleted_at=row['at'], deleted_by='Test Staff')
                return route.fulfill(
                    json={'date': day, 'dispensed': [row], 'bills': [bill, gone]}
                )
            if path.startswith('/api/billing'):
                if req.method == 'PUT' or path.endswith('/delete'):
                    changes.append((req.method, path, body))
                    if req.method == 'PUT':
                        edit = {'by': 'Test Staff', 'at': '2026-12-31T11:00:00+05:30'}
                        changed.update(consultation=300, total=550.5, version=1, edits=[edit])
                    else:
                        changed.update(deleted_by='Test Staff', deleted_at='2026-12-31T12:00:00+05:30')
                    return route.fulfill(json=dict(changed_bill, **changed))
                if req.method == 'POST':
                    bills.append(body)
                bill = {
                    'bill_number': 'BILL-20261231-0001',
                    'consultation': 500,
                    'procedure': 0,
                    'medicine': 250.5,
                    'total': 750.5,
                    'created_at': '2026-12-31T10:00:00+05:30',
                    'by': 'Test Staff',
                    'version': 0,
                    'edits': [],
                }
                changed_bill.update(bill)
                bill.update(changed)
                if req.method == 'POST':
                    return route.fulfill(status=201, json=bill)
                return route.fulfill(
                    json={
                        'patient': {'name': 'Priya Sharma', 'patient_number': 'P-EXISTING'},
                        'clinic': {'name': 'Test Clinic', 'address': 'Sample Road', 'phone': None},
                        'bills': [bill] if bills else [],
                    }
                )
            if path.startswith('/api/dispensing'):
                if req.method == 'POST':
                    given.append(body)
                    return route.fulfill(status=201, json={'dispensed': len(body['items'])})
                done = {
                    'quantity': 2,
                    'dispensed_at': '2026-12-31T10:00:00+05:30',
                    'by': 'Test Staff',
                }
                lines = [
                    {'medicine': 'Ed. Alpha', 'dose': 'BD', 'given': done if given else None},
                    {'medicine': 'Ed. Beta', 'dose': '', 'given': None},
                ]
                history = [done | {'medicine': 'Ed. Alpha', 'dose': 'BD'}] if given else []
                return route.fulfill(
                    json={
                        'patient': {'name': 'Priya Sharma', 'patient_number': 'P-EXISTING'},
                        'prescriptions': [
                            {'visit_id': 'visit1', 'visit_date': day, 'lines': lines}
                        ],
                        'history': history,
                    }
                )
            if path.endswith('/history'):
                visits_seen = [
                    {
                        'id': f'visit{n}',
                        'visit_date': f'2026-12-{28 - n}',
                        'visit_type': 'follow_up',
                        'status': 'completed',
                    }
                    for n in range(1, 8)
                ]
                lines = [{'medicine': 'Ed. Alpha', 'dose': 'BD', 'given': None}]
                prescriptions = [{'visit_id': 'visit1', 'visit_date': day, 'lines': lines}]
                return route.fulfill(json={'visits': visits_seen, 'prescriptions': prescriptions})
            assert path.startswith('/api/visits'), path
            if mode['forbidden']:
                return route.fulfill(status=403, json={'detail': 'Access changed'})
            if path.endswith('/remove'):
                entry = next(x for x in visits if x['queue_entry']['id'] == path.split('/')[-2])
                assert body == {'expected_version': entry['queue_entry']['version']}
                if mode.get('refuse'):
                    detail = 'A bill is already made, so this patient stays in the queue.'
                    return route.fulfill(status=409, json={'detail': detail})
                entry['queue_entry']['status'] = entry['visit']['status'] = 'cancelled'
                return route.fulfill(json={'created': False, **entry})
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
        # A waiting patient can only be removed; there are no other actions on the row.
        assert page.locator('#home-rows button').all_inner_texts() == ['Remove']
        assert page.locator('#btn_staff_nav_queue').count() == 0
        page.screenshot(path=os.environ.get('HOME_SHOT', '/tmp/eyenova-visits/home.png'))
        page.locator('[data-filter=completed]').click()
        page.get_by_text('No patients here now.').wait_for()
        page.locator('[data-filter=all]').click()
        # Another day is asked for by its date; Today goes back.
        assert not page.locator('#btn_home_today').is_visible()
        with page.expect_request(lambda r: 'day=2026-12-20' in r.url):
            page.locator('#ctrl_home_day').fill('2026-12-20')
        page.locator('#btn_home_today').click()
        page.locator('#btn_home_today').wait_for(state='hidden')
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
        assert page.locator('#ctrl_patient_search').input_value() == '9876543210'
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
        # A patient added by mistake is removed, after a question; a refusal is explained.
        page.locator('#btn_staff_dashboard').click()
        remove = rows.get_by_role('button', name='Remove')
        page.once('dialog', lambda d: d.dismiss())
        remove.click()
        assert visits[-1]['queue_entry']['status'] == 'waiting'
        mode['refuse'] = True
        page.once('dialog', lambda d: d.accept())
        remove.click()
        page.get_by_text('A bill is already made').wait_for()
        mode['refuse'] = False
        page.screenshot(path='/tmp/eyenova-visits/remove.png')
        page.once('dialog', lambda d: d.accept())
        remove.click()
        page.get_by_text('Taken out of the queue: Priya Sharma').wait_for()
        page.get_by_text('No patients yet today.').wait_for()
        search()
        page.get_by_role('button', name='Add to queue', exact=True).click()
        page.locator('#visit-form').wait_for()
        page.locator('#btn_create_visit').click()
        rows.get_by_text('Waiting', exact=True).wait_for()
        # Earlier visits under the patient's details: three lines, closed; older ones on request.
        search()
        page.route('**/api/patients/' + person['id'], lambda r: r.fulfill(json={'patient': person}))
        page.get_by_role('button', name='View / edit').click()
        tiles = page.locator('#patient-visit-list .date-tile')
        tiles.first.wait_for()
        # Five date squares, nothing open until one is clicked.
        assert page.locator('#patient-visit-list .date-tile:visible').count() == 5
        assert page.locator('#patient-visit-list h4').count() == 0
        page.get_by_role('button', name='Older (2)').click()
        assert page.locator('#patient-visit-list .date-tile:visible').count() == 7
        tiles.nth(1).click()
        page.locator('#patient-visit-list').get_by_text('No medicines were prescribed.').wait_for()
        tiles.first.click()
        page.locator('#patient-visit-list').get_by_text('Ed. Alpha · BD · not given').wait_for()
        page.screenshot(
            path=os.environ.get('VISITS_SHOT', '/tmp/eyenova-visits/history.png'), full_page=True
        )
        page.locator('#btn_patient_back_search').click()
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
            {
                'visit_id': 'visit1',
                'items': [{'medicine': 'Ed. Alpha', 'dose': 'BD', 'quantity': 2}],
            }
        ]
        page.get_by_text('Dispensed 31-12-2026').wait_for()
        assert page.locator('#dispense-history tr').count() == 1
        assert page.get_by_role('checkbox', name='Give Ed. Alpha').is_disabled()
        page.screenshot(
            path=os.environ.get('DISPENSE_SHOT', '/tmp/eyenova-visits/dispense.png'), full_page=True
        )
        page.locator('#btn_dispense_back').click()
        assert page.locator('#dispense-rows tr').count() == 0
        # Bill a patient from a search result: total, receipt and earlier bills.
        search()
        page.get_by_role('button', name='Bill', exact=True).click()
        page.get_by_text('No bills yet.').wait_for()
        page.locator('#btn_bill_generate').click()
        page.get_by_text('Enter at least one charge.').wait_for()
        page.locator('#ctrl_bill_consultation').fill('abc')
        page.locator('#btn_bill_generate').click()
        page.get_by_text('Enter amounts in rupees').wait_for()
        page.locator('#ctrl_bill_consultation').fill('500')
        page.locator('#ctrl_bill_medicine').fill('250.50')
        assert page.locator('#bill-total').inner_text() == '₹750.50'
        page.locator('#btn_bill_generate').click()
        page.locator('#bill-receipt').get_by_text('BILL-20261231-0001').wait_for()
        assert [b['consultation'] for b in bills] == ['500']
        assert 'Test Clinic' in page.locator('#bill-receipt').inner_text()
        assert page.locator('#bill-history tr').count() == 1
        page.screenshot(
            path=os.environ.get('BILL_SHOT', '/tmp/eyenova-visits/bill.png'), full_page=True
        )
        page.emulate_media(media='print')
        page.evaluate("document.body.classList.add('printing-receipt')")
        assert (
            page.locator('#bill-receipt').is_visible()
            and not page.locator('#btn_bill_back').is_visible()
        )
        page.evaluate("document.body.classList.remove('printing-receipt')")
        page.emulate_media(media='screen')
        # A wrong bill is corrected in the same boxes, then deleted; both stay on record.
        history = page.locator('#bill-history')
        history.get_by_role('button', name='Edit').click()
        assert page.locator('#ctrl_bill_consultation').input_value() == '500'
        page.get_by_role('button', name='Cancel correction').click()
        assert page.locator('#ctrl_bill_consultation').input_value() == ''
        history.get_by_role('button', name='Edit').click()
        page.locator('#ctrl_bill_consultation').fill('300')
        page.get_by_role('button', name='Save correction').click()
        page.get_by_text('Bill BILL-20261231-0001 corrected.').wait_for()
        assert changes[0][2] == {'version': 0, 'consultation': '300', 'procedure': '0', 'medicine': '250.5'}
        page.locator('#bill-receipt').get_by_text('Corrected by Test Staff').wait_for()
        page.locator('#btn_bill_generate').get_by_text('Generate Bill').wait_for()
        page.once('dialog', lambda d: d.accept())
        history.get_by_role('button', name='Delete').click()
        history.get_by_text('Deleted by Test Staff').wait_for()
        assert changes[1][2] == {'version': 1}
        assert history.get_by_role('button').count() == 0
        page.screenshot(path='/tmp/eyenova-visits/bill-deleted.png', full_page=True)
        page.locator('#btn_bill_back').click()
        assert page.locator('#bill-receipt h2').count() == 0
        # After the doctor completes, the queue row offers Dispense, and Back returns to the queue.
        visits[0]['queue_entry']['status'] = visits[0]['visit']['status'] = 'completed'
        page.locator('#btn_staff_dashboard').click()
        # The row is faded, its buttons are not.
        shade = """e => { let shown = 1; for (; e; e = e.parentElement) shown *= getComputedStyle(e).opacity; return shown; }"""
        rows.get_by_role('button', name='Dispense').first.wait_for()
        assert rows.get_by_role('button', name='Dispense').first.evaluate(shade) == 1
        assert page.locator('#home-rows tr[data-status=completed] td[data-field=patient_name]').first.evaluate(shade) < 1
        page.locator('#home-rows').get_by_role('button', name='Dispense').click()
        page.locator('#dispense-patient').filter(has_text='P-EXISTING').wait_for()
        page.locator('#btn_dispense_back').click()
        assert page.locator('#staff-dashboard').is_visible()
        visits[0]['queue_entry']['status'] = 'waiting'
        visits[0]['visit']['status'] = 'registered'
        # Daily report: a deleted bill is listed but not counted, and each list has its Excel.
        nav('report')
        page.locator('#report-bills').get_by_text('Deleted by Test Staff, not counted').wait_for()
        assert 'Total of 1 bill' in page.locator('#report-totals').inner_text()
        assert page.locator('#report-dispensed tbody tr').count() == 1
        page.screenshot(path='/tmp/eyenova-visits/report.png', full_page=True)
        for button in ('#btn_report_dispensed', '#btn_report_bills'):
            with page.expect_download() as got:
                page.locator(button).click()
            assert got.value.suggested_filename == 'bills.xlsx'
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
