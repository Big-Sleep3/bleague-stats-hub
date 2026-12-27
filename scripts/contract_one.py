"""Keep official BO player averages separate from opening-day contract terms."""
import json
import re
import unicodedata
from collections import Counter
from playwright.sync_api import sync_playwright
from official_detail import club_urls, roster_links, player_detail
from update_stats import ROOT, save, now

CLUBS = {
    "青森ワッツ": "青森",
    "岩手ビッグブルズ": "岩手",
    "山形ワイヴァンズ": "山形",
    "福島ファイヤーボンズ": "福島",
    "越谷アルファーズ": "越谷",
    "さいたまブロンコス": "埼玉",
    "東京ユナイテッドバスケットボールクラブ": "東京U",
    "アースフレンズ東京Z": "東京Z",
    "立川ダイス": "立川",
    "東京八王子ビートレインズ": "八王子",
    "横浜エクセレンス": "横浜EX",
    "新潟アルビレックスBB": "新潟",
    "金沢サムライズ": "金沢",
    "福井ブローウィンズ": "福井",
    "岐阜スゥープス": "岐阜",
    "ベルテックス静岡": "静岡",
    "ファイティングイーグルス名古屋": "FE名古屋",
    "バンビシャス奈良": "奈良",
    "トライフープ岡山": "岡山",
    "徳島ガンバロウズ": "徳島",
    "香川ファイブアローズ": "香川",
    "愛媛オレンジバイキングス": "愛媛",
    "ライジングゼファー福岡": "福岡",
    "熊本ヴォルターズ": "熊本",
    "鹿児島レブナイズ": "鹿児島"
}
DEST = ROOT / "contracts/b-one.json"


def norm(s):
    return re.sub(r"[\s・.]", "", unicodedata.normalize("NFKC", s)).lower()


def run(page):
    opening = json.loads((DEST.parent / "official-2026-27.json").read_text())
    known = {(x["club"], norm(x["name"])): x for x in opening["players"] if x["category"] == "B.ONE"}
    assert {c for c, _ in known} == set(CLUBS)
    page.set_default_timeout(25000)
    def visit(url):
        response = page.goto(url, wait_until="domcontentloaded")
        if not response or not response.ok:
            raise RuntimeError(url)
        page.wait_for_timeout(550)
        return page.content()

    visit("https://www.bleague.jp/club/")
    buttons = page.get_by_role("button", name="B.ONE", exact=True)
    next(b for b in buttons.all() if b.is_visible()).click()
    page.get_by_text("福井ブローウィンズ", exact=True).first.wait_for(state="attached")
    urls = club_urls(page.content())
    print("Club links", len(urls), flush=True)
    players = {}
    for url in urls:
        html = visit(url)
        club = next((c for c in CLUBS if norm(c) in norm(page.title())), None)
        if not club:
            continue
        for p in roster_links(html):
            try:
                row = player_detail(visit(p["url"]), CLUBS[club], **p, competition="BO")
            except ValueError as exc:
                print(club, p["name"], str(exc), flush=True)
                continue
            if not row.get("number") or not row.get("pos"):
                continue
            key = club, norm(row["name"])
            row["club"] = club
            if key in known:
                row["name"] = known[key]["name"]
            if key in players and players[key]["url"] != row["url"]:
                raise ValueError("Ambiguous player identity")
            players[key] = row
        print(club, len(players), flush=True)
    counts = Counter(c for c, _ in players)
    if set(counts) != set(CLUBS) or min(counts.values()) < 7 or len(players.keys() & known.keys()) < 245:
        raise ValueError(f"Incomplete BO snapshot {counts}")
    old = json.loads(DEST.read_text()) if DEST.exists() else {}
    rows = [players[k] for k in sorted(players)]
    if len(rows) < .96 * len(old.get("players", [])):
        raise ValueError("Unexpected roster loss")
    previous = {(r["club"], r["url"]): r for r in old.get("players", [])}
    if len({(r["club"], r["url"]) for r in rows}) != len(rows):
        raise ValueError("Duplicate B.ONE player profile within a club")
    for r in rows:
        prior = previous.get((r["club"], r["url"]))
        if prior and norm(prior["name"]) == norm(r["name"]) and not r.get("name_en") and prior.get("name_en"):
            r["name_en"] = prior["name_en"]
    if old.get("players") != rows:
        save(DEST, dict(season="2026-27", category="B.ONE", retrieved=now(), players=rows))


if __name__ == "__main__":
    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        run(browser.new_page(locale="ja-JP"))
        browser.close()
