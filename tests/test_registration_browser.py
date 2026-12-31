"""Check registration with real static HTML and mocked registration API."""

import os, sys, time, subprocess, urllib.request
from pathlib import Path
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
BASE = 'http://127.0.0.1:8021'
env = dict(
    os.environ,
    SUPABASE_URL='https://example.supabase.co',
    SUPABASE_PUBLISHABLE_KEY='placeholder',
    SUPABASE_SECRET_KEY='placeholder',
)
server = subprocess.Popen(
    [sys.executable, '-m', 'uvicorn', 'backend.main:app', '--port', '8021', '--host', '127.0.0.1'],
    cwd=ROOT,
    env=env,
    stdout=subprocess.DEVNULL,
    stderr=subprocess.DEVNULL,
)
try:
    for i in range(60):
        try:
            urllib.request.urlopen(BASE + '/register', timeout=1).close()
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
        calls = []
        mode = {'error': True}
        errors = []
        page.on('pageerror', lambda e: errors.append(str(e)))

        def api(route):
            data = route.request.post_data_json
            calls.append(data)
            assert set(data) == {
                'full_name',
                'clinic_name',
                'clinic_address',
                'clinic_phone_number',
                'login_id',
                'password',
            }
            if mode['error']:
                route.fulfill(
                    status=409, json={'detail': 'This User ID is already in use. Choose another.'}
                )
            else:
                route.fulfill(
                    status=201,
                    json={'message': 'Account created. Sign in with your User ID and password.'},
                )

        page.route('**/api/auth/register', api)
        page.goto(BASE + '/login')
        page.get_by_role('link', name='Create doctor account', exact=True).click()
        assert page.url == BASE + '/register'
        # The only picture is the clinic logo, hidden until there is one.
        assert page.locator('img:not([data-clinic-logo])').count() == 0
        assert page.locator('#register-form input[required]').count() == 5
        for id, value in {
            'ctrl_full_name': 'Dr Test',
            'ctrl_clinic_name': 'Test Hospital',
            'ctrl_login_id': 'newdoctor',
            'ctrl_password': 'Example123',
            'ctrl_password_confirmation': 'Different123',
        }.items():
            page.locator('#' + id).fill(value)
        page.locator('#btn_register').click()
        page.get_by_role('alert').filter(has_text='Passwords do not match').wait_for()
        assert not calls
        page.locator('#ctrl_password_confirmation').fill('Example123')
        page.locator('#btn_register').click()
        page.get_by_role('alert').filter(has_text='already in use').wait_for()
        assert page.locator('#register-form').is_visible()
        assert page.locator('#ctrl_password').input_value() == 'Example123'
        mode['error'] = False
        page.locator('#ctrl_login_id').fill('anotherdoctor')
        page.locator('#btn_register').click()
        page.get_by_role('status').filter(has_text='Account created').wait_for()
        assert page.locator('#register-form').is_hidden()
        assert page.locator('#ctrl_password').input_value() == ''
        page.get_by_role('link', name='Sign in to your new doctor account').click()
        assert page.url == BASE + '/login'
        page.set_viewport_size({'width': 390, 'height': 844})
        page.goto(BASE + '/register')
        assert page.evaluate('document.documentElement.scrollWidth <= innerWidth')
        page.screenshot(path='/tmp/eyenova-registration/register-mobile.png', full_page=True)
        page.set_viewport_size({'width': 1440, 'height': 1100})
        page.screenshot(path='/tmp/eyenova-registration/register-desktop.png', full_page=True)
        context = browser.new_context(java_script_enabled=False)
        static = context.new_page()
        static.goto(BASE + '/register')
        assert static.locator('#ctrl_full_name').is_visible()
        assert static.locator('#btn_register').is_visible()
        assert not errors, errors
        browser.close()
        print(
            'PASS registration page/link, native HTML without JS, confirmation, duplicate retry, success/password clearing, mobile layout; APIs mocked.'
        )
finally:
    server.terminate()
    server.wait(timeout=10)
