"""Orbital server 3. Compatible with the original Pages workflow and FR255 v0.9.1."""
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
