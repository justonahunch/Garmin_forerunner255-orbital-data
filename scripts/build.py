import json, datetime as dt, urllib.request, pathlib, re
ROOT=pathlib.Path(__file__).resolve().parents[1]
now=dt.datetime.now(dt.timezone.utc)
epoch=dt.date(1970,1,1)
events=[]
def add(date,name,source):
    day=(dt.date.fromisoformat(date)-epoch).days
    if day >= (now.date()-epoch).days: events.append({'day':day,'name':name,'source':source})
for date,name in [('2027-02-06','ANNULAR SOLAR ECLIPSE'),('2027-08-02','TOTAL SOLAR ECLIPSE'),('2028-01-26','ANNULAR SOLAR ECLIPSE'),('2028-07-22','TOTAL SOLAR ECLIPSE'),('2029-01-14','PARTIAL SOLAR ECLIPSE'),('2030-06-01','ANNULAR SOLAR ECLIPSE'),('2030-11-25','TOTAL SOLAR ECLIPSE')]:
    add(date,name,'https://eclipse.gsfc.nasa.gov/SEdecade/SEdecade2021.html')
# Approximate annual meteor shower peak dates, not precise predictions.
for year in range(now.year,now.year+3):
    for md,name in [('01-04','QUADRANTIDS PEAK'),('08-12','PERSEIDS PEAK'),('12-14','GEMINIDS PEAK')]: add(f'{year}-{md}',name,'Annual approximate meteor shower peak')
# Only explicitly named exploration milestones; exclude routine launches.
url='https://ll.thespacedevs.com/2.3.0/events/upcoming/?limit=50'
try:
    req=urllib.request.Request(url,headers={'User-Agent':'OrbitalWatch/0.9'})
    with urllib.request.urlopen(req,timeout=30) as r: payload=json.load(r)
    for item in payload.get('results',[]):
        name=item.get('name','').upper()
        if not re.search(r'FLYBY|PERIHELION|ORBIT INSERTION|LUNAR LANDING|MARS LANDING|ASTEROID SAMPLE',name): continue
        date=item.get('date','')[:10]
        name=re.sub(r'[^A-Z0-9 -]',' ',name)
        name=' '.join(name.split())
        if len(name)>30: name=name[:27].rsplit(' ',1)[0]+'...'
        if date and name: add(date,name,url)
except Exception as exc: print('Optional mission feed unavailable:',exc)
events.sort(key=lambda e:(e['day'],e['name']))
out=ROOT/'public'; out.mkdir(exist_ok=True)
(out/'orbital.json').write_text(json.dumps({'version':1,'generated':now.isoformat(),'events':events[:24]},separators=(',',':'))+'\n')
print('Published',len(events[:24]),'events')
