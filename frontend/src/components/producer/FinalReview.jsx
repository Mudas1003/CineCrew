import React,{useState} from "react";
export default function FinalReview({id,data,busy,refresh,onApproved,onDocumentation}){
 const [ack,setAck]=useState(false),[saving,setSaving]=useState(false),[error,setError]=useState("");
 const r=data.review, approved=data.context?.status==="approved";
 const warnings=[...(r?.warnings||[])];
 if(data.tasks?.statistics?.readiness_percentage<100) warnings.push("Production tasks remain incomplete.");
 if(data.crew?.members?.some(m=>m.status!=="confirmed"&&m.status!=="completed")) warnings.push("Some personnel are not confirmed.");
 if(data.bookings?.bookings?.some(b=>["pending","requested","rejected"].includes(b.permission_status)&&b.status!=="cancelled")) warnings.push("Location or booking permissions need attention.");
 if(data.schedule?.statistics?.scene_coverage_percentage<100) warnings.push("Not all scenes are scheduled.");
 for(const key of ["tasks","crew","bookings","schedule"]) if(!data[key]) warnings.push(key+" data unavailable; review manually.");
 async function approve(){setSaving(true);setError("");try{const res=await fetch(`http://localhost:8000/api/projects/${encodeURIComponent(id)}/approve`,{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({department:"producer",version:r.version})});const d=await res.json();if(!res.ok)throw Error(typeof d.detail==="string"?d.detail:JSON.stringify(d.detail));onApproved?.(d.data);await refresh();}catch(e){setError(e.message)}finally{setSaving(false)}}
 if(approved)return <div className="po-panel"><h2>Production approved.</h2><p>Documentation Centre is unlocked. Live production records remain editable.</p><button onClick={onDocumentation}>Open Documentation Centre</button></div>;
 return <div className="po-panel"><h2>Final production review</h2>{!r?<p>Review unavailable. Refresh to retry.</p>:<><p>Production plan V{r.version}</p>{r.checks.map(c=><p key={c.label} style={{color:c.passed?"#a5d8b2":"#efaaaa",margin:"12px 0"}}>{c.passed?"✓":"✗"} {c.label}</p>)}<h3>Review warnings</h3>{warnings.length?warnings.map(w=><p key={w} style={{margin:"8px 0"}}>{w}</p>):<p>No reported warnings.</p>}<label style={{display:"flex",flexDirection:"row",alignItems:"center",margin:"20px 0"}}><input style={{width:"auto"}} type="checkbox" checked={ack} onChange={e=>setAck(e.target.checked)}/>I have reviewed the production plan and outstanding arrangements.</label><button disabled={!ack||!r.can_approve||busy||saving} onClick={approve}>{saving?"Approving…":"Approve Production Plan"}</button></>}{error&&<p role="alert">{error}</p>}</div>
}
