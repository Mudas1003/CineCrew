import React, {useState, useRef} from "react";
const kinds = ["actor","camera","key","fill","practical","reflector","furniture","window"];
const colors = {actor:"#c59d60",camera:"#d4ab68",key:"#f8dc92",fill:"#a5c9e0",practical:"#e9ad49",reflector:"#d4d1be",furniture:"#8b7351",window:"#7bacc9"};
function initial(scene) {
  if (Array.isArray(scene.lighting_layout)) return scene.lighting_layout;
  const names = [...new Set((scene.shots || []).flatMap(s => (s.characters || "").split(/[,;\n]/)).map(s=>s.trim()).filter(s=>s && !/^(—|-|none|n\/a)$/i.test(s)))].slice(0,8);
  return [...names.map((label,i)=>({id:`actor-${i}`,kind:"actor",label,x:260+(i%3)*60,y:140+Math.floor(i/3)*60,angle:0})),
    {id:"camera",kind:"camera",label:"Camera A",x:110,y:300,angle:315},
    {id:"key",kind:"key",label:"Key light",x:90,y:100,angle:25},
    {id:"fill",kind:"reflector",label:"Reflector",x:510,y:200,angle:180}];
}
export default function LightingStudio({scene,editable,onSave}) {
  const [objects,setObjects]=useState(()=>initial(scene));
  const [selected,setSelected]=useState(null);
  const [kind,setKind]=useState("key");
  const svg=useRef(null), drag=useRef(null);
  const current=objects.find(o=>o.id===selected);
  const update=(id,patch)=>setObjects(old=>old.map(o=>o.id===id?{...o,...patch}:o));
  function move(e){
    if(!editable || !drag.current || !svg.current) return;
    const pt=svg.current.createSVGPoint(); pt.x=e.clientX; pt.y=e.clientY;
    const matrix=svg.current.getScreenCTM(); if(!matrix) return;
    const p=pt.matrixTransform(matrix.inverse());
    update(drag.current,{x:Math.max(25,Math.min(615,p.x)),y:Math.max(25,Math.min(375,p.y))});
  }
  async function downloadPNG(){
    const xml=new XMLSerializer().serializeToString(svg.current);
    const url=URL.createObjectURL(new Blob([xml],{type:"image/svg+xml;charset=utf-8"}));
    try {const img=new Image(); img.src=url; await img.decode(); const canvas=document.createElement("canvas");canvas.width=1920;canvas.height=1200;canvas.getContext("2d").drawImage(img,0,0,1920,1200); const a=document.createElement("a");a.href=canvas.toDataURL("image/png");a.download=`Scene-${scene.scene_number}-lighting.png`;a.click();} catch(e){window.alert("PNG export failed: "+e.message);} finally{URL.revokeObjectURL(url);}
  }
  function download(){
    const xml=new XMLSerializer().serializeToString(svg.current);
    const url=URL.createObjectURL(new Blob([xml],{type:"image/svg+xml"}));
    const a=document.createElement("a"); a.href=url; a.download=`Scene-${scene.scene_number}-lighting.svg`; a.click(); setTimeout(()=>URL.revokeObjectURL(url),1000);
  }
  return <div style={{marginTop:20}}>
    <h3>Scene {scene.scene_number} — Lighting floor plan</h3>
    <p>{scene.heading} · {Array.isArray(scene.lighting_layout)?"Saved layout / editable draft":"Suggested starter layout — adjust to actual location"}</p>
    <svg ref={svg} xmlns="http://www.w3.org/2000/svg" viewBox="0 0 640 400" style={{width:"100%",background:"#171717",touchAction:"none",border:"1px solid #51412b",borderRadius:10}} onPointerMove={move} onPointerUp={()=>drag.current=null} onPointerCancel={()=>drag.current=null}>
      <rect width="640" height="400" fill="#171717"/><rect x="8" y="8" width="624" height="384" fill="none" stroke="#777" strokeDasharray="6 4"/>
      {Array.from({length:16},(_,i)=><path key={`v${i}`} d={`M${i*40} 0 V400`} stroke="#292929"/>)}
      {Array.from({length:10},(_,i)=><path key={`h${i}`} d={`M0 ${i*40} H640`} stroke="#292929"/>)}
      {objects.map(o=><g key={o.id} transform={`translate(${o.x} ${o.y}) rotate(${o.angle})`} pointerEvents="none">
        {["camera","key","fill","reflector","window"].includes(o.kind)&&<path d="M0 0 L220 -65 L220 65 Z" fill={colors[o.kind]} opacity=".12" stroke={colors[o.kind]} strokeDasharray="5 4"/>}
        {o.kind==="practical"&&<circle r="45" fill={colors[o.kind]} opacity=".12"/>}
      </g>)}
      {objects.map(o=><g key={o.id} transform={`translate(${o.x} ${o.y})`} style={{cursor:editable?"grab":"default"}} onPointerDown={e=>{setSelected(o.id);if(editable){drag.current=o.id;e.currentTarget.setPointerCapture(e.pointerId);}}}>
        <g transform={`rotate(${o.angle})`}>
          {o.kind==="actor"||o.kind==="practical"?<circle r="17" fill={colors[o.kind]}/>:<rect x={o.kind==="furniture"?-36:-20} y={o.kind==="reflector"?-30:-13} width={o.kind==="furniture"?72:40} height={o.kind==="reflector"?60:26} rx="4" fill={colors[o.kind]}/>}
          {o.kind==="actor"&&<path d="M12 -6 L25 0 L12 6 Z" fill="#fff"/>}
          {o.kind==="camera"&&<path d="M20 -8 L32 -15 V15 L20 8 Z" fill={colors[o.kind]}/>}
        </g>
        {selected===o.id&&<circle r="24" fill="none" stroke="#fff" strokeDasharray="3 3"/>}
        <text y="-29" textAnchor="middle" fontSize="12" fill="#f3e6cf" stroke="#171717" strokeWidth="3" paintOrder="stroke">{o.label}</text>
      </g>)}
    </svg>
    <div className="cc-camera-actions">
      <select value={kind} onChange={e=>setKind(e.target.value)}>{kinds.map(k=><option key={k}>{k}</option>)}</select>
      <button disabled={!editable||objects.length>=60} onClick={()=>setObjects(old=>[...old,{id:crypto.randomUUID(),kind,label:kind,x:320,y:200,angle:0}])}>+ Add object</button>
      <button disabled={!editable||!current} onClick={()=>{setObjects(old=>old.filter(o=>o.id!==selected));setSelected(null);}}>Remove selected</button>
      <button disabled={!editable} className="cc-camera-gold" onClick={()=>onSave(objects)}>Save layout</button>
      <button onClick={download}>Export SVG</button><button onClick={downloadPNG}>Export PNG</button>
    </div>
    {current&&<div className="cc-camera-actions"><label>Label <input disabled={!editable} maxLength={100} value={current.label} onChange={e=>update(selected,{label:e.target.value})}/></label><label>Direction <input disabled={!editable} type="range" min="0" max="360" value={current.angle} onChange={e=>update(selected,{angle:Number(e.target.value)})}/>{current.angle}°</label></div>}
    <p>Actor arrows indicate facing direction. Add furniture and windows to match the actual location; label lights with output, modifier and colour temperature. Drag objects to reposition. Select an object to change its label or direction. This is a conceptual floor plan, not a measured lighting simulation.</p>
  </div>;
}
