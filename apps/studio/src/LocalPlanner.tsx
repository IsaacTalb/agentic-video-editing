import {useState} from "react";
import {get,write,type Episode} from "./api";
import {Icon} from "./icons";

type Models = {enabled:boolean; status:"disabled"|"ready"|"unavailable"; models:string[]; message?:string};

export function LocalPlanner({onCreate,disabled=false}:{onCreate:(episode:Episode)=>void;disabled?:boolean}){
  const [models,setModels]=useState<Models|null>(null);
  const [model,setModel]=useState("");
  const [idea,setIdea]=useState("");
  const [proposal,setProposal]=useState("");
  const [mode,setMode]=useState<"check"|"draft"|null>(null);
  const [error,setError]=useState("");
  const busy=disabled||mode!==null;
  const errorText=(failure:unknown)=>failure instanceof Error?failure.message:"The local planner could not finish the request.";
  async function discover(){
    setMode("check");setError("");
    try{
      const next=await get<Models>("/api/local-models");
      setModels(next);setModel(old=>next.models.includes(old)?old:next.models[0]??"");
    }catch(failure){setError(errorText(failure));}
    finally{setMode(null);}
  }
  async function requestDraft(){
    setMode("draft");setError("");
    try{
      const result=await write<{episode:Episode}>("/api/proposals","POST",{idea:idea.trim(),model});
      setProposal(JSON.stringify(result.episode,null,2));
    }catch(failure){setError(errorText(failure));}
    finally{setMode(null);}
  }
  function saveDraft(){
    try{
      const value:unknown=JSON.parse(proposal);
      if(!value||typeof value!=="object"||Array.isArray(value))throw new Error("The episode must be a JSON object.");
      setError("");onCreate(value as Episode);
    }catch(failure){setError(errorText(failure));}
  }
  return <details className="panel edit-panel local-planner">
    <summary><Icon name="script"/>Draft from an idea <small>Optional · LM Studio</small></summary>
    <div className="planner-body">
      <p className="muted">Generate a proposal with a local model, then review or edit its episode JSON before creating a project. No project is saved automatically.</p>
      <div className="actions"><button type="button" onClick={()=>void discover()} disabled={busy}>{mode==="check"?"Checking local models…":models?"Refresh models":"Check local models"}</button>{models&&<span role="status">{models.status==="ready"?"Local endpoint ready":models.status==="disabled"?"Planner disabled":"Local endpoint unavailable"}</span>}</div>
      {models?.status==="disabled"&&<p className="muted">Start LM Studio’s local server, enable <code>STUDIO_LOCAL_LLM_ENABLED=1</code> for the Studio process, then restart Studio. Manual projects work without it.</p>}
      {models?.message&&<p className="muted">{models.message}</p>}
      {models?.status==="ready"&&models.models.length>0&&<form onSubmit={event=>{event.preventDefault();if(!busy&&model&&idea.trim())void requestDraft();}}>
        <label>Local model<select required value={model} disabled={busy} onChange={e=>setModel(e.target.value)}>{models.models.map(id=><option key={id} value={id}>{id}</option>)}</select></label>
        <label>Video idea<textarea required rows={3} maxLength={4000} value={idea} disabled={busy} onChange={e=>setIdea(e.target.value)} placeholder="A short rooftop story with two characters and one quiet punchline."/></label>
        <button type="submit" disabled={busy||!model||!idea.trim()}>{mode==="draft"?"Waiting for local model…":"Generate proposal"}</button>
      </form>}
      {proposal&&<div className="proposal-review"><label>Review episode JSON<textarea className="mono" rows={12} spellCheck={false} disabled={busy} value={proposal} onChange={e=>setProposal(e.target.value)}/></label><button type="button" className="primary" disabled={busy||!proposal.trim()} onClick={saveDraft}>Create project from proposal</button></div>}
      {error&&<p className="message error" role="alert">{error}</p>}
    </div>
  </details>;
}
