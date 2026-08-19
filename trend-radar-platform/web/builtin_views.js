import {executiveRadar,localClusterMap} from './views_radar_cluster.js';
import {ontologyMap,sources} from './views_ontology_sources.js';
import {provenance,agentRuns} from './views_prov_agent.js';
import {modelLab,pluginManager} from './views_model_plugins.js';

export async function renderDeclarative(root,{api,escape},view){
  const schema=view.schema||{};
  const data=await api(schema.endpoint||'/api/signals?limit=100');
  const rows=Array.isArray(data)?data:data.items||[];
  const columns=schema.columns||Object.keys(rows[0]||{}).slice(0,6);
  if(schema.presentation==='cards'){
    root.innerHTML=`<div class="grid three-col">${rows.map(row=>`<article class="card card-pad"><h2>${escape(row[schema.title_field||'title']||'Item')}</h2>${columns.map(column=>`<p><b>${escape(column)}:</b> ${escape(Array.isArray(row[column])?row[column].join(', '):row[column])}</p>`).join('')}</article>`).join('')}</div>`;
  }else{
    root.innerHTML=`<div class="card card-pad"><h2 class="panel-title">${escape(view.title)}</h2><div class="table-wrap"><table><thead><tr>${columns.map(column=>`<th>${escape(column)}</th>`).join('')}</tr></thead><tbody>${rows.map(row=>`<tr>${columns.map(column=>`<td>${escape(Array.isArray(row[column])?row[column].join(', '):row[column])}</td>`).join('')}</tr>`).join('')}</tbody></table></div></div>`;
  }
}


export const builtinViews={executiveRadar,localClusterMap,ontologyMap,sources,provenance,agentRuns,modelLab,pluginManager};
