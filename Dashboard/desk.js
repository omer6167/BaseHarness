
'use strict';
const $=id=>document.getElementById(id), meta=n=>document.querySelector(`meta[name=${n}]`)?.content||'',key=meta('key');
// Texts are written in Turkish. en.js holds the English ones. Without a saved choice, follow the browser.
const lang=meta('lang')||((window.navigator?.language||'tr').startsWith('tr')?'tr':'en');
const L=(s,v={})=>(lang==='en'&&EN.text[s]||s).replace(/\{(\w+)\}/g,(m,k)=>k in v?v[k]:m);
// Messages from the local server may end with a name or path.
function S(s){
 if(lang!=='en'||!s)return s||'';
 if(EN.text[s])return EN.text[s];
 for(const [from,to] of EN.patterns)if(new RegExp(from).test(s))return s.replace(new RegExp(from),(m,...g)=>to.replace(/\$(\d)/g,(x,i)=>S(g[i-1])));
 const m=s.match(/^(.+?)( · |: )(.*)$/s);
 return m&&EN.text[m[1]]?EN.text[m[1]]+m[2]+m[3]:s;
}
const areas={instructions:L('Talimatlar'),memory:L('Hafıza'),resources:L('Kaynaklar')}, kinds={preference:L('Tercih'),experience:L('Deneyim')},types={web:'Web',onenote:'OneNote',pdf:'PDF',word:'Word',folder:L('Klasör')};
const titles={home:L('Genel bakış'),...areas,skills:L('Beceriler'),projects:L('Projeler'),agents:L('Ajanlar'),events:L('Etkinlik'),pending:L('Öneriler'),archive:L('Arşiv'),plan:L('Yol haritam'),settings:L('Ayarlar')};
const ops={show:L('Görüntüleme'),search:L('Arama'),list:L('Listeleme'),add:L('Ekleme'),learn:L('Öğrenme'),edit:L('Düzenleme'),delete:L('Silme'),archive:L('Arşivleme'),restore:L('Geri alma'),propose:L('Öneri'),rate:L('Değerlendirme'),approve:L('Onay'),reject:L('Ret')};
let db,tab=window.location?.hash==='#skills'?'skills':'home',active=[],counts={};
const locale=lang==='en'?'en-GB':'tr-TR';
const fold=s=>s.toLocaleLowerCase('tr').normalize('NFD').replace(/\p{M}/gu,'').replaceAll('ı','i');
const esc=x=>String(x??'').replaceAll('&','&amp;').replaceAll('<','&lt;').replaceAll('>','&gt;').replaceAll('"','&quot;');
const date=s=>new Date(s).toLocaleString(locale,{dateStyle:'short',timeStyle:'short'});
const btn=(t,act='',name='')=>`<button type="button" class="${name}" data-act="${esc(act)}">${esc(t)}</button>`;
const mascot=pose=>`<span class="mascot ${pose}" aria-hidden="true"></span>`;
function card(t,body,pose=''){
 const empty=!body&&pose;
 const art=pose?mascot(pose):'';
 return `<section class="card${empty?' empty-card':''}">${empty?art:''}<h2>${esc(t)}${empty?'':art}</h2>${body||'<p class="muted">'+L('Henüz kayıt yok.')+'</p>'}</section>`;
}
const row=(t,sub,action,badge='')=>`<button type="button" class="row" data-act="${esc(action)}"><div>${esc(t)}<small>${esc(sub)}</small></div>${badge?`<em>${esc(badge)}</em>`:''}<strong>›</strong></button>`;
const rec=r=>row(r.baslik,r.kategori+' · '+(r.koken?L('Ajan tarafından kaydedildi'):areas[r.alan]),'record:'+db.rows.indexOf(r),r.pending?L('Bekliyor'):types[r.kaynakTuru]||kinds[r.tur]||'');
const options=(obj,val)=>Object.entries(obj).map(([k,v])=>`<option value="${esc(k)}" ${val===k?'selected':''}>${esc(v)}</option>`).join('');
// Sample records live only in this page. Never load or mutate the local workspace in this mode.
const demo=window.location?.hash==='#demo';
function sampleData(){
 const now=Date.now(),hour=3600000;
 const project=(name,done,total,last,next,agent,age)=>({
  name:L(name),docs:{},note:{},warnings:[],brief:{done,total,now:[L(last)],next:L(next)},
  sessions:[{time:new Date(now-age*hour).toISOString(),agent,done:L(last),next:L(next)}]
 });
 const record=(alan,baslik,kategori,not,age)=>({
  alan,baslik:L(baslik),kategori:L(kategori),not:L(not),zaman:new Date(now-age*hour).toISOString(),
  id:'demo-'+alan,etiketler:[],durum:'saved'
 });
 return {workspace:L('Örnek panel'),projects:[
  project('Bahçe günlüğü',7,10,'Takvime aylık görünüm eklendi.','Artık yıllarda şubatı test et.','codex',1),
  project('Patika haritası',19,24,'250 rota çevrimdışı denendi.','Haritayı 500 rotayla dene.','claude',4),
  project('Tarif kutusu',4,9,'Tariflere malzeme listesi eklendi.','Alışveriş listesine porsiyon ekle.','codex',23)
 ],rows:[
  record('resources','Takvim testleri','Tarihler','Şubatın son gününü 2024, 2025 ve 2100 için kontrol et.',2),
  record('memory','Harita önbelleği','Çevrimdışı kullanım','Son kullanılan rotayı cihazda saklayınca harita bağlantısız açıldı.',5),
  record('instructions','Porsiyon hesabı','Tarifler','Miktarları bir, iki ve dört kişilik tariflerle doğrula.',24)
 ],events:[],errors:[],agents:[],skills:[],skillNotes:{},plan:''};
}
const demoButton=()=>btn(L('Örnek verileri göster'),'demo','btn demo-start');
async function api(route,data={}){
 if(demo)throw Error(L('Örnek veriler salt okunur.'));
 let res;
 try{res=await fetch('/'+route,{method:'POST',headers:{'Content-Type':'application/json','X-Harness':key},body:JSON.stringify(data)})}
 catch{throw Error(L('Yerel sunucuya erişilemiyor. Panel.cmd ile yeniden açın.'))}
 if(res.status===403)throw Error(L('Oturum geçersiz. Sayfayı yeniden açın.'));
 const result=await res.json();
 if(!res.ok)throw Error(S(result.error)||L('İşlem gerçekleşmedi.'));
 return result;
}
function error(e){$( $('dialog').open?'error':'alert').textContent=e.message}
async function load(){
 db=demo?sampleData():await api('read');
 projectData();
 document.title=db.workspace+' · '+L('Çalışma alanım');
 active=db.rows.filter(r=>!r.pending&&r.durum!=='archived');
 counts={...Object.fromEntries(Object.keys(areas).map(k=>[k,active.filter(r=>r.alan===k).length])),
 skills:(o=>o.center.length+o.local.length)(ownSkills()),projects:db.projects.length,pending:db.rows.filter(r=>r.pending).length,archive:db.rows.filter(r=>r.durum==='archived'&&!r.pending).length};
 $('date').textContent=new Date().toLocaleDateString(locale,{weekday:'long',day:'numeric',month:'long',year:'numeric'});
 $('alert').textContent=db.errors.map(S).join(' ');
 $('date').insertAdjacentHTML('afterbegin',I('calendar'));
 const cat=$('category'), prev=cat.value;
 cat.innerHTML='<option value="">'+L('Tüm kategoriler')+'</option>'+[...new Set(db.rows.map(r=>r.kategori))].sort().map(c=>`<option>${esc(c)}</option>`).join('');
 cat.value=prev; if(cat.selectedIndex===-1)cat.value='';
 render();
}
let libraryOpen=false;
function go(k){
 hideMenu();if($('dialog').open)$('dialog').close();
 tab=k;selected=-1;projectQuery='';libraryOpen=false;
 if([...cats,'skills'].includes(k))folded.delete('library');
 if(['agents','pending','archive','plan','settings'].includes(k))folded.delete('manage');
 if(k==='events'){stream='journal';agentFilter=''}

 if(k==='skills'){allSkills=false;skillFilter='all';skillGroup='';skillText=''}
 if(!demo&&window.location)window.history.replaceState(null,'',k==='skills'?'#skills':'/');
 $('category').value='';$('query').value='';render();window.scrollTo(0,0)}

function roadmap(text){
 const blocks=text.split(/^## /m);
 const intro=blocks.shift().replace(/^# .*\n/,'').trim();
 const summary=card(L('Yol haritam'),`<p>${esc(intro)}</p><small>${esc(db.workspace)} / ROADMAP.md</small>`);
 return summary+blocks.map(block=>{
 const [title,...lines]=block.trim().split(/\r?\n/);
 const tasks=lines.filter(t=>/^- \[[ xX]\]/.test(t));
 const done=tasks.filter(t=>/^- \[[xX]\]/.test(t)).length;
 const meter=tasks.length?`<p class="muted">${done} / ${tasks.length}</p>`:'';
 return card(title,meter+lines.filter(Boolean).map(line=>{
 const task=line.match(/^- \[([xX ])\] (.*)$/);
 if(!task)return `<p>${esc(line)}</p>`;
 const dest=/Instructions/.test(line)?'instructions':/Memory/.test(line)?'memory':/Resources/.test(line)?'resources':/beceriler|skills/i.test(line)?'skills':/Dashboard/.test(line)?'home':null;
 const label=task[1]===' '?L('Bekliyor'):L('Tamam');
 if(dest)return row(task[2],titles[dest],'go:'+dest,label);
 return `<p><span class="pill">${label}</span> ${esc(task[2])}</p>`;
 }).join(''));
 }).join('');
}



// Escape first, then format. Project documents are shown as text, never as HTML.
const inline=s=>esc(s).replace(/\*\*(.+?)\*\*/g,'<b>$1</b>').replace(/`([^`]+)`/g,'<code>$1</code>').replace(/\[([^\]]+)\]\([^)]*\)/g,'$1');
function markdown(text){
 return text.split(/\r?\n/).filter(l=>l.trim()&&!/^\s*(<!--|\|?[\s:|-]+\|?$)/.test(l)).map(l=>{
  let m;
  if(m=l.match(/^(#{1,6}) (.*)/))return m[1].length===1?'':`<h3>${inline(m[2])}</h3>`;
  if(m=l.match(/^\s*[-*] \[([ xX])\] (.*)/))return `<p class="task ${m[1]===' '?'':'ok'}"><i>${m[1]===' '?'○':'✓'}</i><span>${inline(m[2])}</span></p>`;
  if(m=l.match(/^\s*[-*] (.*)/))return `<p class="task"><i>•</i><span>${inline(m[1])}</span></p>`;
  if(l.trim().startsWith('|'))return `<p class="cells">${l.trim().replace(/^\||\|$/g,'').split('|').map(c=>`<span>${inline(c.trim())}</span>`).join('')}</p>`;
  return `<p>${inline(l)}</p>`;
 }).join('');
}
const docNames={durum:L('Durum'),plan:L('Yol haritası'),kurallar:L('Kurallar'),gereksinim:L('Gereksinimler'),mimari:L('Mimari'),kararlar:L('Kararlar')};
let found=null;
let linking=null;
async function preview(path){
 linking=await api('link',{path});
 const docs=Object.entries(linking.docs).map(([k,v])=>`<p class="task ok"><i>✓</i><span>${esc(docNames[k])} · ${esc(v)}</span></p>`).join('')||'<p>'+L('Tanınan belge yok. Proje yine de bağlanabilir.')+'</p>';
 dialog(L('{name} bağlansın mı?',{name:linking.name}),`<p class="location">${esc(linking.path)}</p>${linking.fixed?'':`<label>${L('Projenin adı')}<input id="linkname" maxlength="100" value="${esc(linking.name)}"></label>`}
 <h3>${L('Bulunan belgeler')}</h3>${docs}<h3>${L('Eklenecekler')}</h3><p>${linking.fixed?L('Proje tanımı zaten var.'):L('.harness klasörü.')} ${L('Claude ve Codex için yerel oturum bağlantısı.')} ${linking.hooks.length?L('Mevcut ajan ayarların korunur, bağlantı yanlarına eklenir.'):''}</p>
 <p class="muted">${linking.hooks.length?L('Belgelerin değişmez. Commit veya push yapılmaz.'):L('Mevcut dosyaların değişmez. Commit veya push yapılmaz.')}</p>`,btn(L('Vazgeç'),'close')+btn(L('Bağla'),'connect','primary'));
}


let skillFilter='all',skillGroup='',skillText='';
function skillOwner(s){
 return s.owner.startsWith('app-')&&s.name.startsWith('render-')?'Render':s.owner;
}
// A project copy of a central skill belongs to the same entry, not to a second one.
let allSkills=false;
function ownSkills(){
 const items=db.inventory?.items||[],same=(a,b)=>a.name.toLowerCase()===b.name.toLowerCase();
 const center=items.filter(s=>s.group==='Personal'),project=items.filter(s=>s.group==='Proje');
 return {center:center.map(s=>({s,uses:project.filter(p=>same(p,s))})),
  local:project.filter((p,i)=>!center.some(s=>same(p,s))&&project.findIndex(x=>same(x,p)&&x.owner===p.owner)===i)};
}
function ownScreen(inv){
 const {center,local}=ownSkills(),note=s=>db.skillNotes?.[s.name]||{};
 const entry=(s,extra)=>`<button type="button" class="row" data-act="skill:${inv.items.indexOf(s)}"><div>${esc(note(s).title||s.name)}<small>${esc(note(s).text||s.copies.find(c=>c.description)?.description||L('Açıklama yok.'))}</small>${extra}</div><strong>›</strong></button>`;
 const hashOf=s=>s.copies[0]?.hash;
 const uses=({s,uses})=>uses.map(p=>`<span class="pill ${hashOf(p)===hashOf(s)?'':'warn'}">${esc(hashOf(p)===hashOf(s)?p.owner:L('{owner} · kopyası farklı',{owner:p.owner}))}</span>`).join('');
 const others=inv.items.length-center.length-local.length-center.reduce((n,c)=>n+c.uses.length,0);
 return card(L('Becerilerim · {n}',{n:center.length}),'<p class="muted">'+L('Merkezde duran, Claude ve Codex için ortak beceriler. Yeşil etiket, becerinin kopyasının bulunduğu projeyi gösterir.')+'</p>'+(center.map(c=>entry(c.s,uses(c))).join('')||'<p>'+L('Henüz kendi becerin yok. Skills klasörüne ekleyebilirsin.')+'</p>'))+
 (local.length?card(L('Yalnız projede olanlar · {n}',{n:local.length}),local.map(s=>entry(s,`<span class="pill">${esc(s.owner)}</span>`)).join('')):'')+
 `<p class="muted">${L('Sistemle ve ajanlarla hazır gelen, senin yönetmediğin {n} beceri gizlendi.',{n:others})} ${btn(L('Diğerlerini göster'),'allskills')}</p>`;
}
function skillsScreen(){
 const inv=db.inventory;
 if(!inv)return card(L('Beceri envanteri'),'<p>'+L('Envanter okunamadı. Panel.cmd ile güncel sunucuyu açın.')+'</p>');
 return allSkills?btn(L('‹ Yalnız becerilerim'),'allskills')+inventoryScreen(inv):ownScreen(inv);
}
function inventoryScreen(inv){
 const filters=[['all',L('Tümü'),inv.items.length],['Codex','Codex',inv.totals.Codex],['Claude','Claude',inv.totals.Claude],['both',L('Ortak'),inv.common]];
 const groups=['Harness','Personal','Kullanıcı','Proje','Sistem','Eklenti'];
 return `${db.localInventory?'':'<p>'+L('Sadece bu klasördeki beceriler listeleniyor. İstemcileri karşılaştırmak için Ayarlar → Yerel ajan taraması seçeneğini aç.')+'</p>'}<div class="skillstats">${filters.map(([f,t,n])=>`<button type="button" data-act="filter:${f}" aria-pressed="${f===skillFilter}">${esc(t)} <b>${n}</b></button>`).join('')}</div>
 <div class="search skillfind"><input type="search" id="skillq" aria-label="${L('Beceri ara')}" value="${esc(skillText)}" placeholder="${L('Beceri, açıklama veya eklenti ara…')}">
 <select id="skillgroup" aria-label="${L('Beceri kaynağı')}"><option value="">${L('Tüm kaynaklar')}</option>${groups.map(g=>`<option value="${g}" ${g===skillGroup?'selected':''}>${g==='Harness'?L('Temel'):g==='Personal'?L('Kişisel'):L(g)} (${inv.groups[g]||0})</option>`).join('')}</select></div>
 <p class="muted">${L('Beceri adına tıklayarak içeriği, sürümleri ve konumları inceleyebilirsin. “Güncel” merkezle eşleşen dosyaları gösterir. Eklenti dosyası bulunması oturumda etkin olduğu anlamına gelmez.')}</p>
 <div id="skilllist">${skillRows(inv)}</div>
 <details><summary>${L('Desteklenen tarama alanları')}</summary><p>${esc(L('Kullanıcı ve sistem dizinleri, Core/skills, Skills ve eklenti önbellekleri. Projeler · {list}',{list:inv.projects.join(', ')||L('Yok')}))}</p><p>${L('Kayıtlar aynı kapsam ve beceri adıyla gruplanır. Aynı eklentinin farklı sürümleri birlikte gösterilir. Yalnız SKILL.md içeren dizinler sayılır. “—” taranan konumlarda kopya bulunmadığını gösterir.')}</p></details>`;
}
function skillRows(inv){
 const terms=fold(skillText.trim()).split(/\s+/);
 const matches=inv.items.filter(s=>{
  if(skillGroup&&s.group!==skillGroup)return false;
  const has=agent=>s.copies.some(c=>c.agent===agent);
  if(skillFilter==='both'?!has('Codex')||!has('Claude'):skillFilter!=='all'&&!has(skillFilter))return false;
  const value=fold([s.name,s.group,s.owner,skillOwner(s),...s.copies.map(c=>c.description)].join(' '));
  return terms.every(t=>value.includes(t));
 });
 const badge=state=>`<span class="state ${['Güncel','Bulundu','Projede'].includes(state)?'green':['Farklı','Ad çakışması',L('Kontrol et')].includes(state)?'amber':''}">${esc(L(state))}</span>`;
 const sections=['Harness','Personal','Kullanıcı','Proje','Sistem','Eklenti'];
 const content=sections.map(group=>{
  const list=matches.filter(s=>s.group===group);
  if(!list.length){
   if(group==='Personal'&&!inv.groups.Personal&&!skillText&&(!skillGroup||skillGroup===group)&&skillFilter==='all')return card(L('Kişisel beceriler'),'<p class="muted">'+L('Skills içinde henüz bir SKILL.md yok.')+'</p>');
   return '';
  }
  const entries=list.map(s=>{
   const copies=s.copies.filter(c=>c.agent==='Codex'||c.agent==='Claude');
   const paths=copies.length>new Set(copies.map(c=>c.agent)).size?' · '+L('{n} kopya',{n:copies.length}):'';
   const label=skillOwner(s)||({Harness:L('Ortak merkez'),Personal:L('Kişisel merkez'),Kullanıcı:L('Kullanıcı dizini'),Sistem:L('Yerleşik')})[s.group];
   return `<button class="skillrow" data-act="skill:${inv.items.indexOf(s)}"><span>${esc(s.name)}<small>${esc(label)}${paths}</small></span>${badge(s.states.Codex)}${badge(s.states.Claude)}<strong>›</strong></button>`;
  }).join('');
  const label=({Kullanıcı:L('Kullanıcı becerileri'),Proje:L('Proje becerileri'),Sistem:L('Sistem becerileri'),Eklenti:L('Eklentiler'),Personal:L('Kişisel beceriler'),Harness:L('Temel beceriler')})[group];
  return card(label+' · '+list.length,`<div class="skillhead"><span>${L('Beceri')}</span><span>Codex</span><span>Claude</span><span></span></div>${entries}`);
 }).join('');
 return `<p class="muted">${L('{n} beceri gösteriliyor',{n:matches.length})}</p>`+(content||card(L('Sonuç yok'),'<p>'+L('Başka bir sözcük veya kaynak seçebilirsin.')+'</p>'));
}
function skillDetail(s){
 const desc=s.copies.find(c=>c.description)?.description;
 const paths=s.copies.map((c,i)=>`<div class="copy"><b>${esc(L(c.agent))}</b> · ${esc(L(c.status))}${c.version?' · '+esc(c.version):''}<small>SKILL.md · ${esc(c.hash)}</small>
 <p class="location">${esc(c.path)}</p>${c.description&&c.description!==desc?`<p>${esc(c.description)}</p>`:''}
 ${btn(L('İçeriği göster'),'source:'+i)}<pre id="source${i}" hidden></pre></div>`).join('');
 const seen=new Set();
 const plans=s.compare.map(c=>{
  const agent=c.ajan.toLowerCase();
  const differences=['eksik','fazla','degisen'].map(k=>c[k]?.length?`<p>${({eksik:L('Eksik'),fazla:L('Fazla'),degisen:L('Değişmiş')})[k]} · ${esc(c[k].join(', '))}</p>`:'').join('');
  let command='';
  if(['codex','claude'].includes(agent)&&!seen.has(agent)&&s.states[c.ajan]!=='Ad çakışması'&&/^[a-zA-Z0-9_-]+$/.test(s.name)){
   seen.add(agent);
   const base=`harness skills ${c.personal?'--personal ':''}--install ${s.name} --agent ${agent}`;
   command=`<details><summary>${L('Kurulum ve güncelleme seçenekleri')}</summary><p>${L('Terminalde değişiklikleri önizle')}</p><pre>${esc(base)}</pre><p>${L('Önceki sürüme dönüşü önizle')}</p><pre>${esc(base)} --rollback</pre><small>${L('Bu komutlar dosya değiştirmez. İncelenmiş işlemi uygulamak için ayrıca --confirm gerekir. Çakışan yerel düzenlemeler korunur.')}</small></details>`;
  }
  return `<div class="copy"><b>${esc(c.ajan)} · ${esc(L(c.durum))}</b><small>${esc(L('Paket · merkez {a} / kurulu {b}',{a:c.merkez,b:c.yuklu||'—'}))}</small>${differences}${command}</div>`;
 }).join('');
 dialog(s.name,`<span class="pill">${esc(L(s.group))}</span> ${esc(skillOwner(s))}<p>${esc(desc||L('Açıklama bulunamadı.'))}</p>${plans||'<p class="muted">'+L('Merkezden yönetilmiyor. Bu görünüm yalnızca envanter içindir.')+'</p>'}<h3>${L('Dosya konumları')}</h3>${paths}`);
 $('body').dataset.skill=String(db.inventory.items.indexOf(s));
}
async function sourceText(i){
 const copy=db.inventory.items[Number($('body').dataset.skill)].copies[i];
 const pre=$('source'+i),button=pre.previousElementSibling;
 if(!pre.hidden){pre.hidden=true;button.textContent=L('İçeriği göster');return}
 if(!pre.textContent){
  button.disabled=true;
  try{pre.textContent=(await api('skill',{id:copy.id})).text}
  finally{button.disabled=false}
 }
 pre.hidden=false;button.textContent=L('İçeriği gizle');
}


function render(){
 const old=$('nav').scrollTop;
 nav();$('nav').scrollTop=old;
 $('add').hidden=demo||['skills','agents','plan','settings'].includes(tab);
 $('heading').textContent=selected>=0?projects[selected].name:titles[tab];
 const cat=$('category').value,q=fold($('query').value.trim());
 $('query').parentElement.hidden=!(tab in areas||['pending','archive'].includes(tab)||tab==='home'&&(libraryOpen||q||cat));
 let html='';
 if(tab==='home'&&!q&&!cat){
  html=overview();
 }else if(tab==='events'){
  html=journalPage();
 }else if(demo&&['settings','agents','skills','plan'].includes(tab)){
 html=card(titles[tab],'<p>'+L('Bu bölüm kendi çalışma alanında kullanılabilir.')+'</p>'+btn(L('Örnekten çık'),'demo','primary'));
 }else if(tab==='skills'){
 html=skillsScreen();
 }else if(tab==='projects'){
 html=projectsScreen();
 }else if(tab==='plan'){
 html=db.plan?roadmap(db.plan):card(L('Yol haritam'),'<p>'+L('Henüz ROADMAP.md yok.')+'</p>');
 }else if(tab==='agents'){
 html=card(L('Ajan bağlantıları'),db.agents.map(a=>'<p><b>'+esc(a.name)+'</b> <span class="pill">'+esc(L(a.status))+'</span><small>'+esc(a.file)+'</small></p>').join('')||'<p>'+L('Agents/README.md dosyasındaki adımları izle. Karşılaştırma için yerel ajan taramasını aç.')+'</p>')+
 card(L('Başlangıç yönergesi'),'<p class="muted">'+L('Agents / Instructions.md · Kurulu istemcilerde yalnızca işaretli bölüm karşılaştırılır.')+'</p><pre>'+esc(db.agentText||'')+'</pre>'+btn(L('Çalışma talimatlarını aç'),'go:instructions'));
 }else if(tab==='settings'){
 html=card(L('Bu kişisel alan'),row(L('Yerel ajan taraması'),L('Codex ve Claude becerilerini tara, varsa başlangıç yönergelerini karşılaştır.'),'setting:localInventory',db.localInventory?L('Açık'):L('Kapalı'))+row(L('Kişisel öğrenme'),L('Ajanın genel yazılım tercihi ve deneyimi kaydetmesine izin ver.'),'setting:learning',db.learning?L('Açık'):L('Kapalı'))+row(L('Yerel etkinlik geçmişi'),L('İşlem türü, zaman, sayı ve kayıt kimlikleri. Kapatmak yeni kayıtları durdurur.'),'setting:activity',db.activity?L('Açık'):L('Kapalı'))+'<p>'+L('Müşteri bilgilerini, sırları veya konuşma dökümlerini eklemeyin. Bu ayarlar başka bir uygulamanın dosya erişimini engellemez.')+'</p>','guard');
 if(!demo)html+=card(L('Örnek panel'),demoButton());
 }else{
 const list=(tab==='pending'?db.rows.filter(r=>r.pending):tab==='archive'?db.rows.filter(r=>!r.pending&&r.durum==='archived'):active).filter(r=>(!(tab in areas)||r.alan===tab)&&(!cat||r.kategori===cat)&&q.split(/\s+/).every(w=>fold([r.baslik,r.not,r.kategori,r.url,r.referans,...r.etiketler].join(' ')).includes(w)));
 const pose=list.length
  ? ({instructions:'work',pending:'wave'}[tab]||'read')
  : (tab==='memory'||tab==='resources'?'read':'rest');
 html=card((cat||titles[tab])+' · '+list.length,list.map(rec).join(''),pose);
 }
 $('page').innerHTML=html;
 if($('projectQuery'))$('projectQuery').oninput=e=>{projectQuery=e.target.value;$('projectList').innerHTML=projectList()};
 if($('agentFilter'))$('agentFilter').onchange=e=>{agentFilter=e.target.value;render()};
 if(tab==='skills'&&db.inventory&&allSkills){
  $('skillq').oninput=e=>{skillText=e.target.value;$('skilllist').innerHTML=skillRows(db.inventory)};
  $('skillgroup').onchange=e=>{skillGroup=e.target.value;$('skilllist').innerHTML=skillRows(db.inventory)};
 }
}
function eventRow(e){return row((ops[e.islem]||e.islem)+' · '+areas[e.alan],date(e.zaman),'event:'+db.events.indexOf(e),L('{n} kayıt',{n:e.adet}))}
function dialog(title,body,buttons=''){
 $('title').textContent=title;$('error').textContent='';$('body').innerHTML=body;$('buttons').innerHTML=buttons||btn(L('Kapat'),'close');
 if(!$('dialog').open)$('dialog').showModal();
}
function detail(i){
 const r=db.rows[i],arch=r.durum==='archived';
 const links=r.url?`<p><a href="${esc(r.url)}" rel="noopener noreferrer" target="_blank">${esc(r.url)}</a></p>`:'';
 dialog(r.baslik,`<small>${areas[r.alan]} · ${esc(r.kategori)} · ${date(r.zaman)}</small><p>${esc(r.not)}</p>${r.etiketler.map(t=>`<span class="pill">${esc(t)}</span>`).join('')}${links}`+
 [r.referans,r.gerekce&&L('Öğrenme gerekçesi')+' · '+r.gerekce,r.lisans&&L('Lisans')+' · '+L(r.lisans),r.degerlendirme,r.ortam].filter(Boolean).map(s=>`<p>${esc(s)}</p>`).join('')+`<p class="muted">${esc(r.id)}</p>`,
 demo?'':r.pending?btn(L('Reddet'),'reject:'+i,'danger')+btn(L('Onayla'),'approve:'+i,'primary'):arch?btn(L('Kalıcı sil'),'delete:'+i,'danger')+btn(L('Geri al'),'restore:'+i,'primary'):btn(L('Arşivle'),'archive:'+i)+btn(L('Düzenle'),'edit:'+i,'primary'));
}
let editing=null;
function editor(i=null){
 if(demo)return;
 editing=i;
 const r=db.rows[i]||{},domain=r.alan||(tab in areas?tab:'resources');
 const field=(label,name,v='',max=120)=>`<label>${label}<input name="${name}" maxlength="${max}" value="${esc(v)}"></label>`;
 dialog(r.id?L('Kaydı düzenle'):L('Kayıt ekle'),`<label>${L('Alan')}<select name="domain" ${r.id?'disabled':''}>${options(areas,domain)}</select></label>
 <div id="kind"><label>${L('Tür')}<select name="kind">${options(kinds,r.tur)}</select></label></div>
 ${field(L('Başlık'),'title',r.baslik)}${field(L('Kategori'),'category',r.kategori,60)}
 <label>${L('Not veya saklama nedeni')}<textarea name="note" maxlength="700" required>${esc(r.not)}</textarea></label>
 ${field(L('Etiketler · virgülle ayır'),'tags',r.etiketler?.join(', '),490)}
 <div id="resource"><label>${L('Kaynak türü')}<select name="type">${options(types,r.kaynakTuru)}</select></label>
 ${field(L('HTTPS bağlantısı'),'url',r.url,500)}${field(L('Defter, belge veya klasör adı'),'reference',r.referans,240)}${field(L('Lisans'),'license',r.lisans||L('Bilinmiyor'),80)}</div>
 <small>${L('Müşteri bilgisi, gizli bağlantı ve özel yol girmeyin. Kaynak içeriği taranmaz.')}</small>`,btn(L('İptal'),'close')+'<button type="submit" class="primary">'+L('Kaydet')+'</button>');
 const f=$('form').elements;
 function sync(){
 $('kind').hidden=f.domain.value!=='memory';$('resource').hidden=f.domain.value!=='resources';
 f.url.parentElement.hidden=f.type.value!=='web';f.reference.parentElement.hidden=f.type.value==='web';
 }
 f.domain.onchange=f.type.onchange=sync;sync();
}
async function save(payload){
 const out=await api('change',payload);$('dialog').close();await load();if(out.uyari)$('alert').textContent=S(out.uyari);
}
const ref=r=>({domain:r.alan,id:r.id,version:r.guncelleme||r.zaman});
$('form').onsubmit=async e=>{
 e.preventDefault();if(!e.submitter||e.submitter.type!=='submit')return;
 const d=Object.fromEntries(new FormData(e.target));
 if(editing!==null)Object.assign(d,ref(db.rows[editing]));
 if(d.type==='web')d.reference='';else d.url='';
 try{await save({...d,action:editing===null?'add':'edit'})}catch(ex){error(ex)}
};
async function act(cmd){
 const [op,...rest]=cmd.split(':'),id=rest.join(':'),i=Number(id);
 if(op==='demo'){
  window.history.replaceState(null,'',demo?'/':'#demo');
  window.location.reload();return;
 }
 if(op==='menu'){focusBack=true;document.body.classList.add('open');$('wrap').inert=true;$('closeNav').focus();return}
 if(op==='hide'){hideMenu();return}
 if(op==='fold'||op==='dock'){menuAction(op,id);return}
 if(op==='search'){universalSearch();return}
 if(op==='library'){libraryOpen=true;render();$('query').focus();return}
 if(op==='history'){go('events');stream='history';render();return}
 if(op==='stream'){stream=id;render();return}
 if(op==='view'){view=id;render();return}
 if(op==='quick'||op==='open'){
  if($('dialog').open)$('dialog').close();
  hideMenu();
  if(selected<0)previous=tab;
  tab='projects';selected=i;folded.delete('project');
  if(!demo)window.history.replaceState(null,'','/');
  render();window.scrollTo(0,0);return;
 }
 if(op==='back'){selected=-1;tab=previous;render();window.scrollTo(0,0);return}
 if(op==='pin'){
  pin=pin===i?-1:i;pinPreference(pin<0?null:projects[pin].name);render();
  if(tab==='home')window.scrollTo(0,0);
  return;
 }
 if(op==='lock'){
  if(confirm(L('Yerel Dashboard kapatılsın mı?'))){
   await api('stop');db=null;document.body.classList.remove('open');
   document.body.textContent=L('Oturum kapandı. Yeniden açmak için Panel.cmd dosyasını çalıştırın.');
  }
  return;
 }
 if(op==='language'){await api('change',{action:'settings',key:'language',value:lang==='en'?'tr':'en'});window.location.reload();return}
 if(op==='close')$('dialog').close();
 if(op==='go')go(id);
 if(op==='cat'){libraryOpen=true;$('category').value=id;render();$('query').focus()}
 if(op==='record')detail(i);
 if(op==='edit')editor(i);
 if(op==='setting'&&confirm(L('Bu ayarı değiştirmek istiyor musun?')))return save({action:'settings',key:id,value:!db[id]});
 if(op==='event'){
 const ev=db.events[i];dialog(ops[ev.islem]||ev.islem,db.rows.filter(r=>r.alan===ev.alan&&ev.ids.includes(r.id)).map(rec).join('')||L('Erişilebilir sonuç yok.'));
 }
 if(op==='project'){
 const p=db.projects[i];dialog(p.name,[...p.warnings.map(S),S(p.latest),p.note.done,p.note.next,p.note.verified,...Object.values(p.docs)].filter(Boolean).map(v=>`<p>${esc(v)}</p>`).join('')||L('Proje özeti yok.'));
 }
 if(op==='doc'){
  const [n,k]=[Number(rest[0]),rest[1]],p=db.projects[n],out=await api('doc',{project:p.name,key:k});
  dialog(p.name+' · '+docNames[k],`<small>${esc(out.path)}</small><div class="doc">${markdown(out.text)}</div>`);
 }
 if(op==='find'){found=(await api('candidates')).items;render();$('connectBox')?.scrollIntoView({block:'nearest'})}
 if(op==='link'){
  const path=id==='folder'?$('folder').value:found[i].path;
  if(path.trim())await preview(path);
 }
 if(op==='connect'){
  const out=await api('link',{path:linking.path,name:$('linkname')?.value||'',confirm:true});
  found=null;$('dialog').close();await load();$('alert').textContent=S(out.uyari)||L('{name} bağlandı.',{name:out.name});
 }
 if(op==='skill')skillDetail(db.inventory.items[i]);
 if(op==='allskills'){allSkills=!allSkills;render();window.scrollTo(0,0)}
 if(op==='source')await sourceText(i);
 if(op==='filter'){
  skillFilter=id;skillGroup='';skillText='';render();
 }
 if(['approve','archive','restore','reject','delete'].includes(op)){
 const r=db.rows[i],payload={action:op,...ref(r)};
 if(op==='delete'){payload.verify=prompt(L('Kalıcı silmek için kaydın başlığını yaz. Kaynak belge etkilenmez.'));if(payload.verify===null)return}
 else if(!confirm(L('“{title}” · {op}. Uygulansın mı?',{title:r.baslik,op:ops[op]})))return;
 return save(payload);
 }
}
const qs=s=>document.querySelector(s),I=ico,en=lang==='en';
const sym={instructions:'book',memory:'memo',resources:'link',skills:'code',plan:'map'};
const cats=Object.keys(areas);
let projects=[],recent=[],journal=[],pin=-1,selected=-1,previous='home',view='cards',projectQuery='',stream='journal',agentFilter='';
const stamp=p=>p.time?date(p.time):L('Durum belgesi yok');
const actionLink=(act,name)=>`<button class="bare" data-act="${act}">${name} ${I('arrow')}</button>`;
const tag=s=>`<span class="pill">${esc(s)}</span>`;
const switches=(act,values,current)=>`<div class="seg">${Object.entries(values).map(([v,name])=>`<button data-act="${act}:${v}" aria-pressed="${v===current}">${v==='cards'?I('home'):v==='table'?I('table'):''}${name}</button>`).join('')}</div>`;
const noNext=()=>L('Sıradaki iş belirtilmedi.');
const binding=()=>`<div class="search"><input id="folder" aria-label="${L('Proje klasörü')}" placeholder="${L('Başka bir yerdeyse klasör yolunu yapıştır')}">${btn(L('Bak'),'link:folder')}</div>`;
const linkProjects=()=>{
 if(demo)return '';
 const list=found===null?btn(L('Projelerimi bul'),'find','primary'):found.map((c,i)=>row(c.name,c.docs.join(', ')||L('Henüz durum belgesi yok'),'link:'+i,L('Bağla'))).join('')||'<p class="muted">'+L('Yakındaki klasörlerde yeni bir Git projesi bulunamadı.')+'</p>';
 return `<div id="connectBox">${card(L('Yeni proje bağla'),'<p class="muted">'+L('Bağlı projelerinin yanındaki klasörlere bakar. Bağlamadan önce ne ekleneceğini gösterir.')+'</p>'+list+binding())}</div>`;
};
// Project names never enter HTML unescaped. The pin is scoped to this browser tab.
function pinPreference(value){
 if(demo)return;
 const key='desk.pin:'+db.workspace;
 try{
  if(value===null)sessionStorage.removeItem(key);
  else if(value!==undefined)sessionStorage.setItem(key,value);
  return sessionStorage.getItem(key);
 }catch{return value}
}
// Keep colors stable when a refresh inserts projects earlier in the server list.
const tones=new Map();
function projectData(){
 const openName=projects[selected]?.name;
 const pinned=pinPreference()??projects[pin]?.name;
 journal=[];
 projects=db.projects.map((p,id)=>{
  if(!tones.has(p.name))tones.set(p.name,tones.size%4);
  const b=p.brief||{},sessions=p.sessions||[];
  const changed=Number(b.updated)||0;
  const entries=sessions.map(s=>({
   id,time:Date.parse(s.time),agent:s.agent==='codex'?'Codex':s.agent==='claude'?'Claude':'',
   automatic:!!s.changes,kind:s.changes?L('Otomatik kayıt'):L('Oturum özeti'),
   last:s.changes?L('Değişiklik gözlendi.')+' '+s.changes.map(S).join(' · '):s.done,next:s.next
  })).filter(e=>Number.isFinite(e.time));
  const handed=Date.parse(p.note?.zaman);
  if(Number.isFinite(handed))entries.push({id,time:handed,kind:L('Son devir'),last:p.note.done,next:p.note.next});
  if(changed)entries.push({id,time:changed,kind:L('Durum belgesi'),last:b.now?.[0],next:b.next});
  entries.sort((a,b)=>b.time-a.time);
  journal.push(...entries);
  const latest=entries[0];
  // A hook can report activity, but only a written update can supply a next step.
  const summary=entries.find(e=>e.last&&!e.automatic);
  return {...p,id,tone:tones.get(p.name),time:latest?.time||0,agent:latest?.agent,done:b.done||0,total:b.total||0,
   last:summary?.last||b.now?.[0]||p.note?.done||latest?.last||S(p.latest)||L('Durum bilgisi yok'),
   next:entries.find(e=>e.next)?.next||b.next||p.note?.next||''};
 });
 selected=projects.findIndex(p=>p.name===openName);
 pin=projects.findIndex(p=>p.name===pinned);
 recent=projects.map(p=>p.id).sort((a,b)=>projects[b].time-projects[a].time);
 journal.sort((a,b)=>b.time-a.time);
}
function projectCard(p,big=false){
 const id=p.id,pinned=pin===id,name=pinned?L('Sabitlemeyi kaldır'):L('Sabitle');
 return `<article class="project tone${p.tone} ${big?'hero':''}">${big?silk:''}
 <div class="pname">${emblem(p.tone)}<div><h2>${esc(p.name)}</h2><small>${stamp(p)}${p.agent?` <i></i> ${p.agent}`:''}</small></div></div>${ring(p,big)}
 <div class="last">${I('memo')}<span>${inline(p.last)}</span></div>
 <div class="next"><b>${L('Sıradaki iş')}</b><h3>${inline(p.next||noNext())}</h3>${p.warnings.length?`<span class="pill warn">${L('Kontrol et')}</span>`:''}</div>
 <div class="spread actions">${selected===id?btn(L('Son kayıt'),'project:'+id,'btn primary'):`<button class="${big?'btn primary':'bare'}" data-act="open:${id}">${L('Projeyi aç')} ${I('arrow')}</button>`}
 <button class="pin ${pinned?'selected':''}" data-act="pin:${id}" aria-pressed="${pinned}" aria-label="${name}" title="${name}">${I('pin')}${big?`<span>${name}</span>`:''}</button></div></article>`;
}
function projectList(){
 const words=fold(projectQuery.trim()).split(/\s+/);
 const list=recent.map(i=>projects[i]).filter(p=>words.every(w=>fold([p.name,p.last,p.next,p.head].join(' ')).includes(w)));
 if(!list.length)return card(L('Sonuç yok'),'<p>'+L('Proje bulunamadı.')+'</p>');
 if(view==='cards')return `<div class="two">${list.map(p=>projectCard(p)).join('')}</div>`;
 return `<div class="matrix"><div class="tr top"><span>${L('Proje')}</span><span>${L('Son durum')}</span><span>${L('Sıradaki iş')}</span><span>${L('İlerleme')}</span></div>${list.map(p=>`<button class="tr" data-act="open:${p.id}"><span><strong>${esc(p.name)}</strong><small>${stamp(p)}</small>${p.warnings.length?`<span class="pill warn">${L('Kontrol et')}</span>`:''}</span><span class="prev"><b>${L('Son durum')}</b>${inline(p.last)}</span><span class="todo"><b>${L('Sıradaki iş')}</b>${inline(p.next||noNext())}</span><span class="prog">${p.total?`${p.done} / ${p.total}<progress value="${p.done}" max="${p.total}" aria-label="${L('Yol haritası')}"></progress>`:'—'}</span>${I('next')}</button>`).join('')}</div>`;
}
function projectsScreen(){
 if(selected>=0){
  const p=projects[selected],b=p.brief||{};
  const docs=Object.keys(docNames).filter(k=>p.docs[k]).map(k=>btn(docNames[k],`doc:${selected}:${k}`)).join('');
  return `<div class="stack"><div class="spread">${btn('‹ '+L('Geri'),'back','bare')}${btn(L('Tüm projeler'),'go:projects','bare')}</div>
  ${projectCard(p,true)}
  <section class="card stack"><div class="split"><h2>${L('Durum')}</h2><span class="pill ${p.warnings.length?'warn':''}">${p.warnings.length?L('Kontrol et'):L('Bağlı')}</span></div>
  <small>${b.updated?L('Durum')+' '+date(b.updated):L('Durum belgesi yok')}${p.head?' · '+esc(p.head):''}</small>
  ${p.warnings.map(s=>`<p class="warning">${esc(S(s))}</p>`).join('')}
  ${b.next?`<p class="task"><b>${L('Sırada')}</b><span>${inline(b.next)}</span></p>`:''}
  ${(b.now||[]).map(l=>`<p class="task"><i>•</i><span>${inline(l)}</span></p>`).join('')||(b.next?'':'<p class="muted">'+L('Durum belgesinde madde yok.')+'</p>')}
  ${docs?`<div class="actions">${docs}</div>`:''}</section></div>`;
 }
 return (projects.length?`<div class="spread toolbar"><label class="lookup">${I('search')}<input type="search" id="projectQuery" value="${esc(projectQuery)}" aria-label="${L('Projelerde ara')}" placeholder="${L('Projelerde ara')}"></label>
 ${switches('view',{cards:L('Kartlar'),table:L('Tablo')},view)}</div><div id="projectList">${projectList()}</div>`:'')+linkProjects();
}
function journalPage(){
 const tabs=switches('stream',{journal:L('Çalışma günlüğü'),history:L('İşlem geçmişi')},stream);
 if(stream==='history')return `<div class="line toolbar">${tabs}</div>`+card(L('Harness işlem geçmişi'),'<p class="muted">'+L('Son 80 işlem. Sonuçlarda dönen ilk 10 kayıt gösterilir. Bu liste ajanın hangi bilgiyi kullandığını kanıtlamaz. Arama metni saklanmaz.')+'</p>'+db.events.map(eventRow).join(''));
 const rows=journal.filter(x=>!agentFilter||x.agent===agentFilter);
 return `<div class="spread toolbar">${tabs}<select aria-label="${L('Ajanlar')}" id="agentFilter">${options({'':L('Tümü'),Codex:'Codex',Claude:'Claude'},agentFilter)}</select></div>
 <section class="panel timebox"><p class="muted intro">${L('Durum belgeleri, son devirler ve proje başına en fazla 8 yerel oturum kaydı. Otomatik kayıtlar test sonucu değildir.')}</p>
 ${rows.map(e=>`<div class="moment"><time>${date(e.time)}</time><article>
 <div class="spread"><h3>${esc(projects[e.id].name)}</h3>${tag([e.agent,e.kind].filter(Boolean).join(' · '))}</div>
 <p class="sub">${inline(e.last||L('Durum bilgisi yok'))}</p><button data-act="open:${e.id}">${e.next?`<span class="cap">${L('Sıradaki iş')}</span>`:''}<span class="story">${inline(e.next||L('Projeyi aç'))} ${I('out')}</span></button></article></div>`).join('')||L('Henüz kayıt yok.')}</section>`;
}
function overview(){
 const order=[...new Set([pin,...recent])].filter(i=>i>=0);
 const main=order.length?projectCard(projects[order[0]],true):`<section class="project hero emptyHero">${silk}${mascot('wave')}<div class="pname">${logo()}<h2>${esc(db.workspace)}</h2></div><div class="next"><b>${L('Projeler')}</b><h3>${L('Henüz bağlı proje yok')}</h3></div><div class="actions">${btn(L('Proje bağla'),'go:projects','btn primary')}${demoButton()}</div></section>`;
 const more=order.length>1?`<div class="spread section"><h2>${L('Diğer projeler')}</h2>${actionLink('go:projects',L('Tüm projeler')+' · '+order.length)}</div><div class="two">${order.slice(1,3).map(i=>projectCard(projects[i])).join('')}</div>`:'';
 const groups=new Map();
 for(const r of active)groups.set(r.kategori,(groups.get(r.kategori)||0)+1);
 const summary=journal.slice(0,3).map(e=>`<button class="item" data-act="open:${e.id}"><span class="copy"><strong>${esc(projects[e.id].name)}</strong><small>${inline(e.last||e.kind)}</small></span><small>${date(e.time)}</small>${I('next')}</button>`).join('');
 const latest=active.slice(0,5).map(r=>`<button class="item" data-act="record:${db.rows.indexOf(r)}"><span class="badge">${I(sym[r.alan])}</span><span class="copy"><strong>${esc(r.baslik)}</strong><small>${esc(r.kategori)} · ${areas[r.alan]}</small></span>${I('next')}</button>`).join('');
 return main+more+`<div class="two summary"><section class="panel timebox mini"><div class="spread"><h2>${L('Çalışma günlüğü')}</h2>${actionLink('go:events',L('Tümü'))}</div>${summary||L('Henüz kayıt yok.')}</section>
 <section class="panel"><div class="spread"><h2>${L('Son kayıtlar')}</h2>${btn(L('Kütüphanede ara'),'library','bare')}</div>${latest||L('Henüz kayıt yok.')}</section></div>`+
 '<div class="grid">'+card(L('Konular'),[...groups].sort((a,b)=>b[1]-a[1]).map(([k,n])=>`<button class="row" data-act="cat:${esc(k)}"><div>${esc(k)}</div><meter min="0" max="${active.length}" value="${n}"></meter>${n}</button>`).join(''))+
 card(L('Son işlemler'),db.events.slice(0,3).map(eventRow).join('')+row(L('Etkinliği aç'),db.activity?L('Cihazda işlem kaydı açık'):L('İşlem kaydı kapalı'),'history'))+
 card(L('Çalışma alanım'),row(L('Yol haritam'),L('İlk kullanım ve sonraki denemeler'),'go:plan')+row(L('Kişisel öğrenme'),db.learning?L('Açık · İzinli ajan kaydı'):L('Kapalı'),'go:settings')+row(L('Projeler'),L('{n} bağlı proje',{n:counts.projects}),'go:projects'))+
 card(L('Kütüphane'),[...cats,'skills'].map(k=>row(titles[k],L({instructions:'Çalışma kuralları',memory:'Tercih ve deneyim',resources:'Başvuru noktaları',skills:'Ortak merkezde'}[k]),'go:'+k,counts[k]+'')).join(''))+'</div>';
}

const icons={
logo:'M4 3h5L5 21H0zM18 3h5l-4 18h-5zM9 10h6l-1 4H8z',
arrow:'M4 12h16m-7-7 7 7-7 7',out:'M6 18 18 6M7 6h11v11',check:'M5 12l4 4L19 6',
book:'M12 6Q7 3 2 5v14q5-2 10 1 5-3 10-1V5q-5-2-10 1v14',
memo:'M6 4h14v16H4V4h2m2 6h8m-8 4h5',link:'M10 13a5 5 0 0 0 7 0l3-3a5 5 0 0 0-7-7l-2 2m3 6a5 5 0 0 0-7 0l-3 3a5 5 0 0 0 7 7l2-2',
code:'M7 7l-5 5 5 5m10-10 5 5-5 5M14 4l-4 16',
map:'M2 6l7-3 6 3 7-3v15l-7 3-6-3-7 3zm7-3v15m6-12v15',
box:'M3 7l9-4 9 4-9 4zM3 7v11l9 4 9-4V7m-9 4v11',
leaf:'M5 18C-2 6 15 7 20 2c2 17-8 21-15 16ZM3 22l11-12',
search:'M17 10a7 7 0 1 1-14 0 7 7 0 1 1 14 0zm-2 5 6 6',
phone:'M6 2h12v20H6zM11 18h2',screen:'M2 4h20v13H2zM12 17v4m-5 0h10'}
function ico(name){return `<svg viewBox="0 0 24 24" aria-hidden="true" fill="${name==='logo'?'currentColor':'none'}" stroke="${name==='logo'?'none':'currentColor'}" stroke-linecap="round" stroke-linejoin="round" stroke-width="1.8"><path d="${icons[name]}"/></svg>`}

Object.assign(icons,{
 home:'M3 3h7v7H3zM14 3h7v7h-7zM3 14h7v7H3zM14 14h7v7h-7z',
 projects:'M2 6V4h8l2 3h10v13H2V6zm0 5h20',
 agents:'M4 7h16v13H4zM12 7V3m-2 0h4M8 12v2m8-2v2M2 11v5m20-5v5m-12 1h4',
 events:'M3 11a9 9 0 1 1 2 7M3 5v6h6m3-4v6l4 2',
 pending:'M9 18c0-4-4-4-4-9a7 7 0 1 1 14 0c0 5-4 5-4 9zm1 3h4',
 archive:'M3 4h18v4H3zm2 4v12h14V8m-9 4h4',
 settings:'M4 7h4m4 0h8M4 17h9m4 0h3M12 7a2 2 0 1 1-4 0 2 2 0 1 1 4 0m5 10a2 2 0 1 1-4 0 2 2 0 1 1 4 0',
 plus:'M12 4v16M4 12h16',close:'M5 5l14 14M19 5 5 19',menu:'M3 6h18M3 12h18M3 18h18',next:'M9 5l7 7-7 7',
 pin:'M15 3l6 6-3 1-4 5-1 5-9-9 5-1 5-4zM8 16l-6 6',
 table:'M3 4h18v16H3zm0 5h18m-18 5h18M10 9v11',
 globe:'M22 12a10 10 0 1 1-20 0 10 10 0 1 1 20 0M2 12h20M12 2q-9 10 0 20 9-10 0-20',
 flag:'M5 22V3m0 1q4-3 8 0t7 0v10q-4 3-7 0t-8 0',
 back:'M20 12H4m7 7-7-7 7-7',edit:'M4 16L17 3l4 4L8 20l-5 1zM14 6l4 4'
})
Object.assign(icons,{
 calendar:'M5 5h14q2 0 2 2v12q0 2-2 2H5q-2 0-2-2V7q0-2 2-2zm3-3v6m8-6v6M3 11h18M7 15h2m3 0h2m-7 3h2',
 done:'M21 12a9 9 0 1 1-9-9q3 0 5 1.5M8 11l4 4 9-10',
 logout:'M10 4H4v16h6m-1-8h12m-5-5 5 5-5 5',
 spark:'M12 2c-1 7-3 9-10 10 7 1 9 3 10 10 1-7 3-9 10-10-7-1-9-3-10-10z',
})
function logo(){
 return `<svg viewBox="0 0 38 36" fill="none" aria-hidden="true"><path d="M8 2h10l-4 15-12 8z" fill="#6959fa"/><path d="m24 19 12-8-6 23H20z" fill="#3528b2"/><path d="M2 25 14 13h10L36 2l-2 9-12 12H12L0 34z" fill="#8173ff"/><path d="M26 2h10l-9 11H16z" fill="#4236df"/><path d="M0 34h10l10-11H10z" fill="#4532e0"/></svg>`
}
function emblem(index){
 const figures=[
 Array.from({length:10},(_,j)=>`<ellipse cx="20" cy="12.6" rx="4.5" ry="9.2" transform="rotate(${36*j} 20 20)"/>`).join(''),
 Array.from({length:5},(_,j)=>`<path d="M${2.5+j*2} ${28-j*.2} 13 8Q16 2 19 8L32 31" transform="translate(${j*2} 0)"/>`).join(''),
 Array.from({length:6},(_,j)=>`<path d="M20 ${4+j*3.5} 36 ${11+j*3.5} 20 ${18+j*3.5} 4 ${11+j*3.5}z"/>`).join(''),
 Array.from({length:7},(_,j)=>`<rect x="8" y="8" width="24" height="24" rx="5" transform="rotate(${j*12} 20 20)"/>`).join('')
 ]
 return `<span class="emblem"><svg viewBox="0 0 40 40" aria-hidden="true" fill="none" stroke="currentColor" stroke-width="1.65" stroke-linejoin="round">${figures[index%figures.length]}</svg></span>`
}
const silk=(()=>{
 const line=(n,fn)=>Array.from({length:n},(_,j)=>fn(j/(n-1),j)).join('')
 const paths=(n,id,alpha,fn)=>`<g fill="none" stroke="url(#${id})" stroke-width="1.08" opacity="${alpha}">${line(n,(v,j)=>`<path d="${fn(v,j).replace(/\d+\.\d+/g,x=>(+x).toFixed(1))}"/>`)}</g>`
 const grad=(id,cols)=>`<linearGradient id="${id}">${cols.map((c,i)=>`<stop offset="${i/(cols.length-1)}" stop-color="${c}"/>`).join('')}</linearGradient>`
 const sky=line(96,(_,j)=>`<circle cx="${(137*j+23)%1120}" cy="${j*191%353}" r="${j%5===0?1.4:.65}" fill="#dbf9ff" opacity="${.13+j%7*.08}"/>`)
 return `<div class="weave"><svg class="silk" viewBox="0 0 1120 350" preserveAspectRatio="none" aria-hidden="true">
 <defs>
 ${grad('dawn',['#5031e0','#7056ff','#bc8aff','#7362ff','#4052fb','#67f5eb','#9887ff'])}
 ${grad('glass',['#4c51ff','#a69cff','#5ad2ff','#89f7ff','#5b60fd','#6864ff','#a981ff'])}
 ${grad('dusk',['#443ddb','#5a3aea','#967aff','#8eacff','#9a86ff','#7752ff'])}
 ${grad('edge',['#353e96','#8891ff','#72daff','#5ef2df','#aedafa'])}
 </defs>
 ${sky}
 ${paths(18,'dusk',.41,u=>`M170 ${380+192*u} C460 ${250-280*u} 520 ${456-172*u} 676 ${225-172*u} S900 ${-3+412*u} 1210 ${-42+148*u}`)}
 ${paths(39,'dawn',.69,u=>`M240 ${395+130*u} C450 ${402-140*u} 480 ${48+200*u} 666 ${204+76*u} S890 ${495-195*u} 1190 ${24-180*u}`)}
 ${paths(35,'glass',.78,u=>`M300 ${423-u*48} C500 ${214+344*u} 553 ${456-326*u} 730 ${172+62*u} S878 ${283+55*u} 1200 ${-76+279*u}`)}
 ${paths(18,'edge',.8,u=>`M285 ${373+92*u} C500 ${422-39*u} 631 ${268-194*u} 817 ${142+76*u} S1004 ${404-202*u} 1200 ${152-211*u}`)}
 ${paths(19,'dusk',.56,u=>`M430 ${444+70*u} C612 ${323-135*u} 718 ${236+159*u} 862 ${291-163*u} S1075 ${90+199*u} 1190 ${314-71*u}`)}
 </svg></div>`
})()
function ring(p,large=false){
 if(!p.total)return `<div class="knot none" title="${L('Yol haritası yok')}">${large?mascot('work'):logo()}</div>`
 const frac=p.done/p.total,percent=new Intl.NumberFormat(en?'en':'tr',{style:'percent'}).format(frac)
 const steps=`${p.done} / ${p.total} ${L('adım')}`,label=L('Yol haritası')+' · '+steps+' · '+percent
 const a=2*Math.PI*frac,x=(60+50*Math.sin(a)).toFixed(2),y=(60-50*Math.cos(a)).toFixed(2)
 const ticks=large?`<defs><linearGradient id="lit" x1="0" y1="0" x2=".9" y2=".8"><stop stop-color="#98ffeb"/><stop offset=".5" stop-color="#79e5ff"/><stop offset="1" stop-color="#b1acff"/></linearGradient></defs><circle cx="60" cy="60" r="57" stroke="#dae5ff" stroke-width="2.6" opacity=".6" pathLength="240" stroke-dasharray=".42 1.58"/><circle cx="60" cy="60" r="57" stroke="#ffffff" stroke-width="4" pathLength="240" stroke-dasharray=".55 19.45"/>`:''
 return `<div class="knot" role="img" aria-label="${label}" title="${label}"><svg viewBox="0 0 120 120" aria-hidden="true" fill="none" stroke-width="${large?4.5:8}">${ticks}<circle cx="60" cy="60" r="50" stroke="${large?'#ffffff27':'var(--track,#e5e3fc)'}"/>
 ${frac?`<circle class="arc" cx="60" cy="60" r="50" pathLength="100" stroke="${large?'url(#lit)':'var(--tone,#6057ec)'}" stroke-linecap="round" stroke-dasharray="${frac*100} 100" transform="rotate(-90 60 60)"/>${large?`<circle cx="${x}" cy="${y}" r="5" fill="#8effef" opacity=".22"/><circle cx="${x}" cy="${y}" r="2.8" fill="#fff" stroke="#9cfdf3" stroke-width="1"/>`:''}`:''}</svg>
 <strong>${percent}</strong><small>${steps}</small>${large?mascot(frac===1&&!p.warnings.length?'done':'work'):''}</div>`
}


Object.assign(icons,{
 switcher:'M3 4h18v16H3zM9 4v16m3-8h6m-3-3 3 3-3 3',
 down:'m6 9 6 6 6-6',
})
let wideDock=true
const folded=new Set()
let focusBack=null
const mobile=()=>matchMedia('(max-width:930px)').matches
const compact=()=>!wideDock&&!mobile()
const waves=`<svg class="navwave" viewBox="0 0 280 120" preserveAspectRatio="none" fill="none" aria-hidden="true"><defs><linearGradient id="nw"><stop stop-color="#7c73ff"/><stop offset=".4" stop-color="#9993fc"/><stop offset=".8" stop-color="#62ccff"/><stop offset="1" stop-color="#a3fffa"/></linearGradient></defs><g stroke="url(#nw)" stroke-width=".8">${Array.from({length:24},(_,k)=>`<path d="M-10 ${28+k*3.4} C60 ${4+k*3.8} 81 ${136-k*4.4} 158 ${72+k*1.55} S231 ${-14+k*4} 300 ${36+k*1.95}"/>`).join('')}</g></svg>`
function nav(){
 document.body.classList.toggle('slim',compact())
 dismissTip()
 const treeOpen=!compact() && projects.length>0
 const brand=`<div class="brand">${logo()}<span title="${esc(db.workspace)}">${esc(db.workspace)}</span></div>`
 const iconBtn=(cmd,ic,label,cls='aux')=>`<button ${cmd==='lock'?'id="stop"':''} data-act="${cmd}" aria-label="${label}" data-tip="${label}" class="${cls}">${I(ic)}</button>`
 const toggle=iconBtn('dock','switcher',wideDock?L('Şeridi daralt'):L('Şeridi genişlet'),'aux dock-toggle')
 $('mobile').innerHTML=`${brand}<div class="line">${iconBtn('menu','menu',L('Menü'),'square')}</div>`
 const group=(key,name,children)=>{
 const shut=folded.has(key)&&!compact()
 return `<section class="navset"><button class="groupLabel" data-act="fold:${key}" aria-expanded="${!shut}" aria-controls="set-${key}">${name}${I('down')}</button><div class="navlist" id="set-${key}" ${shut?'hidden':''}>${children}</div></section>`
 }
 const row=k=>{
 const active=tab===k && !(treeOpen&&k==='projects'&&selected>=0&&!folded.has('project')&&shortcuts.includes(selected))
 const num=k in counts?`<span class="count ${k==='pending'&&counts[k]?'notify':''}">${counts[k]}</span>`:''
 const label=titles[k]+(k in counts?' · '+counts[k]:'')
 return `<button data-act="go:${k}" data-tip="${label}" aria-label="${label}" class="navlink ${active?'on':''}" ${active?'aria-current="page"':''}>${I(sym[k]||k)}<b>${titles[k]}</b>${num}</button>`
 }
 const quick=(id)=>{
 const p=projects[id],name=esc(p.name),percent=p.total?new Intl.NumberFormat(en?'en':'tr',{style:'percent'}).format(p.done/p.total):'—'
 return `<button data-act="quick:${id}" title="${name} · ${percent}" class="quick tone${p.tone} ${selected===id?'on':''}" ${selected===id?'aria-current="page"':''}>${emblem(p.tone)}<b>${name}</b>${pin===id?I('pin'):''}<span class="pc">${percent}</span></button>`
 }
 const shortcuts=[...new Set([pin,selected,...recent])].filter(i=>i>=0).slice(0,3)
 const tree=treeOpen?`<div class="split-tree">${row('projects')}<button class="toggle-tree" data-act="fold:project" aria-expanded="${!folded.has('project')}" aria-controls="subtree" aria-label="${L('Son projeler')}">${I('down')}</button></div><div id="subtree" ${folded.has('project')?'hidden':''}>${shortcuts.map(quick).join('')}</div>`:row('projects')
 const lib=group('library',L('Kütüphane'),[...cats,'skills'].map(row).join(''))
 const manage=group('manage',L('Yönetim'),['agents','pending','archive','plan','settings'].map(row).join(''))
 const close=`<button id="closeNav" class="square" data-act="hide" aria-label="${L('Kapat')}">${I('close')}</button>`
 const switchLanguage=L('English'),logout=L('Oturumu kapat')
 const active=projects[pin<0?recent[0]:pin]
 const lead=!active?'':`<button class="jump" data-act="quick:${projects.indexOf(active)}" title="${esc(active.name)}">${waves}<span class="jump-meta">${I(pin<0?'events':'pin')} ${pin<0?L('Son proje'):L('Sabit proje')}</span><span class="jump-name"><b>${esc(active.name)}</b>${I('out')}</span></button>`
 qs('#nav').innerHTML=`<div class="navtop">${brand}${toggle}${close}</div>
 <nav aria-label="${L('Ana menü')}"><div class="navlist startset">${row('home')}${tree}${row('events')}</div>${lib}${manage}</nav>
 <div class="bottom">${compact()?'':lead}<div class="navfoot"><div class="state"><i></i><b>${L('Bu bilgisayar')}</b></div><div class="utilities"><button class="aux lang" id="lang" data-act="language" data-tip="${switchLanguage}" title="${switchLanguage}" aria-label="${switchLanguage}">${I('globe')}<span>${en?'TR':'EN'}</span></button>${iconBtn('lock','logout',logout)}</div></div></div>`
}
function dismissTip(){ qs('#navtip').hidden=true }
function labelTip(el){
 if(!el)return
 const label=el.dataset.tip
 if(!label||mobile()||!compact()&& !el.classList.contains('aux'))return
 const tip=qs('#navtip')
 tip.textContent=label
 tip.hidden=false
 const r=el.getBoundingClientRect(),box=qs('#nav').getBoundingClientRect()
 tip.style.left=Math.min(box.right+9,innerWidth-tip.offsetWidth-10)+'px'
 tip.style.top=Math.min(innerHeight-tip.offsetHeight-6,Math.max(5,r.top+(r.height-tip.offsetHeight)/2))+'px'
}
qs('#nav').addEventListener('pointerover',e=>{if(e.pointerType==='mouse')labelTip(e.target.closest('button'))})
qs('#nav').addEventListener('pointerout',dismissTip)
qs('#nav').addEventListener('focusin',e=>{if(e.target.matches(':focus-visible'))labelTip(e.target.closest('button'))})
qs('#nav').addEventListener('focusout',dismissTip)
qs('#nav').addEventListener('scroll',dismissTip)
function menuAction(a,v){
 if(a==='fold'){
 const y=qs('#nav').scrollTop
 if(folded.has(v))folded.delete(v);else folded.add(v)
 nav();qs('#nav').scrollTop=y
 qs('#nav [data-act="fold:'+v+'"]').focus({preventScroll:true})
 }else if(a==='dock'){
 wideDock=!wideDock;nav();qs('#nav').scrollTop=0;qs('.dock-toggle').focus({preventScroll:true})
 }
}


function hideMenu(){
 document.body.classList.remove('open');
 $('wrap').inert=false;
 if(focusBack)qs('[data-act="menu"]')?.focus({preventScroll:true});
 focusBack=null;
 dismissTip();
}
function universalSearch(){
 dialog(L('Her yerde ara'),`<input id="global" type="search" autocomplete="off" aria-label="${L('Her yerde ara')}" placeholder="${L('Proje, kayıt, beceri veya menü')}"><div id="results"></div>`);
 const field=$('global');
 field.oninput=()=>{
  const words=fold(field.value.trim()).split(/\s+/);
  const hit=(...fields)=>words.every(w=>fold(fields.join(' ')).includes(w));
  const results=[
   ...Object.entries(titles).filter(([,name])=>hit(name)).map(([k,name])=>row(name,L('Ana menü'),'go:'+k)),
   ...projects.filter(p=>hit(p.name,p.last,p.next)).map(p=>row(p.name,p.next||p.last,'open:'+p.id)),
   ...active.filter(r=>hit(r.baslik,r.not,r.kategori,r.url,r.referans,...r.etiketler)).map(rec),
   ...(db.inventory?.items||[]).flatMap((s,i)=>hit(s.name,s.owner,db.skillNotes?.[s.name]?.title)?[row(s.name,L('Beceriler'),'skill:'+i)]:[])
  ];
  $('results').innerHTML=results.join('')||L('Sonuç yok');
 };
 field.oninput();field.focus();
}
function setupDashboard(){
 if(demo){
  document.body.classList.add('demo');
  $('refresh').hidden=true;
  $('alert').insertAdjacentHTML('beforebegin',`<div class="demo-strip"><strong>${L('Örnek veriler · Salt okunur')}</strong>${btn(L('Örnekten çık'),'demo','btn')}</div>`);
 }
 window.addEventListener('hashchange',()=>{if((window.location.hash==='#demo')!==demo)window.location.reload()});
 $('findAll').insertAdjacentHTML('afterbegin',I('search'));
 $('add').insertAdjacentHTML('afterbegin',I('plus'));
 document.addEventListener('keydown',e=>{
  if($('dialog')?.open||!db)return;
  if(e.key==='Escape')hideMenu();
  if(e.key==='/'&&!e.ctrlKey&&!e.metaKey&&!e.altKey&&!e.target.matches('input,textarea,select,[contenteditable]')){
   e.preventDefault();hideMenu();universalSearch();
  }
  if(e.key==='Tab'&&document.body.classList.contains('open')){
   const list=[...$('nav').querySelectorAll('button')].filter(b=>b.offsetWidth);
   const first=list[0],last=list[list.length-1];
   if(e.shiftKey&&document.activeElement===first){last.focus();e.preventDefault()}
   if(!e.shiftKey&&document.activeElement===last){first.focus();e.preventDefault()}
  }
 });
 matchMedia('(max-width:930px)').addEventListener('change',()=>{if(db){hideMenu();nav()}});
 const motion=matchMedia('(prefers-reduced-motion:no-preference) and (pointer:fine)');
 document.addEventListener('pointermove',e=>{
  const hero=e.target.closest('.hero');
  if(!hero||!motion.matches)return;
  const b=hero.getBoundingClientRect();
  hero.style.setProperty('--mx',((e.clientX-b.left)/b.width-.5)*20+'px');
  hero.style.setProperty('--my',((e.clientY-b.top)/b.height-.5)*16+'px');
 });
}

document.addEventListener('click',e=>{const b=e.target.closest('[data-act]');if(b)act(b.dataset.act).catch(error)});
$('refresh').onclick=()=>load().catch(error);
$('query').oninput=$('category').onchange=render;
$('close').onclick=()=>$('dialog').close();$('add').onclick=()=>editor();

// Fixed page texts in desk.html
setupDashboard();
document.documentElement.lang=lang;
for(const el of document.querySelectorAll('[data-l]')){
 for(const name of el.dataset.l.split(' '))if(name==='text')el.textContent=L(el.textContent);else el.setAttribute(name,L(el.getAttribute(name)));
}
load().catch(error);
