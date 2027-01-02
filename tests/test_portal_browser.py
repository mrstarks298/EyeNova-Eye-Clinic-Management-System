"""Exercise real HTML/CSS/JS with mocked account APIs and a temporary local server."""

import json
import base64
import re
from io import BytesIO
from PIL import Image
import os
from pathlib import Path
import subprocess
import sys
import time
import urllib.error
import urllib.request

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).parents[1]
BASE = 'http://127.0.0.1:8019'
# Counts the pages of a PDF made by Chrome.
PdfPages = re.compile(rb'/Type\s*/Page(?![s])')
TENANT = '90ec890a-f06c-4be5-a854-b6bd022eb307'
ACCOUNT = {
    'clinic': {'id': TENANT, 'tenant_name': 'EyeNova Clinic'},
    'role': 'doctor',
    'user': {'id': 'example-user', 'login_id': 'doctor01', 'full_name': 'Doctor'},
    'memberships': [
        {
            'tenant_id': TENANT,
            'role': 'doctor',
            'saas_tenants': {'id': TENANT, 'tenant_name': 'EyeNova Clinic', 'is_active': True},
        }
    ],
}
env = dict(
    os.environ,
    SUPABASE_URL='https://example.supabase.co',
    SUPABASE_PUBLISHABLE_KEY='sb_publishable_placeholder',
    SUPABASE_SECRET_KEY='sb_secret_placeholder',
)
server = subprocess.Popen(
    [
        sys.executable,
        '-m',
        'uvicorn',
        'login:app',
        '--app-dir',
        str(ROOT / 'backend/login'),
        '--host',
        '127.0.0.1',
        '--port',
        '8019',
    ],
    env=env,
    stdout=subprocess.DEVNULL,
    stderr=subprocess.DEVNULL,
)
try:
    for attempt in range(60):
        try:
            urllib.request.urlopen(BASE + '/login', timeout=2).close()
            break
        except (urllib.error.URLError, ConnectionError):
            time.sleep(0.2)
    else:
        raise AssertionError('Temporary server did not start')

    for path, expected in [
        ('/login', 200),
        ('/staff/login', 200),
        ('/staff', 200),
        ('/eyenova_prescription_main.html', 200),
        ('/assets/auth/portal.js', 200),
        ('/assets/auth/screens.json', 404),
        ('/api/auth/me', 401),
        ('/api/staff?tenant_id=' + TENANT, 401),
        ('/backend/login/.env', 404),
        ('/assets/auth/../../backend/login/.env', 404),
    ]:
        try:
            with urllib.request.urlopen(BASE + path, timeout=5) as result:
                status = result.status
        except urllib.error.HTTPError as exc:
            status = exc.code
        assert status == expected, (path, status, expected)

    with sync_playwright() as p:
        browser = p.chromium.launch(
            executable_path='/usr/bin/google-chrome', headless=True, args=['--no-sandbox']
        )
        context = browser.new_context(viewport={'width': 1440, 'height': 960})
        page = context.new_page()
        errors = []
        page.on('pageerror', lambda exc: errors.append(str(exc)))
        staff = []
        logo_store = {'logo_base64': None}
        logo_buffer = BytesIO()
        Image.new('RGBA', (40, 30), (35, 110, 140, 200)).save(logo_buffer, format='WEBP')
        saved_logo = 'data:image/webp;base64,' + base64.b64encode(logo_buffer.getvalue()).decode()
        calls = []
        mode = {'role': 'doctor', 'expired': False, 'expires_in': 3600}
        papers = []
        saved_notes = []
        queue = {'status': 'waiting', 'version': 1}

        rule_files, rule_rows = [], {'dx': None, 'rx': None}

        def api(route):
            request = route.request
            path = request.url.split(BASE)[1]
            body = request.post_data_json if request.post_data else None
            calls.append((request.method, path, body, request.headers.get('authorization')))
            if path == '/api/auth/login':
                if body['password'] == 'wrong':
                    route.fulfill(status=401, json={'detail': 'Invalid user ID or password.'})
                else:
                    route.fulfill(
                        json={'access_token': 'mock-token', 'expires_in': mode['expires_in']}
                    )
            elif path == '/api/auth/me':
                if mode['expired'] or mode.get('me_denied') or mode.get('membership_conflict'):
                    route.fulfill(
                        status=403
                        if (mode.get('me_denied') or mode.get('membership_conflict'))
                        else 401,
                        json={'detail': 'Access unavailable.'},
                    )
                    return
                account = json.loads(json.dumps(ACCOUNT))
                account['memberships'][0]['role'] = mode['role']
                account['role'] = mode['role']
                if mode.get('different_clinic'):
                    account['clinic'] = {
                        'id': '11111111-2222-4333-8444-555555555555',
                        'tenant_name': 'Other Clinic',
                    }
                if mode['role'] == 'staff':
                    account['user'] = {
                        'id': 'test-staff',
                        'login_id': 'staff1',
                        'full_name': 'Saurabh Staff',
                    }
                route.fulfill(json=account)
            elif mode['expired']:
                route.fulfill(status=401, json={'detail': 'Invalid or expired access token.'})
            elif path.endswith('/history'):
                route.fulfill(
                    json={
                        'visits': [
                            {
                                'visit_date': '2026-12-01',
                                'visit_type': 'new',
                                'notes': {
                                    'rx': 'Ed. Last Time Drop',
                                    'advice': 'Old advice.',
                                    'ocular_history': 'Cataract surgery RE',
                                    'impressions': 'Dry eye',
                                },
                            }
                        ]
                    }
                )
            elif path.startswith('/api/doctor/visits/'):
                if request.method == 'PUT':
                    saved_notes.append(body)
                    route.fulfill(json={'version': body['version'] + 1})
                else:
                    patient = {'patient_number': '3012202601', 'name': 'Ram Singh', 'age': 40}
                    patient.update(gender='male', village='Amgaon')
                    route.fulfill(
                        json={'patient': patient, 'visit_date': '2026-12-30', 'notes': None}
                    )
            elif path == '/api/doctor/queue/entry-1/status':
                queue['status'], queue['version'] = body['status'], queue['version'] + 1
                route.fulfill(json={})
            elif path.startswith('/api/doctor/todays-opd'):
                one = {
                    'queue_number': 1,
                    'patient_number': '3012202601',
                    'patient_name': 'Ram Singh',
                }
                one.update(
                    visit_id='visit-1',
                    visit_type='follow_up',
                    status=queue['status'],
                    queue_id='entry-1',
                    queue_version=queue['version'],
                    added_at='2026-12-30T04:45:00Z',
                )
                route.fulfill(
                    json={
                        'date': '2026-12-30',
                        'total': 1,
                        'new': 0,
                        'follow_up': 1,
                        'patients': [one],
                    }
                )
            elif path == '/api/doctor/rule-files/rx-entry':
                rule_rows['rx'] = {
                    'rx': [
                        {
                            'dx': body['diagnosis'],
                            'rx': body['medicines'].split('\n'),
                            'adv': [],
                            'review': '',
                        }
                    ]
                }
                rule_files.append(
                    {
                        'id': 'file-2',
                        'kind': 'rx',
                        'version': 2,
                        'file_name': 'RX.xlsx',
                        'is_current': True,
                    }
                )
                route.fulfill(status=201, json={'version': 2, 'added': 1, 'skipped': ['Dry Eye']})
            elif path == '/api/doctor/rule-files':
                route.fulfill(json={'files': rule_files, 'current': rule_rows})
            elif path.startswith('/api/clinic/paper-formats') and path.endswith('/image'):
                route.fulfill(json={'image_base64': papers[0]['image_base64_saved']})
            elif path.startswith('/api/clinic/paper-formats'):
                if request.method == 'POST':
                    assert body['image_base64'].startswith('data:image/png;base64,')
                    paper = {key: body[key] for key in body if key != 'image_base64'}
                    paper.update(id='paper-1', version=1, is_current=True)
                    paper['image_base64_saved'] = body['image_base64']
                    papers.append(paper)
                    route.fulfill(status=201, json={'paper': paper})
                elif request.method == 'PUT' and path.endswith('/paper-1'):
                    papers[0].update(body)
                    route.fulfill(json={'paper': papers[0]})
                elif path.endswith('/image'):
                    route.fulfill(json={'image_base64': saved_logo})
                else:
                    route.fulfill(json={'papers': papers})
            elif path == '/api/clinic/logo' and request.method == 'GET':
                route.fulfill(json=logo_store)
            elif path == '/api/clinic/logo' and request.method == 'PUT':
                if mode.get('logo_fail'):
                    route.fulfill(
                        status=503,
                        json={
                            'detail': 'Logo storage is not ready. Apply the clinic-logo SQL migration first.'
                        },
                    )
                else:
                    assert set(body) == {'logo_base64'}
                    assert body['logo_base64'].startswith('data:image/png;base64,')
                    logo_store['logo_base64'] = saved_logo
                    route.fulfill(json=logo_store)
            elif path.startswith('/api/doctor/phrases'):
                if request.method == 'PUT':
                    box = path.rsplit('/', 1)[1]
                    if body['items'] is None:
                        mode['phrases'].pop(box)
                    else:
                        mode.setdefault('phrases', {})[box] = body['items']
                    route.fulfill(json={'saved': True})
                else:
                    route.fulfill(json={'phrases': mode.get('phrases', {})})
            elif path.startswith('/api/records'):
                bill = {'bill_number': 'BILL-1', 'created_at': '2026-12-31T10:00:00+05:30',
                        'consultation': 500, 'procedure': 0, 'medicine': 0, 'total': 500,
                        'edits': [], 'deleted_at': None, 'patient_number': 'P-1', 'name': 'Asha'}
                visit = {'visit_id': 'v1', 'visit_date': '2026-12-31', 'visit_type': 'new',
                         'patient_number': 'P-1', 'name': 'Asha', 'doctor': 'Dr A',
                         'notes': {'rx': 'Ed. Alpha - BD', 'advice': '<img src=x>', 'pva_od': ''}}
                found = {'patients': [{'patient_number': 'P-1', 'name': 'Asha',
                                       'registered_on': '2026-12-31'}],
                         'visits': [visit, dict(visit, visit_id='v2', name='Ravi', notes=None)],
                         'dispensed': [], 'bills': [bill]}
                if '/excel' in path:
                    route.fulfill(json={'file_name': 'records.xlsx', 'file_base64': 'UEsDBA=='})
                elif path.startswith('/api/records/patients?'):
                    route.fulfill(json={'patients': [
                        {'id': 'p1', 'name': 'Asha', 'patient_number': 'P-1',
                         'village': 'Gondia', 'phone_number': '9000000001'}]})
                else:
                    route.fulfill(json={'date': '2026-12-31', **found})
            elif path == '/api/account/password':
                if body['current_password'] != 'Example123':
                    route.fulfill(status=422, json={'detail': 'The current password is not correct.'})
                else:
                    route.fulfill(json={'changed': True})
            elif path == '/api/account/recovery-code':
                route.fulfill(json={'recovery_code': 'AAAA-BBBB-CCCC-DDDD'})
            elif path == '/api/auth/forgot':
                route.fulfill(json={'recovery_code': 'EEEE-FFFF-GGGG-HHHH'})
            elif path.startswith('/api/staff/') and request.method == 'PUT':
                if path.endswith('/active'):
                    staff[0]['is_active'] = body['is_active']
                route.fulfill(json={})
            elif path.startswith('/api/staff') and request.method == 'GET':
                route.fulfill(json={'staff': staff})
            elif path == '/api/staff' and request.method == 'POST':
                if any(person['login_id'] == body['login_id'] for person in staff):
                    route.fulfill(
                        status=409,
                        json={'detail': 'This User ID is already in use. Choose another.'},
                    )
                    return
                person = {
                    'id': 'new-staff',
                    'login_id': body['login_id'],
                    'full_name': body['full_name'],
                    'is_active': True,
                    'created_at': '2026-12-26',
                }
                staff.append(person)
                route.fulfill(
                    status=201, json={'user': person, 'tenant_id': TENANT, 'role': 'staff'}
                )
            else:
                route.fulfill(status=404, json={'detail': 'Unknown test route'})

        context.route('**/api/**', api)

        def sign_in(password='Example123', login_id='doctor01'):
            page.locator('#ctrl_login_id').fill(login_id)
            page.locator('#ctrl_password').fill(password)
            page.locator('#btn_login').click()

        def navigate(section):
            # Cards are on the dashboard, so go back there first.
            if not page.locator('#btn_nav_' + section).is_visible():
                page.locator('#btn_doctor_dashboard').click()
            page.locator('#btn_nav_' + section).click()
            # Clinic settings has four cards: paper, diagnosis file, Rx file and logo.
            cards = 4 if section == 'settings' else 1
            assert page.locator('[data-doctor-section]:visible').count() == cards

        page.goto(BASE + '/login')
        page.locator('#btn_login').wait_for()
        page.screenshot(path=str(ROOT / 'tests/login-desktop.png'), full_page=True)
        assert page.evaluate("typeof window.__shell") == 'undefined', (
            'Legacy local login must be inactive'
        )
        page.locator('#btn_login').click()
        assert len(calls) == 0, 'Empty form should not call API'
        sign_in('wrong')
        page.get_by_role('alert').filter(has_text='Invalid user ID').wait_for()
        assert page.locator('#ctrl_password').input_value() == ''

        sign_in()
        page.locator('#doctor-dashboard').wait_for()
        assert page.locator('img[src="/assets/auth/logo.png"]').count() == 0
        assert page.locator('.topbar [data-clinic-logo]').is_hidden()
        # After login the doctor sees the dashboard.
        assert page.locator('#doctor-section-title').inner_text() == 'Dashboard'
        # Today's numbers and patients are on the dashboard without any click.
        page.get_by_role('cell', name='Ram Singh').wait_for()
        assert page.locator('#doctor-opd [data-opd=total]').inner_text() == '1'
        assert page.locator('#doctor-opd [data-opd=follow_up]').inner_text() == '1'
        # An earlier day is only for reading: no Call button and no name to open.
        with page.expect_request(lambda r: 'day=2026-12-20' in r.url):
            page.locator('#ctrl_opd_day').fill('2026-12-20')
        page.locator('#opd-rows tr').first.wait_for()
        page.wait_for_function("!document.querySelector('#opd-rows button')")
        page.locator('#btn_opd_today').click()
        page.locator('#opd-rows button').first.wait_for()
        # The list reads itself again on returning to the tab, without any click.
        with page.expect_request('**/api/doctor/todays-opd'):
            page.evaluate("document.dispatchEvent(new Event('visibilitychange'))")
        assert page.get_by_role('cell', name='10:15').count() == 1
        # The prescription sheet: open the patient, click phrases, type and save.
        # The doctor calls the patient, then marks the visit completed.
        page.get_by_role('button', name='Call queue 1', exact=True).click()
        page.get_by_role('button', name='Complete queue 1', exact=True).click()
        page.locator('#opd-rows').get_by_text('Completed', exact=True).wait_for()
        assert page.locator('.opd-actions button').count() == 0
        assert queue == {'status': 'completed', 'version': 3}
        page.screenshot(path=os.environ.get('LIST_SHOT', '/tmp/eyenova-list.png'))
        # Counts stand left of the list, and a click anywhere on the row opens the patient.
        counts_box = page.locator('#doctor-opd .opd-counts').bounding_box()
        table_box = page.locator('#opd-table').bounding_box()
        assert counts_box['x'] + counts_box['width'] < table_box['x']
        page.locator('#opd-rows [data-field=patient_number]').click()
        page.locator('.paper-spot').filter(has_text='Ram Singh').wait_for()
        for phrase in ('Right Eye', 'Redness of eye', 'Watering'):
            page.get_by_role('button', name=phrase, exact=True).click()
        for phrase in ('Ed. Dew Eye', 'Tab. Baclofen'):
            page.get_by_role('button', name=phrase, exact=True).click()
        page.locator('#intake-form [name=pva_od]').select_option('6/9')
        page.locator('#intake-form [name=advice]').fill('Use dark glasses.')
        page.evaluate('window.scrollTo(0, 0)')
        page.screenshot(path=os.environ.get('INTAKE_SHOT', '/tmp/eyenova-intake.png'))
        # Diagnosis: suggestions for the complaint; a ticked one goes into Impressions.
        # The patient's name stays in the bar; the big page title makes room.
        assert page.locator('.intake-bar #intake-name').text_content() == 'Ram Singh'
        assert not page.locator('#doctor-section-title').is_visible()
        page.screenshot(path=os.environ.get('BAR_SHOT', '/tmp/eyenova-bar.png'))

        # The page itself does not scroll; only the sheet does, and nothing else moves.
        def top_of(selector):
            return round(page.locator(selector).bounding_box()['y'])

        fits = 'document.documentElement.scrollHeight <= innerHeight + 1'
        assert page.evaluate(fits)
        parts = (
            '#doctor-workspace .topbar',
            '.intake-bar',
            '.phrases:not(.phrases-right)',
            '.phrases-right',
        )
        before = [top_of(part) for part in parts]
        page.locator('.sheet-scroll').evaluate('box => (box.scrollTop = box.scrollHeight)')
        page.mouse.wheel(0, 3000)
        page.wait_for_timeout(150)
        assert page.locator('.sheet-scroll').evaluate('box => box.scrollTop') > 200
        assert [top_of(part) for part in parts] == before and page.evaluate(fits)
        out = page.locator('#btn_logout').bounding_box()
        assert out['x'] < 230 and out['y'] + out['height'] > page.viewport_size['height'] - 40, out
        page.screenshot(path=os.environ.get('SCROLL_SHOT', '/tmp/eyenova-scroll.png'))
        page.locator('.sheet-scroll').evaluate('box => (box.scrollTop = 0)')
        # The menu folds to a thin strip for more room, and opens again.
        arrow = page.locator('#doctor-sidebar #btn_menu')
        arrow.click()
        assert page.locator('#doctor-sidebar nav').is_hidden() and arrow.text_content() == '»'
        assert page.locator('#doctor-sidebar').bounding_box()['width'] < 60
        assert page.evaluate("localStorage.getItem('eyenova.menu_hidden')") == '1'
        page.screenshot(path=os.environ.get('MENU_SHOT', '/tmp/eyenova-menu.png'))
        arrow.click()
        assert page.locator('#doctor-sidebar nav').is_visible() and arrow.text_content() == '«'
        page.locator('#btn_intake_back').click()
        assert page.locator('#doctor-section-title').is_visible()
        # The dashboard offers the unfinished notes; Back and Forward move between screens.
        assert page.locator('#resume-name').text_content() == 'Ram Singh'
        # Once the patient is completed there is nothing to go back to.
        was, queue['status'] = queue['status'], 'completed'
        page.locator('#btn_refresh_opd').click()
        page.locator('#intake-resume').wait_for(state='hidden')
        queue['status'] = 'waiting'
        # Shown again for the steps below, without typing (that would save once more).
        page.evaluate("document.getElementById('intake-resume').hidden = false")
        page.go_back()
        page.locator('.intake-bar').wait_for()
        page.go_forward()
        page.locator('#btn_resume').click()
        page.locator('.intake-bar').wait_for()
        queue['status'] = was
        # Notes save themselves a little after typing stops, with no button and no question.
        saves = lambda: sum(1 for method, path, _, _ in calls if method == 'PUT' and path.endswith('/consultation'))
        before = saves()
        with page.expect_response(lambda r: r.request.method == 'PUT' and r.url.endswith('/consultation'), timeout=8000):
            page.evaluate("""() => { const box = document.querySelector('#intake-form [name=referred_by]');
                box.value = 'Dr. Test'; box.dispatchEvent(new Event('input', { bubbles: true })); }""")
        page.locator('#intake-status').filter(has_text='Saved').wait_for()
        assert saves() == before + 1 and saved_notes[-1]['notes']['referred_by'] == 'Dr. Test'
        page.evaluate("""() => { const box = document.querySelector('#intake-form [name=referred_by]');
            box.value = ''; box.dispatchEvent(new Event('input', { bubbles: true })); }""")
        assert page.evaluate("window.EyeNovaIntake.savedFirst('go on')")
        assert saved_notes[-1]['notes']['referred_by'] == ''
        page.locator('#btn_intake_back').click()
        page.get_by_role('button', name='Ram Singh ✎').click()

        # Opening the patient again reads neither the paper nor its picture from the server.
        def paper_reads():
            return sum(
                1 for method, path, _, _ in calls if method == 'GET' and 'paper-formats' in path
            )

        before_reads = paper_reads()
        page.locator('#btn_intake_back').click()
        page.get_by_role('button', name='Ram Singh ✎').click()
        page.locator('#intake-form[data-paper]').wait_for()
        assert paper_reads() == before_reads, (before_reads, paper_reads())
        # Unsaved typing is still there, without a question.
        page.locator('#intake-form[data-paper]').wait_for()
        assert page.locator('#doctor-intake[data-loading]').count() == 0
        assert page.locator('#intake-form [name=advice]').input_value() == 'Use dark glasses.'
        # Last visit: shown on request; copying fills only the boxes that are still empty.
        page.get_by_role('button', name='Last visit: 01-12-2026').click()
        assert page.locator('#history-list h4').count() == 0
        page.locator('#history-list .date-tile').first.click()
        assert 'Ed. Last Time Drop' in page.locator('#history-panel').text_content()
        rx_before = page.locator('#intake-form [name=rx]').input_value()
        page.get_by_role('button', name='Copy everything').click()
        assert (
            page.locator('#intake-form [name=ocular_history]').input_value()
            == 'Cataract surgery RE'
        )
        assert page.locator('#intake-form [name=rx]').input_value() == rx_before
        page.screenshot(path=os.environ.get('HISTORY_SHOT', '/tmp/eyenova-history.png'))
        page.locator('#intake-form [name=ocular_history]').fill('')
        page.locator('#intake-form [name=impressions]').fill('')
        page.locator('#btn_history_close').click()
        assert page.locator('#history-panel').is_hidden()
        page.locator('#btn_diagnosis').click()
        suggestions = page.locator('#diagnosis-list input')
        suggestions.first.wait_for()
        first = suggestions.first.get_attribute('value')
        page.locator('#btn_add_impressions').click()
        page.get_by_text('Tick a diagnosis first').wait_for()
        suggestions.first.check()
        page.locator('#btn_add_impressions').click()
        page.locator('#btn_add_impressions').click()
        assert page.locator('#intake-form [name=impressions]').input_value() == first
        # The complaint buttons stay while the panel is open, and the suggestions follow.
        complaints = page.locator('#intake-form [name=chief_complaints]')
        written = complaints.input_value()
        assert page.locator('.phrases').first.is_visible()
        page.get_by_role('button', name='Itching', exact=True).click()
        page.get_by_role('button', name='Itching', exact=True).click()
        assert complaints.input_value() == written + ', Itching'
        page.get_by_role('button', name='Left Eye', exact=True).click()
        page.get_by_role('button', name='Both Eyes', exact=True).click()
        assert complaints.input_value() == written + ', Itching, Left Eye, Both Eyes'
        # Nothing is written twice, but the same complaint can be written for another eye.
        complaints.fill('Right Eye: Watering, Itching')
        page.get_by_role('button', name='Watering', exact=True).click()
        page.get_by_text('Watering is already added.').wait_for()
        assert complaints.input_value() == 'Right Eye: Watering, Itching'
        for phrase in ('Left Eye', 'Watering', 'Right Eye'):
            page.get_by_role('button', name=phrase, exact=True).click()
        assert complaints.input_value() == 'Right Eye: Watering, Itching, Left Eye: Watering'
        # Edit phrases: remove, add, and go back to the starter list; saved for the clinic.
        def phrase(name):
            # The cross shown while editing is drawn by CSS, so the text is matched, not the label.
            return page.locator('.phrases [data-phrase]').filter(has_text=re.compile(f'^{name}$'))

        before = complaints.input_value()
        page.locator('#btn_edit_phrases').click()
        phrase('Floaters').click()
        phrase('Floaters').wait_for(state='detached')
        assert 'Floaters' not in mode['phrases']['chief_complaints']
        page.once('dialog', lambda d: d.accept('Double vision'))
        page.get_by_role('button', name='+ Add').first.click()
        phrase('Double vision').wait_for()
        assert mode['phrases']['chief_complaints'][-1] == 'Double vision'
        page.once('dialog', lambda d: d.accept('watering'))
        page.get_by_role('button', name='+ Add').first.click()
        page.get_by_text('watering is already in the list.').wait_for()
        assert complaints.input_value() == before  # editing writes nothing on the sheet
        page.locator('#btn_edit_phrases').click()
        phrase('Double vision').click()
        assert complaints.input_value().endswith('Double vision')
        complaints.fill(before)
        page.locator('#btn_edit_phrases').click()
        page.once('dialog', lambda d: d.accept())
        page.get_by_role('button', name='Starter list').first.click()
        phrase('Floaters').wait_for()
        assert phrase('Double vision').count() == 0 and 'chief_complaints' not in mode['phrases']
        page.locator('#btn_edit_phrases').click()
        # Suggestions while typing: matching phrases of the box; Tab or a click takes one.
        suggest = page.locator('#typing-list')
        typed_in = page.locator('#intake-form [name=systemic_history]')
        typed_in.click()
        page.wait_for_timeout(500)
        page.keyboard.type('Diab')
        suggest.get_by_role('option', name='Diabetes mellitus').wait_for()
        page.screenshot(path=os.environ.get('TYPING_SHOT', '/tmp/eyenova-typing.png'))
        page.keyboard.press('Tab')
        assert typed_in.input_value() == 'Diabetes mellitus' and suggest.is_hidden()
        page.keyboard.type(', hyper')
        suggest.get_by_role('option').first.click()
        assert typed_in.input_value() == 'Diabetes mellitus, Hypertension'
        page.keyboard.type(', asth')
        page.keyboard.press('Escape')
        assert suggest.is_hidden() and typed_in.input_value().endswith(', asth')
        # A phrase button writes without opening the list.
        before_button = page.locator('#intake-form [name=chief_complaints]').input_value()
        page.get_by_role('button', name='Headache', exact=True).click()
        assert suggest.is_hidden()
        page.locator('#intake-form [name=chief_complaints]').fill(before_button)
        typed_in.fill('')
        # Dose bar: it follows the medicine line of the Rx box and rewrites only that line.
        medicine = page.locator('#intake-form [name=rx]')
        bar = page.locator('#dose-bar')
        kept = medicine.input_value()
        medicine.fill('Use warm water\nEd. Dew Eye')
        bar.wait_for()
        assert page.locator('#dose_food').is_hidden() and page.locator('#dose_qty_part').is_hidden()
        page.locator('#dose_freq').select_option('4 times a day')
        page.locator('#dose_days').fill('7')
        page.locator('#dose_days').press('Tab')
        assert medicine.input_value() == 'Use warm water\nEd. Dew Eye - 4 times a day for 7 days'
        assert bar.bounding_box()['height'] < 60  # one line
        page.screenshot(path=os.environ.get('DOSE_SHOT', '/tmp/eyenova-dose.png'))
        page.locator('#dose_days').press('Enter')
        assert medicine.input_value().endswith('7 days\n') and bar.is_hidden()
        page.keyboard.type('Tab. Baclofen BD')
        bar.wait_for()
        assert page.locator('#dose_freq').input_value() == 'BD'
        page.locator('#dose_food').select_option('after food')
        page.locator('#dose_days').fill('1')
        page.locator('#dose_days').press('Tab')
        assert medicine.input_value().split('\n')[2] == 'Tab. Baclofen - BD for 1 day after food'
        page.locator('#dose_freq').select_option('STAT')
        assert medicine.input_value().split('\n')[2] == 'Tab. Baclofen - STAT'
        assert page.locator('#dose_days_part').is_hidden()
        # A word of the doctor's own is kept, and plain text has no bar.
        medicine.fill('Inj. Acyclovir - weekly')
        bar.wait_for()
        medicine.fill('Review after 5 days')
        assert bar.is_hidden()
        medicine.fill(kept)
        complaints.fill(written)
        page.wait_for_timeout(400)
        first = suggestions.first.get_attribute('value')
        suggestions.first.check()
        page.locator('#btn_add_impressions').click()
        page.locator('#intake-form [name=impressions]').fill(first)
        page.screenshot(path=os.environ.get('DX_SHOT', '/tmp/eyenova-diagnosis.png'))
        # Final diagnosis: the panel lists Rx and Advice of each diagnosis; a click adds a line
        # and a second click takes it out.
        page.locator('#diagnosis-list input').first.uncheck()
        page.locator('#btn_final_diagnosis').click()
        page.get_by_text('Tick a diagnosis first').wait_for()
        page.locator('#diagnosis-list input[value="Acute Conjunctivitis"]').check()
        page.locator('#diagnosis-list input[value="Dry Eye Syndrome"]').check()
        page.locator('#btn_final_diagnosis').click()
        sections = page.locator('#diagnosis-lines details')
        assert sections.count() == 2
        assert (
            'Acute Conjunctivitis' in page.locator('#intake-form [name=impressions]').input_value()
        )
        rx = page.locator('#intake-form [name=rx]')
        before = rx.input_value()
        with_lines = sections.filter(has_text='Acute Conjunctivitis')
        if not with_lines.get_attribute('open') == '':
            with_lines.locator('summary').click()
        line = with_lines.locator('[data-field=rx]').first
        line.click()
        assert rx.input_value() == f"{before}\n{line.get_attribute('data-line')}"
        assert line.get_attribute('aria-pressed') == 'true'
        page.screenshot(path=os.environ.get('RX_SHOT', '/tmp/eyenova-final.png'))
        line.click()
        assert rx.input_value() == before and line.get_attribute('aria-pressed') == 'false'
        assert page.locator('#diagnosis-lines .line-heading').count() > 0
        with_lines.locator('summary').click()
        assert not line.is_visible()
        page.locator('#btn_back_diagnosis').click()
        assert page.locator('#diagnosis-list').is_visible()
        page.locator('#intake-form [name=impressions]').fill(first)
        page.locator('#btn_diagnosis_close').click()
        assert page.locator('.phrases').first.is_visible()
        page.locator('#btn_save_intake').click()
        page.get_by_text('Saved to the patient record.').wait_for()
        # "Saved" is a pop-up that goes away by itself after three seconds.
        assert page.locator('#toast').is_visible()
        page.locator('#toast').wait_for(state='hidden', timeout=4500)
        # The bar does not repeat the name and details that the paper shows.
        assert page.locator('#intake-name').is_hidden()
        assert page.locator('#intake-details').is_hidden()
        assert page.locator('.paper-spot[data-detail=name]').inner_text() == 'Ram Singh'
        # Print: the notes go inside the paper's area; empty lines are left out.
        page.evaluate(
            '() => { window.printed = false; window.print = () => (window.printed = true); }'
        )
        page.locator('#ctrl_print_paper').check()
        page.locator('#btn_print_rx').click()
        page.wait_for_function('window.printed === true')
        sheet_text = page.locator('#print-area').text_content()
        assert 'Ed. Dew Eye' in sheet_text
        assert page.locator('#print-area [data-print=pva_od]').text_content() == '6/9'
        # No paper uploaded yet: the sample paper is used, so the name prints on its line.
        assert page.locator('#print-fields [data-field=name]').text_content() == 'Ram Singh'
        assert page.locator('#print-fields [data-field=age]').text_content() == '40 / Male'
        assert page.locator('#print-fields [data-field=number]').text_content() == '3012202601'
        assert page.locator('#print-fields [data-field=date]').text_content() == '30-12-2026'
        assert page.locator('#print-fields [data-field=sex]').count() == 0
        assert page.locator('#print-paper').get_attribute('src').startswith('data:image/png')
        page.wait_for_function('!document.querySelector("#print-paper").hidden')
        # The template's titles are printed, also where nothing was written.
        assert 'Chief complaints:' in sheet_text and 'Anterior segment' in sheet_text
        # The printed page really shows the sheet, and nothing else.
        page.emulate_media(media='print')
        assert page.locator('#print-area').is_visible()
        assert not page.locator('#doctor-workspace').is_visible()
        page.pdf(path=os.environ.get('RX_PDF', '/tmp/eyenova-rx.pdf'), prefer_css_page_size=True)
        page.emulate_media(media='screen')
        page.evaluate("window.dispatchEvent(new Event('afterprint'))")
        # Without the Print button, patient screens still do not print.
        page.emulate_media(media='print')
        assert not page.locator('#print-area').is_visible()
        page.emulate_media(media='screen')
        # Rx and Advice that do not fit go on to a second page; no word is lost.
        long_advice = '\n'.join(f'Take rest {n}.' for n in range(1, 41))
        page.locator('#intake-form [name=advice]').fill(long_advice)
        page.evaluate('window.printed = false')
        page.locator('#btn_print_rx').click()
        page.wait_for_function('window.printed === true')
        first = page.locator('#print-area [data-print=advice]').text_content()
        second = page.locator('#page2-text p').text_content()
        assert page.locator('#page2-text b').text_content() == 'Advice (continued)'
        assert first and (first + '\n' + second) == long_advice, (first[-40:], second[:40])
        # Page 2 is the same paper with the same patient details, Advice in its own column.
        assert page.locator('#page2-fields [data-field=name]').text_content() == 'Ram Singh'
        source = "e => e.getAttribute('src')"
        assert page.locator('#page2-paper').evaluate(source) == page.locator('#print-paper').evaluate(source)
        left = "e => e.style.left"
        assert page.locator('#page2-text .page2-box').evaluate(left) == page.locator('#print-area [data-block=advice]').evaluate(left)
        page.emulate_media(media='print')
        two = page.pdf(prefer_css_page_size=True)
        assert len(PdfPages.findall(two)) == 2, len(PdfPages.findall(two))
        page.emulate_media(media='screen')
        page.evaluate("window.dispatchEvent(new Event('afterprint'))")
        # More than two pages can hold is refused, never cut off.
        page.locator('#intake-form [name=advice]').fill('Take rest.\n' * 150)
        page.evaluate('window.printed = false')
        page.locator('#btn_print_rx').click()
        page.get_by_text('Advice is too long for two pages', exact=False).wait_for()
        assert page.evaluate('window.printed') is False
        # Any other space that is too small is still refused, never cut off.
        page.locator('#intake-form [name=advice]').fill('Use dark glasses.')
        page.locator('#intake-form [name=systemic_history]').fill('Diabetes since long. ' * 45)
        page.evaluate('window.printed = false')
        page.locator('#btn_print_rx').click()
        page.get_by_text('The space for Systemic', exact=False).wait_for()
        assert page.evaluate('window.printed') is False
        page.locator('#intake-form [name=systemic_history]').fill('')
        # Fonts: chosen for headings and writing, remembered, and used on paper.
        page.locator('#btn_fonts').click()
        page.locator('#font-tools [name=head_size]').select_option('11')
        page.locator('#font-tools [name=write_size]').select_option('16')
        page.locator('#font-tools [name=write_font]').select_option('Georgia')
        written = page.locator('#intake-form [name=advice]')
        sheet_width = page.locator('#intake-form').bounding_box()['width']
        px = lambda node: float(node.evaluate('e => getComputedStyle(e).fontSize')[:-2])
        assert abs(px(written) - 16 * sheet_width / 794) < 0.5, (px(written), sheet_width)
        assert 'Georgia' in written.evaluate('e => getComputedStyle(e).fontFamily')
        # The patient's details on the paper keep their size, so that they are not cut off.
        named = page.locator('.paper-spot[data-detail=name]')
        assert abs(px(named) - 1.64 * sheet_width / 100) < 0.5, px(named)
        assert named.evaluate('e => e.scrollHeight <= e.clientHeight + 1')
        page.screenshot(path=os.environ.get('FONT_SHOT', '/tmp/eyenova-fonts.png'))
        page.evaluate('window.printed = false')
        page.locator('#btn_print_rx').click()
        page.wait_for_function('window.printed === true')
        printed = page.locator('#print-area [data-print=advice]')
        assert page.locator('#intake-message').is_hidden()
        assert abs(px(printed) - 16) < 0.5, px(printed)
        assert page.locator('#print-page2').get_attribute('hidden') == ''
        page.evaluate("window.dispatchEvent(new Event('afterprint'))")
        assert 'eyenova.prescription_fonts' in page.evaluate('Object.keys(localStorage)')
        for name in ('head_size', 'write_size', 'write_font'):
            page.locator(f'#font-tools [name={name}]').select_option('')
        assert 'eyenova.prescription_fonts' not in page.evaluate('Object.keys(localStorage)')
        page.locator('#btn_fonts').click()
        page.locator('#intake-form [name=advice]').fill('Use dark glasses.')
        page.locator('#btn_save_intake').click()
        page.get_by_text('Saved to the patient record.').wait_for()
        notes = saved_notes[-1]['notes']
        assert notes['chief_complaints'] == 'Right Eye: Redness of eye, Watering'
        assert notes['rx'] == 'Ed. Dew Eye\nTab. Baclofen'
        assert notes['pva_od'] == '6/9' and notes['fundus_od'].startswith('CDR 0.3')
        page.set_viewport_size({'width': 390, 'height': 844})
        assert page.evaluate('document.documentElement.scrollWidth <= innerWidth')
        page.set_viewport_size({'width': 1440, 'height': 900})
        page.locator('#btn_doctor_dashboard').click()
        page.screenshot(path=os.environ.get('OPD_SHOT', '/tmp/eyenova-opd.png'), full_page=True)
        page.set_viewport_size({'width': 390, 'height': 844})
        assert page.evaluate('document.documentElement.scrollWidth <= innerWidth')
        page.set_viewport_size({'width': 1440, 'height': 900})
        navigate('list')
        page.get_by_text('A place for your team').wait_for()
        assert page.locator('#scr_auth_users_create').is_hidden()
        assert page.locator('#scr_saas_tenants_logo_update').is_hidden()
        navigate('settings')
        before_logo = len([call for call in calls if call[0] == 'PUT'])
        page.locator('#ctrl_logo_base64').set_input_files(
            {'name': 'large.png', 'mimeType': 'image/png', 'buffer': b'x' * (1024 * 1024 + 1)}
        )
        page.locator('#btn_save_clinic_logo').click()
        page.get_by_role('alert').filter(has_text='1 MB or smaller').wait_for()
        assert len([call for call in calls if call[0] == 'PUT']) == before_logo
        page.locator('#ctrl_logo_base64').set_input_files(
            {'name': 'wrong.svg', 'mimeType': 'image/svg+xml', 'buffer': b'<svg/>'}
        )
        page.locator('#btn_save_clinic_logo').click()
        page.get_by_role('alert').filter(has_text='Choose a PNG').wait_for()
        assert len([call for call in calls if call[0] == 'PUT']) == before_logo
        mode['logo_fail'] = True
        page.locator('#ctrl_logo_base64').set_input_files(str(ROOT / 'tests/logo.png'))
        page.locator('#btn_save_clinic_logo').click()
        page.get_by_role('alert').filter(has_text='Apply the clinic-logo SQL migration').wait_for()
        mode['logo_fail'] = False
        page.locator('#btn_save_clinic_logo').click()
        page.get_by_text('Clinic logo saved.', exact=False).wait_for()
        page.locator('.topbar [data-clinic-logo]').wait_for(state='visible')
        assert page.locator('.clinic-summary [data-clinic-logo]').get_attribute('src') == saved_logo
        assert page.locator('.topbar [data-clinic-logo]').get_attribute('src') == saved_logo
        page.wait_for_function("document.querySelector('[data-clinic-logo]').naturalWidth > 0")

        # Diagnosis and Rx files: an entry typed here is used by the diagnosis panel.
        navigate('settings')
        card = page.locator('[data-rule-file=rx]')
        card.get_by_text('In use: the built-in starter file').wait_for()
        card.locator('summary', has_text='Add or change one entry').click()
        card.locator('[name=diagnosis]').fill('Dry Eye Syndrome')
        card.locator('[name=medicines]').fill('Ed. My Own Drop')
        card.get_by_role('button', name='Save entry').click()
        page.get_by_text('Saved. Now using version 2.').wait_for()
        card.get_by_text('In use: version 2 · RX.xlsx').wait_for()
        # Prescription paper: a sheet with a header and footer; the empty middle is found.
        navigate('settings')
        sheet = page.evaluate("""() => {
            const c = document.createElement('canvas'); c.width = 850; c.height = 1100;
            const x = c.getContext('2d'); x.fillStyle = '#fff'; x.fillRect(0, 0, 850, 1100);
            x.fillStyle = '#123'; x.fillRect(0, 0, 850, 220); x.fillRect(0, 1000, 850, 100);
            return c.toDataURL('image/png').split(',')[1]; }""")

        def drag(x1, y1, x2, y2):
            page.mouse.move(x1, y1)
            page.mouse.down()
            page.mouse.move(x2, y2, steps=6)
            page.mouse.up()

        preview = page.locator('#paper-preview')
        item = lambda key: page.locator(f'#paper-preview [data-box={key}]')

        def place_of(key):
            item(key).scroll_into_view_if_needed()
            box, paper = item(key).bounding_box(), preview.bounding_box()
            return box['x'] - paper['x'], box['y'] - paper['y'], box['width'], box['height']

        def same(first, second):
            return all(abs(a - b) < 2 for a, b in zip(first, second))

        def move(key, dx, dy, part=''):
            item(key).scroll_into_view_if_needed()
            box = page.locator(f'#paper-preview [data-box={key}]{part}').bounding_box()
            x, y = box['x'] + box['width'] / 2, box['y'] + box['height'] / 2
            drag(x, y, x + dx, y + dy)

        # One click shows the template: every item is a box of its own.
        page.locator('[data-template=classic]').click()
        page.get_by_text('This is the complete layout').wait_for()
        assert page.locator('#paper-preview .paper-box').count() == 16
        assert 'Impressions:' in item('impressions').text_content()
        # Sex has no place of its own on Classic: it is written with Age.
        assert page.locator('.paper-removed button:visible').count() == 1
        original = place_of('rx')
        # An item can be moved and resized ...
        move('rx', 40, -60)
        move('rx', 50, 30, ' .paper-corner')
        moved = place_of('rx')
        assert moved[0] > original[0] + 30 and moved[2] > original[2] + 40, (original, moved)
        # ... removed, and added back from the list to its usual place.
        advice_at = place_of('advice')
        item('advice').locator('.paper-remove').click()
        assert item('advice').count() == 0
        page.locator('.paper-removed [data-pick=advice]').click()
        assert same(place_of('advice'), advice_at)
        # Clicking the template again brings the original back.
        item('date').locator('.paper-remove').click()
        page.locator('[data-template=classic]').click()
        item('date').wait_for()
        assert same(place_of('rx'), original)
        for name in ('side', 'simple'):
            page.locator(f'[data-template={name}]').click()
            page.locator(f'[data-template={name}][data-chosen]').wait_for()
            item('rx').wait_for()
        preview.screenshot(path=os.environ.get('LAYOUT_SHOT', '/tmp/eyenova-layout.png'))
        # The simple template has no address line; it waits in the list.
        assert page.locator('.paper-removed button:visible').count() == 2
        # A file dropped on the card is read like a chosen one.
        for name, kind in (('notes.txt', 'text/plain'), ('dropped.png', 'image/png')):
            page.evaluate(
                """async ([name, type]) => {
                const canvas = document.createElement('canvas');
                canvas.width = 400; canvas.height = 560;
                const blob = await new Promise((done) => canvas.toBlob(done, type));
                const data = new DataTransfer();
                data.items.add(new File([type === 'image/png' ? blob : 'text'], name, { type }));
                document.querySelector('#paper-form .drop-box').dispatchEvent(
                  new DragEvent('drop', { dataTransfer: data, bubbles: true, cancelable: true }));
            }""",
                [name, kind],
            )
            if kind == 'text/plain':
                page.get_by_text('Choose a JPG or PNG picture').wait_for()
        preview.wait_for()
        # The doctor's own paper: all items are placed inside its empty area.
        page.locator('#ctrl_paper_file').set_input_files(
            {'name': 'rx.png', 'mimeType': 'image/png', 'buffer': base64.b64decode(sheet)}
        )
        page.get_by_text('All items are placed', exact=False).wait_for()
        assert page.locator('#paper-preview .paper-box').count() == 16
        item('ocular_history').locator('.paper-remove').click()
        page.locator('#btn_save_paper').click()
        page.get_by_text('Prescription paper saved', exact=False).wait_for()
        saved = papers[0]['positions']
        assert 'rx' in saved and 'vision' in saved and 'ocular_history' not in saved
        # A saved paper can be changed again. A single value can be added to a printed line.
        page.get_by_role('button', name='View / change').click()
        item('rx').wait_for()
        page.locator('.paper-picker summary').click()
        preview.scroll_into_view_if_needed()
        paper = preview.bounding_box()
        target = {'x': paper['width'] * 0.5, 'y': paper['height'] * 0.12}
        page.locator('[data-pick=pr_od]').drag_to(preview, target_position=target)
        assert item('pr_od').count() == 1
        move('name', 0, -20)
        page.locator('#btn_save_paper').click()
        page.get_by_text('Prescription paper saved', exact=False).wait_for()
        assert 'pr_od' in papers[0]['positions']
        # Print: each item at its place; a removed one is not printed.
        page.evaluate(
            '''async (paper) => {
            window.print = () => {};
            const api = async (path) => path.endsWith('/image')
              ? { image_base64: paper.image_base64_saved } : { papers: [paper] };
            await window.EyeNovaPrint.print({ api, withPaper: false,
              notes: { rx: 'Ed. Dew Eye', ocular_history: 'Cataract', pr_od: 'Accurate' },
              patient: { name: 'Ram Singh', number: '3012202601', age: 40, date: '2026-12-30' } });
        }''',
            papers[0],
        )
        assert page.locator('#print-fields [data-field=name]').text_content() == 'Ram Singh'
        assert page.locator('#print-fields [data-field=pr_od]').text_content() == 'Accurate'
        assert page.locator('#print-area [data-print=pr_od]').text_content() == ''
        assert page.locator('#print-area [data-print=rx]').text_content() == 'Ed. Dew Eye'
        assert page.locator('#print-area [data-block=ocular_history]').get_attribute('hidden') == ''
        page.evaluate('window.EyeNovaPrint.clear()')
        # The intake sheet shows the same places; typing is saved as before.
        page.locator('#btn_doctor_dashboard').click()
        page.get_by_role('button', name='Ram Singh ✎').click()
        page.locator('#intake-form[data-paper]').wait_for()
        assert page.locator('#intake-form [data-block=ocular_history]').is_hidden()
        assert page.locator('.paper-spot').filter(has_text='Ram Singh').count() == 1
        assert page.locator('.paper-spot [name=pr_od]').count() == 1
        advice = page.locator('#intake-form [name=advice]')
        advice.fill('Cold compress.')
        # Ruled lines show only in the box being typed in.
        lines = 'e => getComputedStyle(e).backgroundImage'
        assert 'repeating-linear-gradient' in advice.evaluate(lines)
        assert page.locator('#intake-form [name=rx]').evaluate(lines) == 'none'
        page.locator('#btn_save_intake').click()
        page.get_by_text('Saved to the patient record.').wait_for()
        assert saved_notes[-1]['notes']['advice'] == 'Cold compress.'

        navigate('create')
        page.locator('#ctrl_full_name').fill('Priya Sharma')
        page.locator('#ctrl_staff_login_id').fill('priya_staff')
        page.locator('#ctrl_staff_password').fill('Example123')
        page.locator('#ctrl_password_confirmation').fill('Different123')
        page.locator('#btn_create_staff').click()
        page.get_by_role('alert').filter(has_text='passwords do not match').wait_for()
        assert not any(method == 'POST' and path == '/api/staff' for method, path, _, _ in calls)

        page.locator('#ctrl_password_confirmation').fill('Example123')
        page.locator('#btn_create_staff').click()
        navigate('list')
        page.locator('#staff-list').get_by_text('Priya Sharma').wait_for()
        assert page.locator('#ctrl_staff_password').input_value() == ''
        posted = [entry for entry in calls if entry[0] == 'POST' and entry[1] == '/api/staff'][-1]
        assert 'tenant_id' not in posted[2] and 'role' not in posted[2]
        assert page.locator('select[name="tenant_id"], #ctrl_tenant_id').count() == 0
        assert page.locator('#account-clinic-name').inner_text() == 'EyeNova Clinic'
        assert page.locator('.topbar [data-hospital-name]').inner_text() == 'EyeNova Clinic'
        assert any(path == '/api/staff' and method == 'GET' for method, path, _, _ in calls)
        assert not any('tenant_id=' in path for _, path, _, _ in calls)
        assert posted[3] == 'Bearer mock-token'
        assert page.evaluate('Object.keys(localStorage).sort()') == [
            'eyenova.clinic_logo',
            'eyenova.hospital_name',
            'eyenova.menu_hidden',
        ]
        # Only the login token is kept for this tab, never the password.
        assert page.evaluate('Object.keys(sessionStorage)') == ['eyenova.session.doctor']
        assert 'Example123' not in page.evaluate('JSON.stringify(sessionStorage)')
        page.screenshot(path=str(ROOT / 'tests/doctor-desktop.png'), full_page=True)

        # Patient history: find, open, and download; notes are shown as text only.
        page.locator('#btn_nav_history').click()
        page.locator('#ctrl_history_search').fill('ash')
        page.get_by_role('button', name='Asha · P-1 · Gondia · 9000000001').click()
        record = page.locator('#history-record')
        record.get_by_text('Ed. Alpha - BD').first.wait_for()
        record.get_by_text('No workup was saved for this visit.').wait_for()
        assert record.get_by_text('<img src=x>').count() == 1 and record.locator('img').count() == 0
        assert record.get_by_text('PVA OD').count() == 0
        page.screenshot(path=os.environ.get('PATIENT_SHOT', '/tmp/eyenova-patient-history.png'), full_page=True)
        for button in ('#btn_history_excel', '#btn_history_all'):
            with page.expect_download() as got:
                page.locator(button).click()
            assert got.value.suggested_filename == 'records.xlsx'
        # End of day: counts, the visit without a workup, and the three downloads.
        page.locator('#btn_nav_endofday').click()
        page.get_by_text('No workup saved for 1 visit(s):').wait_for()
        assert record.inner_text() == ''
        assert '₹500.00' in page.locator('#eod-counts').inner_text()
        page.screenshot(path=os.environ.get('EOD_SHOT', '/tmp/eyenova-end-of-day.png'), full_page=True)
        for button, name in (('#btn_eod_day', 'records.xlsx'), ('#btn_eod_till', 'records.xlsx'),
                             ('#btn_eod_backup', 'eyenova_backup_2026-12-31.json')):
            with page.expect_download() as got:
                page.locator(button).click()
            assert got.value.suggested_filename == name

        # The doctor resets a staff password, then disables and enables the login.
        navigate('list')
        page.get_by_role('button', name='Reset password').click()
        page.locator('#ctrl_reset_password').fill('Fresh1234')
        page.locator('#btn_reset_save').click()
        page.get_by_text('New password saved for Priya Sharma').wait_for()
        assert calls[-1][:3] == ('PUT', '/api/staff/new-staff/password', {'new_password': 'Fresh1234'})
        assert page.locator('#staff-reset').is_hidden()
        page.once('dialog', lambda d: d.accept())
        page.get_by_role('button', name='Disable').click()
        page.get_by_role('button', name='Enable').click()
        page.get_by_role('button', name='Disable').wait_for()
        # My account: a wrong current password is explained and nobody is signed out.
        navigate('account')
        page.locator('#ctrl_current_password').fill('Wrong12345')
        page.locator('#ctrl_new_password').fill('Fresh1234')
        page.locator('#ctrl_new_password_confirmation').fill('Fresh1234')
        page.locator('#btn_change_password').click()
        page.get_by_text('The current password is not correct.').wait_for()
        page.locator('#ctrl_current_password').fill('Example123')
        page.locator('#btn_recovery_code').click()
        page.get_by_text('AAAA-BBBB-CCCC-DDDD').wait_for()
        page.screenshot(path=os.environ.get('ACCOUNT_SHOT', '/tmp/eyenova-account.png'))
        navigate('list')
        navigate('account')
        assert page.get_by_text('AAAA-BBBB-CCCC-DDDD').count() == 0
        page.locator('#ctrl_current_password').fill('Example123')
        page.locator('#ctrl_new_password').fill('Fresh1234')
        page.locator('#ctrl_new_password_confirmation').fill('Fresh1234')
        page.locator('#btn_change_password').click()
        page.get_by_text('Your password is changed.').wait_for()

        # Duplicate IDs are reported without replacing the form or inventing a success.
        navigate('create')
        page.locator('#ctrl_full_name').fill('Priya Sharma')
        page.locator('#ctrl_staff_login_id').fill('priya_staff')
        page.locator('#ctrl_staff_password').fill('Example123')
        page.locator('#ctrl_password_confirmation').fill('Example123')
        page.locator('#btn_create_staff').click()
        page.get_by_role('alert').filter(has_text='already in use').wait_for()
        assert len(staff) == 1

        # Verify staff-provided names render as text, never as HTML.
        navigate('list')
        staff[0]['full_name'] = '<img src=x onerror=alert(1)>'
        page.locator('#btn_refresh_staff').click()
        page.locator('#staff-list').get_by_text(staff[0]['full_name'], exact=True).wait_for()
        assert page.locator('#staff-list img').count() == 0
        staff[0]['full_name'] = 'Priya Sharma'
        page.locator('#btn_refresh_staff').click()
        page.locator('#staff-list').get_by_text('Priya Sharma').wait_for()

        page.set_viewport_size({'width': 390, 'height': 844})
        assert page.evaluate('document.documentElement.scrollWidth <= innerWidth')
        navigate('settings')
        assert page.locator('#doctor-section-title').inner_text() == 'Clinic settings'
        navigate('create')
        assert page.locator('#staff-form').is_visible()
        assert page.locator('#scr_auth_users_list').is_hidden()
        assert page.evaluate('document.documentElement.scrollWidth <= innerWidth')
        navigate('list')
        page.screenshot(path=str(ROOT / 'tests/doctor-mobile.png'), full_page=True)

        mode['expired'] = True
        page.locator('#btn_refresh_staff').click()
        page.locator('#btn_login').wait_for()
        page.get_by_text('Your session ended. Please sign in again.').wait_for()
        mode['expired'] = False
        mode['role'] = 'staff'
        sign_in()
        page.get_by_role('alert').filter(has_text='workspace is for doctors').wait_for()
        assert not page.locator('#btn_create_staff').is_visible()

        # Sign in again as doctor on the mobile-size page.
        mode['role'] = 'doctor'
        page.goto(BASE + '/login')
        page.locator('#btn_login').wait_for()
        assert page.evaluate("typeof window.__shell") == 'undefined'
        assert page.evaluate('document.documentElement.scrollWidth <= innerWidth')
        page.screenshot(path=str(ROOT / 'tests/login-mobile.png'), full_page=True)
        page.locator('#btn_forgot').click()
        assert page.locator('#login-form').is_hidden()
        page.locator('#ctrl_forgot_id').fill('doctor01')
        page.locator('#ctrl_forgot_code').fill('AAAA-BBBB-CCCC-DDDD')
        page.locator('#ctrl_forgot_password').fill('Example123')
        page.locator('#btn_forgot_save').click()
        page.get_by_text('EEEE-FFFF-GGGG-HHHH').wait_for()
        assert page.locator('#forgot-form').is_hidden()
        sign_in()
        page.locator('#doctor-dashboard').wait_for()
        navigate('settings')
        assert page.locator('#clinic-logo-form').is_visible()
        page.locator('#btn_logout').click()
        page.get_by_text('You have signed out.').wait_for()

        mode['expires_in'] = 11
        sign_in()
        page.locator('#doctor-dashboard').wait_for()
        page.get_by_text('Your session ended. Please sign in again.').wait_for(timeout=6000)
        mode['expires_in'] = 3600
        sign_in()
        page.locator('#doctor-dashboard').wait_for()
        assert page.url == BASE + '/doctor#dashboard'
        # A refresh stays signed in, on the same screen.
        navigate('list')
        page.reload()
        page.locator('#scr_auth_users_list').wait_for()
        assert page.url == BASE + '/doctor#list'
        # Opening the login page while signed in goes back to the dashboard.
        page.goto(BASE + '/login')
        page.wait_for_url(BASE + '/doctor#dashboard')
        page.locator('#btn_logout').click()
        page.get_by_text('You have signed out.').wait_for()
        # After signing out the dashboard page sends the visitor to the login page.
        page.goto(BASE + '/doctor')
        page.wait_for_url(BASE + '/login')
        assert not errors, errors
        # Staff has a separate static login page and never loads doctor account APIs.
        page.set_viewport_size({'width': 1440, 'height': 960})
        page.get_by_role('link', name='Sign in to the staff workspace').click()
        page.locator('#scr_auth_staff_login').wait_for()
        page.screenshot(path=str(ROOT / 'tests/staff-login-desktop.png'), full_page=True)
        mode['role'] = 'staff'
        sign_in('wrong', login_id='staff1')
        page.get_by_role('alert').filter(has_text='Invalid user ID').wait_for()
        assert not page.locator('#staff-workspace').is_visible()

        def navigate_staff(section):
            if not page.locator('#btn_staff_nav_' + section).is_visible():
                page.locator('#btn_staff_dashboard').click()
            page.locator('#btn_staff_nav_' + section).click()
            assert page.locator('[data-staff-section]:visible').count() == 1

        staff_start = len(calls)
        sign_in(login_id='staff1')
        page.locator('#staff-workspace').wait_for()
        assert page.locator('#staff-section-title').inner_text() == 'Today’s queue'
        assert page.locator('#staff-account-panel').is_hidden()
        navigate_staff('account')
        assert page.locator('#staff-section-title').inner_text() == 'My account'
        assert page.locator('#patients-workspace').is_hidden()
        assert page.locator('#staff-account-login-id').inner_text() == 'staff1'
        assert page.locator('#staff-account-name').inner_text() == 'Saurabh Staff'
        page.locator('.topbar [data-clinic-logo]').wait_for(state='visible')
        assert page.locator('.clinic-summary [data-clinic-logo]').get_attribute('src') == saved_logo
        assert page.locator('.topbar [data-clinic-logo]').get_attribute('src') == saved_logo
        assert page.locator('#ctrl_logo_base64').count() == 0
        assert page.locator('#btn_create_staff').count() == 0
        assert page.locator('select[name="tenant_id"], #ctrl_tenant_id').count() == 0
        assert page.locator('#account-clinic-name').inner_text() == 'EyeNova Clinic'
        assert page.locator('.topbar [data-hospital-name]').inner_text() == 'EyeNova Clinic'
        assert not any(path.startswith('/api/staff') for _, path, _, _ in calls[staff_start:])
        assert page.locator('#staff-account-clinic').inner_text() == 'EyeNova Clinic'
        navigate_staff('account')
        page.locator('#btn_verify_staff_session').click()
        page.get_by_text('Your account and clinic access are up to date.').wait_for()
        assert page.locator('#staff-account-clinic').inner_text() == 'EyeNova Clinic'
        page.screenshot(path=str(ROOT / 'tests/staff-dashboard-desktop.png'), full_page=True)
        page.set_viewport_size({'width': 390, 'height': 844})
        assert page.evaluate('document.documentElement.scrollWidth <= innerWidth')
        navigate_staff('patients')
        assert page.locator('#staff-section-title').inner_text() == 'Search patients'
        navigate_staff('account')
        page.screenshot(path=str(ROOT / 'tests/staff-dashboard-mobile.png'), full_page=True)
        page.locator('#btn_logout').click()
        page.get_by_text('You have signed out.').wait_for()
        # The login page holds no account data, but shows the clinic's remembered logo.
        assert page.locator('#staff-account-name').count() == 0
        assert page.locator('.brand [data-clinic-logo]').get_attribute('src') == saved_logo
        assert page.locator('.brand [data-clinic-logo]').is_visible()
        page.screenshot(path=str(ROOT / 'tests/staff-login-mobile.png'), full_page=True)

        mode['role'] = 'doctor'
        sign_in()
        page.get_by_role('alert').filter(has_text='workspace is for staff').wait_for()
        assert not page.locator('#staff-workspace').is_visible()
        mode['role'] = 'staff'
        mode['membership_conflict'] = True
        sign_in(login_id='staff1')
        page.get_by_role('alert').filter(has_text='Access unavailable.').wait_for()
        assert not page.locator('#staff-workspace').is_visible()
        mode['membership_conflict'] = False
        sign_in(login_id='staff1')
        page.locator('#staff-workspace').wait_for()
        mode['me_denied'] = True
        navigate_staff('account')
        page.locator('#btn_verify_staff_session').click()
        page.get_by_text('Your clinic access changed. Please sign in again.').wait_for()
        assert not page.locator('#staff-workspace').is_visible()
        mode['me_denied'] = False
        sign_in(login_id='staff1')
        page.locator('#staff-workspace').wait_for()
        mode['different_clinic'] = True
        navigate_staff('account')
        page.locator('#btn_verify_staff_session').click()
        page.get_by_text('Your clinic access changed. Please sign in again.').wait_for()
        mode['different_clinic'] = False
        sign_in(login_id='staff1')
        page.locator('#staff-workspace').wait_for()
        mode['expired'] = True
        navigate_staff('account')
        page.locator('#btn_verify_staff_session').click()
        page.get_by_text('Your session ended. Please sign in again.').wait_for()
        mode['expired'] = False
        mode['expires_in'] = 11
        sign_in(login_id='staff1')
        page.locator('#staff-workspace').wait_for()
        page.get_by_text('Your session ended. Please sign in again.').wait_for(timeout=6000)
        mode['expires_in'] = 3600
        sign_in(login_id='staff1')
        page.locator('#staff-workspace').wait_for()
        assert page.evaluate('Object.keys(localStorage).sort()') == [
            'eyenova.clinic_logo',
            'eyenova.hospital_name',
            'eyenova.menu_hidden',
        ]
        assert page.evaluate('Object.keys(sessionStorage)') == ['eyenova.session.staff']
        page.reload()
        page.locator('#staff-dashboard').wait_for()
        page.locator('#btn_logout').click()
        page.get_by_text('You have signed out.').wait_for()
        assert page.evaluate('sessionStorage.length') == 0
        assert not errors, errors
        # Forms and layout must exist in HTML before any JavaScript runs.
        plain = browser.new_context(java_script_enabled=False)
        static_page = plain.new_page()
        for name, field in (('login', 'login_id'), ('staff/login', 'password')):
            static_page.goto(BASE + '/' + name)
            assert static_page.locator(f'#login-form input[name="{field}"]').is_visible()
        static_page.goto(BASE + '/doctor')
        assert static_page.locator('#staff-form input[name="full_name"]').count() == 1
        assert not static_page.locator('#doctor-workspace').is_visible()
        static_page.goto(BASE + '/staff')
        assert static_page.locator('#patient-form').count() == 1
        assert not static_page.locator('#staff-workspace').is_visible()
        plain.close()
        browser.close()
    print(
        'PASS: Doctor regression suite plus separate staff login/dashboard; single assigned clinic with no selectors or caller-supplied tenant IDs; account refresh; revoked access, ambiguous membership and changed clinic; 401 and expiry; logout; reload; desktop/mobile; static forms without JavaScript. Logo upload size/type checks, retry and persisted staff display passed. APIs mocked; no live users created.'
    )
finally:
    server.terminate()
    try:
        server.wait(timeout=5)
    except subprocess.TimeoutExpired:
        server.kill()
