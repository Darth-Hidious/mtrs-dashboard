import {palette,scoreSignal,short} from './view_utils.js';

async function executiveRadar(root,{api,escape,navigate}){
  const [signals,cluster,health]=await Promise.all([
    api('/api/signals?limit=400'),api('/api/clusters/latest?mode=organisations'),api('/api/health')
  ]);
  const average=field=>signals.length?signals.reduce((sum,item)=>sum+(item[field]||0),0)/signals.length:0;
  const ranked=[...signals].sort((a,b)=>scoreSignal(b)-scoreSignal(a)).slice(0,14);
  const trends=new Map();
  for(const signal of signals){
    const key=signal.local_trend||signal.micro_trend||signal.event_type;
    if(!trends.has(key))trends.set(key,{name:key,count:0,score:0,confidence:0});
    const item=trends.get(key);item.count++;item.score+=scoreSignal(signal);item.confidence+=signal.confidence||0;
  }
  const portfolio=[...trends.values()].map(item=>({...item,score:item.score/item.count,confidence:item.confidence/item.count})).sort((a,b)=>b.score-a.score).slice(0,8);
  root.innerHTML=`
    <div class="grid kpis">
      <div class="card kpi"><strong>${signals.length}</strong><span>signals mapped</span></div>
      <div class="card kpi"><strong>${cluster.nodes?.length||0}</strong><span>organisations mapped</span></div>
      <div class="card kpi"><strong>${Object.keys(cluster.cluster_labels||{}).length}</strong><span>local clusters</span></div>
      <div class="card kpi"><strong>${health.llm.configured?'LIVE':'LOCAL'}</strong><span>extraction mode</span></div>
    </div>
    <div class="grid two-col">
      <section class="card">
        <div class="card-pad"><h2 class="panel-title">Priority weak signals</h2><p class="muted small">Rank = strength × novelty × confidence × local relevance. Demo records are labelled.</p></div>
        ${ranked.map(signal=>`<article class="signal-card">
          <div><span class="pill">${escape(signal.event_type)}</span>${signal.tags?.includes('synthetic')?'<span class="pill warn">synthetic</span>':''}</div>
          <h3>${escape(signal.title)}</h3>
          <p>${escape(signal.mega_trend)} → ${escape(signal.macro_trend)} → ${escape(signal.micro_trend)}</p>
          <div class="metric-bar" title="priority"><i style="width:${Math.round(100*scoreSignal(signal))}%"></i></div>
        </article>`).join('')||'<div class="empty">No signals yet.</div>'}
      </section>
      <aside class="grid" style="align-content:start">
        <section class="card card-pad"><h2 class="panel-title">Trend portfolio</h2>
          ${portfolio.map(item=>`<div style="margin:11px 0"><b>${escape(short(item.name,54))}</b><div class="metric-bar"><i style="width:${Math.min(100,Math.round(item.score*220))}%"></i></div><span class="muted small">${item.count} signals · ${Math.round(item.confidence*100)}% mean confidence</span></div>`).join('')}
        </section>
        <section class="card card-pad"><h2 class="panel-title">Model health</h2>
          <p><b>Mean evidence confidence:</b> ${Math.round(average('confidence')*100)}%</p>
          <p><b>Cluster stability:</b> ${Math.round((cluster.diagnostics?.mean_stability||0)*100)}%</p>
          <p><b>Assignment entropy:</b> ${Math.round((cluster.diagnostics?.mean_entropy||0)*100)}%</p>
          <button class="primary" id="open-map">Open local cluster map</button>
        </section>
      </aside>
    </div>`;
  root.querySelector('#open-map')?.addEventListener('click',()=>navigate('local-cluster-map'));
}

async function localClusterMap(root,{api,escape,toast}){
  let signals=await api('/api/signals?limit=2500');
  let mode='organisations';
  let cluster=await api(`/api/clusters/latest?mode=${mode}`);
  let selectedLens=cluster.lens||'combined';
  let seeds=[];
  root.innerHTML=`
    <div class="grid kpis" id="map-kpis"></div>
    <div class="card card-pad toolbar">
      <b>Node layer</b><button data-mode="organisations" class="primary">organisations</button><button data-mode="signals">signals</button>
      <b style="margin-left:8px">Relationship lens</b>${['combined','semantic','geographic','temporal','ontology','reliability'].map(lens=>`<button data-lens="${lens}" class="${lens===selectedLens?'active':''}">${lens}</button>`).join('')}
      <label>clusters <select id="cluster-k">${[3,4,5,6,7,8].map(k=>`<option ${k===cluster.k?'selected':''}>${k}</option>`).join('')}</select></label>
      <button id="recompute" class="primary">Recompute in JAX</button>
    </div>
    <section class="card split-left">
      <div class="side-panel">
        <h2 class="panel-title">Seed organisations</h2>
        <p class="muted small">Pick known organisations. Candidate nodes are ranked by cluster-membership similarity to the seed set.</p>
        <select id="seed-picker" style="width:100%"></select><button id="add-seed" style="width:100%;margin-top:6px">Add seed</button>
        <div id="seed-list" style="margin:9px 0"></div>
        <h2 class="panel-title" style="margin-top:18px">Candidate nodes</h2><div id="candidate-list"></div>
      </div>
      <canvas class="graph" id="cluster-canvas"></canvas>
      <div class="detail-panel" id="node-detail"><h2>Local relationship map</h2><p>Each node is an organisation or evidence signal. The JAX model blends semantic, geographic, temporal, ontology and provenance-reliability layers.</p><p class="small muted">Drag to pan, scroll to zoom, click a node for evidence.</p></div>
    </section>`;

  const canvas=root.querySelector('#cluster-canvas');
  const ctx=canvas.getContext('2d');
  const detail=root.querySelector('#node-detail');
  let scale=1,offsetX=0,offsetY=0,drag=false,pointerStart=null,moved=false;

  function sourceSignals(node){const ids=new Set(node.signal_ids||[]);return signals.filter(signal=>ids.has(signal.id))}
  function candidates(){
    if(!seeds.length||!cluster.nodes?.length)return [];
    const seedNodes=cluster.nodes.filter(node=>seeds.includes(node.node_id));
    if(!seedNodes.length)return [];
    const dimensions=seedNodes[0].membership.length;
    const centroid=Array.from({length:dimensions},(_,index)=>seedNodes.reduce((sum,node)=>sum+(node.membership[index]||0),0)/seedNodes.length);
    const norm=v=>Math.sqrt(v.reduce((sum,x)=>sum+x*x,0))||1;
    return cluster.nodes.filter(node=>!seeds.includes(node.node_id)).map(node=>{
      const dot=node.membership.reduce((sum,value,index)=>sum+value*(centroid[index]||0),0);
      const similarity=dot/(norm(node.membership)*norm(centroid));
      return {...node,candidateScore:similarity*(0.55+0.45*node.stability)*(0.6+0.4*node.confidence)};
    }).sort((a,b)=>b.candidateScore-a.candidateScore).slice(0,8);
  }
  function updatePanels(){
    const cand=candidates();
    root.querySelector('#map-kpis').innerHTML=`
      <div class="card kpi"><strong>${cluster.nodes?.length||0}</strong><span>${cluster.mode||mode} mapped</span></div>
      <div class="card kpi"><strong>${Object.keys(cluster.cluster_labels||{}).length}</strong><span>local clusters</span></div>
      <div class="card kpi"><strong>${cand.length}</strong><span>candidate nodes</span></div>
      <div class="card kpi"><strong>${Math.round((cluster.diagnostics?.mean_stability||0)*100)}%</strong><span>mean perturbation stability</span></div>`;
    const picker=root.querySelector('#seed-picker');
    const available=(cluster.nodes||[]).filter(node=>!seeds.includes(node.node_id));
    picker.innerHTML=available.map(node=>`<option value="${escape(node.node_id)}">${escape(node.label)}</option>`).join('');
    root.querySelector('#seed-list').innerHTML=seeds.map(id=>{const node=cluster.nodes.find(item=>item.node_id===id);return node?`<span class="seed-chip">${escape(short(node.label,28))}<button data-remove="${escape(id)}">×</button></span>`:''}).join('')||'<span class="muted small">No seed selected</span>';
    root.querySelectorAll('[data-remove]').forEach(button=>button.addEventListener('click',()=>{seeds=seeds.filter(id=>id!==button.dataset.remove);updatePanels();draw()}));
    root.querySelector('#candidate-list').innerHTML=cand.map((node,index)=>`<article class="signal-card" data-candidate="${escape(node.node_id)}"><span class="pill dark">#${index+1}</span><h3>${escape(short(node.label,52))}</h3><p>${Math.round(node.candidateScore*100)}% relationship score · ${Math.round(node.stability*100)}% stable</p></article>`).join('')||'<div class="muted small">Add one or more seed organisations.</div>';
    root.querySelectorAll('[data-candidate]').forEach(card=>card.addEventListener('click',()=>showNode(cluster.nodes.find(node=>node.node_id===card.dataset.candidate))));
  }
  function project(node){const width=canvas.clientWidth,height=canvas.clientHeight;return{x:width/2+offsetX+node.x*150*scale,y:height/2+offsetY+node.y*150*scale}}
  function draw(){
    const width=canvas.clientWidth,height=canvas.clientHeight;ctx.clearRect(0,0,width,height);
    const candIds=new Set(candidates().map(node=>node.node_id));
    for(const node of cluster.nodes||[]){
      const point=project(node);const seed=seeds.includes(node.node_id),candidate=candIds.has(node.node_id);
      const radius=(mode==='organisations'?6:4)+5*Math.min(1,node.confidence||0.5);
      ctx.beginPath();ctx.arc(point.x,point.y,radius+(seed||candidate?2:0),0,Math.PI*2);
      ctx.fillStyle=seed?'#e06f38':candidate?'#007d96':palette[node.cluster%palette.length]+'a8';ctx.fill();
      if(node.stability<.55){ctx.strokeStyle='#d24d4d';ctx.lineWidth=1.5;ctx.stroke()}
    }
    ctx.font='600 13px system-ui';ctx.textAlign='center';ctx.fillStyle='#32485a';
    for(const [id,label] of Object.entries(cluster.cluster_labels||{})){
      const members=(cluster.nodes||[]).filter(node=>node.cluster===Number(id));if(!members.length)continue;
      const x=members.reduce((sum,node)=>sum+project(node).x,0)/members.length;
      const y=members.reduce((sum,node)=>sum+project(node).y,0)/members.length;
      ctx.fillText(short(label,26),x,y);
    }
  }
  function showNode(node){
    if(!node)return;const evidence=sourceSignals(node);
    detail.innerHTML=`<h2>${escape(node.label)}</h2><span class="pill">cluster ${node.cluster+1}: ${escape(cluster.cluster_labels?.[node.cluster]||'')}</span>
      <p><b>Node type:</b> ${escape(node.node_type)}<br><b>Evidence confidence:</b> ${Math.round(node.confidence*100)}%<br><b>Local relevance:</b> ${Math.round(node.locality*100)}%<br><b>Assignment entropy:</b> ${Math.round(node.entropy*100)}%<br><b>Perturbation stability:</b> ${Math.round(node.stability*100)}%</p>
      <h3>Connected concepts</h3><div>${(node.tags||[]).map(tag=>`<span class="tag">${escape(tag)}</span>`).join('')}</div>
      <h3>Evidence</h3>${evidence.slice(0,12).map(signal=>`<article class="signal-card"><h3>${escape(signal.title)}</h3><p>${escape(signal.source_quote||signal.summary)}</p><a href="#provenance" data-prov="${escape(signal.prov_uri)}">PROV-O lineage</a></article>`).join('')||'<p class="muted">No linked evidence.</p>'}`;
  }
  function resize(){const rect=canvas.getBoundingClientRect();canvas.width=Math.max(1,rect.width*devicePixelRatio);canvas.height=Math.max(1,rect.height*devicePixelRatio);ctx.setTransform(devicePixelRatio,0,0,devicePixelRatio,0,0);draw()}
  async function recompute(){
    try{
      cluster=await api('/api/clusters/recompute',{method:'POST',body:JSON.stringify({k:Number(root.querySelector('#cluster-k').value),lens:selectedLens,mode})});
      seeds=[];updatePanels();resize();toast(`JAX ${cluster.mode} clustering complete`);
    }catch(error){toast(error.message)}
  }
  root.querySelectorAll('[data-lens]').forEach(button=>button.addEventListener('click',()=>{selectedLens=button.dataset.lens;root.querySelectorAll('[data-lens]').forEach(item=>item.classList.toggle('active',item===button))}));
  root.querySelectorAll('[data-mode]').forEach(button=>button.addEventListener('click',async()=>{mode=button.dataset.mode;root.querySelectorAll('[data-mode]').forEach(item=>item.classList.toggle('primary',item===button));cluster=await api(`/api/clusters/latest?mode=${mode}`);if(!cluster.nodes?.length)await recompute();else{seeds=[];updatePanels();resize()}}));
  root.querySelector('#recompute').addEventListener('click',recompute);
  root.querySelector('#add-seed').addEventListener('click',()=>{const value=root.querySelector('#seed-picker').value;if(value&&!seeds.includes(value)){seeds.push(value);updatePanels();draw()}});
  canvas.addEventListener('wheel',event=>{event.preventDefault();scale=Math.max(.3,Math.min(3.5,scale*(event.deltaY<0?1.1:.9)));draw()},{passive:false});
  canvas.addEventListener('pointerdown',event=>{drag=true;moved=false;pointerStart=[event.clientX,event.clientY];canvas.setPointerCapture(event.pointerId)});
  canvas.addEventListener('pointermove',event=>{if(!drag)return;const dx=event.clientX-pointerStart[0],dy=event.clientY-pointerStart[1];if(Math.abs(dx)+Math.abs(dy)>2)moved=true;offsetX+=dx;offsetY+=dy;pointerStart=[event.clientX,event.clientY];draw()});
  canvas.addEventListener('pointerup',event=>{if(!moved){const rect=canvas.getBoundingClientRect(),x=event.clientX-rect.left,y=event.clientY-rect.top;let best=null,distance=22;for(const node of cluster.nodes||[]){const point=project(node),d=Math.hypot(x-point.x,y-point.y);if(d<distance){best=node;distance=d}}if(best)showNode(best)}drag=false});
  const observer=new ResizeObserver(resize);observer.observe(canvas);updatePanels();resize();
  return()=>observer.disconnect();
}


export {executiveRadar,localClusterMap};
