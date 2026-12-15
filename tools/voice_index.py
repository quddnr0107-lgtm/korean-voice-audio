import hashlib,json,sqlite3,subprocess,sys,re
from pathlib import Path
db=sqlite3.connect('voice.sqlite')
db.executescript("""
CREATE TABLE IF NOT EXISTS audio(sha256 TEXT PRIMARY KEY,bytes INTEGER);
CREATE TABLE IF NOT EXISTS sources(uri TEXT,sha256 TEXT REFERENCES audio,voice TEXT,lesson TEXT,status TEXT,metadata TEXT,PRIMARY KEY(uri,sha256));
CREATE TABLE IF NOT EXISTS sentences(voice TEXT,speech_hash TEXT,speech TEXT,sha256 TEXT,metadata TEXT,PRIMARY KEY(voice,speech_hash,sha256));
CREATE TABLE IF NOT EXISTS requests(lesson TEXT,run INTEGER,metadata TEXT,PRIMARY KEY(lesson,run));
CREATE INDEX IF NOT EXISTS lookup ON sources(voice,lesson);
""")
def add(uri,h,n,v,k,state,meta):
    assert re.fullmatch('[0-9a-f]{64}',h) and n>0
    db.execute('insert or ignore into audio values(?,?)',(h,n))
    assert db.execute('select bytes from audio where sha256=?',(h,)).fetchone()==(n,)
    db.execute('insert or replace into sources values(?,?,?,?,?,?)',(str(uri),h,v,k,state,json.dumps(meta,ensure_ascii=False)))
def read(p):return json.loads(Path(p).read_text())
def digest(p):
    with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def local():
    pins=read('work/pins.json')['files']
    assert len(set(x['path'] for x in pins))==303
    for x in pins:
        k=Path(x['path']).stem
        p=Path('work',k+'.mp3')
        if p.exists():assert digest(p)==x['sha256']
        add('bora-audio-48k/'+x['path'],x['sha256'],x['bytes'],'김보라',k,'matched' if p.exists() else 'manifest',x)
    q=read('work/queue.json')
    for key,x in read('out/bank.json')['items'].items():
        t=q[key]['speech']
        assert hashlib.sha256(t.encode()).hexdigest()==key
        h=x['sha256']
        assert digest(Path('out/bank',h+'.mp3'))==h
        db.execute('insert or replace into sentences values(?,?,?,?,?)',('김보라',key,t,h,json.dumps(x,ensure_ascii=False)))
    for root in ['work','out']:
        for p in Path(root).rglob('*'):
            if p.suffix.lower() not in ['.mp3','.wav','.flac','.m4a','.ogg','.aac','.opus'] or 'venv' in p.parts:continue
            if p.parent==Path('work') and re.fullmatch('(TB|DR|RL|MS)-[0-9]{3}',p.stem) and p.suffix=='.mp3':continue
            add(p,digest(p),p.stat().st_size,'김보라' if p.parent==Path('out/bank') else None,None,'candidate' if p.parent==Path('out/bank') else 'unreviewed',{})
    for x in read('park.json'):
        db.execute('insert or replace into requests values(?,?,?)',(x['lesson'],x['run'],json.dumps(x)))
def releases():
    data=subprocess.check_output(['gh','api','--paginate','--slurp','repos/quddnr0107-lgtm/korean-voice-audio/releases?per_page=100'])
    for page in json.loads(data):
        for r in page:
            if r['draft']:continue
            for a in r['assets']:
                if not a['name'].lower().endswith(('.mp3','.wav','.flac','.m4a','.opus','.ogg','.aac')):continue
                h=(a.get('digest') or '').removeprefix('sha256:')
                if not h:
                    import tempfile
                    with tempfile.TemporaryFile() as f:
                        subprocess.run(['gh','api','-H','Accept: application/octet-stream',a['url']],stdout=f,check=True)
                        assert f.tell()==a['size']
                        f.seek(0)
                        h=hashlib.file_digest(f,'sha256').hexdigest()
                m=re.search(r'(TB|DR|RL|MS)-[0-9]{3}',a['name'].upper())
                add(a['browser_download_url'],h,a['size'],'박소정' if r['tag_name'].startswith('park-') else None,m[0] if m else None,'release',{'asset':a['id'],'tag':r['tag_name']})
with db:
    if 'local' in sys.argv:local()
    if 'releases' in sys.argv:releases()
assert db.execute('pragma integrity_check').fetchone()==('ok',)
print(db.execute('select status,count(*) from sources group by status').fetchall())
for t in ['audio','sentences','requests']:print(t,db.execute('select count(*) from '+t).fetchone())
