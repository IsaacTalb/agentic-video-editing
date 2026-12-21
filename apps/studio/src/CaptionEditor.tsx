import {useEffect,useState} from "react";
import {get,write,type Project} from "./api";

type Cue={id:string;startFrame:number;endFrame:number;text:string};
type Track={sourceHash:string;cues:Cue[]};
type CaptionState={revision:number;sourceHash:string;durationFrames:number;fps:number;generated:Cue[];track:Track|null;needsReview:boolean};

export function CaptionEditor({project,readOnly,onSave,onDirty}:{project:Project;readOnly:boolean;onSave:(project:Project)=>void;onDirty:(changed:boolean)=>void}){
  const [state,setState]=useState<CaptionState>();
  const [rows,setRows]=useState<Cue[]>([]);
  const [notice,setNotice]=useState("");
  const [error,setError]=useState("");
  const [saving,setSaving]=useState(false);
  const path="/api/projects/"+encodeURIComponent(project.id)+"/captions";
  useEffect(()=>{
    let active=true;
    setState(undefined);
    setError("");
    void get<CaptionState>(path).then(s=>{
      if(active){setState(s);setRows(s.track?.cues??s.generated);}
    }).catch(e=>{if(active)setError(e instanceof Error?e.message:String(e));});
    return()=>{active=false;};
  },[path,project.revision]);
  const changed=!!state&&JSON.stringify(rows)!==JSON.stringify(state.track?.cues??state.generated);
  useEffect(()=>{onDirty(changed||saving);return()=>onDirty(false);},[changed,saving,onDirty]);
  const sameRevision=state?.revision===project.revision;
  const disabled=saving||readOnly||project.archived||!sameRevision;
  function patch(id:string,change:Partial<Cue>){setRows(before=>before.map(c=>c.id===id?{...c,...change}:c));}
  async function save(track:Track|null) {
    setError("");setNotice("");setSaving(true);
    try{
      const next=await write<Project>(path,"PATCH",{revision:project.revision,track});
      onSave(next);
      setNotice(track?"Caption track saved.":"Restored estimated captions.");
    }catch(e){setError(e instanceof Error?e.message:String(e));}
    finally{setSaving(false);}
  }
  function add(){
    if(!state)return;
    let start=0;
    for(const row of rows){
      if(row.startFrame>start)break;
      start=Math.max(start,row.endFrame);
    }
    const next=rows.find(row=>row.startFrame>start);
    const end=Math.min(start+24,next?.startFrame??state.durationFrames);
    if(end>start) setRows([...rows,{id:"cue-"+crypto.randomUUID(),startFrame:start,endFrame:end,text:""}].sort((a,b)=>a.startFrame-b.startFrame));
  }
  const issue=state&&rows.findIndex((row,i)=>!Number.isInteger(row.startFrame)||!Number.isInteger(row.endFrame)||
    row.startFrame<(rows[i-1]?.endFrame??0)||row.endFrame<=row.startFrame||row.endFrame>state.durationFrames||
    row.text.split("\n").length>2||row.text.split("\n").some(line=>!line.trim()));
  return <section className="panel edit-panel caption-editor">
    <div className="section-heading"><h2>Subtitle track</h2>{state&&<small className="muted">{state.fps} fps · {state.durationFrames} frames</small>}</div>
    {error&&<p role="alert">{error}</p>}
    {notice&&<p role="status">{notice}</p>}
    {!state&&!error&&<p className="muted">Loading caption timing…</p>}
    {state&&<>
      <p className="muted">{state.track?"Manual captions are saved separately from the script in each project revision.":"These starting cues are estimated from the script, not transcribed."} Frame ranges include start and exclude end.</p>
      {state.needsReview&&<p role="alert">The script changed. Review these saved cues against the new duration before exporting, or restore the new estimated captions.</p>}
      {!sameRevision&&<p role="alert">A newer version is available. Reopen the project before editing.</p>}
      {readOnly&&<p className="muted">Save script edits before editing captions.</p>}
      <div className="caption-list">{rows.map((row,i)=><fieldset className="caption-cue" key={row.id} disabled={disabled}>
        <legend>Cue {i+1}</legend>
        <label>Caption {i+1} text<textarea rows={2} maxLength={1000} value={row.text} onChange={e=>patch(row.id,{text:e.target.value})}/></label>
        <label>Cue {i+1} start frame<input type="number" min={0} max={state.durationFrames-1} step={1} value={Number.isNaN(row.startFrame)?"":row.startFrame} onChange={e=>patch(row.id,{startFrame:e.target.valueAsNumber})}/></label>
        <label>Cue {i+1} end frame<input type="number" min={1} max={state.durationFrames} step={1} value={Number.isNaN(row.endFrame)?"":row.endFrame} onChange={e=>patch(row.id,{endFrame:e.target.valueAsNumber})}/></label>
        <button onClick={()=>setRows(before=>before.filter(c=>c.id!==row.id))}>Remove cue {i+1}</button>
      </fieldset>)}</div>
      {issue!==undefined&&issue>=0&&<p className="muted">Cue {issue+1} needs one or two nonempty lines and an ordered, non-overlapping frame range inside the video.</p>}
      {!rows.length&&<p className="muted">No cues. Saving an empty manual track turns captions off for this revision.</p>}
      <div className="actions">
        <button disabled={disabled||rows.length>=1500} onClick={add}>Add cue</button>
        <button className="primary" disabled={disabled||(!changed&&!state.needsReview)||(issue??-1)>=0} onClick={()=>void save({sourceHash:state.sourceHash,cues:rows})}>Save captions</button>
        {changed&&<button disabled={disabled} onClick={()=>setRows(state.track?.cues??state.generated)}>Discard unsaved caption edits</button>}
        {state.track&&<button disabled={disabled} onClick={()=>{if(window.confirm("Replace the manual track with estimated captions in a new revision?"))void save(null);}}>Restore estimated captions</button>}
      </div>
      {sameRevision&&!state.needsReview&&!readOnly&&<div className="actions">
        <a className="button" href={path+"?format=srt"} download="captions.srt">Download saved SRT</a>
        <a className="button" href={path+"?format=vtt"} download="captions.vtt">Download saved VTT</a>
      </div>}
    </>}
  </section>;
}
