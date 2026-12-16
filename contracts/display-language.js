/* Presentation-only translations. Never change source data or filter identifiers. */
(function(){
  'use strict';
  const clubs = [
    ['北海道','レバンガ北海道','Levanga Hokkaido'],['青森','青森ワッツ','Aomori Wat’s'],
    ['岩手','岩手ビッグブルズ','Iwate Big Bulls'],['仙台','仙台89ERS','Sendai 89ERS'],
    ['秋田','秋田ノーザンハピネッツ','Akita Northern Happinets'],['山形','山形ワイヴァンズ','Yamagata Wyverns'],
    ['福島','福島ファイヤーボンズ','Fukushima Firebonds'],['茨城','茨城ロボッツ','Ibaraki Robots'],
    ['宇都宮','宇都宮ブレックス','Utsunomiya Brex'],['群馬','群馬クレインサンダーズ','Gunma Crane Thunders'],
    ['越谷','越谷アルファーズ','Koshigaya Alphas'],['埼玉','さいたまブロンコス','Saitama Broncos'],
    ['A千葉','アルティーリ千葉','Altiri Chiba'],['千葉J','千葉ジェッツ','Chiba Jets'],
    ['A東京','アルバルク東京','Alvark Tokyo'],['東京SR','東京サンロッカーズ','Sunrockers Shibuya','サンロッカーズ渋谷','SR渋谷'],
    ['東京U','東京ユナイテッドバスケットボールクラブ','Tokyo United Basketball Club'],
    ['東京Z','アースフレンズ東京Z','Earthfriends Tokyo Z'],['立川','立川ダイス','Tachikawa Dice'],
    ['八王子','東京八王子ビートレインズ','Tokyo Hachioji Bee Trains'],
    ['しながわ','しながわシティバスケットボールクラブ','Shinagawa City Basketball Club'],
    ['川崎','川崎ブレイブサンダース','Kawasaki Brave Thunders'],['横浜BC','横浜ビー・コルセアーズ','Yokohama B-Corsairs'],
    ['横浜EX','横浜エクセレンス','Yokohama Excellence'],['湘南','ウォルガ湘南','Wolga Shonan'],
    ['新潟','新潟アルビレックスBB','Niigata Albirex BB'],['富山','富山グラウジーズ','Toyama Grouses'],
    ['金沢','金沢サムライズ','Kanazawa Samuraiz'],['福井','福井ブローウィンズ','Fukui Blowinds'],
    ['信州','信州ブレイブウォリアーズ','Shinshu Brave Warriors'],['岐阜','岐阜スゥープス','Gifu Swoops'],
    ['静岡','ベルテックス静岡','Veltex Shizuoka'],['三遠','三遠ネオフェニックス','San-en NeoPhoenix'],
    ['三河','シーホース三河','SeaHorses Mikawa'],['名古屋D','名古屋ダイヤモンドドルフィンズ','Nagoya Diamond Dolphins'],
    ['FE名古屋','ファイティングイーグルス名古屋','Fighting Eagles Nagoya'],['三重','ヴィアティン三重','Veertien Mie'],
    ['滋賀','滋賀レイクス','Shiga Lakes'],['京都','京都ハンナリーズ','Kyoto Hannaryz'],
    ['大阪','大阪エヴェッサ','Osaka Evessa'],['神戸','神戸ストークス','Kobe Storks'],
    ['奈良','バンビシャス奈良','Bambitious Nara'],['島根','島根スサノオマジック','Shimane Susanoo Magic'],
    ['岡山','トライフープ岡山','TryHoop Okayama'],['広島','広島ドラゴンフライズ','Hiroshima Dragonflies'],
    ['山口','山口パッツファイブ','Yamaguchi Pats Five'],['徳島','徳島ガンバロウズ','Tokushima Gambarous'],
    ['香川','香川ファイブアローズ','Kagawa Five Arrows'],['愛媛','愛媛オレンジバイキングス','Ehime Orange Vikings'],
    ['福岡','ライジングゼファー福岡','Rizing Zephyr Fukuoka'],['佐賀','佐賀バルーナーズ','Saga Ballooners'],
    ['長崎','長崎ヴェルカ','Nagasaki Velca'],['熊本','熊本ヴォルターズ','Kumamoto Volters'],
    ['鹿児島','鹿児島レブナイズ','Kagoshima Rebnise'],['琉球','琉球ゴールデンキングス','Ryukyu Golden Kings']
  ];
  const norm=v=>String(v||'').normalize('NFKC').replace(/\s+/g,'').toLowerCase();
  const clubMap=new Map();
  for(const [short,full,en,...aliases] of clubs)for(const key of [short,full,...aliases])clubMap.set(norm(key),en);
  function club(v,lang){return lang==='en'?(clubMap.get(norm(v))||v):v}
  function player(p,lang){return lang==='en'?(p.verifiedNameEn||p.name):p.name}
  function secondary(p,lang){return lang==='en'?(p.verifiedNameEn?'':'English name unverified; original name shown'):(p.verifiedNameEn||'')}
  let namesPromise;
  function names(){
    if(!namesPromise)namesPromise=fetch('../data/player-names-en.json',{cache:'no-store'}).then(r=>r.ok?r.json():null).then(payload=>{
      const blocked=new Set("buy ticket tickets club player players information news schedule stats statistics basketball league game games merchandise login log in member members watch live stream highlights results ranking rankings about privacy policy visit home away next previous see more sign up account shop now checkout cart register subscribe".split(" "));
      const entries=Object.entries(payload?.names||{}).filter(([id,n])=>/^\d+$/.test(id)&&typeof n==='string'&&/^[A-Za-zÀ-ÖØ-öø-ÿ.'’\-\s]{4,85}$/.test(n)&&n.trim().split(/\s+/).length>=2&&!n.trim().split(/\s+/).some(w=>blocked.has(w.toLowerCase().replace(/[.'’\-]/g,""))));
      const counts=new Map();
      for(const [,n] of entries){const k=norm(n);counts.set(k,(counts.get(k)||0)+1)}
      return Object.fromEntries(entries.filter(([,n])=>counts.get(norm(n))<5));
    }).catch(()=>({}));
    return namesPromise;
  }
  // 2026-27 opening snapshot only. Name source: https://www.bleague.jp/roster_detail/?PlayerID={id}
  // The club key identifies the PDF row, not a player's current registration.
  const openingNames = new Map([
    ['秋田ノーザンハピネッツ|リード・トラビス', ['33095', 'Reid Travis']],
    ['茨城ロボッツ|中村 功平', ['18845', 'Kohei Nakamura']],
    ['茨城ロボッツ|久岡 幸太郎', ['18478', 'Kotaro Hisaoka']],
    ['茨城ロボッツ|平尾 充庸', ['8561', 'Atsunobu Hirao']],
    ['宇都宮ブレックス|田臥 勇太', ['8650', 'Yuta Tabuse']],
    ['宇都宮ブレックス|石川 裕大', ['51000425', 'Yudai Ishikawa']],
    ['アルティーリ千葉|ブランドン・アシュリー', ['51000189', 'Brandon Ashley']],
    ['アルティーリ千葉|エヴァンス ルーク', ['9418', 'Luke Evans']],
    ['千葉ジェッツ|菅野 ブルース', ['51000431', 'Bruce Kanno']],
    ['千葉ジェッツ|ネイト・ウィリアムズ', ['51000641', 'Nate Williams']],
    ['千葉ジェッツ|ルーク・メイ', ['51000374', 'Luke Maye']],
    ['東京サンロッカーズ|ラウリー・アルキンズ', ['51000515', 'Rawle Alkins']],
    ['東京サンロッカーズ|大森 康瑛', ['55000162', 'Kouei Omori']],
    ['川崎ブレイブサンダース|伊久江 ロイ英輝', ['51000491', 'Roy Hideki Igwe']],
    ['横浜ビー・コルセアーズ|兪 龍海', ['5100000025', 'Tatsumi Yu']],
    ['横浜ビー・コルセアーズ|谷口 光貴', ['8488', 'Hiroki Taniguchi']],
    ['富山グラウジーズ|水戸 健史', ['8501', 'Takeshi Mito']],
    ['シーホース三河|西田 公陽', ['51000362', 'Koyo Nishida']],
    ['名古屋ダイヤモンドドルフィンズ|今西 優斗', ['51000222', 'Yuto Imanishi']],
    ['滋賀レイクス|田中 流嘉州', ['51000590', 'Lucas Tanaka']],
    ['大阪エヴェッサ|青木 保憲', ['15817', 'Yasunori Aoki']],
    ['大阪エヴェッサ|合田 怜', ['8690', 'Rei Goda']],
    ['大阪エヴェッサ|ダモンテ・ドッド', ['43452', 'Damonte Dodd']],
    ['神戸ストークス|ジェイレン・マクダニエルズ', ['51000636', 'Jalen McDaniels']],
    ['島根スサノオマジック|ジェームズ・マイケル・マカドゥ', ['32992', 'James Michael McAdoo']],
    ['長崎ヴェルカ|大友 隆太郎', ['10872', 'Ryutaro Otomo']],
    ['長崎ヴェルカ|岩下 准平', ['51000586', 'Junpei Iwashita']],
    ['琉球ゴールデンキングス|平良 宗龍', ['55000079', 'Shutatsu Taira']],
    ['琉球ゴールデンキングス|グラント・ジェレット', ['18430', 'Grant Jerrett']]
  ]);
  function verifiedName(p,map){
    const id=String(p?.url||'').match(/[?&]PlayerID=(\d+)/)?.[1];
    if(id && map[id])return map[id];
    if(p?.category!=='B.PREMIER'||p.contract?.sourceType!=='league'||p.openingStatus==='post_opening')return '';
    const entry=openingNames.get(p.club+'|'+p.name);
    return entry&&(!id||id===entry[0])?entry[1]:'';
  }
  const baseNote='B.LEAGUE公式 2026-27開幕時点。オプション年は保証年を意味しない。';
  function note(raw,lang){if(lang!=='en'||!raw)return raw;
    return notes[raw]||null;
  }
  const notes={
    [baseNote]:'Official B.LEAGUE 2026–27 opening-roster snapshot. Option seasons are not guaranteed seasons.',
    "2025-26から3年契約。2026-27は契約2年目、2027-28まで。PO/TOは当該発表で確認できず。":"Three-year contract starting in 2025–26. 2026–27 is year two; through 2027–28. PO/TO not confirmed in this announcement.",
    "2025-26からの2年契約。2026-27は2年目。当該発表ではPO/TOの種類・対象年の記載を確認できず":"Two-year contract starting in 2025–26. 2026–27 is year two. PO/TO type and season not confirmed in the announcement.",
    "2026-11-09、双方合意で大阪との選手契約を解除。同日15:00から自由交渉選手リスト公示。加入時発表：https://www.evessa.com/news/detail/id=24985。旧契約の総年数・PO/TOは未公表。現所属・獲得可能性は別途最新情報の確認が必要。":"On Nov 9, 2026, the player and Osaka mutually terminated the contract. Listed as a free agent at 15:00 that day. Original signing: https://www.evessa.com/news/detail/id=24985. Previous total years and PO/TO undisclosed. Verify current club and availability separately.",
    "2026-11-10、双方合意で長崎との選手契約を解除。同日自由交渉選手リスト公示。加入時発表：https://www.velca.jp/news/detail/id=50955。旧契約の総年数・PO/TOは未公表。現所属・獲得可能性は別途最新情報の確認が必要。":"On Nov 10, 2026, the player and Nagasaki mutually terminated the contract. Listed as a free agent that day. Original signing: https://www.velca.jp/news/detail/id=50955. Previous total years and PO/TO undisclosed. Verify current club and availability separately.",
    "2026-11-13に千葉Jが新たな選手契約締結を公式発表。2026-11-01付の旧契約満了（2026-11-02発表：https://chibajets.jp/news/detail/id=27499）後の再契約。新契約の総年数・最終契約シーズン・PO/TOは未公表。旧契約の終了と新契約の締結を混同しない。":"Chiba Jets announced a new contract on Nov 13, 2026 after the previous contract expired Nov 1 (announced Nov 2: https://chibajets.jp/news/detail/id=27499). New duration, last season and PO/TO undisclosed. Do not confuse the previous expiry with the new signing.",
    "2026-27〜2028-29の3年間。オプションは発表文に記載なし":"Three seasons, 2026–27 through 2028–29. Options not stated in the release.",
    "2026-27〜2029-30の4年間。オプションは発表文に記載なし":"Four seasons, 2026–27 through 2029–30. Options not stated in the release.",
    "2026-27から2027-28までの2シーズン。2027-28はプレーヤーオプション（行使状況は未確認）。":"Two seasons, 2026–27 through 2027–28. 2027–28 is a player option (exercise status unverified).",
    "2026-27から2年契約（2027-28まで）。当該発表ではPO/TOの種類・対象年の記載を確認できず":"Two-year contract from 2026–27 through 2027–28. PO/TO type and season not confirmed in the announcement.",
    "2026-27から2年間（2027-28まで）。PO/TO条件は当該発表で確認できず。":"Two years from 2026–27 through 2027–28. PO/TO conditions not confirmed.",
    "2026-27から3年契約（2028-29まで）。当該発表ではPO/TOの種類・対象年の記載を確認できず":"Three-year contract from 2026–27 through 2028–29. PO/TO type and season not confirmed in the announcement.",
    "2026-27から3年間の複数年契約。オプションは発表文に記載なし":"Three-year multi-year contract from 2026–27. Options not stated in the announcement.",
    "2026-27から3年間（2028-29まで）。PO/TO条件は当該発表で確認できず。":"Three years from 2026–27 through 2028–29. PO/TO conditions not confirmed.",
    "2026-27から4年契約（2029-30まで）。当該発表ではPO/TOの種類・対象年の記載を確認できず":"Four-year contract from 2026–27 through 2029–30. PO/TO type and season not confirmed.",
    "2026-27シーズンから2028-29シーズンまでの3年契約をクラブ公式発表で確認。PO/TOの有無・対象年は当該発表では未公表。":"Club announcement confirms three seasons, 2026–27 through 2028–29. PO/TO existence and seasons undisclosed.",
    "2026-27シーズンの選手契約締結を公式発表。総契約年数・最終契約シーズン・PO/TO条件は未公表。":"Club announced a contract for 2026–27. Total years, final season and PO/TO terms undisclosed.",
    "2026-27シーズン契約継続。契約期限は2028年6月30日。原契約の開始年・総契約年数・PO/TOは当該発表で確認できず。":"Contract continues for 2026–27 and expires June 30, 2028. Original start year, total duration and PO/TO not confirmed.",
    "2027-28と2028-29はともに選手オプション":"Both 2027–28 and 2028–29 are player options.",
    "2027-28は選手オプション":"2027–28 is a player option.",
    "2027-28は選手オプション。B.LEAGUE掲載媒体記事":"2027–28 is a player option, according to a media report carried by B.LEAGUE.",
    "2027-28までの契約と報道。契約起点・オプションは未確認":"Reported to be contracted through 2027–28. Contract start and options unverified.",
    "2028-29は選手オプション":"2028–29 is a player option.",
    "3年複数年契約。オプションについて当該発表で記載確認できず":"Three-year multi-year agreement. Options not confirmed in the announcement.",
    "B.LEAGUE公式2026-11-10開幕時点契約年数一覧表（2ページ目）に基づく。PO/TOは明示された年のみ登録。過去の契約起点・更新歴はこの資料からは確定しない。":"Based on the official B.LEAGUE Nov 10, 2026 opening-roster contract-duration table (page 2). Only explicitly listed PO/TO seasons are recorded. Prior start dates and renewals cannot be established from this table.",
    "U22制度で2026-27が最終年との報道。通常契約の満了と同義ではない":"Reported as the final season under the U22 framework (2026–27). This is not equivalent to ordinary contract expiry.",
  };
  window.ContractDisplay={club,player,secondary,names,verifiedName,note};
})();
