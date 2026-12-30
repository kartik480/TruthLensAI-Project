"""Copies the saved demo results from the local API into a static Vercel site (Build Output API v3)."""
import json, re, shutil, sys, urllib.error, urllib.request
from pathlib import Path
ROOT = Path(__file__).parent; OUT = ROOT/'.vercel/output'; ST = OUT/'static'
shutil.rmtree(OUT, ignore_errors=True); shutil.copytree(ROOT/'dist', ST); (ST/'d').mkdir()
over, n = {}, 0
def get(path, optional=False, save=None):
    global n
    try: r = urllib.request.urlopen('http://127.0.0.1:8010/api/'+path, timeout=60)
    except urllib.error.HTTPError as e:
        if optional and e.code in (404, 409, 422): return None
        raise SystemExit(f'{path}: {e.code}')
    body, kind = r.read(), r.headers['content-type']; n += 1
    (ST/f'd/{n}').write_bytes(body); over[f'd/{n}'] = {'path': 'api/'+(save or path), 'contentType': kind}
    return json.loads(body) if 'json' in kind else body
for p in ('health','stats','models/image','models/image-claim','models/video','models/audio','models/text'): get(p)
for i in get('investigations'):
    d = get('investigations/'+i['id'])
    for q in ('runs','claim-runs'): get(f"{q}?investigation_id={i['id']}", save=f"by/{q}/{i['id']}")
    for e in d['evidence']:
        get(f"evidence/{e['id']}/"+('image' if e['kind']=='image' else 'media'))
        if e['kind']=='video':
            c = sum(get(f"evidence/{e['id']}/frames/{k}", True) is not None for k in range(12)); print('frames', e['filename'], c)
for r in get('runs'): get('runs/'+r['id']); get(f"runs/{r['id']}/report.html", True)
for r in get('claim-runs'):
    for s in ('','/evidence','/assessment'): get('claim-runs/'+r['id']+s)
(ST/'readonly.json').write_text(json.dumps({'detail':'This online demo is read-only, so nothing was sent. New investigations need the AI models, which run on the project\'s own computer. Open "Investigations" to see saved results.'}))
shutil.copy(ROOT/'demo.js', ST/'demo.js')
G='https://github.com/kartik480/TruthLensAI-Project'
banner=f'''<div role="note" style="padding:.6rem 1rem;background:#17324d;color:#fff;font:14px/1.5 system-ui,sans-serif;text-align:center"><b>Online demo with saved results from 30 December 2026.</b> You cannot start new investigations here. Results can be wrong. <a style="color:#9fd3ff;text-decoration:underline" href="/investigations/ff5a9af24de946daa866ae3a422fbb95">Open an example</a> · <a style="color:#9fd3ff;text-decoration:underline" href="{G}">Code</a> · <a style="color:#9fd3ff;text-decoration:underline" href="{G}/blob/main/docs/ATTRIBUTION.md">Media credits</a></div>'''
h=(ST/'index.html').read_text('utf-8')
h=h.replace('<head>','<head>\n    <script src="/demo.js"></script>',1).replace('<body>','<body>\n    '+banner,1)
(ST/'index.html').write_text(h,'utf-8')
q=lambda p:{'src':f'^/api/{p}$','has':[{'type':'query','key':'investigation_id','value':'(?<id>[0-9a-f]{32})'}],'dest':f'/api/by/{p}/$id'}
cfg={'version':3,'routes':[
 {'src':'/.*','headers':{'X-Content-Type-Options':'nosniff','X-Frame-Options':'DENY','Referrer-Policy':'no-referrer'},'continue':True},
 {'src':'^/readonly\\.json$','status':403,'dest':'/readonly.json'},
 q('runs'),q('claim-runs'),{'handle':'filesystem'},{'src':'^/api/.*','status':404},{'src':'/.*','dest':'/index.html'}],'overrides':over}
(OUT/'config.json').write_text(json.dumps(cfg))
bad=re.compile(rb'(?i)[a-z]:[\\/]+(users|truthlens)|nstudio|/Users/|api_key|tvly-|AIza[\w-]{20}')
keys=[l.split('=',1)[1].strip().strip('"\'').encode() for l in Path('D:/TruthLensAI(Project)/backend/.env').read_text('utf-8').splitlines() if 'KEY' in l and '=' in l]
hits=[(str(f.relative_to(ST)),over.get(f'd/{f.name}',{}).get('path'),bool(bad.search(b)),any(k and k in b for k in keys)) for f in ST.rglob('*') if f.is_file() for b in [f.read_bytes()] if bad.search(b) or any(k and k in b for k in keys)]
print(n,'saved answers;',sum(f.stat().st_size for f in ST.rglob('*') if f.is_file())//2**20,'MB; private data found:',hits)
