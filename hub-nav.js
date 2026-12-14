/* B.PREMIER STATS HUB: one-page navigation shared by all public tools. */
(function(){
  'use strict';
  var source=document.currentScript;
  if(!source||!source.src)return;
  var base=new URL('.',source.src);
  var routes=[
    {id:'advanced',path:'index.html#advanced',ja:'クラブ詳細',en:'Team Advanced'},
    {id:'basic',path:'index.html#basic',ja:'クラブ基本',en:'Team Basic'},
    {id:'players',path:'index.html#players',ja:'個人成績',en:'Player Stats'},
    {id:'compare',path:'index.html#compare',ja:'クラブ比較',en:'Compare Teams'},
    {id:'lab',path:'advanced-lab.html',ja:'高度 ADVANCED',en:'Advanced Lab'},
    {id:'defense',path:'defense.html',ja:'守備 DEFENSE',en:'Defense Lab'},
    {id:'tts',path:'tts.html',ja:'シュート時間 TTS',en:'Time to Shot'},
    {id:'winloss',path:'win-loss.html',ja:'勝敗分析',en:'Win / Loss'},
    {id:'lineup',path:'lineup-preview.html',ja:'ラインナップ β',en:'Lineup Analytics β'},
    {id:'opponent',path:'opponent-scout.html',ja:'対戦相手 SCOUT',en:'Opponent Scout'},
    {id:'contracts',path:'contracts/index.html',ja:'契約HUB',en:'Contract Hub'},
    {id:'recruiting',path:'recruiting/index.html',ja:'大学リクルート',en:'College Recruiting'}
  ];
  var quickIds=["advanced","basic","players","compare","lab","defense","tts","winloss","lineup","opponent","contracts","recruiting"];
  var current='advanced';
  var nav=null,select=null,currentText=null;


  // JIS prefecture code order; same-prefecture teams follow league listing.
  var prefectureClubs=[[1,"北海道","レバンガ北海道"],[2,"青森","青森ワッツ"],[3,"岩手","岩手ビッグブルズ"],[4,"仙台","仙台89ERS"],[5,"秋田","秋田ノーザンハピネッツ"],[6,"山形","山形ワイヴァンズ"],[7,"福島","福島ファイヤーボンズ"],[8,"茨城","茨城ロボッツ"],[9,"宇都宮","宇都宮ブレックス"],[10,"群馬","群馬クレインサンダーズ"],[11,"越谷","越谷アルファーズ"],[11,"埼玉","さいたまブロンコス"],[12,"A千葉","アルティーリ千葉"],[12,"千葉J","千葉ジェッツ"],[13,"A東京","アルバルク東京"],[13,"東京SR","東京サンロッカーズ","サンロッカーズ渋谷","SR渋谷"],[13,"東京U","東京ユナイテッドバスケットボールクラブ"],[13,"東京Z","アースフレンズ東京Z"],[13,"立川","立川ダイス"],[13,"八王子","東京八王子ビートレインズ"],[13,"しながわ","しながわシティバスケットボールクラブ"],[14,"川崎","川崎ブレイブサンダース"],[14,"横浜BC","横浜ビー・コルセアーズ"],[14,"横浜EX","横浜エクセレンス"],[14,"湘南","ウォルガ湘南"],[15,"新潟","新潟アルビレックスBB"],[16,"富山","富山グラウジーズ"],[17,"金沢","金沢サムライズ"],[18,"福井","福井ブローウィンズ"],[20,"信州","信州ブレイブウォリアーズ"],[21,"岐阜","岐阜スゥープス"],[22,"静岡","ベルテックス静岡"],[23,"三遠","三遠ネオフェニックス"],[23,"三河","シーホース三河"],[23,"名古屋D","名古屋ダイヤモンドドルフィンズ"],[23,"FE名古屋","ファイティングイーグルス名古屋"],[24,"三重","ヴィアティン三重"],[25,"滋賀","滋賀レイクス"],[26,"京都","京都ハンナリーズ"],[27,"大阪","大阪エヴェッサ"],[28,"神戸","神戸ストークス"],[29,"奈良","バンビシャス奈良"],[32,"島根","島根スサノオマジック"],[33,"岡山","トライフープ岡山"],[34,"広島","広島ドラゴンフライズ"],[35,"山口","山口パッツファイブ"],[36,"徳島","徳島ガンバロウズ"],[37,"香川","香川ファイブアローズ"],[38,"愛媛","愛媛オレンジバイキングス"],[40,"福岡","ライジングゼファー福岡"],[41,"佐賀","佐賀バルーナーズ"],[42,"長崎","長崎ヴェルカ"],[43,"熊本","熊本ヴォルターズ"],[46,"鹿児島","鹿児島レブナイズ"],[47,"琉球","琉球ゴールデンキングス"]];
  var clubRanks=new Map();
  function normalizeClub(v){return String(v||'').normalize('NFKC').replace(/\s+/g,'').toLowerCase()}
  prefectureClubs.forEach(function(g,i){g.slice(1).forEach(function(n){clubRanks.set(normalizeClub(n),i)})});
  function sortClubSelects(){
    var relative=location.pathname.slice(base.pathname.length);
    var ids=relative===''||relative==='index.html'?['club','compareA','compareB']:
      ['opponent-scout.html','contracts/index.html','contracts/salary-estimate.html'].includes(relative)?['club']:[];
    ids.forEach(function(id){
      var sel=document.getElementById(id);if(!sel||sel.tagName!=='SELECT'||sel.querySelector('optgroup'))return;
      var opts=Array.from(sel.options),rank=function(o){if(!o.value)return -1;return clubRanks.get(normalizeClub(o.value))??clubRanks.get(normalizeClub(o.textContent))??9999};
      var ordered=opts.slice().sort(function(a,b){return rank(a)-rank(b)});
      if(ordered.every(function(o,i){return o===opts[i]}))return;
      var selected=opts.filter(function(o){return o.selected});
      ordered.forEach(function(o){sel.appendChild(o)});
      opts.forEach(function(o){o.selected=selected.includes(o)});
    });
  }
  function installClubOrder(){
    sortClubSelects();
    var observer=new MutationObserver(function(records){
      if(records.some(function(r){return r.target.nodeName==='SELECT'||r.target.nodeName==='OPTION'||Array.from(r.addedNodes).some(function(n){return n.nodeType===1&&(n.matches('select,option')||n.querySelector('select'))})}))sortClubSelects();
    });
    observer.observe(document.body,{childList:true,subtree:true});
  }

  function findCurrent(){
    var path=location.pathname;
    var root=base.pathname;
    var relative=path.indexOf(root)===0?path.slice(root.length):path.split('/').slice(-2).join('/');
    if(relative===''||relative==='index.html'){
      var hash=location.hash.slice(1).toLowerCase();
      return ['advanced','basic','players','compare'].indexOf(hash)>=0?hash:'advanced';
    }
    if(relative==='opponent-scout.html')return 'opponent';
    if(relative==='defense.html')return 'defense';
    if(relative==='tts.html')return 'tts';
    if(relative==='win-loss.html')return 'winloss';
    if(relative==='lineup-preview.html')return 'lineup';
    if(relative==='advanced-lab.html')return 'lab';
    if(['contracts/index.html','contracts/salary.html','contracts/watch.html','contracts/staff.html','contracts/salary-estimate.html'].includes(relative))return 'contracts';
    if(['recruiting/index.html','recruiting/sources.html','recruiting/staff.html'].includes(relative))return 'recruiting';
    return 'advanced';
  }
  function language(){
    return document.documentElement.lang.toLowerCase().indexOf('en')===0?'en':'ja';
  }
  function textFor(route){return route[language()]}
  function aFor(route,quick){
    var a=document.createElement('a');
    a.className='hub-nav-link';
    a.href=new URL(route.path,base).href;
    a.dataset.hubPage=route.id;
    a.textContent=textFor(route);
    if(quick)a.dataset.hubQuick='true';
    return a;
  }
  function sync(){
    if(!nav)return;
    current=findCurrent();
    var lang=language();
    var chosen=routes.find(function(r){return r.id===current})||routes[0];
    currentText.textContent=lang==='ja'?'ページを移動':'Switch page';
    select.setAttribute('aria-label',lang==='ja'?'移動先ページ':'Choose a page');
    nav.setAttribute('aria-label',lang==='ja'?'STATS HUB ページ切り替え':'STATS HUB page navigation');
    nav.querySelectorAll('[data-hub-page]').forEach(function(a){
      var r=routes.find(function(x){return x.id===a.dataset.hubPage});
      if(!r)return;
      a.textContent=textFor(r);
      if(r.id===current)a.setAttribute('aria-current','page');
      else a.removeAttribute('aria-current');
    });
    Array.from(select.options).forEach(function(option){
      var r=routes.find(function(x){return x.id===option.value});
      if(r)option.textContent=textFor(r);
    });
    select.value=current;
    var caption=nav.querySelector('.hub-nav-brand-desc');
    caption.textContent=lang==='ja'?'データ・スカウティング':'DATA & SCOUTING';
    nav.querySelector('.hub-nav-brand').setAttribute('aria-label',lang==='ja'?'STATS HUB トップへ':'STATS HUB home');
    document.documentElement.style.scrollPaddingTop=(window.innerWidth<=830?'110px':'60px');
  }
  function unifyMast(){
    var relative=location.pathname.slice(base.pathname.length);
    if(!['','index.html','defense.html','tts.html','win-loss.html','lineup-preview.html','advanced-lab.html','opponent-scout.html'].includes(relative))return;
    var old=document.querySelector('body > header');
    if(!old)return;
    var mast=document.createElement('header');mast.className='hub-unified-mast';
    var inner=document.createElement('div');inner.className='hub-unified-inner';
    var brand=document.createElement('div');brand.className='hub-unified-brand';
    var title=document.createElement('strong');title.textContent='◈ BASKETBALL STATS LAB';
    var sub=document.createElement('small');sub.textContent='UNOFFICIAL SCOUTING DASHBOARD';brand.append(title,sub);
    var right=document.createElement('div');right.className='hub-unified-right';
    var season=document.createElement('span');season.textContent='2026–27 · B.PREMIER';right.append(season);
    var ids=relative==='defense.html'?['ja','en']:relative==='advanced-lab.html'?['langBtn']:relative==='opponent-scout.html'?['lang']:relative==='tts.html'||relative==='win-loss.html'||relative==='lineup-preview.html'?['lang']:['langJa','langEn'];
    var controls=document.createElement('div');controls.className='hub-unified-lang';
    ids.forEach(function(id){var el=document.getElementById(id);if(el){var label=el.closest('label');if(label&&relative==='opponent-scout.html')controls.append(label);else controls.append(el)}});
    controls.setAttribute('role','group');controls.setAttribute('aria-label','Language');
    if(ids.length===1&&controls.firstElementChild){
      var original=document.getElementById(ids[0]);
      if(original&&original.tagName==='BUTTON'){
        original.hidden=true;
        var buttons=['ja','en'].map(function(lang){var b=document.createElement('button');b.type='button';b.textContent=lang==='ja'?'日本語':'English';b.addEventListener('click',function(){if(language()!==lang)original.click()});controls.append(b);return b});
        var refresh=function(){buttons.forEach(function(b,i){b.setAttribute('aria-pressed',String(language()===(i===0?'ja':'en')))})};
        new MutationObserver(refresh).observe(document.documentElement,{attributes:true,attributeFilter:['lang']});refresh();
      }
    }
    right.append(controls);inner.append(brand,right);mast.append(inner);old.replaceWith(mast);
  }
  function installAverageAlignment(){
    var pending=false;
    function align(){
      pending=false;
      document.querySelectorAll('table').forEach(function(table){
        if(!table.tFoot||!table.tHead||!table.tHead.rows.length)return;
        var headers=Array.from(table.tHead.rows[table.tHead.rows.length-1].cells);
        Array.from(table.tFoot.rows).forEach(function(row){
          if(row.cells.length!==headers.length||headers.some(function(h){return h.colSpan!==1}))return;
          Array.from(row.cells).forEach(function(cell,i){
            var h=getComputedStyle(headers[i]);
            var frozen=h.position==='sticky'&&h.left!=='auto';
            cell.style.position='sticky';
            cell.style.bottom='0px';
            cell.style.left=frozen?h.left:'auto';
            cell.style.zIndex=frozen?'4':'1';
            cell.style.textAlign=h.textAlign;
            cell.style.paddingLeft=h.paddingLeft;
            cell.style.paddingRight=h.paddingRight;
            if(frozen)cell.style.backgroundColor='#eaf1f5';
          });
        });
      });
    }
    function schedule(){if(!pending){pending=true;requestAnimationFrame(align)}}
    new MutationObserver(function(records){
      if(records.some(function(r){return r.target.closest&&r.target.closest('table')||Array.from(r.addedNodes).some(function(n){return n.nodeType===1&&(n.matches('table')||n.querySelector('table'))})}))schedule();
    }).observe(document.body,{childList:true,subtree:true});
    window.addEventListener('resize',schedule);
    schedule();
  }
  function init(){
    if(document.getElementById('hubGlobalNav'))return;
    nav=document.createElement('nav');
    nav.id='hubGlobalNav';
    nav.setAttribute('aria-label','STATS HUB ページ切り替え');
    var inner=document.createElement('div');inner.className='hub-nav-inner';
    var brand=document.createElement('a');brand.className='hub-nav-brand';
    brand.href=new URL('index.html#advanced',base).href;
    var mark=document.createElement('span');mark.className='hub-nav-mark';mark.textContent='◈';
    var labels=document.createElement('span');
    var name=document.createElement('strong');name.className='hub-nav-brand-name';name.textContent='STATS HUB';
    var caption=document.createElement('small');caption.className='hub-nav-brand-desc';caption.textContent='データ・スカウティング';
    labels.append(name,caption);brand.append(mark,labels);
    inner.appendChild(brand);
    var links=document.createElement('div');links.className='hub-nav-links';
    routes.forEach(function(r){links.appendChild(aFor(r,false))});inner.appendChild(links);
    var mobile=document.createElement('div');mobile.className='hub-nav-mobile';
    currentText=document.createElement('label');currentText.className='hub-nav-mobile-label';
    currentText.htmlFor='hubNavSelect';currentText.textContent='ページを移動';
    select=document.createElement('select');select.className='hub-nav-select';select.id='hubNavSelect';
    routes.forEach(function(r){var o=document.createElement('option');o.value=r.id;o.textContent=textFor(r);select.appendChild(o)});
    select.addEventListener('change',function(){
      var r=routes.find(function(x){return x.id===select.value});
      if(r)location.href=new URL(r.path,base).href;
    });
    mobile.append(currentText,select);inner.appendChild(mobile);
    var quick=document.createElement('div');quick.className='hub-nav-quick';
    quickIds.forEach(function(id){var r=routes.find(function(x){return x.id===id});quick.appendChild(aFor(r,true))});
    inner.appendChild(quick);nav.appendChild(inner);
    document.body.insertBefore(nav,document.body.firstChild);
    window.addEventListener('hashchange',sync);
    window.addEventListener('popstate',sync);
    window.addEventListener('hub-nav-refresh',sync);
    new MutationObserver(sync).observe(document.documentElement,{attributes:true,attributeFilter:['lang']});
    unifyMast();
    sync();
    installClubOrder();
    installAverageAlignment();
  }
  if(document.readyState==='loading')document.addEventListener('DOMContentLoaded',init,{once:true});
  else init();
})();
