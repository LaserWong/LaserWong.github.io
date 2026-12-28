'use strict';
(() => {
const api='https://laserwong-chat.greation32.chatgpt.site/api/';
// The session lives in this page's closure, never in a URL or browser storage.
let session=null;
function reset(){
  if(!session)return;
  session=null;
  document.body.hidden=true;
  location.reload();
}
addEventListener('pagehide',()=>{
  if(session){session=null;document.body.hidden=true}
});
addEventListener('pageshow',e=>{if(e.persisted)location.reload()});
async function request(route, payload, signal) {
  const headers={};
  if(route!=='unlock'){
    if(!session)throw Error('Locked');
    headers['X-Chat-Session']=session;
  }
  if(payload)headers['Content-Type']='application/json';
  const response=await fetch(api+route,{
    method:payload?'POST':'GET',
    headers,body:payload?JSON.stringify(payload):undefined,signal,
    cache:'no-store',credentials:'omit',redirect:'error',referrerPolicy:'no-referrer'
  });
  if(route!=='unlock' && response.status===401){
    reset();
    throw Error('Locked');
  }
  return response;
}

const entry=document.getElementById('entry'), show=document.getElementById('reveal'), login=document.getElementById('unlock'), statusEl=document.getElementById('status');
show.onclick=()=>{
  const visible=entry.type==='password';entry.type=visible?'text':'password';
  show.setAttribute('aria-label',visible?'隐藏密码':'显示密码');show.setAttribute('aria-pressed',visible?'true':'false');entry.focus();
};
login.onsubmit=async e=>{
  e.preventDefault();
  const button=login.querySelector('[type=submit]');
  if(button.disabled)return;
  button.disabled=true;
  statusEl.textContent='';
  try{
    const r=await request('unlock',{password:entry.value});
    const data=await r.json();
    if(r.ok && data.ok && typeof data.session==='string' && data.session){
      entry.value='';
      session=data.session;
    }else{
      statusEl.textContent=data.error||'暂时无法进入，请刷新页面。';
    }
  }catch{statusEl.textContent='连接失败，请稍后重试。'}
  if(!session){
    button.disabled=false;
    entry.select();
    return;
  }
  document.getElementById('gateStyle').disabled=true;
  document.getElementById('chatStyle').media='all';
  const template=document.getElementById('chatTemplate');
  document.body.replaceChildren(template.content.cloneNode(true));
  startChat();
};

// Only read preferences and conversation history after an authenticated unlock.
function startChat(){
const $ = s => document.querySelector(s);
const el = (type, cls, value) => {
  const n = document.createElement(type);
  if (cls) n.className = cls;
  if (value !== undefined) n.textContent = value;
  return n;
};
const shapes = {
  logout:'M10 4H4v16h6m-1-8h12m-5-5 5 5-5 5',
  panel:'M4 3.5h16q1.5 0 1.5 1.5v14q0 1.5-1.5 1.5H4q-1.5 0-1.5-1.5V5Q2.5 3.5 4 3.5ZM9 4v16',
  plus:'M12 4v16M4 12h16',search:'M17.5 10.5a7 7 0 1 1-14 0 7 7 0 1 1 14 0ZM16 16l5 5',
  home:'M3.5 10 12 3l8.5 7v10H15v-6H9v6H3.5Z',
  lock:'M5 10h14v11H5z M8 10V7a4 4 0 1 1 8 0v3 M12 14v3',
  edit:'M14 5H5a2 2 0 0 0-2 2v12a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2v-8M16 4l4 4M9 15l1-4 9-9 3 3-9 9Z',
  moon:'M20.8 14.3A9 9 0 0 1 9.7 3.2 9 9 0 1 0 20.8 14.3Z',
  sun:'M16 12a4 4 0 1 1-8 0 4 4 0 1 1 8 0M12 2v2m0 16v2M2 12h2m16 0h2M5 5l1.4 1.4m11.2 11.2L19 19M5 19l1.4-1.4M17.6 6.4 19 5',
  layers:'m12 3 10 5-10 5L2 8zM2 12l10 5 10-5M2 16l10 5 10-5',
  chevron:'m5 9 7 7 7-7',send:'M3 4 22 12 3 20l3-8Z M6 12h8',
  stop:'M6 6h12v12H6z',book:'M12 6c-3-2-6-2-10-1v14c4-1 7-1 10 1 3-2 6-2 10-1V5c-4-1-7-1-10 1Zm0 0v14',
  sigma:'M19 7V4H5l8 8-8 8h14v-3', code:'m7 7-5 5 5 5M17 7l5 5-5 5M14 4l-4 16',
  pen:'M3 21l4-9L17 3l4 4-9 10-9 4Zm11-15 4 4M3 21l6-6m4 6h8',
  info:'M21 12a9 9 0 1 1-18 0 9 9 0 0 1 18 0ZM12 11v5m0-9v.5',
  delete:'M3 6h18M9 6V3h6v3M6 6l1 15h10l1-15m-8 4v7m4-7v7',
  copy:'M9 9h12v12H9zM5 15H3V3h12v2', retry:'M3 5v6h6M3 11a9 9 0 1 1 2 7',
  check:'m4 13 5 5 11-12'
};
function icon(name) {
  const ns='http://www.w3.org/2000/svg', svg=document.createElementNS(ns,'svg'), p=document.createElementNS(ns,'path');
  for (const [k,v] of Object.entries({width:18,height:18,viewBox:'0 0 24 24',stroke:'currentColor',fill:name==='stop'?'currentColor':'none','stroke-width':'1.75','stroke-linecap':'round','stroke-linejoin':'round','aria-hidden':'true'})) svg.setAttribute(k,v);
  p.setAttribute('d',shapes[name]); svg.append(p); return svg;
}
document.querySelectorAll('[data-icon]').forEach(n=>n.prepend(icon(n.dataset.icon)));
function button(name, label, action) {
  const b=el('button','icon'); b.type='button'; b.title=label; b.setAttribute('aria-label',label); b.append(icon(name)); b.onclick=action; return b;
}
function artwork() {
  const svg=$('#figure'), ns=svg.namespaceURI;
  for(let i=0;i<26;i++) {
    const t=i/25, ellipse=document.createElementNS(ns,'ellipse');
    const attrs={cx:62+72*t,cy:52,rx:22+14*Math.sin(Math.PI*t),ry:46,transform:'rotate('+(-55+110*t)+' '+(62+72*t)+' 52)',fill:'none',stroke:'currentColor','stroke-width':1.15,opacity:.38+.48*t};
    for(const [k,v] of Object.entries(attrs)) ellipse.setAttribute(k,v);
    svg.append(ellipse);
  }
  const dot=document.createElementNS(ns,'circle');
  for(const [k,v] of Object.entries({cx:148,cy:20,r:5.8,fill:'var(--dot)',stroke:'var(--paper)','stroke-width':1.6})) dot.setAttribute(k,v);
  svg.append(dot);
}
artwork();
const pane=$('#frame'), mobile=matchMedia('(max-width: 800px)'), promptBox=$('#prompt'), send=$('#send'), scroller=$('#scroll'), menu=$('#models'), choice=$('#choice');
const pref = key=>{try{return localStorage.getItem('xw.'+key)}catch{return null}};
function save(key,value){try{localStorage.setItem('xw.'+key,value)}catch{toast('本地存储已满或不可用，内容仅在此页保留')}}
let timer;
function toast(msg){clearTimeout(timer);$('#toast').hidden=false;$('#toast').textContent=msg;timer=setTimeout(()=>$('#toast').hidden=true,3000)}
function dialog(title,body,confirm){
  $('#heading').textContent=title; $('#body').textContent=body; $('#cancel').hidden=!confirm;
  $('#ok').textContent=confirm?'删除':'知道了';
  $('#ok').onclick=()=>{$('#dialog').close();confirm?.()};
  $('#cancel').onclick=()=>$('#dialog').close(); $('#dialog').showModal();
}
$('#privacy').onclick=()=>dialog('密码访问','输入密码后可使用本站，API 费用由站长承担。刷新页面或锁定后需要重新输入密码。对话记录保存在当前浏览器中，同一域名下的页面也可读取。锁定后记录仍然保留。每次发送时，网站会将本次问题和最近最多 10 轮问答提交给 OpenAI。共用设备上请在离开前删除本地记录。');
$('#logout').onclick=async()=>{
  active?.abort();
  document.body.hidden=true;
  // Clear this tab even if the server cannot acknowledge the lock.
  const timeout=setTimeout(reset,5000);
  try{await request('lock',{})}catch{}finally{clearTimeout(timeout);reset()}
};
function theme(dark){document.documentElement.classList.toggle('dark',dark);$('#theme').replaceChildren(icon(dark?'sun':'moon'))}
theme(pref('theme')?pref('theme')==='dark':matchMedia('(prefers-color-scheme: dark)').matches);
$('#theme').onclick=()=>{const dark=!document.documentElement.classList.contains('dark');theme(dark);save('theme',dark?'dark':'light')};
function setSide(open){pane.classList.toggle('closed',!open); $('main').inert=open&&mobile.matches;closeMenu()}
setSide(!mobile.matches);
mobile.onchange=()=>setSide(!mobile.matches);
$('#hide').onclick=$('#shade').onclick=()=>setSide(false);
$('#show').onclick=()=>setSide(true);
let models=[], chosen=pref('model'), ready=false, active=null, chats=[], current=null;
try{const saved=JSON.parse(pref('history'));if(Array.isArray(saved)) chats=saved.filter(c=>typeof c.id==='string'&&Array.isArray(c.turns)&&c.turns.length&&c.turns.every(t=>typeof t.q==='string'&&typeof t.a==='string'))}catch{}
function closeMenu(){menu.hidden=true;choice.setAttribute('aria-expanded','false')}
function setModel(id) {
  closeMenu();
  const found=models.find(m=>m.id===id)||models[0];
  chosen=found?.id; $('#model').textContent=found?.name||'选择模型';
  choice.disabled=!found||!!active;
  menu.replaceChildren();
  models.forEach(m=>{
    const row=el('button'), name=el('div','',m.name);row.type='button';
    row.setAttribute('role','menuitemradio');row.setAttribute('aria-checked',m.id===chosen);
    name.append(el('small','',m.description));row.append(name);
    if(m.id===chosen)row.append(icon('check'));
    row.onclick=()=>{setModel(m.id);save('model',m.id);promptBox.focus()};
    menu.append(row);
  });
}
function openMenu(){
  const box=choice.getBoundingClientRect(), above=box.top, below=innerHeight-box.bottom;
  menu.hidden=false;choice.setAttribute('aria-expanded','true');
  Object.assign(menu.style,{left:Math.max(8,Math.min(box.left,innerWidth-menu.offsetWidth-10))+'px',maxHeight:(Math.max(above,below)-20)+'px',bottom:above>below?(innerHeight-box.top+7)+'px':'auto',top:below>=above?(box.bottom+7)+'px':'auto'});
  menu.querySelector('[aria-checked=true]')?.focus({preventScroll:true});
}
choice.onclick=()=>menu.hidden?openMenu():closeMenu();
menu.onkeydown=e=>{if(['ArrowUp','ArrowDown'].includes(e.key)){e.preventDefault();const pos=[...menu.children].indexOf(document.activeElement);menu.children[(pos+(e.key==='ArrowUp'?-1:1)+models.length)%models.length]?.focus()}};
document.addEventListener('pointerdown',e=>{if(!$('#picker').contains(e.target)) closeMenu()});
$('#picker').addEventListener('focusout',e=>{if(e.relatedTarget&&!$('#picker').contains(e.relatedTarget))closeMenu()});
addEventListener('resize',closeMenu);
async function refresh(){
  $('#check').disabled=true;choice.disabled=true;
  let issue='';
  try{
    const r=await request('models'), data=await r.json();
    if(!r.ok||!Array.isArray(data.models))throw Error();
    models=data.models;setModel(chosen);
    issue=!data.configured?'对话服务尚未配置，请联系站长。':data.error||'';
    ready=!issue&&!!models.length;
  }catch{ready=false;issue='无法获取模型列表，请稍后重新检查。'}
  $('#notice').textContent=issue;
  $('#config').hidden=!issue;$('#check').disabled=false;adjust();
}
$('#check').onclick=refresh;
function adjust(){
  promptBox.rows=current?1:2;
  promptBox.style.height='auto';promptBox.style.height=promptBox.scrollHeight+'px';
  send.disabled=!active&&(!ready||!promptBox.value.trim());
  $('#length').textContent=promptBox.value.length>=10500?promptBox.value.length+'/12000':'';
}
promptBox.oninput=adjust;
document.querySelectorAll('#prompts button').forEach(b=>b.onclick=()=>{promptBox.value=b.dataset.prefix+'\n\n'+promptBox.value;adjust();promptBox.focus();promptBox.setSelectionRange(promptBox.value.length,promptBox.value.length)});
promptBox.onkeydown=e=>{if(e.key==='Enter'&&!e.isComposing&&!e.shiftKey&&(!matchMedia('(pointer:coarse)').matches||e.ctrlKey||e.metaKey)){e.preventDefault();if(!active&&!send.disabled)$('#composer').requestSubmit()}};
const md=window.markdownit({html:false,breaks:true,linkify:false,typographer:false}).disable('image');
md.validateLink=url=>/^https?:\/\//i.test(url);
// Parse math before Markdown escapes backslashes or converts underscores to emphasis.
md.inline.ruler.before('escape','math',(state,silent)=>{
  const from=state.pos, src=state.src;
  if(src[from]!=='$'&&src[from]!=='\\')return false;
  const begin=src.slice(from,from+2);
  const left=['\\(','\\[','$$'].includes(begin)?begin:src[from]==='$'?'$':null;
  if(!left)return false;
  const right=left==='\\('?'\\)':left==='\\['?'\\]':left;
  const start=from+left.length;
  if(left==='$'&&/\s/.test(src[start]))return false;
  let end=src.indexOf(right,start);
  while(end!==-1&&src[end-1]==='\\')end=src.indexOf(right,end+right.length);
  if(end<=start||end+right.length>state.posMax||(left==='$'&&/\s/.test(src[end-1])))return false;
  if(!silent){
    const token=state.push('math','span',0);
    token.content=src.slice(start,end);token.blockMath=left==='$$'||left==='\\[';
  }
  state.pos=end+right.length;return true;
});
md.renderer.rules.math=(tokens,i)=>{
  const t=tokens[i];
  return '<span class="tex" data-block="'+(t.blockMath?'1':'0')+'">'+md.utils.escapeHtml(t.content)+'</span>';
};
function render(node,str) {
  try{
    node.innerHTML=md.render(str);
    node.querySelectorAll('a').forEach(a=>{a.rel='noreferrer noopener';a.target='_blank'});
    if(window.temml)node.querySelectorAll('.tex').forEach(n=>{
      const source=n.textContent;
      if(source.length>8000)return;
      try{temml.render(source,n,{displayMode:n.dataset.block==='1',trust:false,throwOnError:true,maxExpand:300,maxSize:[20,50]})}catch{n.textContent=source}
    });
  }catch{node.textContent=str}
}
function persist(){save('history',JSON.stringify(chats))}
function title(c){return c?.turns[0]?.q.replace(/\s+/g,' ').slice(0,52)||'新对话'}
function drawSide(){
  const list=$('#history'), term=$('#search').value.trim().toLowerCase();
  list.replaceChildren();
  for(const c of chats){
    if(term&&!c.turns.some(t=>(t.q+' '+t.a).toLowerCase().includes(term)))continue;
    const line=el('div','past'+(c===current?' active':'')), open=el('button','',title(c));
    open.title=title(c);open.onclick=()=>switchTo(c);
    const del=button('delete','删除对话',()=>{
      if(active)return toast('请先停止生成');
      dialog('删除对话？','将从当前浏览器删除「'+title(c)+'」的全部消息。',()=>{
        chats=chats.filter(x=>x!==c);persist();if(c===current)switchTo(null);else drawSide();
      });
    });
    line.append(open,del);list.append(line);
  }
  if(!list.childElementCount)list.append(el('div','empty',term?'没有匹配的对话':'暂无对话'));
}
function bottom(){scroller.scrollTop=scroller.scrollHeight}
function view(){
  $('main').classList.toggle('talk',!!current);$('#title').textContent=title(current);document.title=title(current)+' · XW Chat';
  $('#log').replaceChildren();current?.turns.forEach((t,i)=>drawTurn(t,i));drawSide();adjust();bottom();
}
function switchTo(c){
  if(active)return toast('请先停止生成');
  if(mobile.matches)setSide(false);
  closeMenu();promptBox.value='';current=c;$('#search').value='';
  const prev=c?.turns.at(-1)?.model;if(models.some(m=>m.id===prev))setModel(prev);
  view();if(!mobile.matches)promptBox.focus();
}
$('#search').oninput=drawSide;
$('#new').onclick=$('#newsmall').onclick=()=>switchTo(null);
document.addEventListener('keydown',e=>{
  if($('#dialog').open)return;
  if((e.ctrlKey||e.metaKey)&&e.key.toLowerCase()==='k'){e.preventDefault();switchTo(null)}
  if(e.key==='Escape'){if(!menu.hidden){closeMenu();choice.focus()}else if(mobile.matches&&!pane.classList.contains('closed'))setSide(false);else active?.abort()}
});
async function copyText(s){
  try{await navigator.clipboard.writeText(s);toast('已复制')}catch{toast('复制失败，请选中文字手动复制')}
}
function drawTurn(t,i) {
  const block=el('section','turn'), tag=el('div','by'), img=el('img'), body=el('div','answer'), tools=el('div','tools');
  img.src='./icon.svg';img.width=24;img.height=24;img.alt='';tag.append(img,el('span','',t.name));
  block.append(el('div','query',t.q),tag,body);
  if(t.a){render(body,t.a);tools.append(button('copy','复制回答',()=>copyText(t.a)))}
  if(t.error)block.append(el('div','error',t.error));
  if(!active){
    if(i===current.turns.length-1)tools.append(button('retry','重新生成',()=>{if(ready&&!active)ask(t.q,true);else toast('请先检查连接状态')}));
    tools.append(button('edit','将问题放回输入框',()=>{promptBox.value=t.q;adjust();promptBox.focus()}));
  }
  block.append(tools);$('#log').append(block);
  return body;
}
function context(turns,q){
  const items=[{role:'user',content:q}];let used=q.length;
  for(const t of turns.slice().reverse()){
    if(!t.a||t.error)continue;
    if(items.length>=21||used+t.q.length+t.a.length>60000)break;
    items.unshift({role:'user',content:t.q},{role:'assistant',content:t.a});
    used+=t.q.length+t.a.length;
  }
  return items;
}
async function stream(response,delta) {
  if(!response.ok){
    const detail=await response.json().catch(()=>null);
    return detail?.error||'暂时无法获取回答，请稍后重试。';
  }
  if(!response.body||!response.headers.get('content-type')?.includes('application/x-ndjson'))return '本次访问已过期，请刷新页面并重新输入密码。';
  const reader=response.body.pipeThrough(new TextDecoderStream()).getReader();
  let rest='';
  try{
    while(true){
      const {value,done}=await reader.read();
      if(done)break;
      const lines=(rest+value).split('\n');rest=lines.pop();
      for(const line of lines){
        if(!line)continue;
        const event=JSON.parse(line);
        if(event.error)return event.error;
        if(event.delta)delta(event.delta);
        if(event.done)return '';
      }
    }
    return '回答中断，请重新生成。';
  }finally{await reader.cancel().catch(()=>{})}
}
function busy(value){
  send.replaceChildren(icon(value?'stop':'send'));
  send.title=value?'停止生成':'发送';send.setAttribute('aria-label',send.title);
  choice.disabled=value;promptBox.required=!value;adjust();
}
async function ask(q,retry=false){
  const model=models.find(m=>m.id===chosen);
  if(!q||!ready||!model||active)return;
  if(!current)current={id:crypto.randomUUID(),turns:[]};
  const c=current;
  chats=[c,...chats.filter(x=>x!==c)];
  const previous=retry?c.turns.pop():null;
  const messages=context(c.turns,q), turn={q,a:'',model:model.id,name:model.name};
  if(!retry)promptBox.value='';
  $('#search').value='';closeMenu();active=new AbortController();busy(true);
  c.turns.push(turn);
  view();
  const answer=$('#log .turn:last-child .answer');
  answer.textContent='正在思考';answer.classList.add('pending');
  bottom();let last=0;
  try{
    const res=await request('chat',{model:model.id,messages},active.signal);
    turn.error=await stream(res,text=>{
      turn.a+=text;
      if(last&&performance.now()-last<85)return;
      last=performance.now();
      const follow=scroller.scrollHeight-scroller.scrollTop-scroller.clientHeight<110;
      answer.classList.remove('pending');render(answer,turn.a);if(follow)bottom();
    });
  }catch{turn.error=active.signal.aborted?'已停止生成。':'连接中断，请检查网络后重试。'}
  finally{
    const oldScroll=scroller.scrollTop, follow=scroller.scrollHeight-oldScroll-scroller.clientHeight<110;
    if(previous?.a&&turn.error){c.turns[c.turns.length-1]=previous;toast(turn.error+' 已保留原回答。')}
    active=null;busy(false);persist();view();if(!follow)scroller.scrollTop=oldScroll;
    if(!mobile.matches)promptBox.focus({preventScroll:true});
  }
}
$('#composer').onsubmit=e=>{e.preventDefault();if(active){active.abort();return}ask(promptBox.value.trim())};
view();refresh();
}
})();
