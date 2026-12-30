'use strict';
const $=s=>document.querySelector(s), agencies=['ICE','CNFL','RACSA'], states=['Pendiente','En curso','Resuelto'], colors=['#ffb841','#3267ea','#15b49e'];
const agency=$('#agency'),modal=$('dialog'), nav=[...document.querySelectorAll('nav button')];
const esc=s=>String(s).replaceAll('&','&amp;').replaceAll('<','&lt;').replaceAll('>','&gt;');
const date=s=>new Date(s).toLocaleString('es-CR',{day:'numeric',month:'short',hour:'2-digit',minute:'2-digit',timeZone:'America/Costa_Rica'});
let cases=[],page=0,timer,sequence=0;
const icons=[
'M3 5h18v15H3z M7 3v4m10-4v4M3 10h18M7 15h5',
'M21 12a9 9 0 1 1-18 0 9 9 0 1 1 18 0M12 7v5l3 2',
'M21 12a9 9 0 1 1-18 0 9 9 0 1 1 18 0M8 12l3 3 5-6',
'M20 14a8 8 0 1 1-16 0 8 8 0 1 1 16 0M12 14l3-4M10 2h4m-2 0v4m6 2 2-2'];
function overview(){
 const counts=states.map(s=>cases.filter(c=>c.status===s).length),n=cases.length;
 const avg=cases.reduce((a,c)=>a+(c.status===states[2]?Date.parse(c.updated_at)-Date.parse(c.created_at):0),0)/3600000/counts[2];
 const values=[n,n-counts[2],n?Math.round(100*counts[2]/n)+' %':'—',counts[2]?avg.toLocaleString('es-CR',{maximumFractionDigits:1})+' h':'—'];
 $('#metrics').innerHTML=['Solicitudes totales','Abiertas','Tasa de resolución','Tiempo medio de cierre'].map((label,i)=>`<article class="metric"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="${icons[i]}"/></svg><div>${label}<strong>${values[i]}</strong></div></article>`).join('');
 const groups=agencies.map(a=>['target','origin'].map(k=>cases.filter(c=>c[k]===a).length));
 const max=Math.max(1,...groups.flat());
 $('#bars').innerHTML=groups.map((pair,i)=>`<div class="bar">${agencies[i]}<div class="track">${pair.map((x,j)=>`<div title="${j?'Enviadas':'Recibidas'}" style="width:${x/max*100}%"><span>${x}</span></div>`).join('')}</div></div>`).join('');
 let start=0;
 $('#ring').innerHTML='<svg viewBox="0 0 120 120" aria-hidden="true">'+counts.map((x,i)=>{
 const len=n?100*x/n:0,offset=start;start+=len;
 return `<circle cx="60" cy="60" r="49" pathLength="100" transform="rotate(-90 60 60)" stroke="${colors[i]}" stroke-width="17" fill="none" stroke-dasharray="${Math.max(0,len-.65)} 100" stroke-dashoffset="-${offset}"/>`;
 }).join('')+'</svg><div><strong>'+n+'</strong>Total</div>';
 $('#legend').innerHTML=['Pendientes','En curso','Resueltas'].map((s,i)=>`<div><i style="background:${colors[i]}"></i>${s}<b>${counts[i]}</b></div>`).join('');
}
function table(){
 const q=$('#query').value.trim().toLowerCase(),b=$('#box').selectedIndex,s=$('#state');
 const rows=page===0?cases.slice(0,5):cases.filter(c=>(!b||c[b===1?'target':'origin']===agency.value)&&(!s.selectedIndex||s.value===c.status)&&('#'+c.id+' '+c.title).toLowerCase().includes(q));
 $('tbody').innerHTML=rows.map(c=>`<tr data-id="${c.id}"><td><button><em>#${c.id}</em>${esc(c.title)}</button></td><td>${c.origin} &nbsp; → &nbsp; ${c.target}</td><td><i style="background:${({Alta:'#ed6262',Media:'#ffb841',Baja:'#78a1c5'})[c.priority]}"></i>${c.priority}</td><td><span class="pill s${states.indexOf(c.status)}">${c.status}</span></td><td>${date(c.updated_at)}</td><td>›</td></tr>`).join('')||'<tr><td colspan="6">Sin solicitudes para esta selección.</td></tr>';
}
function show(i){
 page=i;nav.forEach((el,j)=>el.classList.toggle('active',i===j));
 $('h1').textContent=['Resumen corporativo','Solicitudes','Integración por API'][i];
 $('#summary').hidden=$('#more').hidden=i!==0;
 $('#filters').hidden=i!==1;$('#api').hidden=i!==2;$('#list').hidden=i===2;
 $('#tableTitle').textContent=i?'Bandeja de solicitudes':'Últimas solicitudes';table();
}
async function request(path='',options={}){
 const res=await fetch('/api/v1/cases'+path,options);
 const data=await res.json();
 if(!res.ok)throw Error(data.error||'Error de comunicación');return data;
}
async function refresh(){
 const seq=++sequence;
 try{
 const data=await request();if(seq!==sequence)return;
 const changed=JSON.stringify(data)!==JSON.stringify(cases);
 cases=data;if(changed||!$('tbody').children.length){overview();table()}
 $('#warning').hidden=true;$('#sync').textContent='Actualizado · '+new Date().toLocaleTimeString('es-CR');
 }catch{$('#warning').hidden=false;$('#warning').textContent='Sin conexión local. Los datos pueden estar desactualizados. Reintentando…'}
}
function openForm(c){
 const a=agency.value,next=c?states[states.indexOf(c.status)+1]:null;
 const can=!c||(next&&c.target===a);
 modal.innerHTML=`<div class="flex"><h2>${c?'Solicitud #'+c.id:'Nueva solicitud'}</h2><button aria-label="Cerrar">✕</button></div>`+
 (c?`<h3>${esc(c.title)}</h3><p>${c.origin} → ${c.target} · Prioridad ${c.priority}</p>`+c.history.map(e=>`<section class="event"><b>${e.status} · ${e.agency}</b><p>${esc(e.note)}</p><time>${date(e.at)}</time></section>`).join(''):'<p>Origen · '+a+' — Solo datos ficticios</p>')+
 (can?`<form>${c?'':`<label>Asunto<input required maxlength="160" name="title"></label><label>Empresa receptora<select name="target">${agencies.filter(x=>x!==a).map(x=>'<option>'+x+'</option>').join('')}</select></label><label>Prioridad<select name="priority"><option>Media</option><option>Alta</option><option>Baja</option></select></label>`}<label>${c?'Nota de seguimiento':'Descripción'}<textarea name="note" rows="3" maxlength="2000"></textarea></label><p role="alert"></p><button class="primary">${c?(next===states[1]?'Iniciar atención':'Resolver solicitud'):'Crear solicitud'}</button></form>`:next?'<p>Para atenderla, selecciona '+c.target+' en «Actuar como».</p>':'<p>Solicitud cerrada.</p>');
 $('dialog button').onclick=()=>modal.close();
 if(can){
 const form=$('form'),btn=$('form button');let key=crypto.randomUUID();
 form.oninput=()=>key=crypto.randomUUID();
 form.onsubmit=async e=>{
 e.preventDefault();if(btn.disabled)return;btn.disabled=true;
 const payload=Object.fromEntries(new FormData(form)),headers={'Content-Type':'application/json','X-Agency':a};
 if(c)payload.status=next;else headers['Idempotency-Key']=key;
 try{
 const result=await request(c?'/'+c.id:'',{method:c?'PATCH':'POST',headers,body:JSON.stringify(payload)});
 if(form.isConnected)modal.close();
 $('#toast').textContent='Solicitud #'+result.id+' · '+result.status;$('#toast').hidden=false;
 clearTimeout(timer);timer=setTimeout(()=>$('#toast').hidden=true,3500);
 await refresh();
 }catch(err){form.querySelector('p').textContent=err.message;btn.disabled=false;refresh()}
 };
 }
 modal.showModal();
}
nav.forEach((el,i)=>el.onclick=()=>show(i));
$('#more').onclick=()=>show(1);$('#create').onclick=()=>openForm();
$('tbody').onclick=e=>{const row=e.target.closest('[data-id]');if(row)openForm(cases.find(c=>c.id===Number(row.dataset.id)))};
$('#filters').oninput=agency.onchange=table;
$('pre').textContent="Invoke-RestMethod -Uri '"+location.origin+"/api/v1/cases' -Method Post -ContentType 'application/json' -Headers @{'X-Agency'='ICE'} -Body '{\"title\":\"Revisar enlace de prueba\",\"target\":\"RACSA\",\"priority\":\"Media\"}'";
refresh();setInterval(refresh,15000);
