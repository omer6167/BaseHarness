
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
const card=(t,body)=>`<section class="card"><h2>${esc(t)}</h2>${body||'<p class="muted">'+L('Henüz kayıt yok.')+'</p>'}</section>`;
const row=(t,sub,action,badge='')=>`<button type="button" class="row" data-act="${esc(action)}"><div>${esc(t)}<small>${esc(sub)}</small></div>${badge?`<em>${esc(badge)}</em>`:''}<strong>›</strong></button>`;
const rec=r=>row(r.baslik,r.kategori+' · '+(r.koken?L('Ajan tarafından kaydedildi'):areas[r.alan]),'record:'+db.rows.indexOf(r),r.pending?L('Bekliyor'):types[r.kaynakTuru]||kinds[r.tur]||'');
const options=(obj,val)=>Object.entries(obj).map(([k,v])=>`<option value="${esc(k)}" ${val===k?'selected':''}>${esc(v)}</option>`).join('');
async function api(route,data={}){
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
 db=await api('read');
 $('workspace').textContent=db.workspace;
 document.title=db.workspace+' · '+L('Çalışma alanım');
 active=db.rows.filter(r=>!r.pending&&r.durum!=='archived');
 counts={...Object.fromEntries(Object.keys(areas).map(k=>[k,active.filter(r=>r.alan===k).length])),
 skills:(o=>o.center.length+o.local.length)(ownSkills()),projects:db.projects.length,pending:db.rows.filter(r=>r.pending).length,archive:db.rows.filter(r=>r.durum==='archived'&&!r.pending).length};
 $('date').textContent=new Date().toLocaleDateString(locale,{weekday:'long',day:'numeric',month:'long',year:'numeric'});
 $('alert').textContent=db.errors.map(S).join(' ');
 const cat=$('category'), prev=cat.value;
 cat.innerHTML='<option value="">'+L('Tüm kategoriler')+'</option>'+[...new Set(db.rows.map(r=>r.kategori))].sort().map(c=>`<option>${esc(c)}</option>`).join('');
 cat.value=prev; if(cat.selectedIndex===-1)cat.value='';
 render();
}
function go(k){tab=k;
 if(k==='skills'){allSkills=false;skillFilter='all';skillGroup='';skillText=''}
 if(window.location)window.history.replaceState(null,'',k==='skills'?'#skills':'/');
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
const progress=b=>b.total?`<div class="progress"><meter min="0" max="${b.total}" value="${b.done}"></meter><small>${L('Yol haritası')} ${b.done} / ${b.total}</small></div>`:'';
let found=null;
function projectsScreen(){
 const cards=db.projects.map((p,i)=>{
  const b=p.brief||{now:[],total:0};
  const docs=Object.keys(docNames).filter(k=>p.docs[k]).map(k=>btn(docNames[k],`doc:${i}:${k}`)).join('');
  return `<section class="card project"><div class="split"><h2>${esc(p.name)}</h2><span class="pill">${p.warnings.length?L('Kontrol et'):L('Bağlı')}</span></div>
  <small>${b.updated?L('Durum')+' '+date(b.updated):L('Durum belgesi yok')}${p.head?' · '+esc(p.head):''}</small>
  ${b.now.map(l=>`<p class="task"><i>•</i><span>${inline(l)}</span></p>`).join('')||'<p class="muted">'+L('Durum belgesinde madde yok.')+'</p>'}
  ${progress(b)}<div class="actions">${docs}${btn(L('Son kayıt'),'project:'+i)}</div></section>`;
 }).join('');
 const list=found===null?btn(L('Projelerimi bul'),'find','primary'):found.map((c,i)=>row(c.name,c.docs.join(', ')||L('Henüz durum belgesi yok'),'link:'+i,L('Bağla'))).join('')||'<p class="muted">'+L('Yakındaki klasörlerde yeni bir Git projesi bulunamadı.')+'</p>';
 return `<div class="projects">${cards}</div>`+card(L('Yeni proje bağla'),'<p class="muted">'+L('Bağlı projelerinin yanındaki klasörlere bakar. Bağlamadan önce ne ekleneceğini gösterir.')+'</p>'+list+
 `<div class="search"><input id="folder" aria-label="${L('Proje klasörü')}" placeholder="${L('Başka bir yerdeyse klasör yolunu yapıştır')}">${btn(L('Bak'),'link:folder')}</div>`);
}
let linking=null;
async function preview(path){
 linking=await api('link',{path});
 const docs=Object.entries(linking.docs).map(([k,v])=>`<p class="task ok"><i>✓</i><span>${esc(docNames[k])} · ${esc(v)}</span></p>`).join('')||'<p>'+L('Tanınan belge yok. Proje yine de bağlanabilir.')+'</p>';
 dialog(L('{name} bağlansın mı?',{name:linking.name}),`<p class="location">${esc(linking.path)}</p>${linking.fixed?'':`<label>${L('Projenin adı')}<input id="linkname" maxlength="100" value="${esc(linking.name)}"></label>`}
 <h3>${L('Bulunan belgeler')}</h3>${docs}<h3>${L('Eklenecekler')}</h3><p>${linking.fixed?L('Proje tanımı zaten var.'):L('.harness klasörü.')} ${linking.hooks.length?L('Mevcut ajan ayarların korunur, oturum bağlantısı kurulmaz.'):L('Claude ve Codex için yerel oturum bağlantısı.')}</p>
 <p class="muted">${L('Mevcut dosyaların değişmez. Commit veya push yapılmaz.')}</p>`,btn(L('Vazgeç'),'close')+btn(L('Bağla'),'connect','primary'));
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
 $('add').hidden=['skills','agents','plan','settings'].includes(tab);
 $('nav').innerHTML=Object.entries(titles).map(([k,t])=>(k==='instructions'?'<small>'+L('Kütüphane')+'</small>':k==='projects'?'<small>'+L('Yönetim')+'</small>':'')+`<button data-act="go:${k}" class="${k===tab?'on':''}">${t} ${k in counts?`<span>${counts[k]}</span>`:''}</button>`).join('');
 $('heading').textContent=titles[tab];
 const cat=$('category').value,q=fold($('query').value.trim());
 $('query').parentElement.hidden=!(tab in areas||['home','pending','archive'].includes(tab));
 let html='';
 if(tab==='home'&&!q&&!cat){
 const subtitle={instructions:L('Çalışma kuralları'),memory:L('Tercih ve deneyim'),resources:L('Başvuru noktaları'),skills:L('Ortak merkezde')};
 const groups=new Map();
 for(const r of active)groups.set(r.kategori,(groups.get(r.kategori)||0)+1);
 html='<div class="tiles">'+Object.entries(subtitle).map(([k,s])=>`<button data-act="go:${k}"><span>${titles[k]} <span>↗</span></span><b>${counts[k]}</b><small>${s}</small></button>`).join('')+'</div>';
 html+=card(L('Projelerim'),db.projects.map((p,i)=>`<button type="button" class="row" data-act="go:projects"><div>${esc(p.name)}<small>${inline(p.brief?.now[0]||p.latest||L('Durum bilgisi yok'))}</small></div>${progress(p.brief||{total:0})}<strong>›</strong></button>`).join('')||row(L('Proje bağla'),L('Henüz bağlı proje yok'),'go:projects'));
 html+='<div class="grid">'+card(L('Son kayıtlar'),active.slice(0,5).map(rec).join(''))+'<div>'+card(L('Konular'),[...groups].sort((a,b)=>b[1]-a[1]).map(([k,n])=>`<button class="row" data-act="cat:${esc(k)}"><div>${esc(k)}</div><meter min="0" max="${active.length}" value="${n}"></meter>${n}</button>`).join(''))+'</div></div>';
 html+='<div class="grid">'+card(L('Son işlemler'),db.events.slice(0,3).map(eventRow).join('')+row(L('Etkinliği aç'),db.activity?L('Cihazda işlem kaydı açık'):L('İşlem kaydı kapalı'),'go:events'))+card(L('Çalışma alanım'),row(L('Yol haritam'),L('İlk kullanım ve sonraki denemeler'),'go:plan')+row(L('Kişisel öğrenme'),db.learning?L('Açık · İzinli ajan kaydı'):L('Kapalı'),'go:settings')+row(L('Projeler'),L('{n} bağlı proje',{n:counts.projects}),'go:projects'))+'</div>';
 }else if(tab==='events'){
 html=card(L('Harness işlem geçmişi'),'<p class="muted">'+L('Son 80 işlem. Sonuçlarda dönen ilk 10 kayıt gösterilir. Bu liste ajanın hangi bilgiyi kullandığını kanıtlamaz. Arama metni saklanmaz.')+'</p>'+db.events.map(eventRow).join(''));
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
 html=card(L('Bu kişisel alan'),row(L('Yerel ajan taraması'),L('Codex ve Claude becerilerini tara, varsa başlangıç yönergelerini karşılaştır.'),'setting:localInventory',db.localInventory?L('Açık'):L('Kapalı'))+row(L('Kişisel öğrenme'),L('Ajanın genel yazılım tercihi ve deneyimi kaydetmesine izin ver.'),'setting:learning',db.learning?L('Açık'):L('Kapalı'))+row(L('Yerel etkinlik geçmişi'),L('İşlem türü, zaman, sayı ve kayıt kimlikleri. Kapatmak yeni kayıtları durdurur.'),'setting:activity',db.activity?L('Açık'):L('Kapalı'))+'<p>'+L('Müşteri bilgilerini, sırları veya konuşma dökümlerini eklemeyin. Bu ayarlar başka bir uygulamanın dosya erişimini engellemez.')+'</p>');
 }else{
 const list=(tab==='pending'?db.rows.filter(r=>r.pending):tab==='archive'?db.rows.filter(r=>!r.pending&&r.durum==='archived'):active).filter(r=>(!(tab in areas)||r.alan===tab)&&(!cat||r.kategori===cat)&&q.split(/\s+/).every(w=>fold([r.baslik,r.not,r.kategori,r.url,r.referans,...r.etiketler].join(' ')).includes(w)));
 html=card((cat||titles[tab])+' · '+list.length,list.map(rec).join(''));
 }
 $('page').innerHTML=html;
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
 r.pending?btn(L('Reddet'),'reject:'+i,'danger')+btn(L('Onayla'),'approve:'+i,'primary'):arch?btn(L('Kalıcı sil'),'delete:'+i,'danger')+btn(L('Geri al'),'restore:'+i,'primary'):btn(L('Arşivle'),'archive:'+i)+btn(L('Düzenle'),'edit:'+i,'primary'));
}
let editing=null;
function editor(i=null){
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
 if(op==='language'){await api('change',{action:'settings',key:'language',value:lang==='en'?'tr':'en'});window.location.reload();return}
 if(op==='close')$('dialog').close();
 if(op==='go')go(id);
 if(op==='cat'){$('category').value=id;render()}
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
 if(op==='find'){found=(await api('candidates')).items;render()}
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
document.addEventListener('click',e=>{const b=e.target.closest('[data-act]');if(b)act(b.dataset.act).catch(error)});
$('refresh').onclick=()=>load().catch(error);
$('query').oninput=$('category').onchange=render;
$('close').onclick=()=>$('dialog').close();$('add').onclick=()=>editor();
$('stop').onclick=async()=>{if(confirm(L('Yerel Dashboard kapatılsın mı?')))try{await api('stop');db=null;document.body.textContent=L('Oturum kapandı. Yeniden açmak için Panel.cmd dosyasını çalıştırın.')}catch(e){error(e)}};
// Fixed page texts in desk.html
document.documentElement.lang=lang;
for(const el of document.querySelectorAll('[data-l]')){
 for(const name of el.dataset.l.split(' '))if(name==='text')el.textContent=L(el.textContent);else el.setAttribute(name,L(el.getAttribute(name)));
}
load().catch(error);
