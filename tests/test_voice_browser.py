"""Speak: real speech model, spoken test sentence through a fake microphone, mocked APIs."""

import json, os, shutil, subprocess, sys, tempfile, time, urllib.request
from pathlib import Path
from urllib.parse import urlparse
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
BASE = 'http://127.0.0.1:8029'
if not (ROOT / 'frontend/vendor/vosk/model-en-in.tar.gz').exists() or not shutil.which('ffmpeg'):
    print('SKIP voice browser: run scripts/get_voice_model.py and install ffmpeg')
    sys.exit(0)

work = tempfile.mkdtemp(prefix='eyenova-voice-')
wav = f'{work}/say.wav'
# A computer voice says the sentence, then stays quiet so that the sentence is finished.
subprocess.run(
    [
        'ffmpeg',
        '-loglevel',
        'error',
        '-y',
        '-f',
        'lavfi',
        '-i',
        "flite=text='right eye watering':voice=slt",
        '-f',
        'lavfi',
        '-i',
        "flite=text='laser treatment':voice=slt",
        '-filter_complex',
        '[0]adelay=1000,apad=pad_dur=3[a];[1]apad=pad_dur=3[b];[a][b]concat=n=2:v=0:a=1',
        '-ar',
        '48000',
        '-ac',
        '1',
        wav,
    ],
    check=True,
)
env = dict(
    os.environ,
    SUPABASE_URL='https://example.supabase.co',
    SUPABASE_PUBLISHABLE_KEY='placeholder',
    SUPABASE_SECRET_KEY='placeholder',
)
server = subprocess.Popen(
    [sys.executable, '-B', '-m', 'uvicorn', 'backend.main:app', '--port', '8029'],
    cwd=ROOT,
    env=env,
    stdout=subprocess.DEVNULL,
    stderr=subprocess.DEVNULL,
)

ANSWERS = {
    '/api/auth/me': {
        'user': {'id': 'doctor-1', 'full_name': 'Test Doctor', 'login_id': 'doc'},
        'role': 'doctor',
        'clinic': {'id': 'c', 'tenant_name': 'Test Clinic'},
    },
    '/api/clinic/logo': {'logo_base64': None},
    '/api/staff': {'staff': []},
    '/api/clinic/paper-formats': {'papers': []},
    '/api/doctor/rule-files': {'files': [], 'current': {'dx': None, 'rx': None}},
    '/api/doctor/todays-opd': {
        'date': '2026-12-31',
        'total': 1,
        'new': 1,
        'follow_up': 0,
        'patients': [
            {
                'visit_id': 'v1',
                'queue_number': 1,
                'patient_number': '1',
                'patient_name': 'Test Patient',
                'visit_type': 'new',
                'status': 'waiting',
                'added_at': '2026-12-31T04:00:00Z',
                'queue_id': 'q1',
                'queue_version': 1,
            }
        ],
    },
    '/api/doctor/visits/v1/consultation': {
        'patient': {
            'patient_number': '1',
            'name': 'Test Patient',
            'age': 40,
            'gender': 'male',
            'village': 'V',
        },
        'visit_date': '2026-12-31',
        'notes': None,
    },
    '/api/doctor/visits/v1/history': {'visits': []},
}

try:
    for _ in range(60):
        try:
            urllib.request.urlopen(BASE + '/login', timeout=1).close()
            break
        except Exception:
            time.sleep(0.2)
    with sync_playwright() as p:
        # A normal profile, as a real user has: the model is kept in browser storage.
        browser = p.chromium.launch_persistent_context(
            f'{work}/profile',
            executable_path='/usr/bin/google-chrome',
            viewport={'width': 1440, 'height': 900},
            args=[
                '--no-sandbox',
                '--use-fake-ui-for-media-stream',
                '--use-fake-device-for-media-stream',
                f'--use-file-for-fake-audio-capture={wav}',
            ],
        )
        page = browser.new_page()
        errors = []
        page.on('pageerror', lambda e: errors.append(str(e)))
        page.add_init_script(
            "sessionStorage.setItem('eyenova.session.doctor', JSON.stringify({token: 't', endsAt: Date.now() + 3600000}))"
        )
        page.route('**/api/**', lambda r: r.fulfill(json=ANSWERS[urlparse(r.request.url).path]))
        page.goto(BASE + '/doctor')
        page.locator('#opd-rows button').first.click()
        page.locator('#btn_voice').click()
        # The sheet is ready when its patient name is shown.
        page.get_by_text('Test Patient').first.wait_for()
        page.wait_for_timeout(1000)
        page.locator('#btn_voice_record').click()
        choice = page.locator('#voice-matches button').filter(has_text='Watering')
        choice.first.wait_for(timeout=60000)
        print('heard:', page.locator('#voice-heard').inner_text())
        print('offered:', page.locator('#voice-matches button').all_inner_texts())
        box = page.locator('#intake-form [name=chief_complaints]')
        assert box.input_value() == '', 'nothing may be written without a tap'
        page.screenshot(path=os.environ.get('VOICE_SHOT', f'{work}/voice.png'))
        offered = [t.lower() for t in page.locator('#voice-matches button').all_inner_texts()]
        assert len(offered) == len(set(offered)), offered
        choice.first.click()
        assert 'Watering' in box.input_value()
        # Not what was said: choose from the list; it is offered first next time.
        page.locator('#ctrl_voice_other').select_option('Itching')
        assert 'Itching' in box.input_value()
        stored = page.evaluate("JSON.parse(localStorage.getItem('eyenova.voice.doctor-1'))")
        assert list(stored.values()) == ['Itching'], stored
        # Another box: its own list; a phrase of that box is heard and written there.
        page.locator('#ctrl_voice_target').select_option('ocular_history')
        page.locator('#btn_voice_record').click()
        laser = page.locator('#voice-matches button').filter(has_text='Laser treatment')
        laser.first.wait_for(timeout=60000)
        laser.first.click()
        assert page.locator('#intake-form [name=ocular_history]').input_value() == 'Laser treatment'
        # The model does not know most medicine names: the panel says so, and they can be chosen.
        page.locator('#ctrl_voice_target').select_option('rx')
        page.locator('#btn_voice_record').click()
        page.get_by_text('cannot be heard by the speech model').wait_for(timeout=60000)
        assert page.locator('#ctrl_voice_other option').count() > 50
        words = page.evaluate("""() => {
            const match = window.EyeNovaVoiceMatch;
            const known = new Set(['aspirin', 'diabetes', 'cataract', 'surgery', 'right', 'eye']);
            return match.phrases(['Tab. Aspirin 75 mg', 'Tab. Baclofen', 'Diabetes mellitus', 'Cataract surgery RE'],
                                 (word) => known.has(word)).map((item) => item.say);
        }""")
        assert words == ['aspirin', 'diabetes', 'cataract surgery right eye'], words
        # "No" turns the meaning round: the complaint is not offered. Unclear words are marked.
        result = page.evaluate("""() => {
            const match = window.EyeNovaVoiceMatch;
            const list = [...match.phrases(['Watering', 'Itching', 'No prior eye surgery'], () => true),
                          ...match.durations()];
            const names = (r) => [r.found.map((f) => f.text + (f.check ? '?' : '')), r.refused];
            return [
              names(match.find('there is no watering since two days', list)),
              names(match.find('no itching and watering', list, ['watering'])),
              names(match.find('no prior eye surgery', list)),
              names(match.find('watering since two days', list)),
            ];
        }""")
        assert result == [
            [[], ['Watering']],
            [['Watering?'], ['Itching']],
            [['No prior eye surgery'], []],
            [['Watering since 2 days'], []],
        ], result
        page.locator('#btn_voice_close').click()
        assert page.locator('#voice-panel').is_hidden()
        assert not errors, errors
        browser.close()
        print('PASS voice browser: real speech model, limited list, tap to write, learned choice.')
finally:
    server.terminate()
    server.wait(timeout=5)
    shutil.rmtree(work, ignore_errors=True)
