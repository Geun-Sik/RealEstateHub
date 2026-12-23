const $=id=>document.getElementById(id), num=v=>v==null?'—':Math.round(v).toLocaleString('ko-KR');
const api=async path=>{let r=await fetch(path,{cache:'no-store'});if(!r.ok)throw Error('API '+r.status);return r.json()};
const map=L.map('map',{zoomSnap:.25,preferCanvas:true}).setView([36.3,127.9],6.75);
L.tileLayer('https://tile.openstreetmap.org/{z}/{x}/{y}.png',{maxZoom:18,attribution:'© OpenStreetMap contributors'}).addTo(map);
const national=[[33.05,124.5],[38.7,131.9]];
map.fitBounds(national,{padding:[12,12],maxZoom:7});
const layer=L.layerGroup().addTo(map),labelLayer=L.layerGroup().addTo(map);let shownCells=[];let rows=[],meta,selected=null,refreshId=0,drawId=0,lastGridKey='',gridCache=new Map();
function format(value,key){return value==null?'자료 없음':num(value)+(key==='trades'?'건':key==='median_manwon_m2'?'만원/㎡':'만원')}
function gridSize(){const z=map.getZoom();return z<8.5?32000:z<9.5?16000:z<10.5?8000:z<11.5?4000:z<12.5?2000:1000}
function filtered(){return rows.filter(x=>!$('province').value||x.province===$('province').value)}
function resetDetail(){selected=null;$('district').textContent='지역 또는 격자를 선택하세요';$('summary').textContent='지도 또는 순위에서 선택';$('trend').replaceChildren()}
async function detail(row){selected='region:'+row.code;$('district').textContent=row.province+' '+row.district;$('summary').textContent='거래 '+num(row.trades)+'건 · 중위 '+format(row.median_manwon_m2,'median_manwon_m2');$('trend').replaceChildren();
 try{const series=await api('api/trend?code='+encodeURIComponent(row.code));if(selected!=='region:'+row.code)return;let max=Math.max(1,...series.map(x=>Number(x.median_manwon_m2)||0));for(const s of series){let d=document.createElement('div');d.className='chartrow';let a=document.createElement('span');a.textContent=s.month;let i=document.createElement('i');i.style.width=(100*(Number(s.median_manwon_m2)||0)/max)+'%';let b=document.createElement('span');b.textContent=format(s.median_manwon_m2,'median_manwon_m2');d.append(a,i,b);$('trend').append(d)}if(!series.length)$('trend').textContent='아직 수집된 거래 없음'}catch(e){if(selected==='region:'+row.code)$('trend').textContent='조회 오류'}}
function gridDetail(cell){selected='grid:'+cell.cell_id;$('district').textContent=cell.label_name+' · '+(cell.size_m/1000)+'km';$('summary').textContent='유효 거래 '+num(cell.trades)+'건 · 중위 '+format(cell.median_manwon_m2,'median_manwon_m2')+' · 지번 일치 '+num(cell.parcel_count)+'건 / 동 대표 '+num(cell.dong_count)+'건 / 시군구 대표 '+num(cell.district_count)+'건';$('trend').replaceChildren();const h=document.createElement('p');h.textContent=cell.label_full+' · 포함 시군구 (선택 시 지역 전체 월별 추이)';$('trend').append(h);for(const code of cell.region_codes){const r=rows.find(x=>x.code===code);if(!r)continue;const b=document.createElement('button');b.className='row';const a=document.createElement('span');a.textContent=r.province+' '+r.district;const v=document.createElement('span');v.textContent=num(cell.region_breakdown?.[code])+'건';b.append(a,v);b.onclick=()=>detail(r);$('trend').append(b)}}
function rankItems(items,metric,isGrid){const rank=$('rank');rank.replaceChildren();$('rankTitle').textContent=isGrid?'격자별 순위':'지역별 순위';const active=items.filter(x=>x[metric]!=null).sort((a,b)=>Number(b[metric])-Number(a[metric]));active.slice(0,20).forEach((r,i)=>{const b=document.createElement('button');b.className='row';const l=document.createElement('span');l.textContent=(i+1)+'. '+(isGrid?r.label_name+' · '+r.label_full.replace(/\s+\S+$/,''):r.province+' '+r.district);const v=document.createElement('span');v.textContent=format(r[metric],metric);b.append(l,v);b.onclick=()=>{if(isGrid){gridDetail(r);map.fitBounds(L.geoJSON(r.geometry).getBounds(),{maxZoom:map.getZoom(),padding:[20,20]})}else{map.setView([r.lat,r.lon],10);detail(r)}};rank.append(b)});if(!active.length)rank.textContent='수집된 거래가 아직 없습니다.'}
function color(v,max){if(v==null)return '#91a3b4';const t=Math.sqrt(Math.max(0,Number(v))/max);return t>.7?'#ffab55':t>.4?'#46cdbc':'#5b95eb'}
function scale(items,f){return Math.max(1,...items.filter(x=>x[f]!=null).map(x=>Number(x[f])))}
function drawLabels(){
 labelLayer.clearLayers();
 if($('mode').value!=='grid')return;
 const bounds=map.getBounds().pad(.04);
 for(const c of shownCells){
   const center=[c.center_lat,c.center_lon];
   if(!bounds.contains(center))continue;
   const ring=c.geometry.coordinates[0];
   const a=map.latLngToContainerPoint([ring[0][1],ring[0][0]]);
   const b=map.latLngToContainerPoint([ring[2][1],ring[2][0]]);
   const w=Math.max(14,Math.floor(Math.abs(a.x-b.x)-3));
   const h=Math.max(10,Math.floor(Math.abs(a.y-b.y)-3));
   const font=Math.max(7,Math.min(12,Math.floor(w/Math.max(c.label_name.length*.76,3)),h-2));
   const span=document.createElement('span');span.textContent=c.label_name;span.style.fontSize=font+'px';span.style.maxWidth=w+'px';
   L.marker(center,{interactive:false,keyboard:false,icon:L.divIcon({className:'grid-name-marker',html:span,iconSize:[w,Math.min(h,16)],iconAnchor:[w/2,Math.min(h,16)/2]})}).addTo(labelLayer);
 }
}
function legend(isGrid,size,max,f){$('mapNote').textContent=isGrid?'법정동 면적 최대 겹침 기준 이름 · '+(size/1000)+'km · 지번 일치 '+num(shownCells.reduce((a,c)=>a+c.parcel_count,0))+'건 / 대표 위치 추정 '+num(shownCells.reduce((a,c)=>a+c.dong_count+c.district_count,0))+'건':'지역별 대표 위치 · 실제 아파트 위치 아님';$('legendScale').textContent='낮음 → 높음 · 최대 '+format(max,f)+(isGrid?' · '+(size/1000)+'km':'');$('legendMode').textContent=isGrid?'■ 격자 집계':'● 지역 집계'}
function drawRegions(){shownCells=[];labelLayer.clearLayers();const f=$('metric').value;const visible=filtered();const max=scale(visible,f);layer.clearLayers();for(const r of visible){const v=r[f];const t=v==null?0:Math.sqrt(Number(v)/max);const col=color(v,max);const marker=L.circleMarker([r.lat,r.lon],{radius:v==null?3:5+13*t,color:col,weight:1,fillColor:col,fillOpacity:v==null?.13:.75});marker.on('click',()=>detail(r));const tip=document.createElement('span');tip.textContent=r.province+' '+r.district+' · '+format(v,f);marker.bindTooltip(tip);marker.addTo(layer)}legend(false,0,max,f);rankItems(visible,f,false)}
async function draw(){const token=++drawId;if($('mode').value==='region'){lastGridKey='';drawRegions();return}
 const f=$('metric').value,size=gridSize(),month=$('month').value,province=$('province').value;
 if(!month)return;
 const key=month+'|'+size+'|'+province;
 $('mapNote').textContent='격자 집계 조회 중 · '+size/1000+'km';
 try{
   let cells=gridCache.get(key);
   if(!cells){cells=await api('api/grid?month='+month+'&size_m='+size+'&province='+encodeURIComponent(province));gridCache.set(key,cells);if(gridCache.size>24)gridCache.delete(gridCache.keys().next().value)}
   if(token!==drawId)return;
   if(lastGridKey!==key&&selected?.startsWith('grid:'))resetDetail();
   lastGridKey=key;
   const max=scale(cells,f);const next=L.layerGroup();
   for(const cell of cells){const v=cell[f], col=color(v,max);const poly=L.geoJSON(cell.geometry,{style:{color:v==null?'#9aa6b5':'#15364a',weight:1.2,fillColor:col,fillOpacity:v==null?.12:.66,dashArray:cell.covered<cell.districts?'3 3':null}});const tip=document.createElement('span');tip.textContent=cell.label_name+' · '+cell.label_full+' · '+(size/1000)+'km · '+cell.districts+'개 지역 · '+format(v,f)+' · 유효 '+num(cell.trades)+'건';poly.bindTooltip(tip);poly.on('click',()=>gridDetail(cell));poly.addTo(next)}
   layer.clearLayers();next.eachLayer(x=>layer.addLayer(x));shownCells=cells;drawLabels();legend(true,size,max,f);rankItems(cells,f,true)
 }catch(e){if(token!==drawId)return;layer.clearLayers();shownCells=[];labelLayer.clearLayers();$('mapNote').textContent='격자 집계 조회 오류. 잠시 후 다시 선택해 주세요.';$('rank').textContent='격자 조회 실패'}
}
async function reload(){const token=++refreshId,month=$('month').value;try{const result=await api('api/regions?month='+month);if(token!==refreshId)return;rows=result;if($('province').options.length===1){for(const name of [...new Set(rows.map(r=>r.province))].sort()){const o=document.createElement('option');o.value=name;o.textContent=name;$('province').append(o)}}const m=meta.months.find(x=>x.month===month);$('coverage').textContent=(m?.covered||0)+' / '+meta.regions;$('trades').textContent=m?num(m.active):'—';$('cancelled').textContent=m?num(m.cancelled):'—';$('fresh').textContent=m?new Date(m.observed_at).toLocaleString('ko-KR',{month:'2-digit',day:'2-digit',hour:'2-digit',minute:'2-digit',timeZone:'Asia/Seoul'}):'대기';$('status').textContent=m?(m.covered==meta.regions?'전국 지역 조회 완료':'부분 수집'):'API 수집 대기';await draw()}catch(e){$('status').textContent='조회 오류'}}
async function start(){try{meta=await api('api/meta');let options=meta.months.map(m=>m.month);const current=new Date().toLocaleDateString('sv-SE',{timeZone:'Asia/Seoul'}).slice(0,7).replace('-','');if(!options.length)options=[current];for(const month of options){let o=document.createElement('option');o.value=month;o.textContent=month.slice(0,4)+'년 '+month.slice(4)+'월';$('month').append(o)}$('month').value=options.find(m=>m<current)||options[0];await reload()}catch(e){$('status').textContent='서버 연결 오류'}}
$('province').onchange=()=>{resetDetail();const visible=filtered();if(!$('province').value)map.fitBounds(national,{padding:[12,12],maxZoom:7});else if(visible.length)map.fitBounds(visible.map(r=>[r.lat,r.lon]),{padding:[24,24],maxZoom:10});draw()};
$('month').onchange=()=>{resetDetail();reload()};$('metric').onchange=draw;$('mode').onchange=()=>{resetDetail();draw()};
let debounce;map.on('zoomend',()=>{if($('mode').value==='grid'){clearTimeout(debounce);debounce=setTimeout(()=>{const key=$('month').value+'|'+gridSize()+'|'+$('province').value;if(key!==lastGridKey)draw()},160)}});
map.on('moveend zoomend',drawLabels);new ResizeObserver(()=>map.invalidateSize()).observe($('map'));start();
