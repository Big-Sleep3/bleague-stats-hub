# B.PREMIER STATS HUB (2026-27)

B.LEAGUE公式のクラブ詳細18項目（1試合平均・累計）、クラブ基本26項目、個人成績29項目、クラブ同士の比較を1ページにまとめた非公式スカウティングツール。

## 公開方法

GitHub → Settings → Pages → Build and deployment → Deploy from a branch → main → /(root) → Save。

有効化後のURL（公開確認前）: https://big-sleep3.github.io/bleague-stats-hub/

## データ状態

初期版のクラブ詳細は2026-10-26 02:24 JST更新の保存済み26クラブ。クラブ基本は初期0クラブ、個人成績は9選手の抜粋。全データを取得したという意味ではない。


## FOUR FACTORS（2026–27 B.PREMIER 全26クラブ）

[ADVANCED LAB の4 FACTORS](https://big-sleep3.github.io/bleague-stats-hub/advanced-lab.html#four) では、攻撃（OFF）と守備（DEF）の4 Factorsを同じ公式試合別BOXから算出して比較できる。

- **eFG%:** `(FGM + 0.5 × 3PM) / FGA`
- **TOV%:** `TOV / (FGA + 0.44 × FTA + TOV)` （BOXベースの推定ポゼッション）
- **ORB%:** `ORB / (ORB + 相手DREB)` （自チームのOR本数／試投数ではない）
- **FTr:** `FTA / FGA` （FTM/FGAではない）

DEFは相手の同じ4指標。一般にOFF eFG%・ORB%は高いほど、OFF TOV%は低いほど良く、DEFは被eFG%・被ORB%・被FTrが低く相手TOV%が高いほど良い。FTrの方向は文脈も考慮。

公式の試合別JSON `data/defense-games.json` の試合双方のBOX＋DREBを照合し、**各期間の通算値の分子・分母を合計してから割合を算出**する。試合ごとの%の平均は使わない。DEF側の全4数値と直近3/5試合IDを `data/defense.json` とクロスチェックし、照合不一致のクラブは比較可能ランキングの対象外。未確認はN/A扱い。データの元になった公式試合と取得・集計日時を表示する。期間はシーズン全体／直近5／直近3試合、ランキング、ソート、クラブ検索、日英表示、CSV出力に対応。DEFENSE LAB更新時に自動的に反映され、STATS HUB本体の通知Revisionは変更しない。

## ページ切り替え（共通ナビ）

全公開ページの先頭に共通の STATS HUB ナビゲーションを配置。PCでは横並びの8リンク、スマホでは「ページを移動」のプルダウンとスワイプ可能なクイックリンクで行き先を選べる。

- [クラブ詳細](https://big-sleep3.github.io/bleague-stats-hub/index.html#advanced)
- [クラブ基本](https://big-sleep3.github.io/bleague-stats-hub/index.html#basic)
- [個人成績（Per Game / Per 40min）](https://big-sleep3.github.io/bleague-stats-hub/index.html#players)
- [クラブ比較](https://big-sleep3.github.io/bleague-stats-hub/index.html#compare)
- [DEFENSE LAB](https://big-sleep3.github.io/bleague-stats-hub/defense.html)
- [ADVANCED LAB](https://big-sleep3.github.io/bleague-stats-hub/advanced-lab.html)
- [契約HUB](https://big-sleep3.github.io/bleague-stats-hub/contracts/index.html)
- [大学リクルート](https://big-sleep3.github.io/bleague-stats-hub/recruiting/index.html)

いま見ているページを強調表示し、言語切替にも追従する。main のクラブ詳細／基本／個人／比較は URL のハッシュで直接開け、ブラウザの戻る／進むにも対応。共通ナビは `hub-nav.js` と `hub-nav.css` で管理し、7つの公開HTMLから読み込む。

## 自動更新と通知

GitHub Actionsの `Update B.PREMIER Stats` は**日本時間17:00〜翌02:45に15分ごと**、昼13:17・15:17にも公式データを確認する。早朝04:33は登録選手の変更も拾うため全選手の再取得を強制する。

- 通常の確認では26クラブのデータのみ取得。数値に変化があったときに限り全選手の再取得を行い、クラブ成績は先に公開する。
- GitHub Actionsの起動はGitHub側で遅れることがある。更新が検出されても、選手データの反映には時間がかかる場合がある。
- `data/last-data-change.json` に実データ更新の履歴・改訂番号を保持。単なるチェック成功だけでは改訂番号を増やさない。
- ChatGPT側の独立したタスクは**1時間ごと**に改訂番号をチェックし、新しい更新だけ通知する。通知済み番号は `data/notification-watermark.json` に保存して重複を防ぐ。
- 必要なら Actions → Update B.PREMIER Stats → Run workflow から手動更新できる。

- `scripts/update_stats.py`: 公式サイト取得・検証。Playwright使用
- `data/stats.json`: ページが読み込むデータ
- `data/sync-status.json`: 取得の成功・失敗・更新日時
- `tests/test_update_stats.py`: テスト

26クラブ揃わない結果や、個人成績200人未満・23クラブ未満の不完全なデータは更新に採用しない。失敗時には前回の値を保持する。2026年10月28日の初回実行では26クラブの基本・詳細成績と332選手分の成績を取得できた。新しい高速更新モードはGitHub上での検証が必要。

PITP / FBPS / 2NDPTS / PTSOFFTO / POSS は累計÷試合数、%・PACE・RTGは割らずに表示。

出典: https://www.bleague.jp/stats/?year=2026&tab=1&target=club-b1&value=sPointsInThePaint&o=desc&e=2&dt=dtl

公式サイトの利用条件とアクセス負荷に配慮して使用すること。
## 日本語 / English の切り替え

画面右上の「日本語」「English」から表示言語を切り替え可能。ランキング、指標名、フィルタ、比較画面、状態表示、CSVの列見出し、クラブ名は英語UIにも対応。順位と数値は言語にかかわらず同一の公式データを使用し、選手名は公式プロフィールの英語表記を取得できたものから英語へ切り替える。未取得選手は誤訳を避けて日本語のまま表示する。選択した言語はブラウザに保存される（保存が許可される環境のみ）。

UIのブラウザ動作テスト: `tests/test_i18n_ui.py`。

選手名の英語収集は公式選手詳細ページの実在するローマ字表記を使用。初期の主要選手名は表示側に登録済み。全選手の英語名は完全な選手データ再取得後に `data/stats.json` の `name_en` に反映し、数値に変更がない名前補完だけでは更新通知を発火させない。

## 公式英語選手名の一括補完

英語選手名は `scripts/enrich_english.py` で、公式の英語版・日本語版選手プロフィールの同一選手名を照合して収集する。専用 GitHub Actions `Verify English Player Names` はコード変更時、手動実行時、および日本時間05:43に実行する。全選手の名前は `data/player-names-en.json` に選手ID単位で保存し、`index.html` の英語表示・検索・CSVに反映する。取得失敗・未確認の場合は名前を推測しない。

GitHub Actionsの処理が終わるまでは `data/player-names-en.json` の `verified` が 0 のままのことがある。全選手の名前が確認できたかは `verified` と `total_players` を比較すること。

英語名のみの更新はスタッツの変更番号 `data/last-data-change.json` に影響せず、数値更新通知を発火させない。

## DEFENSE LAB（2026-27 / 相手スタッツ）

公開画面: https://big-sleep3.github.io/bleague-stats-hub/defense.html

- 相手2P%・3P%・eFG%・TOV%、被ORB本数・被ORB%、相手2nd Chance PTS・失点・2PA・3PAを26クラブで比較
- 1試合平均 / 合計、順位・並べ替え、クラブ検索、日本語 / English、CSV出力
- 出典はB.LEAGUE公式2026-27レギュラーシーズンの試合別日程と試合全体サマリー（PeriodCategory=18）
- 被ORB% = 相手ORB /（相手ORB + 自チームDREB）。被2nd Chance PTS = 相手サマリーのPT2NDの得点累計
- 相手TOV% = 相手TOV /（相手FGA + 0.44 × 相手FTA + 相手TOV）。これはBOX SCOREベースのFour Factors定義で、公式possessionベースとは区別
- 終了確定フラグ、試合ID、シーズン、チーム、試合得点・シュート内訳を照合。不足した試合や指標をゼロで埋めない
- 全試合を照合できたクラブだけ正式なランキング対象にする。部分集計値は参考表示、未取得ならN/A
- 公式掲載日時が不明の場合、取得日時を公式掲載日時として誤表示しない
- 更新スクリプト: scripts/update_defense.py。検証済み試合キャッシュ: data/defense-games.json。公開指標: data/defense.json
- GitHub Actions: .github/workflows/defense-refresh.yml（定期取得）
- 既存のstats.json、last-data-change.json、notification-watermark.jsonには触れない。定期チェックによる既存数値更新通知の誤発火を防ぐ
- テスト: tests/test_defensive_stats.py、tests/test_defense_ingest.py、tests/test_defense_browser.py

## TIME TO SHOT (TTS) — 2026–27 B.PREMIER

[Time to Shot dashboard](https://big-sleep3.github.io/bleague-stats-hub/tts.html)

The TTS dashboard has two **clearly separate** sources:

1. **ImpactMetrics published reference** (`data/tts-impactmetrics.json` when available): publicly displayed 2026–27 B.PREMIER regular-season club OFFENSE and DEFENSE TTS values are recorded with a source URL, upstream through-date, and retrieval date. Source: https://impactmetrics.jp/bleague/teams?tab=tts&season=2026&league=B.PREMIER&game_class=1. This dataset is independently produced by ImpactMetrics, **not** our independently verified B.LEAGUE play-by-play calculation. Their methodology at https://impactmetrics.jp/methodology/teams-time-to-shot excludes garbage time and heaves. It includes Overall TTS, Off Dead Ball, After DREB, After Steal, 1st Shot Total and After OREB, and shot shares for each category. `scripts/import_impactmetrics_tts.py` reads only the publicly visible table and rejects incomplete/internally inconsistent data. It checks each side contains 26 clubs and verifies that the four start-type shares sum to ~100%. The reference workflow runs once daily at **06:55 JST**, after the publisher's overnight refresh.
2. **Own B.LEAGUE PBP audit** (`data/tts.json`): stays unpopulated until the underlying event and possession reconstruction has passed independent validation. This data is never filled with externally published values or guesses.

- Both sources support team search, OFFENSE / DEFENSE, column sorting, bilingual display and CSV export.
- The ImpactMetrics table does **not** publish underlying shot counts per category. Consequently the footer can only give the **unweighted mean across the 26 published club values** (clearly labelled "26-CLUB MEAN"). This is **not** a verified shot-weighted league-wide mean. Once verified event shot counts become available in the own PBP pipeline, the official-derived league average uses sum of validated total seconds / sum of validated shot attempts.
- Cell fill colors show whether a value is **higher/longer (blue)** or **lower/shorter (red)** than the selected benchmark; they do *not* imply quality for TTS. Missing or unverified own PBP values remain blank.
- The source reference is public, distinguishable, attributed, and does not alter the main STATS HUB official numeric-stats revision watermark.

### TTS event-source audit (in progress)

`scripts/tts_probe.py` reads the league's original v2 PBP feed for a
representative sample of 16 already verified games chosen to cover all 26
clubs in `data/defense-games.json`. It rejects unexpected season/game
identifiers, invalid event/quarter clocks, and any mismatch between PBP
field-goal attempts and official game-level box totals. When the source's
event-number order contains late edits or clock inversions, the audit compares
that ordering with a reconstructed period / descending game-clock sequence,
without changing the timestamps. It measures **experimental** DREB, steal
and OREB to next FGA intervals. They do **not** yet equal validated full
possession TTS or 26-club season statistics.

Run `python -m unittest discover -s tests -p test_tts_probe.py -v` and
`python scripts/tts_probe.py --max-games 3` locally, or use the
`Audit B.PREMIER Time to Shot Events` GitHub Action. The workflow runs
daily, stores a downloadable diagnostic artifact with order anomalies, and never
commits experimental numbers into public
`data/tts.json` and never increments STATS HUB notification revisions.

Before publishing any league TTS number, audit actual PBP feed action ordering,
late free throws, inbound/dead ball possession starts, the 14-second ORB
reset, period boundaries, game-coverage completeness, and reconciliation against
all published team FG attempts. Match ImpactMetrics methodology separately.
