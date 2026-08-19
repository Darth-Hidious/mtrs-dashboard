import { builtinViews, renderDeclarative } from '/web/builtin_views.js';

const state={views:[],active:null,cleanup:null};
const root=document.querySelector('#view-root');
const nav=document.querySelector('#plugin-nav');
const title=document.querySelector('#page-title');
const subtitle=document.querySelector('#page-subtitle');
const toastEl=document.querySelector('#toast');

export const api=async(path,options={})=>{
  const response=await fetch(path,{headers:{'Content-Type':'application/json',...(options.headers||{})},...options});
  if(!response.ok){let message=await response.text();try{message=JSON.parse(message).detail||message}catch{}throw new Error(message)}
  const type=response.headers.get('content-type')||'';
  return type.includes('json')?response.json():response.text();
};
const escapeHtml=(value)=>String(value??'').replace(/[&<>"']/g,char=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[char]));
const toast=(message)=>{toastEl.textContent=message;toastEl.classList.add('show');setTimeout(()=>toastEl.classList.remove('show'),2800)};
const context={api,toast,escape:escapeHtml,formatDate:value=>value?new Date(value).toLocaleString():'—',navigate:route=>{location.hash=route}};

async function activate(route){
  const view=state.views.find(item=>item.route===route)||state.views[0];
  if(!view)return;
  if(state.cleanup)try{await state.cleanup()}catch{}
  state.active=view;
  document.querySelectorAll('.nav-item').forEach(item=>item.classList.toggle('active',item.dataset.route===view.route));
  title.textContent=view.title;
  subtitle.textContent=view.description||'Plugin-composed regional intelligence';
  root.innerHTML=`<div class="loading">Loading ${escapeHtml(view.title)}…</div>`;
  try{
    if(view.renderer.startsWith('builtin:')){
      const name=view.renderer.split(':',2)[1];
      if(!builtinViews[name])throw new Error(`Unknown built-in renderer: ${name}`);
      state.cleanup=await builtinViews[name](root,context,view)||null;
    }else if(view.renderer==='declarative'){
      state.cleanup=await renderDeclarative(root,context,view)||null;
    }else if(view.renderer==='iframe'){
      if(!view.entry)throw new Error('Iframe view has no entry asset');
      const frame=document.createElement('iframe');
      frame.sandbox='allow-scripts';
      frame.style='width:100%;height:76vh;border:0;background:white;border-radius:10px';
      frame.src=view.entry;
      root.replaceChildren(frame);
      state.cleanup=null;
    }else throw new Error(`Unsupported view renderer: ${view.renderer}`);
  }catch(error){root.innerHTML=`<div class="card card-pad"><h2>Plugin failed</h2><pre class="code">${escapeHtml(error.stack||error)}</pre></div>`}
}
function icon(name){return({radar:'◉',graph:'⌘',ontology:'◇',source:'⇩',provenance:'⛓',agent:'✦',math:'∑',plugins:'⬡',settings:'⚙'}[name]||'•')}
async function boot(){
  try{
    const [policy,health,views]=await Promise.all([api('/api/research-policy'),api('/api/health'),api('/api/views')]);
    document.querySelector('#research-banner').textContent=policy.banner||'SCRAPING / DATA COLLECTION FOR RESEARCH PURPOSES ONLY';
    document.querySelector('#status-dot').style.background=health.ok?'#37bd72':'#d85c5c';
    document.querySelector('#status-text').textContent=health.ok?`API online · ${health.profile}`:'offline';
    state.views=views;
    nav.innerHTML=views.map(view=>`<button class="nav-item" data-route="${escapeHtml(view.route)}"><span class="nav-icon">${icon(view.icon)}</span><span class="nav-label">${escapeHtml(view.title)}</span></button>`).join('');
    nav.addEventListener('click',event=>{const button=event.target.closest('.nav-item');if(button)location.hash=button.dataset.route});
    await activate(location.hash.slice(1)||views[0]?.route);
  }catch(error){root.innerHTML=`<div class="card card-pad"><h2>Unable to start dashboard</h2><pre class="code">${escapeHtml(error.stack||error)}</pre></div>`}
}
window.addEventListener('hashchange',()=>activate(location.hash.slice(1)));
document.querySelector('#refresh-view').addEventListener('click',()=>activate(state.active?.route));
boot();
