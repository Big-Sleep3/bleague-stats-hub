#!/usr/bin/env python3
"""Import audited historical club TOP-TEAM PERSONNEL EXPENSES (not player salaries).

B.LEAGUE financial settlement PDFs have the 10 トップチーム人件費 row.
This includes coaches/staff and accounting-year timing differences. The
2026-27 みなし報酬総額 uses a different definition; NEVER subtract it from
past payroll to estimate individual earnings.

Sources: https://www.bleague.jp/about/management/ (official PDF links).
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import statistics
import unicodedata
import urllib.request
from pathlib import Path

import fitz

ROOT = Path(__file__).resolve().parents[1]
OUTPUT = ROOT / "contracts/historical-payroll.json"
STAT_PATH = ROOT / "data/stats.json"
BASE = "https://www.bleague.jp/files/user/about/pdf"
YEARS = {"2025-26": 2025, "2024-25": 2024, "2023-24": 2023}
# Independently published B1/B2 payroll subtotals (all table teams; thousand JPY).
OFFICIAL_TABLE_TOTALS={(2025,1):25976654,(2025,2):4706142,
 (2024,1):20005446,(2024,2):4588471,
 (2023,1):17447931,(2023,2):4098776}

# Exact historical official table headers, to avoid guessing from similar names.
ALIASES = {
    "北海道":"北海道","仙台":"仙台","秋田":"秋田","茨城":"茨城",
    "宇都宮":"宇都宮","群馬":"群馬","千葉J":"千葉J","A東京":"A東京",
    "東京SR":"東京SR","SR渋谷":"東京SR","渋谷":"東京SR",
    "川崎":"川崎","横浜BC":"横浜BC","三遠":"三遠","三河":"三河",
    "名古屋D":"名古屋D","滋賀":"滋賀","京都":"京都","大阪":"大阪",
    "島根":"島根","広島":"広島","佐賀":"佐賀","長崎":"長崎",
    "琉球":"琉球","A千葉":"A千葉","富山":"富山","信州":"信州",
    "神戸":"神戸",
}
# Other clubs identify the full table columns and prevent numeric shifts.
KNOWN_OTHER = {
    "越谷","FE名古屋","新潟","山形","福島","青森","岩手","福岡","熊本","奈良",
    "愛媛","鹿児島","静岡","福井","横浜EX","東京U","立川","金沢",
    "香川","徳島","山口","岐阜","八王子","ベルテックス静岡",
    "滋賀レイクス","バンビシャス奈良","ライジングゼファー福岡",
    "しながわ","三重","さいたま","岡山",
}
NAMES = set(ALIASES) | KNOWN_OTHER


def normalize(s):
    return unicodedata.normalize("NFKC", str(s)).replace(" ", "").replace("　", "")


def read_pdf(year: int, override: str | None):
    if override:
        raw = Path(override).read_bytes()
    else:
        url = f"{BASE}/financial_settlement_{year}.pdf"
        req = urllib.request.Request(url, headers={"User-Agent":"Mozilla/5.0", "Accept":"application/pdf"})
        with urllib.request.urlopen(req, timeout=50) as res:
            raw = res.read(5_000_001)
    if not raw.startswith(b"%PDF") or len(raw) > 5_000_000:
        raise ValueError(f"Year {year}: not a bounded official PDF")
    return raw


def numeric_cell(word):
    s = normalize(word).replace(",", "")
    return int(s) if re.fullmatch(r"\d{3,9}", s) else None


def get_rows(page, target_clubs, year, page_num):
    """Read one balance-sheet B1/B2 page using PDF word coordinates.

    Page text may be emitted in column order (not row order). Anchor the
    exact printed row label and match x-centres to the actual team header.
    """
    words = page.get_text("words", sort=False)
    headers = []
    for x0,y0,x1,y1,token,*_ in words:
        norm = normalize(token)
        # Team labels are above the financial rows in a thin, black header.
        if norm in NAMES:
            headers.append({"club":norm,"x":(x0+x1)/2,"y":(y0+y1)/2})
    salary_labels = [w for w in words if "トップチーム人件費" in normalize(w[4])]
    if not salary_labels:
        raise ValueError(f"{year}: page {page_num} has no official payroll row")
    y_salary = statistics.median((w[1]+w[3])/2 for w in salary_labels)
    headers = [h for h in headers if h["y"] < y_salary-5]
    if not headers:
        raise ValueError(f"{year}: page {page_num} contains no recognized team headers")
    # Pick the most populous header line, not duplicate mentions in explanatory notes.
    bucket = {}
    for h in headers:
        bucket.setdefault(round(h["y"]/4), []).append(h)
    best = max(bucket.values(), key=len)
    # Some font runs have a 4pt y shift, so use the closest label per club.
    baseline = statistics.median(h["y"] for h in best)
    headers = [h for h in headers if abs(h["y"]-baseline)<7]
    by_club={}
    for h in headers:
        canonical=ALIASES.get(h["club"])
        if canonical and canonical in target_clubs:
            by_club.setdefault(canonical, h)
    candidates=[]
    for w in words:
        mid_y=(w[1]+w[3])/2
        if abs(mid_y-y_salary) > 4.5:
            continue
        value=numeric_cell(w[4])
        if value is None: continue
        candidates.append({"x":(w[0]+w[2])/2,"value":value})
    # Diagnostics in CI if a PDF layout changes; do not silently shift columns.
    if len(candidates) < 8 or not by_club:
        raise ValueError(f"{year}: page {page_num}: payroll table unreadable: "
                         f"header={headers[:8]}, salaryWords={candidates[:8]}, salaryY={y_salary}")
    # Reconcile all B1/B2 club column cells with the independently printed subtotal.
    numeric_sorted=sorted(candidates,key=lambda cell:cell["x"])
    actual_subtotal=sum(v["value"] for v in numeric_sorted[:len(headers)])
    official_subtotal=OFFICIAL_TABLE_TOTALS[(year,page_num)]
    if actual_subtotal!=official_subtotal:
        raise ValueError(f"{year} p{page_num} club payroll sum {actual_subtotal} "
                         f"does not reconcile with league source {official_subtotal}")
    x_list=sorted(h["x"] for h in headers)
    gaps=[b-a for a,b in zip(x_list,x_list[1:]) if b>a+3]
    median_gap=statistics.median(gaps) if gaps else 22.0
    threshold=max(5.0,median_gap*0.46)
    result={}
    used=set()
    for club, header in by_club.items():
        possible=sorted(enumerate(candidates),key=lambda t:abs(t[1]["x"]-header["x"]))
        if not possible:
            continue
        idx, match=possible[0]
        if abs(match["x"]-header["x"])>threshold or idx in used:
            continue
        if not (30000 <= match["value"] <= 4000000):
            raise ValueError(f"{year} {club}: implausible top-team compensation {match['value']}")
        used.add(idx)
        result[club]={
            "thousandYen":match["value"],
            "year":year,
            "sourcePage":page_num,
            "metric":"トップチーム人件費",
            "clubLabel":header["club"],
        }
    print(f"{year} page {page_num}: headers={len(headers)}, salaryNums={len(candidates)}, "
          f"selected={len(result)}, clubs={list(result)}",flush=True)
    return result


def main():
    ap=argparse.ArgumentParser()
    for season, year in YEARS.items():
        ap.add_argument(f"--pdf-{year}", dest=f"pdf_{year}")
    ap.add_argument("--output",default=str(OUTPUT))
    args=ap.parse_args()
    stats=json.loads(STAT_PATH.read_text(encoding="utf-8"))
    clubs={x["abbr"] for x in stats["advanced"]}
    if len(clubs)!=26:
        raise ValueError("Expected 26 official B.PREMIER clubs")
    seasons={}
    hashes={}
    for season, year in YEARS.items():
        raw=read_pdf(year,getattr(args,f"pdf_{year}"))
        hashes[season]=hashlib.sha256(raw).hexdigest()
        pdf=fitz.open(stream=raw,filetype="pdf")
        # Page 1 = previous B1, page 2 = previous B2; page 3 is notes.
        if len(pdf)<2:
            raise ValueError(f"{year}: invalid PDF length")
        combined={}
        for page_idx in (0,1):
            rows=get_rows(pdf[page_idx],clubs,year,page_idx+1)
            overlap=set(combined)&set(rows)
            if overlap:
                raise ValueError(f"{year}: duplicate club columns {overlap}")
            combined.update(rows)
        print(f"{season}: found {len(combined)}/26 clubs",flush=True)
        if year==2025 and len(combined)!=26:
            missing=sorted(clubs-set(combined))
            raise ValueError(f"2025-26: incomplete official club finance table: {missing}")
        if len(combined)<15:
            raise ValueError(f"{season}: insufficient historical club coverage")
        seasons[season]=combined
    output={
        "schema":1,
        "currency":"JPY",
        "valuesUnit":"thousand JPY",
        "metric":"トップチーム人件費",
        "caveats":[
            "Includes player AND coach/staff labor costs, not individual player compensation.",
            "Fiscal periods differ between clubs; some do not align to league season.",
            "2026-27 published cap aggregate is NOT the same accounting measure.",
            "Historical expense is used only as a small club-scale context adjustment, not a personal earnings observation."
        ],
        "sources":{s:f"{BASE}/financial_settlement_{y}.pdf" for s,y in YEARS.items()},
        "pdfSha256":hashes,
        "seasons":seasons,
        "clubCoverage":{s:len(rows) for s,rows in seasons.items()},
    }
    dest=Path(args.output)
    serial=json.dumps(output,ensure_ascii=False,indent=2)+"\n"
    if dest.exists() and dest.read_text(encoding="utf-8")==serial:
        print("Historical payroll data unchanged")
    else:
        dest.parent.mkdir(parents=True,exist_ok=True)
        dest.write_text(serial,encoding="utf-8")
        print("Wrote",dest,flush=True)


if __name__=="__main__":
    main()
