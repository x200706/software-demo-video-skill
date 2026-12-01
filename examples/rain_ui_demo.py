"""Example: Rain Autoresearch (Gradio, localhost:7860) — training/evaluation + online prediction, 466910 鞍部.
Copy to the work dir next to lines.py (examples/rain_ui_lines.py renamed) and run:
    python rain_ui_demo.py <path-to-skill>/scripts
"""
import sys
sys.path.insert(0, sys.argv[1] if len(sys.argv) > 1 else '.')
from demo_kit import *  # noqa: F401,F403

connect(url_match='7860')
L = lambda t: label(t, '#left')
blk = lambda t: block_of(f"[...document.querySelectorAll('#left label, #left span')].find(l=>l.innerText.trim().startsWith({json.dumps(t)}))")
MAIN_PLOT = "[...document.querySelectorAll('#main .js-plotly-plot')].filter(e=>e.getBoundingClientRect().height>0).slice(-1)[0]"

# ---- prep (not recorded): training mode, defaults, another station loaded so clicking 鞍部 visibly changes
# real clicks: a JS .click() on Gradio radio labels can update the radio without firing its change handler
ev("(()=>{document.querySelector('#left-scroll').scrollTo(0,0); document.querySelector('#main').scrollTo(0,0); return 1})()")
wait_idle(); click_el(L('線上預測'), ms=100); wait_idle(); click_el(L('訓練與評估'), ms=100); wait_idle()
click_el(L('抓取新資料'), ms=100); wait_idle(); click_el(L('已抓取'), ms=100); wait_idle()
scroll_to(L('預設三種'), '#left-scroll', 300)
click_el(L('語意描述'), ms=100); wait_idle(); click_el(L('預設三種'), ms=100); wait_idle()
ev("(()=>{document.querySelector('#left-scroll').scrollTo(0,0); return 1})()")
ev("(()=>{[...document.querySelectorAll('#hist .hist-title')].find(e=>e.innerText.includes('日月潭')).click(); return 1})()")
sleep(1); wait_idle()
ev("(()=>{document.querySelector('#main').scrollTo(0,0); const st=document.getElementById('hidepred'); if(st) st.textContent=''; return 1})()")

start()
say('intro1', lambda: move(1150, 520, 900))
say('intro2', lambda: (sleep(1.6), hover_el(L('訓練與評估')), sleep(1.0), hover_el(L('線上預測'))))


def f():
    sleep(1.8); click_el(L('抓取新資料'))
    wait_for("(()=>{const l=[...document.querySelectorAll('#left label, #left span')].filter(l=>l.innerText.trim()==='測站').slice(-1)[0]; return !!l && l.getBoundingClientRect().width>0})()", 30)
    hover_el("[...document.querySelectorAll('#left label, #left span')].filter(l=>l.innerText.trim()==='測站').slice(-1)[0].closest('.block')")
say('data1', f)
say('data2', lambda: (hover_el("document.querySelector('#fetch-btn')"), sleep(2.4), click_el(L('已抓取')), wait_idle(10, 0.3)))


def f():
    scroll_to("[...document.querySelectorAll('#left label, #left span')].find(l=>l.innerText.trim().startsWith('指標'))", '#left-scroll', 150)
    sleep(0.6); hover_el(blk('指標')); sleep(1.6); hover_el(blk('觀測雨量'))
say('goal1', f)


def f():
    hover_el("document.querySelector('#left .subs')", dx=-60); sleep(1.2); click_el(L('語意描述')); sleep(1.4)
    hover_el("[...document.querySelectorAll('#left textarea')].find(t=>(t.placeholder||'').startsWith('例：大雨'))")
say('goal2', f)


def f():
    click_el(L('預設三種')); sleep(0.3)
    scroll_to("[...document.querySelectorAll('#left label, #left span')].find(l=>l.innerText.trim().startsWith('最多代數'))", '#left-scroll', 160); hover_el(blk('最多代數'))
say('train1', f)
say('train2', lambda: (sleep(0.8), hover_el("document.querySelector('#start-btn')", ms=900)))


def f():
    global PTS
    click_el("[...document.querySelectorAll('#hist .hist-title')].find(e=>e.innerText.includes('鞍部'))"); sleep(1.0)
    wait_for("(()=>{const g=document.querySelector('#conv-plot .js-plotly-plot'); return !!(g&&g._fullLayout) && !document.querySelector('#main').innerText.includes('processing |')})()", 30)
    sleep(0.5)
    PTS = ev("(()=>{const g=document.querySelector('#conv-plot .js-plotly-plot'), xa=g._fullLayout.xaxis, ya=g._fullLayout.yaxis, b=g.getBoundingClientRect(); const xs=[...new Set(g.data.flatMap(d=>Array.from(d.x||[])))].filter(v=>typeof v==='number').sort((a,b)=>a-b); return xs.map(x=>[b.x+xa._offset+xa.l2p(x), b.y+ya._offset+ya._length/2])})()")
    for x, y in PTS[::max(1, len(PTS) // 4)]:
        move(x, y + 40, 450)
say('res1', f)


def f():
    x, y = PTS[len(PTS) // 2]; click(x, y + 40); sleep(1.2)
    hover_el("[...document.querySelectorAll('#main h3')].find(h=>h.innerText.includes('results.tsv'))", dy=90)
say('res2', f)


def zoom_peak(days):
    # Plotly date axis: d.y may be strings -> compare with +; box must be > ~10 px or Plotly ignores it
    x1, x2, y = ev(f"(()=>{{const g={MAIN_PLOT}, xa=g._fullLayout.xaxis, ya=g._fullLayout.yaxis, b=g.getBoundingClientRect(); const d=g.data[0]; let k=0; for(let i=0;i<d.y.length;i++) if((+d.y[i]||0)>(+d.y[k]||0)) k=i; const t=xa.d2l(d.x[k]); const day=86400000; return [b.x+xa._offset+xa.l2p(t-{days}*day), b.x+xa._offset+xa.l2p(t+{days}*day), b.y+ya._offset+ya._length*0.3]}})()")
    drag(x1, y, x2, y + 8); return x1, x2, y


def f():
    scroll_to(text_el('預測效果', '#main'), '#main', 20); sleep(0.6)
    click_el("[...document.querySelectorAll('#main button, #main label')].find(e=>e.innerText.trim()==='測試集')"); sleep(1.2)
    zoom_peak(30); x1, x2, y = zoom_peak(2.5)
    move((x1 + x2) / 2, y + 120, 900)
say('res3', f, gap=0.6)


def f():
    ev("(()=>{document.querySelector('#left-scroll').scrollTo({top:0,behavior:'smooth'}); document.querySelector('#main').scrollTo({top:0,behavior:'smooth'}); return 1})()"); sleep(0.9)
    # hide the previous run's result until the new one is requested
    ev("(()=>{let st=document.getElementById('hidepred'); if(!st){st=document.createElement('style'); st.id='hidepred'; document.head.appendChild(st);} st.textContent='#main > *{visibility:hidden}'; return 1})()")
    click_el(L('線上預測')); sleep(1.0); hover_el(blk('已訓練完畢之測站'))
say('pred1', f)


def f():
    b = box("document.querySelector('#pred-date-input')"); x0 = b[0] - b[2] / 2 + 22
    move(x0, b[1], 700); ev(f"window.__cur.ripple({x0},{b[1]})")
    # swallow change events for half-typed dates (the app would clamp them and pop a warning)
    ev("(()=>{if(!window.__muteDate){window.__muteDate=true; window.addEventListener('change',e=>{if(window.__mute&&e.target.id==='pred-date-input'){e.stopPropagation();}},true);} window.__mute=true; document.querySelector('#pred-date-input').focus(); return 1})()"); sleep(0.3)
    type_keys('20260809')
    ev("(()=>{window.__mute=false; const i=document.querySelector('#pred-date-input'); i.dispatchEvent(new Event('change',{bubbles:true})); i.blur(); return 1})()"); sleep(0.8)
    click_el(f"{blk('時間點')}.querySelector('input')"); sleep(0.7)
    opt = "[...document.querySelectorAll('ul.options li')].find(l=>l.innerText.trim()==='06:00')"
    ev(f"({opt}).scrollIntoView({{block:'center'}})"); sleep(0.4)
    click_el(opt, ms=500)
say('pred2', f)


def f():
    sleep(1.0); click_el("document.querySelector('#pred-btn')")
    sleep(0.15); ev("(()=>{document.getElementById('hidepred').textContent=''; return 1})()")
say('pred3', f)


def f():
    move(1200, 300, 900); sleep(1.0)
    wait_for("(()=>{const m=document.querySelector('#main'); return !m.innerText.includes('processing |') && !!m.querySelector('.js-plotly-plot') && m.querySelectorAll('table tbody tr').length>0})()", 90)
say('pred4', f)
say('out1', lambda: (sleep(0.4), hover_el(MAIN_PLOT, dx=250, ms=900), sleep(1.5),
                     hover_el("[...document.querySelectorAll('#main table')].slice(-1)[0]", dy=-20, ms=900)))
say('out2', lambda: move(1300, 600, 1200), gap=1.0)
finish()
