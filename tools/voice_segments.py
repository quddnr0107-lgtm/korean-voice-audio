import sqlite3,json,hashlib,re,sys,time
from pathlib import Path
def sha(b):return hashlib.sha256(b).hexdigest()
def read(p):return json.loads(Path(p).read_text())
db=sqlite3.connect('voice.sqlite',timeout=30)
db.executescript("""
create table if not exists scripts(lesson text,source_hash text,source text,primary key(lesson,source_hash));
create table if not exists cues(lesson text,audio_hash text,start_ms integer,end_ms integer,words text,evidence text,primary key(audio_hash,start_ms,end_ms,words,evidence));
create index if not exists by_words on cues(words);
create table if not exists takes(voice text,lesson text,unit text,spoken_hash text,spoken text,settings text,audio_hash text,path text,review text,primary key(voice,lesson,unit,spoken_hash,settings,audio_hash));
""")
def ms(t):
 h,m,s=('0:'+t).split(':')[-3:]
 return (int(h)*3600+int(m)*60)*1000+round(float(s)*1000)
def build():
 scripts=read('input/scripts.json')
 scripts.update(read('input/scripts-production-deltas.json'))
 hashes=read('input/scripts-production-sha256.json')
 extra=read('input/extra_timings.json')
 for x in read('work/pins.json')['files']:
  k=Path(x['path']).stem
  t=scripts[k]['source']
  if sha(t.encode())!=hashes[k]:raise ValueError(k)
  db.execute('insert or ignore into scripts values(?,?,?)',(k,hashes[k],t))
  limit=round(x['samples']*1000/x['rate'])
  p=Path('subs',k+'.vtt')
  if k in extra and extra[k]['sha256']==x['sha256']:
   rows=[(round(a*1000),round(b*1000),w) for a,b,w in extra[k]['cues']]
   evidence='hash'
  elif p.exists():
   rows=[(ms(a),ms(b),' '.join(w.split())) for a,b,w in re.findall(r'([\d:.]+) --> ([\d:.]+)[^\n]*\n(.*?)(?=\n\s*\n|\Z)',p.read_text(),re.S)]
   if not rows or abs(rows[-1][1]-limit)>=2000:continue
   evidence='duration_candidate'
  else:continue
  db.executemany('insert or ignore into cues values(?,?,?,?,?,?)',[(k,x['sha256'],a,b,w,evidence) for a,b,w in rows if 0<=a<b<=limit and w.strip()])
def take(p):
 r=read(p)
 if r.get('blocked') is not False or r.get('status')!='passed' or r.get('file')!='final.wav':return
 u=read(p.with_name('source.json'))['unit']
 a=p.with_name('final.wav')
 h=sha(a.read_bytes())
 if h!=r['sha256'] or sha(u['spoken'].encode())!=r['spoken_sha256'] or u['id']!=r['unit_id'] or sha(u['source'].encode())!=r['source_sha256']:raise ValueError(p)
 v=r.get('voice') or r['render_settings']['speaker']
 db.execute('insert or ignore into takes values(?,?,?,?,?,?,?,?,?)',(v,r['lesson_id'],u['id'],r['spoken_sha256'],u['spoken'],r['render_settings_sha256'],h,str(a),'pending'))
def scan(root,seen):
 for p in Path(root).rglob('receipt.json'):
  try:
   stamp=tuple(p.with_name(n).stat().st_mtime_ns for n in ['receipt.json','source.json','final.wav'])
   if seen.get(p)==stamp:continue
   with db:take(p)
   seen[p]=stamp
  except FileNotFoundError:continue
  except (ValueError,KeyError,OSError) as e:print('Skipped',p,e,flush=True)
if __name__=='__main__':
 if '--build' in sys.argv:
  with db:build()
 seen={}
 while True:
  scan(sys.argv[1],seen)
  if '--watch' not in sys.argv:break
  time.sleep(15)
 print(db.execute('select evidence,count(distinct lesson),count(*) from cues group by evidence').fetchall())
 print(db.execute('select count(*) from takes').fetchone())
