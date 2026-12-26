"""Orbital server 4. Compatible with the original Pages workflow and FR255 v0.9.1."""
import datetime as dt
import itertools
import json
import math
from pathlib import Path
import re
import subprocess
import sys
import urllib.parse
import urllib.request

# Single-file upgrade for the existing GitHub runner. Verify the PyPI wheel.
if __name__ == '__main__' and __import__('os').environ.get('GITHUB_ACTIONS') == 'true':
    subprocess.run([sys.executable,'-m','pip','install','--only-binary=:all:',
                    '--no-deps','--require-hashes','-r','/dev/stdin'],check=True,
                   input=b'astronomy-engine==2.1.19 --hash=sha256:232ba7dd2bbf42225c48be6721b676e8c6c079dbd4588d2781dfa68adcb6f67f\n')
import astronomy as astro

ROOT = Path(__file__).resolve().parents[1]
DAY = dt.timedelta(days=1)
EPOCH = dt.date(1970,1,1)
LL = 'https://ll.thespacedevs.com/2.3.0/'
CAD = 'https://ssd-api.jpl.nasa.gov/cad.api'
JPL = 'https://ssd.jpl.nasa.gov/api/horizons.api'
AE = 'Astronomy Engine 2.1.19'
SHOWERS = {'01-04':'Quadrantids','04-22':'Lyrids','05-06':'Eta Aquariids',
           '07-30':'S Delta Aquariids','08-12':'Perseids','10-21':'Orionids',
           '11-17':'Leonids','12-14':'Geminids','12-22':'Ursids'}

def fetch(url):
    req=urllib.request.Request(url,headers={'User-Agent':'OrbitalCalendar/3.0','Accept':'application/json'})
    with urllib.request.urlopen(req,timeout=35) as stream:
        return json.load(stream)

def sky(today,add):
    start=astro.Time.Parse(today.isoformat())
    until=start.ut+366
    def event(t,name,rank):
        add(t.Utc().date(),name,rank,AE)
    q=astro.SearchMoonQuarter(start)
    while q.time.ut<until:
        name=['New Moon','First Quarter Moon','Full Moon','Last Quarter Moon'][q.quarter]
        if q.quarter==2 and astro.GeoMoon(q.time).Length()*149597870.7<360000:
            name='Supermoon'
        event(q.time,name,3 if name=='Supermoon' else 1)
        q=astro.NextMoonQuarter(q)
    for year in [today.year,today.year+1]:
        for k,t in vars(astro.Seasons(year)).items():
            event(t,k.replace('_',' '),3)
        for md,name in SHOWERS.items():
            add(dt.date.fromisoformat(str(year)+'-'+md),name+' Peak',4,'Approximate annual peak')
    for kind,search in [('Solar',astro.SearchGlobalSolarEclipse),('Lunar',astro.SearchLunarEclipse)]:
        t=start
        while t.ut<until:
            e=search(t)
            event(e.peak,e.kind.name+' '+kind+' Eclipse',6)
            t=e.peak.AddDays(10)
    for b in [astro.Body.Mercury,astro.Body.Venus]:
        event(astro.SearchTransit(b,start).peak,b.name+' Transit',6)
        t=start
        while t.ut<until:
            el=astro.SearchMaxElongation(b,t)
            if not el: break
            event(el.time,b.name+' Max Elongation',3)
            t=el.time.AddDays(10)
    for b in [astro.Body.Mars,astro.Body.Jupiter,astro.Body.Saturn,astro.Body.Uranus,astro.Body.Neptune]:
        event(astro.SearchRelativeLongitude(b,0,start),b.name+' Opposition',4)
    # Find close apparent sky pairings. Refine sampled minima to about one minute.
    bodies=[astro.Body.Moon,astro.Body.Mercury,astro.Body.Venus,astro.Body.Mars,astro.Body.Jupiter,astro.Body.Saturn]
    pairs=list(itertools.combinations(bodies,2))
    hist={pair:[180,180] for pair in pairs}
    for i in range(-2,1468):
        t=start.AddDays(i/4)
        pos={b:astro.GeoVector(b,t,True) for b in bodies}
        for a,b in pairs:
            z=astro.AngleBetween(pos[a],pos[b])
            x,y=hist[a,b]
            hist[a,b]=[y,z]
            if not (x>y<=z and y<5): continue
            def sep(t):
                return astro.AngleBetween(astro.GeoVector(a,t,True),astro.GeoVector(b,t,True))
            lo,hi=-0.5,0.
            for _ in range(17):
                h=(hi-lo)/3
                if sep(t.AddDays(lo+h))<sep(t.AddDays(hi-h)): hi-=h
                else: lo+=h
            peak=t.AddDays((lo+hi)/2)
            lunar=a==astro.Body.Moon
            if sep(peak)<(4 if lunar else 3) and astro.AngleFromSun(b,peak)>12:
                event(peak,a.name+' Near '+b.name,2 if lunar else 4)

def missions(kind,add,get):
    launch=kind=='launches'
    rows=get(LL+kind+'/upcoming/?limit=50')['results']
    for row in rows:
        key='net' if launch else 'date'
        precision=(row.get(key+'_precision') or {}).get('name','').lower()
        if precision not in ('second','minute','hour','day'): continue
        if (row.get('status') or {}).get('abbrev') in ('TBD','Hold','Failure'): continue
        name=(row.get('name') or '').upper()
        if launch:
            mission=row.get('mission') or {}
            name=(mission.get('name') or name.split('|')[-1]).strip().upper()
            if not re.search('ARTEMIS|LUNAR|MOON|MARS|TELESCOPE|ASTEROID|EUROPA|TITAN|VENUS|JUPITER|DRAGONFLY|SPACE OBSERVATORY|DEEP SPACE|PLANETARY SCIENCE',name+' '+str(mission.get('type','')).upper()): continue
            name=name[:16]+' LAUNCH'
        else:
            if not re.search('FLYBY|FLY-BY|PERIHELION|INSERTION|LANDING|TOUCHDOWN|SAMPLE RETURN|ENCOUNTER|ARRIVAL|TELESCOPE.*DEPLOY|ORBIT ENTRY',name): continue
            if re.search('CONFERENCE|BRIEFING|REHEARSAL|SIMULATION|STARLINK',name): continue
            name=re.sub(r'TROJAN ASTEROID |[(][0-9]+[)] |& QUETA ','',name)
            if len(name)>23: name=name[:22-len(name.split()[-1])].strip()+' '+name.split()[-1]
        if row.get(key):
            date=dt.datetime.fromisoformat(row[key]).astimezone(dt.timezone.utc).date()
            add(date,name,5,row.get('url',LL))

def comets(today,add,get):
    url=CAD+'?kind=c&date-min='+str(today)+'&date-max='+str(today+365*DAY)+'&dist-max=0.5'
    r=get(url)
    for record in r.get('data',[]):
        row=dict(zip(r['fields'],record))
        when=dt.datetime.strptime(row['cd'],'%Y-%b-%d %H:%M')-dt.timedelta(seconds=69)
        add(when.date(),'Comet '+row['des']+' Flyby',3,url)

def parker(today,add,get):
    cfg=dict(COMMAND='-96',CENTER='500@10',EPHEM_TYPE='VECTORS',START_TIME=str(today-DAY),
             STOP_TIME=str(today+366*DAY),STEP_SIZE='6 h',VEC_TABLE='1',CSV_FORMAT='YES',OUT_UNITS='AU-D')
    url=JPL+'?'+urllib.parse.urlencode({k:"'"+v+"'" for k,v in cfg.items()})
    result=get(url)['result']
    if '$$SOE' not in result or '$$EOE' not in result: raise ValueError('No Parker vector coverage')
    samples=[]
    for line in result.split('$$SOE')[1].split('$$EOE')[0].strip().splitlines():
        col=line.split(',')
        samples.append((float(col[0]),math.hypot(*map(float,col[2:5]))))
    for (_,x),(jd,y),(_,z) in zip(samples,samples[1:],samples[2:]):
        if x>y<=z and y<0.1:
            peak=jd+0.125*(x-z)/(x-2*y+z)
            add(EPOCH+math.floor(peak-2440587.5-69/86400)*DAY,'Parker Perihelion',5,url)

def select(rows):
    # Stable winners by day. Suppress routine entries just ahead of major events.
    best={}
    for row in sorted(rows,key=lambda r:(-r['rank'],r['name'])):
        best.setdefault(row['day'],row)
    return [r for d,r in sorted(best.items()) if not (r['rank']<=2 and
            any(best.get(d+i,{}).get('rank',0)>=4 for i in (1,2)))]

def build(now,get=fetch):
    today=now.date()
    rows=[]
    def add(date,title,rank,source):
        if not today<=date<=today+365*DAY: return
        name=' '.join(re.sub('[^A-Z0-9 -]',' ',title.upper()).split())[:23].strip()
        if name:
            rows.append(dict(day=(date-EPOCH).days,date=str(date),name=name,rank=rank,source=source))
    sky(today,add)
    status={}
    for key,fn in [('events',lambda:missions('events',add,get)),('launches',lambda:missions('launches',add,get)),
                   ('comets',lambda:comets(today,add,get)),('parker',lambda:parker(today,add,get))]:
        n=len(rows)
        try:
            fn()
            status[key]=len(rows)-n
        except Exception as exc:
            print('::warning::',key,str(exc)[:140])
            status[key]='unavailable'
    picks=select(rows)
    events=[{'day':r['day'],'name':r['name']} for r in picks[:24]]
    feed=dict(version=1,generated=now.isoformat(),events=events)
    assert len(events)==24 and all(a['day']<b['day'] for a,b in zip(events,events[1:]))
    assert len(json.dumps(feed))<1800
    return feed,dict(generated=now.isoformat(),sources=status,calendar=sorted(rows,key=lambda r:r['day']),selected=picks)

# Optional config.json lives at the root of the data repository.
DEFAULTS = dict(revision=1,syncHours=24,retryMinutes=30,spacecraft=True,
                spacecraftLabels=True,moon=True,pluto=True,countdown=True,
                amberEvent=True,sunColor="FFAA00")
def settings(path):
    raw=json.loads(path.read_text(encoding="utf-8-sig")) if path.exists() else {}
    if not isinstance(raw,dict) or set(raw)-set(DEFAULTS):
        raise ValueError("Unknown config key or invalid object")
    c={**DEFAULTS,**raw}
    for k,v in DEFAULTS.items():
        if type(c[k]) is not type(v): raise ValueError("Bad type for "+k)
    for k,lo,hi in [('revision',1,999999),('syncHours',1,72),('retryMinutes',15,60)]:
        if not lo<=c[k]<=hi: raise ValueError("Out of range "+k)
    if not re.fullmatch('[0-9a-fA-F]{6}',c['sunColor']): raise ValueError("Invalid sunColor")
    return c

TARGETS={'V1':-31,'V2':-32,'NH':-98,'P10':-23,'P11':-24}
def spacecraft(today,get):
    points=[]
    details={}
    for label,target in TARGETS.items():
        params=dict(COMMAND=str(target),CENTER='500@10',EPHEM_TYPE='VECTORS',
                    START_TIME=str(today),STOP_TIME=str(today+DAY),STEP_SIZE='1 d',
                    VEC_TABLE='2',CSV_FORMAT='YES',OUT_UNITS='AU-D')
        url=JPL+'?'+urllib.parse.urlencode({k:"'"+v+"'" for k,v in params.items()})
        try:
            line=get(url)['result'].split('$$SOE')[1].strip().splitlines()[0].split(',')
            if abs(float(line[0])-2440587.5-(today-EPOCH).days)>0.001: raise ValueError('Bad epoch')
            x,y,z=map(float,line[2:5])
            d=math.hypot(x,y,z)
            if not 50<d<500: raise ValueError('Bad range')
            # Geometric J2000 ecliptic, compressed outer band of the original face.
            a=math.atan2((0.4*y-0.916515*z)*2,x)
            r=108+min(10,(d-60)/12)
            xy=[round(130+r*math.cos(a)),round(99+0.5*r*math.sin(a))]
            points.extend(xy)
            details[label]=dict(au=round(d,5),pixel=xy,source=url)
        except Exception as exc:
            print('::warning::',label,str(exc)[:120])
            details[label]='unavailable'
            points.extend([-1,-1])
    return points,details

def publish(now,get=fetch,root=ROOT):
    c=settings(root/'config.json')
    feed,report=build(now,get)
    xy,details=spacecraft(now.date(),get)
    report.update(spacecraft=details,config=c)
    cfg=[int(v,16) if k=='sunColor' else int(v) for k,v in c.items()]
    extended=dict(feed,format=10,cfg=cfg,xy=xy,epoch=(now.date()-EPOCH).days)
    out=root/'public'
    out.mkdir(exist_ok=True)
    for name,value in [('orbital',feed),('v10',extended),('calendar',report)]:
        (out/(name+'.json')).write_text(json.dumps(value,separators=(',',':'))+'\n')
    print(report['sources'],feed['events'][:3],cfg,xy)

if __name__=='__main__':
    publish(dt.datetime.now(dt.timezone.utc))
