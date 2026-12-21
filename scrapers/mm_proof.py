"""
Dec 21 2026 — proves every Marauder's Map layer on the live Premier Prospect CRM (data-app "prospectplus").
Signs in as the permanent QA device only (never a new device), browses read-only at phone and computer size (opens
pages, scrolls, taps nav, filters, opens a lead, types a marker into the search box), then reads the viewer's own API
behind its passcode and checks: listed, time/run time/device/town, pages and named taps, replay recorded with the typed
marker absent, heat map for Phone and Computer, and Live while a visit is still open. Writes nothing to any lead.
"""
import os, sys, json, time, requests
from qa_check import qa_session, SB, HS

BASE = 'https://sharplifee.github.io/prospectplus-dashboard/crm'
APP = 'prospectplus'; MARK = 'MMPROOF' + str(int(time.time()))[-6:]; TYPED = 'MMTYPED' + MARK[-6:]
VIEW = f'{SB}/functions/v1/marauders-map-view'

def view(action, **kw):
    pw = requests.get(f'{SB}/rest/v1/master_credentials?select=value&label=eq.Marauder%27s%20Map%20viewer%20passcode&is_active=is.true&limit=1', headers=HS, timeout=30).json()[0]['value']
    r = requests.post(VIEW, headers={'x-map-key': pw, 'content-type': 'application/json'}, json={'action': action, 'app': APP, **kw}, timeout=60)
    return r.json()

def browse(pw, sess, phone):
    if phone:
        ctx = pw.chromium.launch().new_context(**{**pw.devices['iPhone 13'], 'user_agent': pw.devices['iPhone 13']['user_agent'] + ' ' + MARK})
    else:
        ctx = pw.chromium.launch().new_context(viewport={'width': 1366, 'height': 900}, user_agent='Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Safari/537.36 Edg/131.0 ' + MARK)
    ctx.add_init_script(f"try{{localStorage.setItem('pp.session', {json.dumps(json.dumps(sess))})}}catch(e){{}}")
    p = ctx.new_page()
    p.goto(f'{BASE}/index.html', wait_until='load', timeout=90000); p.wait_for_timeout(3000)
    for y in range(0, 3000, 400): p.mouse.wheel(0, 400); p.wait_for_timeout(250)
    (p.locator('nav.tabs a[href="leads.html"]') if phone else p.locator('aside a[href="leads.html"]')).first.click()
    p.wait_for_selector('#rows table', timeout=60000); p.wait_for_timeout(1500)
    p.click('#s'); p.keyboard.type(TYPED, delay=40); p.click('button:has-text("Apply")'); p.wait_for_timeout(2500)
    p.click('button:has-text("Reset")'); p.wait_for_selector('#rows table tbody tr', timeout=60000); p.wait_for_timeout(1200)
    p.locator('#rows table tbody tr').first.click(); p.wait_for_selector('#drawer.open', timeout=15000); p.wait_for_timeout(2500)
    p.keyboard.press('Escape'); p.wait_for_timeout(800)
    for y in range(0, 2400, 400): p.mouse.wheel(0, 400); p.wait_for_timeout(250)
    if phone:   # on a phone the page list lives in the More sheet
        p.locator('[data-track="tab-more"]').click(); p.wait_for_timeout(800); p.locator('#pp-more a[href="pipeline.html"]').click()
    else:
        p.locator('aside a[href="pipeline.html"]').click()
    p.wait_for_load_state('load'); p.wait_for_timeout(3000)
    return ctx, p

def main():
    from playwright.sync_api import sync_playwright
    s = qa_session(); sess = {'access_token': s['access_token'], 'refresh_token': '', 'expires_at': int(time.time() * 1000) + 3000 * 1000, 'user': {'id': s['user']['id']}}
    steps = []
    with sync_playwright() as pw:
        cp, _ = browse(pw, sess, True); cp.close()
        cd, page = browse(pw, sess, False)                      # computer visit stays open for the Live check
        page.wait_for_timeout(16000)
        live = [x for x in view('sessions', limit=50).get('sessions', []) if MARK in (x.get('ua') or '')]
        steps.append(('9 Live: an open visit shows Live', any(x.get('live_now') for x in live)))
        cd.close()
    time.sleep(12)
    apps = view('apps').get('apps', [])
    steps.append(('listed in the viewer', any(a['app'] == APP for a in apps)))
    mine = [x for x in view('sessions', limit=100).get('sessions', []) if MARK in (x.get('ua') or '')]
    print('my visits:', json.dumps([{k: x.get(k) for k in ('session', 'started_at', 'seconds', 'active_s', 'device', 'os', 'area', 'pages', 'replay')} for x in mine], default=str))
    ov = [v for v in view('overview', days=1).get('visits', []) if MARK in (v.get('ua') or '')]
    steps.append(('1 time of day recorded', bool(ov) and all(v.get('started_at') for v in ov)))
    steps.append(('2 run time recorded', bool(ov) and all((v.get('seconds') or 0) > 0 for v in ov)))
    devs = {v.get('device') for v in ov}
    steps.append((f'3 device: phone and computer ({sorted(map(str, devs))})', {'phone', 'computer'} <= devs))
    steps.append((f'4 town and state ({sorted({str(v.get("area")) for v in ov})})', bool(ov) and all(v.get('area') for v in ov)))
    taps, secs, pages, typed_leak = set(), set(), set(), False
    for x in mine:
        ev = view('session', session=x['session']).get('events', [])
        blob = json.dumps(ev)
        typed_leak = typed_leak or TYPED in blob
        for e in ev:
            if e['kind'] == 'tap': taps.add(e['name'])
            if e['kind'] == 'section': secs.add(e['name'])
            if e['kind'] in ('open', 'screen'): pages.add(e['name'])
        x['_rr'] = sum(1 for e in ev if e['kind'] == 'rr')
    print('pages:', sorted(pages)); print('sections:', sorted(secs)); print('taps:', sorted(taps))
    steps.append(('5 pages and sections recorded', len(pages) >= 3 and len(secs) >= 3))
    steps.append(('6 taps by name', any(t.startswith('nav-') or t.startswith('tab-') for t in taps) and 'apply' in {t.replace('cta-', '') for t in taps}))
    steps.append((f'7 replay recorded ({[x["_rr"] for x in mine]} chunks)', bool(mine) and all(x['_rr'] > 0 for x in mine)))
    steps.append(('10 typed text never sent', not typed_leak))
    pg = '/prospectplus-dashboard/crm/leads.html'
    for size in ('phone', 'desktop'):
        h = view('heat', page=pg, size=size)
        steps.append((f'8 heat map {size}: {len(h.get("taps", []))} taps, {len(h.get("moves", []))} moves, page sample {bool(h.get("sample"))}', len(h.get('taps', [])) > 0 and bool(h.get('sample'))))
    for n, ok in steps: print(('PASS ' if ok else 'FAIL ') + n)
    if not all(ok for _, ok in steps): sys.exit(1)

if __name__ == '__main__':
    main()
