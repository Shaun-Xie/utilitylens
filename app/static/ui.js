const palette=['#087f81','#466bc1','#e49c44','#8466ab','#75b8d1','#ce5663','#846343','#4c9876','#6554cf','#71849b'];
document.querySelectorAll('.ring i').forEach((el,i)=>el.style.background=palette[i]);
document.querySelectorAll('canvas').forEach(canvas=>{
 const {labels,series,kind,unit}=JSON.parse(canvas.dataset.config);
 const ring=kind==='doughnut', horizontal=kind==='horizontal', line=kind==='line';
 const datasets=Object.entries(series).map(([label,data],i)=>({
  label,data,borderColor:ring?'white':palette[i],borderWidth:line||ring?2:0,
  backgroundColor:ring?palette:line?palette[i]+'16':palette[i],
  fill:line&&Object.keys(series).length===1,tension:.22,pointRadius:labels.length>20?0:3,
  maxBarThickness:28,borderRadius:line||ring?0:3
 }));
 const valueAxis={beginAtZero:!line,grid:{color:'#edf1f5'},ticks:{callback:v=>(unit==='$'?'$':'')+Intl.NumberFormat('en',{notation:'compact'}).format(v)}};
 const category={grid:{display:false},ticks:{maxRotation:0,maxTicksLimit:8}};
 new Chart(canvas,{type:horizontal?'bar':kind,data:{labels,datasets},options:{
 responsive:true,maintainAspectRatio:false,indexAxis:horizontal?'y':'x',
 plugins:{legend:{display:datasets.length>1,position:'bottom',labels:{usePointStyle:true,boxHeight:7}}},
 scales:ring?{}:{x:horizontal?valueAxis:category,y:horizontal?category:valueAxis},
 ...(ring?{cutout:'70%'}:{})}});
});
document.querySelectorAll('th button').forEach(button=>{
 button.onclick=()=>{
 const body=button.closest('table').tBodies[0],index=button.parentNode.cellIndex;
 const value=row=>row.cells[index]?.innerText.replaceAll(',','')||'';
 button.desc=!button.desc;
 [...body.rows].sort((a,b)=>{
 const x=value(a),y=value(b);
 return (button.desc?-1:1)*(isNaN(x)||isNaN(y)?x.localeCompare(y):Number(x)-Number(y));
 }).forEach(row=>body.append(row));
 };
});
document.querySelectorAll('form').forEach(f=>f.addEventListener('submit',()=>f.querySelector('button').textContent='Loading…'));
