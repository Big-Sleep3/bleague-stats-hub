#!/usr/bin/env python3
"""Populate display-only scout player biographies from official roster profiles."""
import asyncio
import datetime as dt
import json
import re
import unicodedata
from pathlib import Path
from urllib.parse import parse_qs, urlparse
from bs4 import BeautifulSoup
from playwright.async_api import async_playwright

ROOT=Path(__file__).resolve().parents[1]
OUT=ROOT/'data/player-scout-profiles.json'
BASE='https://www.bleague.jp/roster_detail/?PlayerID='

def norm(s):
    return re.sub(r'\s+','',unicodedata.normalize('NFKC',str(s or '')))

def parse_profile(html, name):
    soup=BeautifulSoup(html,'html.parser')
    for tag in soup(['script','style','noscript']):
        tag.decompose()
    strings=[norm(s) for s in soup.stripped_strings]
    if not name or norm(name) not in strings:
        return {}
    heights=set()
    hands=set()
    for i,s in enumerate(strings):
        if s in ('身長','身長/体重'):
            if i+1<len(strings):
                m=re.match(r'^(\d{3})cm(?:/|$)',strings[i+1],re.I)
                if m and 140<=int(m[1])<=240:
                    heights.add(int(m[1]))
        else:
            m=re.fullmatch(r'身長(?:/体重)?(\d{3})cm(?:/\d+(?:\.\d+)?kg)?',s,re.I)
            if m and 140<=int(m[1])<=240:
                heights.add(int(m[1]))
        if s=='利き手' and i+1<len(strings):
            hand={'右':'R','左':'L','両':'B','右利き':'R','左利き':'L','両利き':'B'}.get(strings[i+1])
            if hand: hands.add(hand)
    result={}
    if len(heights)==1:result['height_cm']=next(iter(heights))
    if len(hands)==1:result['hand']=next(iter(hands))
    return result

async def main():
    stats=json.loads((ROOT/'data/stats.json').read_text())
    if stats.get('season')!='2026-27' or len(stats.get('players',[]))<200:
        raise RuntimeError('Incomplete or wrong-season roster')
    players={}
    for p in stats['players']:
        pid=parse_qs(urlparse(p.get('url') or '').query).get('PlayerID',[''])[0]
        if re.fullmatch(r'\d+',pid):players[pid]=p
    if len(players)!=len(stats['players']):raise RuntimeError('Player IDs incomplete or duplicated')
    prev=json.loads(OUT.read_text()) if OUT.exists() else {}
    known={k:v for k,v in prev.get('profiles',{}).items() if k in players}
    q=asyncio.Queue()
    for pid,p in players.items():
        if not known.get(pid,{}).get('height_cm') or not known.get(pid,{}).get('hand'):
            q.put_nowait((pid,p))
    if not q.empty():
        async with async_playwright() as pw:
            browser=await pw.chromium.launch(headless=True,args=['--no-sandbox'])
            context=await browser.new_context(locale='ja-JP')
            async def worker():
                page=await context.new_page()
                while True:
                    try:pid,p=q.get_nowait()
                    except asyncio.QueueEmpty:break
                    try:
                        response=await page.goto(BASE+pid,wait_until='domcontentloaded',timeout=25000)
                        if response and response.ok and parse_qs(urlparse(page.url).query).get('PlayerID',[''])[0]==pid:
                            v=parse_profile(await page.content(),p['name'])
                            if v:
                                known[pid]={**known.get(pid,{}),**v,'source':BASE+pid}
                                if 'hand' in v:known[pid].update(hand_source=BASE+pid,hand_type='dominant')
                    except Exception as exc:print(pid,str(exc)[:200],flush=True)
                    finally:
                        q.task_done()
                        await asyncio.sleep(.6)
                await page.close()
            await asyncio.gather(*(worker() for _ in range(3)))
            await browser.close()
    result={'source':'B.LEAGUE official roster profiles; supplementary club profiles and cited shooting-hand sources (hand_source)','season':'2026-27','total_players':len(players),'height_verified':sum(bool(v.get('height_cm')) for v in known.values()),'hand_verified':sum(bool(v.get('hand')) for v in known.values()),'profiles':dict(sorted(known.items()))}
    if any(prev.get(k)!=v for k,v in result.items()):
        result['updated_at']=dt.datetime.now(dt.timezone.utc).isoformat()
        OUT.write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print({k:v for k,v in result.items() if k!='profiles'},flush=True)
if __name__=='__main__':asyncio.run(main())
