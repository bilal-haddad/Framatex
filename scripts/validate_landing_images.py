"""Verify landing photos load and render on first visit with an empty browser cache.

    python scripts/validate_landing_images.py --output data/landing-images

Uses local landing assets and real Chromium image decoding at desktop/mobile sizes,
under throttled and rapid scrolling. No app database or external service is used.
"""
from __future__ import annotations

import argparse
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import shutil
from threading import Thread
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parents[1]
STATIC = ROOT / 'static'


class LandingHandler(SimpleHTTPRequestHandler):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=str(STATIC), **kwargs)

    def translate_path(self, path):
        path = urlsplit(path).path
        relative = 'landing/index.html' if path == '/' else path.removeprefix('/assets/')
        candidate = (STATIC / relative).resolve()
        return str(candidate if candidate == STATIC or STATIC in candidate.parents else STATIC / '404')

    def end_headers(self):
        self.send_header('Cache-Control', 'no-store')
        super().end_headers()

    def log_message(self, *_args):
        pass


def run_case(browser, base, output, width, speed, slow_network, check_all_images=False):
    height = 844 if width == 390 else 900
    context = browser.new_context(viewport={'width': width, 'height': height},
                                  is_mobile=width == 390, has_touch=width == 390,
                                  reduced_motion='no-preference', service_workers='block')
    page = context.new_page()
    cdp = context.new_cdp_session(page)
    cdp.send('Network.enable')
    cdp.send('Network.setCacheDisabled', {'cacheDisabled': True})
    if slow_network:
        cdp.send('Network.emulateNetworkConditions', {
            'offline': False, 'latency': 450, 'downloadThroughput': 140 * 1024,
            'uploadThroughput': 64 * 1024, 'connectionType': 'cellular3g',
        })
    errors, failed = [], []
    page.on('pageerror', lambda error: errors.append(str(error)))
    page.on('requestfailed', lambda request: failed.append(request.url))
    page.goto(base + '/', wait_until='domcontentloaded')
    page.wait_for_function("document.body.classList.contains('motion-enabled')", timeout=5000)

    team = page.locator('.team-media')
    image = team.locator('img')
    team_y = team.evaluate('el => el.getBoundingClientRect().top + scrollY')
    if speed == 'slow':
        page.evaluate('(y) => scrollTo({top: y, behavior: "smooth"})', team_y - height * .82)
        page.wait_for_timeout(1250)
    else:
        # Skip the image section in one scroll, then return. This covers a missed
        # IntersectionObserver delivery as well as the usual first entry.
        bottom = team_y + team.evaluate('el => el.offsetHeight') + height
        page.evaluate('(y) => scrollTo({top: y, behavior: "instant"})', bottom)
        page.wait_for_timeout(100)
        page.evaluate('(y) => scrollTo({top: y, behavior: "instant"})', team_y - 80)

    page.wait_for_function("() => { const img=document.querySelector('.team-media img'); return img.complete && img.naturalWidth > 0; }", timeout=20000)
    image.evaluate('img => img.decode()')
    page.wait_for_function("() => { const el=document.querySelector('.team-media'); return el.classList.contains('is-revealed') && !el.classList.contains('is-pending'); }", timeout=5000)
    page.wait_for_timeout(1300)
    state = team.evaluate("""el => {
      const img=el.querySelector('img'), picture=el.querySelector('picture'), r=img.getBoundingClientRect();
      const visible=e=>{for(;e;e=e.parentElement){const s=getComputedStyle(e);
        if(s.display==='none'||s.visibility==='hidden'||Number(s.opacity)===0)return false;}return true;};
      return {classes:el.className, complete:img.complete, naturalWidth:img.naturalWidth,
        currentSrc:img.currentSrc, imageBox:[r.width,r.height], visible:visible(img),
        pictureClip:getComputedStyle(picture).clipPath, opacity:getComputedStyle(el).opacity};
    }""")
    assert state['naturalWidth'] > 0 and state['complete'], f'{width}px/{speed}: image not decoded: {state}'
    assert state['visible'] and state['imageBox'][0] > 0 and state['imageBox'][1] > 0, f'{width}px/{speed}: image hidden: {state}'
    assert 'is-revealed' in state['classes'] and 'is-pending' not in state['classes'], f'{width}px/{speed}: reveal stuck: {state}'
    assert state['opacity'] == '1', f'{width}px/{speed}: reveal opacity is not visible: {state}'
    screenshot = output / f'team-{width}-{speed}.png'
    image.screenshot(path=str(screenshot))
    from PIL import Image, ImageStat
    variance = sum(ImageStat.Stat(Image.open(screenshot).convert('RGB')).stddev)
    assert variance > 18, f'{width}px/{speed}: rendered photo is visually blank (variance {variance:.1f})'

    image_results = []
    if check_all_images:
        images = page.locator('img')
        for index in range(images.count()):
            item = images.nth(index)
            # A blank carousel slot is an intentional placeholder, not a broken photo.
            if not (item.get_attribute('src') or '').strip() and not (item.get_attribute('srcset') or '').strip():
                continue
            box = item.bounding_box()
            if box:
                item.scroll_into_view_if_needed(timeout=5000)
            item.evaluate('(img, index) => img.setAttribute("data-image-sweep", String(index))', index)
            item.evaluate('img => img.loading = "eager"')
            try:
                page.wait_for_function('(index) => { const img=document.querySelector(`img[data-image-sweep="${index}"]`); return img && img.complete && img.naturalWidth > 0; }',
                                       arg=index, timeout=12000)
            except Exception as exc:
                details = item.evaluate('img => ({src:img.currentSrc, complete:img.complete, width:img.naturalWidth, loading:img.loading})')
                raise AssertionError(f'Photo {index} failed to load ({item.get_attribute("alt")}): {details}') from exc
            item.evaluate('img => img.decode()')
            image_results.append({'alt': item.get_attribute('alt'), 'had_layout': bool(box),
                                  'src': item.evaluate('img => img.currentSrc'),
                                  'width': item.evaluate('img => img.naturalWidth')})
        assert image_results, 'no landing photos found for the image sweep'
    assert not errors, f'{width}px/{speed}: JavaScript errors: {errors}'
    assert not failed, f'{width}px/{speed}: failed requests: {failed}'
    context.close()
    return {'viewport': width, 'scroll': speed, 'slow_network': slow_network,
            'team_photo': state, 'visual_variance': round(variance, 1),
            'photos_decoded': len(image_results), 'image_results': image_results,
            'javascript_errors': errors, 'failed_requests': failed,
            'screenshot': str(screenshot)}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, default=ROOT / 'data' / 'landing-images')
    args = parser.parse_args()
    output = args.output.resolve(); output.mkdir(parents=True, exist_ok=True)
    server = ThreadingHTTPServer(('127.0.0.1', 0), LandingHandler)
    Thread(target=server.serve_forever, daemon=True).start()
    report = {'checks': []}
    try:
        from playwright.sync_api import sync_playwright
        with sync_playwright() as pw:
            browser = pw.chromium.launch(executable_path=shutil.which('chromium') or shutil.which('google-chrome'), headless=True)
            try:
                cases = ((1440, 'slow', True, True), (1440, 'rapid', True, False),
                         (390, 'slow', True, True), (390, 'rapid', True, False))
                for width, speed, slow, sweep in cases:
                    result = run_case(browser, f'http://127.0.0.1:{server.server_port}',
                                      output, width, speed, slow, sweep)
                    report['checks'].append(result)
                    print(f"OK {width}px {speed}: image décodée et visible; {result['photos_decoded']} images vérifiées", flush=True)
            finally:
                browser.close()
    except Exception as exc:
        report['error'] = str(exc)
        print('ÉCHEC:', exc, flush=True)
    finally:
        server.shutdown(); server.server_close()
    report['passed'] = len(report['checks'])
    report['failed'] = bool(report.get('error'))
    (output / 'landing-image-results.json').write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding='utf-8')
    print(f"{report['passed']}/4 scénarios vérifiés", flush=True)
    return 1 if report['failed'] or report['passed'] != 4 else 0


if __name__ == '__main__':
    raise SystemExit(main())
