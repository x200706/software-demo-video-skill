"""Drive a web page over Chrome DevTools Protocol and screen-record it, synced to TTS narration.

Usage in a demo script (run from the work dir that holds lines.py and tts/):
    from demo_kit import *
    connect(url_match='7860')            # tab whose URL contains this
    ...prep the page with ev(...)...
    start()                              # injects fake cursor, starts screencast
    say('intro1', lambda: hover_el(label('Train')))
    ...
    finish()                             # writes rec.json + frames/ for make_video.py
"""
import base64, json, os, shutil, threading, time, urllib.request
import websocket

sleep = time.sleep


class CDP:
    def __init__(self, port=9334, url_match=''):
        tabs = json.load(urllib.request.urlopen(f'http://127.0.0.1:{port}/json'))
        t = [t for t in tabs if t['type'] == 'page' and url_match in t['url']][0]
        self.c = websocket.create_connection(t['webSocketDebuggerUrl'], timeout=300, suppress_origin=True, max_size=None)
        self.i = 0; self.res = {}; self.cv = threading.Condition(); self.lock = threading.Lock()
        self.frames = None; self.frame_dir = None
        threading.Thread(target=self._loop, daemon=True).start()

    def _loop(self):
        while True:
            try:
                m = json.loads(self.c.recv())
            except Exception:
                return
            if m.get('method') == 'Page.screencastFrame':
                p = m['params']
                # ack first and keep data in memory: writing files here throttles the screencast and delays replies
                self._send('Page.screencastFrameAck', {'sessionId': p['sessionId']}, wait=False)
                if self.frames is not None:
                    self.frames.append((time.time(), p['data']))
            elif 'id' in m:
                with self.cv:
                    self.res[m['id']] = m; self.cv.notify_all()

    def _send(self, method, params, wait=True):
        with self.lock:
            self.i += 1; i = self.i
            self.c.send(json.dumps({'id': i, 'method': method, 'params': params}))
        if not wait:
            return None
        with self.cv:
            while i not in self.res:
                self.cv.wait()
            return self.res.pop(i)

    def call(self, method, **params):
        return self._send(method, params)

    def ev(self, js):
        r = self.call('Runtime.evaluate', expression=js, awaitPromise=True, returnByValue=True)
        rr = r.get('result', {})
        if 'exceptionDetails' in rr:
            raise RuntimeError(json.dumps(rr['exceptionDetails'], ensure_ascii=False)[:800])
        return rr.get('result', {}).get('value')

    def shot(self, path):
        d = self.call('Page.captureScreenshot', format='png')['result']['data']
        open(path, 'wb').write(base64.b64decode(d))

    def start_rec(self, d, w, h):
        shutil.rmtree(d, ignore_errors=True); os.makedirs(d); self.frame_dir = d; self.frames = []
        self.call('Page.startScreencast', format='jpeg', quality=92, maxWidth=w, maxHeight=h, everyNthFrame=1)

    def stop_rec(self):
        self.call('Page.stopScreencast'); fr = self.frames; self.frames = None
        out = []
        for n, (t, data) in enumerate(fr):
            fn = os.path.join(self.frame_dir, f'f{n:06d}.jpg')
            open(fn, 'wb').write(base64.b64decode(data)); out.append((t, fn))
        return out


c = None
W, H = 1920, 1080
DUR = {}
timeline = []
T0 = None

CURSOR_JS = r"""
(()=>{ if (window.__cur) { window.__cur.el.remove(); }
 const el=document.createElement('div');
 el.innerHTML='<svg width="30" height="30" viewBox="0 0 24 24"><path d="M4 2 L4 20 L9 15.5 L12.5 22.5 L15.5 21 L12 14 L19 14 Z" fill="#111" stroke="#fff" stroke-width="1.6" stroke-linejoin="round"/></svg>';
 Object.assign(el.style,{position:'fixed',left:'0',top:'0',zIndex:2147483647,pointerEvents:'none',transform:'translate(960px,560px)',filter:'drop-shadow(0 2px 3px rgba(0,0,0,.35))'});
 document.body.appendChild(el);
 window.__cur={el,
  move(x,y,ms){el.style.transition=`transform ${ms}ms cubic-bezier(.4,0,.2,1)`;el.style.transform=`translate(${x-4}px,${y-2}px)`;},
  ripple(x,y){const r=document.createElement('div');Object.assign(r.style,{position:'fixed',left:(x-22)+'px',top:(y-22)+'px',width:'44px',height:'44px',borderRadius:'50%',background:'rgba(0,95,184,.35)',border:'2px solid rgba(0,95,184,.8)',zIndex:2147483646,pointerEvents:'none',transform:'scale(.3)',opacity:'1',transition:'transform 450ms ease-out, opacity 450ms ease-out'});document.body.appendChild(r);requestAnimationFrame(()=>{r.style.transform='scale(1.2)';r.style.opacity='0'});setTimeout(()=>r.remove(),600);}};
 return 1;})()
"""


def connect(port=9334, url_match='', width=1920, height=1080, dur_file='tts/dur.json'):
    global c, W, H, DUR
    c = CDP(port, url_match); W, H = width, height
    c.call('Emulation.setDeviceMetricsOverride', width=W, height=H, deviceScaleFactor=1, mobile=False)
    if os.path.exists(dur_file):
        DUR = json.load(open(dur_file))
    c.ev(CURSOR_JS)   # helpers need the fake cursor even during (unrecorded) prep
    return c


def ev(js): return c.ev(js)


# ---------------- element helpers (expr = a JS expression that evaluates to an element)
def box(expr):
    return ev(f"(()=>{{const e=({expr}); if(!e) return null; const r=e.getBoundingClientRect(); return [r.x+r.width/2, r.y+r.height/2, r.width, r.height]}})()")


def label(text, scope=''):
    return f"[...document.querySelectorAll('{scope} label')].find(l=>l.innerText.trim()==={json.dumps(text)})"


def text_el(text, scope=''):
    """Leaf element whose text starts with `text`."""
    return f"[...document.querySelectorAll('{scope} *')].find(e=>e.children.length==0&&e.innerText&&e.innerText.trim().startsWith({json.dumps(text)}))"


def block_of(expr, sel='.block'):
    return f"({expr}).closest('{sel}')"


# ---------------- cursor + input
def move(x, y, ms=700):
    ev(f"window.__cur.move({x},{y},{ms})")
    c.call('Input.dispatchMouseEvent', type='mouseMoved', x=x, y=y)
    sleep(ms / 1000 + 0.1)


def click(x, y, ms=700):
    move(x, y, ms)
    ev(f"window.__cur.ripple({x},{y})")
    for t in ('mousePressed', 'mouseReleased'):
        c.call('Input.dispatchMouseEvent', type=t, x=x, y=y, button='left', buttons=1 if t == 'mousePressed' else 0,
               clickCount=1)
    sleep(0.35)


def click_el(expr, dx=0, dy=0, ms=700):
    b = box(expr); assert b and b[2] > 0, f'not visible: {expr}'
    assert 0 <= b[1] <= H, f'off screen (scroll first): {expr}'
    click(b[0] + dx, b[1] + dy, ms); return b


def hover_el(expr, dx=0, dy=0, ms=700):
    b = box(expr); assert b and b[2] > 0, f'not visible: {expr}'
    move(b[0] + dx, b[1] + dy, ms); return b


def drag(x1, y1, x2, y2, steps=20, step_s=0.05):
    """Real mouse drag (e.g. Plotly box-zoom: must be > ~10 px wide)."""
    move(x1, y1, 700); sleep(0.2)
    c.call('Input.dispatchMouseEvent', type='mousePressed', x=x1, y=y1, button='left', buttons=1, clickCount=1)
    for i in range(1, steps + 1):
        x = x1 + (x2 - x1) * i / steps; y = y1 + (y2 - y1) * i / steps
        ev(f"window.__cur.move({x},{y},50)")
        c.call('Input.dispatchMouseEvent', type='mouseMoved', x=x, y=y, button='left', buttons=1)
        sleep(step_s)
    c.call('Input.dispatchMouseEvent', type='mouseReleased', x=x2, y=y2, button='left', buttons=0, clickCount=1)
    sleep(0.8)


def type_keys(text, delay=0.17):
    """Type into the focused element key by key (works for <input type=date> segments too)."""
    for ch in text:
        kw = dict(key=ch, text=ch)
        if ch.isdigit():
            kw.update(code='Digit' + ch, windowsVirtualKeyCode=48 + int(ch))
        c.call('Input.dispatchKeyEvent', type='keyDown', **kw)
        c.call('Input.dispatchKeyEvent', type='keyUp', **{k: v for k, v in kw.items() if k != 'text'})
        sleep(delay)


def scroll_to(expr, container, offset=0, tries=3):
    """Smooth-scroll `container` (CSS selector) so the element sits `offset` px below its top.
    Retries: a layout change (e.g. a panel collapsing) can cancel a smooth scroll."""
    js_off = f"(()=>{{const e=({expr}), c=document.querySelector('{container}'); return e.getBoundingClientRect().top - c.getBoundingClientRect().top - {offset}}})()"
    for _ in range(tries):
        ev(f"(()=>{{const e=({expr}), c=document.querySelector('{container}'); c.scrollTo({{top: c.scrollTop + e.getBoundingClientRect().top - c.getBoundingClientRect().top - {offset}, behavior:'smooth'}}); return 1}})()")
        sleep(1.0)
        if abs(ev(js_off)) < 40:
            return
    ev(f"(()=>{{const e=({expr}), c=document.querySelector('{container}'); c.scrollTop += e.getBoundingClientRect().top - c.getBoundingClientRect().top - {offset}; return 1}})()")


def wait_for(js, timeout=60):
    t0 = time.time()
    while time.time() - t0 < timeout:
        if ev(js):
            return True
        sleep(0.3)
    raise TimeoutError(js)


def wait_idle(timeout=180, settle=0.8):
    """Gradio-style apps: wait until no component shows a pending/processing overlay."""
    wait_for("(()=>!document.querySelector('.pending') && !document.body.innerText.includes('processing |'))()", timeout)
    sleep(settle)


# ---------------- recording
def start(lead=0.8, frame_dir='frames'):
    global T0
    ev(CURSOR_JS); sleep(1.0)
    c.start_rec(frame_dir, W, H); T0 = time.time(); sleep(lead)


def say(key, fn=None, gap=0.3):
    """Start narration clip `key` now, run the actions, then wait until the clip (+gap) has finished."""
    t0 = time.time(); timeline.append((key, t0))
    if fn:
        fn()
    rest = DUR.get(key, 0) + gap - (time.time() - t0)
    if rest > 0:
        sleep(rest)


def finish(tail=0.8, out='rec.json'):
    sleep(tail)
    frames = c.stop_rec(); T1 = time.time()
    json.dump({'T0': T0, 'T1': T1, 'timeline': timeline, 'frames': frames}, open(out, 'w'))
    c.shot('final.png')
    print('frames', len(frames), 'length', round(T1 - T0, 1), 's')
    for i, (k, t) in enumerate(timeline):
        nxt = timeline[i + 1][1] if i + 1 < len(timeline) else T1
        print(f'  {k:10s} at {t - T0:6.1f}s  seg {nxt - t:5.1f}s  tts {DUR.get(k, 0):4.1f}s')
