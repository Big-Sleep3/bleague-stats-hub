"""Read league bios, retaining only name-matched profiles from the roster."""
import asyncio, datetime as dt, json, re, unicodedata
from pathlib import Path
from bs4 import BeautifulSoup
from playwright.async_api import async_playwright

ROOT=Path(__file__).resolve().parents[2]
OUT=ROOT/'contracts/profiles.json'
BASE='https://www.bleague.jp/roster_detail/?PlayerID='
NEXT={'しながわシティバスケットボールクラブ':748,'ウォルガ湘南':2728,'ヴィアティン三重':2726,'山口パッツファイブ':2487}

def norm(v):
    return re.sub(r'[\s・]+','',unicodedata.normalize('NFKC',v or ''))

def parse(html,name):
    soup=BeautifulSoup(html,'html.parser')
    for tag in soup(['script','style','noscript']): tag.decompose()
    text=norm(soup.get_text())
    if norm(name) not in norm(soup.title.get_text() if soup.title else ''): return {}
    result={}
    parts=[unicodedata.normalize('NFKC',v).strip() for v in soup.stripped_strings]
    values=set()
    for i,part in enumerate(parts):
        if part.startswith('リーグ登録国籍'):
            v=part[len('リーグ登録国籍'):].strip(': ') or (parts[i+1] if i+1<len(parts) else '')
            if v=='CONGO, THE DEMOCRATIC REPUBLIC OF THE':v='コンゴ民主共和国'
            if not v.startswith('は') and re.fullmatch(r'[ァ-ヿ一-鿿ー・]{2,26}',v):
                values.add(v)
    if len(values)==1:result['registration']=values.pop()
    for key,pattern,low,high in [('height_cm',r'身長(?:/体重)?(\d{3})cm',140,240),
                                 ('weight_kg',r'体重(?:\d{3}cm/)?(\d{2,3}(?:\.\d+)?)kg',40,210)]:
        vals={float(v) for v in re.findall(pattern,text,re.I) if low<=float(v)<=high}
        if len(vals)==1: result[key]=vals.pop()
    # Prefer the roster header over older values in the player's Q&A.
    registered=re.search(r'身長/体重(\d{3})cm/(\d{2,3}(?:\.\d+)?)kg',text,re.I)
    if registered and 140<=int(registered[1])<=240 and 40<=float(registered[2])<=210:
        result.update(height_cm=int(registered[1]),weight_kg=float(registered[2]))
    dates=set()
    for y,m,d in re.findall(r'生年月日(\d{4})[年/-](\d{1,2})[月/-](\d{1,2})',text):
        try: date=dt.date(int(y),int(m),int(d))
        except ValueError:continue
        if 1960<=date.year<=2012: dates.add(date.isoformat())
    if len(dates)==1: result['birth_date']=dates.pop()
    return result

def read(path):return json.loads((ROOT/path).read_text())

async def run():
    profiles=read(OUT)['profiles'] if OUT.exists() else {}
    original=dict(profiles)
    players={}
    for f in ('data/stats.json','contracts/b-one.json'):
        for p in read(f)['players']:
            pid=re.search(r'[?&]PlayerID=(\d+)',p['url'])[1]
            players[pid]={'name':p['name']}
    for entry in read('contracts/opening-bios.json'):
        if entry['source'].startswith(BASE):
            players.setdefault(entry['source'][len(BASE):],{'name':entry['name'],'club':entry['club']})
    roster=read('contracts/official-2026-27.json')['players']
    async with async_playwright() as pw:
        api=await pw.request.new_context(extra_http_headers={'Accept-Language':'ja-JP,ja;q=0.9'},timeout=20000)
        async def fetch(url):
            res=await api.get(url)
            try:
                if not res.ok or res.url.split('?')[0]!=url.split('?')[0]:return ''
                if 'PlayerID=' in url and res.url!=url:return ''
                return await res.text()
            finally:await res.dispose()
        # The released Nara player is absent from the current roster. Locate
        # the official ID from the Oct 9 home BOX, then verify his profile title.
        nara='バンビシャス奈良'
        paschall='エリック・パスカル'
        found=next((pid for pid,p in profiles.items() if p.get('club')==nara and p['name']==paschall),None)
        if found:players[found]={'name':paschall,'club':nara}
        else:
            try:
                import sys
                sys.path.insert(0,str(ROOT/'scripts'))
                from tts_probe import fetch_v2
                game=fetch_v2('507223')
                if str(game['Game']['ScheduleKey'])!='507223':raise ValueError('Nara BOX mismatch')
                for pid in sorted({str(r['PlayerID']) for r in game['HomeBoxscores'] if r.get('PlayerID')}):
                    if not pid.isdigit() or pid in players:continue
                    check=parse(await fetch(BASE+pid),paschall)
                    if check:
                        print('Nara verified',pid,check)
                        players[pid]={'name':paschall,'club':nara}
                        profiles[pid]={**players[pid],**check}
                        break
            except Exception as e:print('Nara unavailable',str(e)[:120])
        for club,team in NEXT.items():
            try:
                html=await fetch('https://www.bleague.jp/club_detail/?TeamID='+str(team)+'&tab=1')
                soup=BeautifulSoup(html,'html.parser')
                if norm(club) not in norm(soup.title.get_text()):continue
                for a in soup.select('a[href*="PlayerID="]'):
                    m=re.search(r'PlayerID=(\d+)',a['href'])
                    txt=norm(a.get_text())
                    matches=[p for p in roster if p['club']==club and norm(p['name']) in txt]
                    if m and len(matches)==1 and m[1] not in players:
                        players[m[1]]={'name':matches[0]['name'],'club':club}
            except Exception as exc:print(club,str(exc)[:110])
        print('Roster IDs',len(players),flush=True)
        queue=asyncio.Queue()
        for pid,p in players.items():
            old=profiles.get(pid,{})
            if norm(old.get('name'))!=norm(p['name']) or not all(old.get(k) for k in ('height_cm','weight_kg','birth_date','registration')):
                queue.put_nowait((pid,p))
        async def worker():
            while not queue.empty():
                pid,p=queue.get_nowait()
                try:
                    raw=await fetch(BASE+pid)
                    fields=parse(raw,p['name'])
                    old=profiles.get(pid,{})
                    if fields:
                        profiles[pid]={**(old if norm(old.get('name'))==norm(p['name']) else {}),**p,**fields}
                    if len(fields)<4:print('Incomplete',pid,p['name'],list(fields),len(raw),flush=True)
                except Exception as exc:print(pid,str(exc)[:120],flush=True)
                finally:queue.task_done()
                await asyncio.sleep(.45)
        await asyncio.gather(*(worker() for _ in range(4)))
        await api.dispose()
    if len(profiles)<len(players)*.85:raise RuntimeError('Insufficient verified player profiles')
    print('Profiles',len(profiles),{k:sum(bool(v.get(k)) for v in profiles.values()) for k in ['height_cm','weight_kg','birth_date','registration','club']})
    from collections import Counter
    print('Registration counts',Counter(v.get('registration') for v in profiles.values()))
    if profiles!=original:
        OUT.write_text(json.dumps({'season':'2026-27','source':BASE,'profiles':dict(sorted(profiles.items()))},ensure_ascii=False,indent=1)+'\n')
if __name__=='__main__':asyncio.run(run())
