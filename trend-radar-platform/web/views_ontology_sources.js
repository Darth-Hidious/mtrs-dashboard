import {short} from './view_utils.js';

async function ontologyMap(root,{api,escape}){
  const signals=await api('/api/signals?limit=2500');
  const tree={name:'Regional trend ontology',children:new Map(),count:signals.length};
  for(const signal of signals){
    const path=[signal.mega_trend||'Unclassified',signal.macro_trend||'Other',signal.micro_trend||signal.event_type||'Signal',signal.local_trend||signal.title];
    let node=tree;
    for(const name of path){if(!node.children.has(name))node.children.set(name,{name,children:new Map(),count:0});node=node.children.get(name);node.count++}
  }
  const width=1100,height=680,cx=width/2,cy=height/2,nodes=[],edges=[];
  function walk(node,depth,parent=null,index=0,siblings=1,parentAngle=0){
    const radius=depth*135;const angle=depth===0?0:(index/Math.max(1,siblings))*Math.PI*2+parentAngle*.15+depth*.17;
    const x=depth===0?cx:cx+Math.cos(angle)*radius,y=depth===0?cy:cy+Math.sin(angle)*radius;
    const id=nodes.length;nodes.push({id,node,depth,x,y});if(parent!==null)edges.push([parent,id]);
    const children=[...node.children.values()];children.forEach((child,i)=>walk(child,depth+1,id,i,children.length,angle));
  }
  walk(tree,0);
  root.innerHTML=`<div class="card card-pad"><h2 class="panel-title">Mega → macro → micro → local</h2><p class="muted small">Node size reflects mapped evidence. Click a concept to inspect its branch.</p><svg viewBox="0 0 ${width} ${height}" style="width:100%;height:680px">${edges.map(([a,b])=>`<line x1="${nodes[a].x}" y1="${nodes[a].y}" x2="${nodes[b].x}" y2="${nodes[b].y}" stroke="#d8e5eb"/>`).join('')}${nodes.map(item=>`<g data-id="${item.id}" style="cursor:pointer"><circle cx="${item.x}" cy="${item.y}" r="${Math.min(25,7+Math.sqrt(item.node.count||signals.length)*2)}" fill="hsl(${185+item.depth*53} 55% ${44+item.depth*5}%)" opacity=".86"/><text class="radial-label" x="${item.x+12}" y="${item.y+4}">${escape(short(item.node.name,36))}</text></g>`).join('')}</svg><div id="ontology-detail" class="card-pad"></div></div>`;
  root.querySelectorAll('[data-id]').forEach(group=>group.addEventListener('click',()=>{const item=nodes[Number(group.dataset.id)];root.querySelector('#ontology-detail').innerHTML=`<h3>${escape(item.node.name)}</h3><p>${item.node.count||signals.length} mapped signals · ontology depth ${item.depth}</p><div>${[...item.node.children.keys()].map(value=>`<span class="tag">${escape(value)}</span>`).join('')||'<span class="muted">Leaf node</span>'}</div>`}));
}

async function sources(root,{api,escape,toast}){
  const policy=await api('/api/research-policy');
  root.innerHTML=`<div class="card card-pad" style="border-left:5px solid #d39b38"><h2 class="panel-title">${escape(policy.banner||'SCRAPING / DATA COLLECTION FOR RESEARCH PURPOSES ONLY')}</h2><p>Use documented APIs, open-data portals and RSS first. HTML is disabled unless a policy layer enables it and the target domain is explicitly allowlisted. A catalogue entry is not permission to collect it.</p></div>
    <div class="grid two-col" style="margin-top:15px">
      <section class="card card-pad"><h2 class="panel-title">Run a controlled source</h2>
        <div class="form-row"><label>Type</label><select id="source-type"><option>rss</option><option>api</option><option>html</option></select></div>
        <div class="form-row"><label>URL</label><input id="source-url" placeholder="https://…" /></div>
        <div class="form-row"><label>Terms/licence note</label><textarea id="source-terms" placeholder="State the source terms, licence or documented research basis."></textarea></div>
        <div class="form-row"><label>Tags</label><input id="source-tags" placeholder="regional-news,energy" /></div>
        <div class="form-row"><label>Allowed HTML domains</label><input id="source-domains" placeholder="example.org (HTML only)" /></div>
        <button id="collect-source" class="primary">Collect and extract signals</button><pre id="source-result" class="code" style="margin-top:12px;display:none"></pre>
      </section>
      <section class="card card-pad"><h2 class="panel-title">public-apis catalogue</h2><p class="muted small">Discovery metadata from public-apis/public-apis. Every API still needs its own terms review and connector configuration.</p><button id="refresh-catalog">Refresh catalogue</button><input id="catalog-filter" placeholder="filter category or name" style="margin-left:6px"/><div id="api-catalog" class="table-wrap" style="max-height:480px;margin-top:10px"></div></section>
    </div>`;
  async function renderCatalog(){const query=root.querySelector('#catalog-filter').value.toLowerCase();const data=await api('/api/catalog/public-apis?limit=700');const filtered=data.filter(item=>!query||`${item.category} ${item.name} ${item.description}`.toLowerCase().includes(query)).slice(0,160);root.querySelector('#api-catalog').innerHTML=`<table><thead><tr><th>Category</th><th>API</th><th>Description</th></tr></thead><tbody>${filtered.map(item=>`<tr><td>${escape(item.category)}</td><td><a href="${escape(item.url)}" target="_blank" rel="noreferrer">${escape(item.name)}</a></td><td>${escape(item.description)}<br><span class="pill warn">catalogue only</span></td></tr>`).join('')}</tbody></table>`}
  root.querySelector('#refresh-catalog').addEventListener('click',async()=>{try{const output=await api('/api/catalog/public-apis/refresh',{method:'POST'});toast(`Imported ${output.count} catalogue entries`);renderCatalog()}catch(error){toast(error.message)}});
  root.querySelector('#catalog-filter').addEventListener('input',renderCatalog);
  root.querySelector('#collect-source').addEventListener('click',async()=>{const result=root.querySelector('#source-result');result.style.display='block';result.textContent='Collecting under the research policy…';try{const output=await api('/api/sources/collect',{method:'POST',body:JSON.stringify({source_type:root.querySelector('#source-type').value,url:root.querySelector('#source-url').value,terms_note:root.querySelector('#source-terms').value,tags:root.querySelector('#source-tags').value.split(',').map(x=>x.trim()).filter(Boolean),allowed_domains:root.querySelector('#source-domains').value.split(',').map(x=>x.trim()).filter(Boolean),extract:true})});result.textContent=JSON.stringify({documents:output.documents.length,signals:output.signals.length,research_only:output.research_only},null,2);toast('Collection completed')}catch(error){result.textContent=error.message;toast(error.message)}});
  renderCatalog();
}


export {ontologyMap,sources};
