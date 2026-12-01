#!/usr/bin/env python3
"""Import B.LEAGUE's 2026-27 opening-day contract and team-pay PDFs.

The publisher's official PDFs are public, and contain 719 player-by-season
contract marks and 51 B.PREMIER/B.ONE team aggregate compensation amounts.
Individual player compensation is NOT published. Do not infer it.

Usage:
  python scripts/import_league_contract_pdfs.py
  python scripts/import_league_contract_pdfs.py --contract-pdf /path/contract.pdf --salary-pdf /path/salary.pdf

The importer validates whole-source coverage, categorical marks, season
continuity, and round-trip counts, and only rewrites JSON if values changed.
"""
from __future__ import annotations
import argparse
import hashlib
import json
import re
import unicodedata
import urllib.request
from collections import Counter
from pathlib import Path

import fitz

ROOT=Path(__file__).resolve().parents[1]
OUT=ROOT/"contracts/official-2026-27.json"
CONTRACT_URL="https://www.bleague.jp/files/user/2026-27_contract.pdf"
SALARY_URL="https://www.bleague.jp/files/user/2026-27_salary.pdf"
ANNOUNCEMENT_URL="https://www.bleague.jp/news_detail/id=667333"
MARKS={"●","選手","クラブ","双方","契約解除","契約満了"}
OPT_KIND={"選手":"PO","クラブ":"TO","双方":"BOTH"}
SEASONS=[2026,2027,2028,2029]


def download(url:str)->bytes:
    req=urllib.request.Request(url,headers={"User-Agent":"Mozilla/5.0 (compatible; STATS-HUB/1.0)","Accept":"application/pdf"})
    with urllib.request.urlopen(req,timeout=50) as response:
        data=response.read(8_000_001)
    if len(data)>8_000_000 or not data.startswith(b"%PDF"):
        raise ValueError("Official source not a bounded PDF: "+url)
    return data


def pdf_bytes(path, url):
    return Path(path).read_bytes() if path else download(url)


def normalize(s):
    return unicodedata.normalize("NFKC",str(s or "")).replace(" ","").replace("　","").replace("・","").lower()


def main():
    ap=argparse.ArgumentParser()
    ap.add_argument("--contract-pdf")
    ap.add_argument("--salary-pdf")
    ap.add_argument("--output",default=str(OUT))
    args=ap.parse_args()
    cb=pdf_bytes(args.contract_pdf,CONTRACT_URL)
    sb=pdf_bytes(args.salary_pdf,SALARY_URL)
    contracts_pdf=fitz.open(stream=cb,filetype="pdf")
    salary_pdf=fitz.open(stream=sb,filetype="pdf")
    if len(contracts_pdf)!=11 or len(salary_pdf)!=12:
        raise ValueError("Official PDF pagination changed: manual review required")
    # The salary report identifies the 26 B.PREMIER and 25 B.ONE clubs.
    salary=[]
    premier=set()
    bone=set()
    table=salary_pdf[5].find_tables().tables
    if len(table)!=1:
        raise ValueError("B.PREMIER salary table missing")
    rows=table[0].extract()
    if rows[0][1:3]!=["クラブ名","みなし報酬総額"]:
        raise ValueError("Unexpected B.PREMIER salary header")
    for row in rows[1:]:
        for start,division in ((0,"東地区"),(3,"西地区")):
            club,amount=row[start+1:start+3]
            if not club or not amount: continue
            n=int(amount.replace(",",""))
            salary.append({"category":"B.PREMIER","club":club,"division":division,
                           "license":"B.PREMIER","amountThousandYen":n,
                           "capThousandYen":800000,"floorThousandYen":500000,
                           "page":6})
            premier.add(club)
    if len(premier)!=26:
        raise ValueError(f"Expected 26 B.PREMIER salary clubs, found {len(premier)}")
    table=salary_pdf[7].find_tables().tables
    if len(table)!=1:
        raise ValueError("B.ONE salary table missing")
    rows=table[0].extract()
    if rows[0][1:4]!=["クラブ名","交付ライセンス","みなし報酬総額"]:
        raise ValueError("Unexpected B.ONE salary header")
    area=None
    for row in rows[1:]:
        for start in (0,4):
            if row[start]:
                # Region is a grouping label, not an inference from a team's current location.
                if start==0: area=row[start]
            club,license_type,amount=row[start+1:start+4]
            if not club or not amount:continue
            if license_type not in {"B.ONE","B.NEXT"}:
                raise ValueError("Unknown official league license "+str(license_type))
            amount=int(amount.replace(",",""))
            floor=150000 if license_type=="B.ONE" else 100000
            salary.append({"category":"B.ONE","club":club,
                           "division":row[start] or None,"license":license_type,
                           "amountThousandYen":amount,
                           "capThousandYen":400000,"floorThousandYen":floor,
                           "page":8})
            bone.add(club)
    if len(bone)!=25 or len(salary)!=51 or premier&bone:
        raise ValueError("Team salary coverage or uniqueness changed")
    players=[]
    unique=set()
    for page_index,page in enumerate(contracts_pdf):
        tables=page.find_tables().tables
        if len(tables)!=1:
            raise ValueError(f"Contract table missing on page {page_index+1}")
        rows=tables[0].extract()
        if rows[0]!=["クラブ","背番号","選手名","2026-27","2027-28","2028-29","2029-30"]:
            raise ValueError(f"Unexpected contract columns on page {page_index+1}")
        for row in rows[1:]:
            if len(row)!=7 or not all(row[:3]):
                raise ValueError("Incomplete player identity or row")
            club,number,name=row[:3]
            marks=row[3:]
            if any(m and m not in MARKS for m in marks):
                raise ValueError(f"Unsupported contract mark: {name} {marks}")
            if not marks[0]:
                raise ValueError("Missing current-season contract mark")
            if any(not marks[i] and any(marks[j] for j in range(i+1,4)) for i in range(4)):
                raise ValueError("Discontinuous contract years")
            key=(normalize(club),normalize(name),str(number))
            if key in unique:
                raise ValueError("Duplicate player "+str(key))
            unique.add(key)
            category="B.PREMIER" if club in premier else "B.ONE" if club in bone else "B.NEXT"
            status="expired" if marks[0]=="契約満了" else "terminated" if marks[0]=="契約解除" else "opening_roster"
            year_count=sum(bool(m) for m in marks) if status=="opening_roster" else None
            opts=[{"year":year,"kind":OPT_KIND[mark]} for year,mark in zip(SEASONS,marks) if mark in OPT_KIND]
            players.append({
                "category":category,"club":club,"number":str(number),"name":name,
                "marks":marks,"startYear":2026 if status=="opening_roster" else None,
                "endYear":2026+year_count if year_count is not None else None,
                "totalYears":year_count,"options":opts,"status":status,
                "sourcePage":page_index+1
            })
    counts=Counter(p["category"] for p in players)
    if dict(counts)!={"B.PREMIER":350,"B.ONE":320,"B.NEXT":49}:
        raise ValueError("Published player count differs from 350/320/49: "+str(dict(counts)))
    all_clubs=Counter(p["club"] for p in players)
    if len(all_clubs)!=55 or set(all_clubs)!=(premier|bone|set(all_clubs)-premier-bone):
        raise ValueError("Contract clubs changed")
    if any(p["category"]=="B.NEXT" for p in players if p["club"] in premier|bone):
        raise ValueError("Category conflict")
    # Official report has 350 B.PREMIER players, 320 B.ONE and 49 B.NEXT.
    # Only 51 B.PREMIER/B.ONE club aggregates exist; no personal salary values.
    dist=salary_pdf[9].find_tables().tables
    if len(dist)!=1:raise ValueError("League salary-band table missing")
    bands=[]
    for label,value in dist[0].extract()[1:]:
        m=re.search(r"(\d+)名\s*（([\d.]+)%）",value or "")
        if not m:raise ValueError("Salary band count not parseable "+str(value))
        bands.append({"label":label,"players":int(m.group(1)),"sharePct":float(m.group(2))})
    if sum(b["players"] for b in bands)!=350:
        raise ValueError("Salary bands must cover exactly 350 Premier players")
    salary.sort(key=lambda x:(x["category"],-x["amountThousandYen"],x["club"]))
    result={
       "schema":1,"season":"2026-27","publishedAt":"2026-11-10",
       "sourceAnnouncement":ANNOUNCEMENT_URL,
       "contractSource":CONTRACT_URL,"salarySource":SALARY_URL,
       "contractSha256":hashlib.sha256(cb).hexdigest(),
       "salarySha256":hashlib.sha256(sb).hexdigest(),
       "asOf":"Opening roster; deregistrations through 2026-11-10",
       "counts":{"B.PREMIER":350,"B.ONE":320,"B.NEXT":49,
                 "allPlayers":719,"contractClubs":55,"salaryClubs":51},
       "contractLegend":{"●":"fixed","選手":"PO","クラブ":"TO",
                         "双方":"BOTH","契約解除":"terminated","契約満了":"expired"},
       "salaryNotes":{
          "amountUnit":"thousand JPY",
          "scope":"Opening-date player fixed compensation incl. base, signing bonuses and allowances; not season-end final totals",
          "B.PREMIER":{"capThousandYen":800000,"floorThousandYen":500000},
          "B.ONE":{"capThousandYen":400000,"licenseBOneFloorThousandYen":150000,
                   "licenseBNextFloorThousandYen":100000},
          "finalReviewPlanned":"2027-09",
          "individualCompensationPublished":False},
       "salaryBandsPremier":bands,
       "salary":salary,"players":players,
    }
    output=Path(args.output)
    raw=json.dumps(result,ensure_ascii=False,indent=2)+"\n"
    if output.exists() and output.read_text(encoding="utf-8")==raw:
        print("No official PDF numeric or roster changes")
    else:
        output.parent.mkdir(parents=True,exist_ok=True)
        output.write_text(raw,encoding="utf-8")
        print("Wrote",output)
    print("Verified official PDF:",len(players),"players,",len(salary),"club aggregates; 350 B.PREMIER")
if __name__=="__main__":
    main()
