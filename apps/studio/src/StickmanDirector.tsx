import {useState, type FormEvent} from "react";
import type {Episode} from "./api";

const styles=[
  {id:"stickman-whiteboard", label:"Whiteboard", detail:"Ink lines on warm paper"},
  {id:"stickman-neon", label:"Neon", detail:"Bright outlines on a dark stage"},
] as const;
const actions=["point","idle","wave","jump"] as const;
const MAX_LINES=12;
const MAX_LINE=100;

export function StickmanDirector({disabled,onCreate,onExample}:{disabled:boolean;onCreate:(episode:Episode)=>void;onExample:()=>void}) {
  const [style,setStyle]=useState<(typeof styles)[number]["id"]>("stickman-whiteboard");
  const [title,setTitle]=useState("");
  const [script,setScript]=useState("");
  const [error,setError]=useState("");
  const parts=script.split(/\r?\n/).map(line=>line.trim()).filter(Boolean);
  const selected=styles.find(option=>option.id===style)!;
  const tooLong=parts.some(line=>[...line].length>MAX_LINE);

  function create(e:FormEvent) {
    e.preventDefault();
    if(!title.trim()||parts.length<1||parts.length>MAX_LINES||tooLong){setError(`Add a title and 1–${MAX_LINES} lines (up to ${MAX_LINE} characters each).`);return;}
    setError("");
    onCreate({
      schemaVersion:1,title:title.trim(),format:"9:16",fps:24,
      environment:style,cast:[{id:"narrator",name:"Narrator",voiceSlot:1,character:"stickman"}],
      shots:parts.map((text,i)=>{
        const action=actions[i%actions.length];
        return {
          id:`scene-${i+1}`,camera:i%2?"detail":"wide",action,
          lines:[{id:`line-${i+1}`,speaker:"narrator",text}],
          ...(action==="idle"?{}:{cues:[{id:`cue-${i+1}`,event:action==="jump"?"land":"pop",offsetFrames:0,query:"short animated accent"}]}),
        };
      }),
    });
  }
  return <section className="panel edit-panel director-panel" aria-labelledby="stickman-director-title">
    <div className="section-heading">
      <div><p className="eyebrow">OFFLINE / 2D ANIMATION</p><h2 id="stickman-director-title">Stickman Director</h2><p>Turn a short script into an editable vertical storyboard, then render it locally.</p></div>
      <button type="button" disabled={disabled} onClick={onExample}>Open stickman example</button>
    </div>
    <details>
      <summary>Create from script</summary>
      <form onSubmit={create}>
        <div className="actions">
          <label>Stickman title <input value={title} onChange={e=>setTitle(e.target.value)} maxLength={160} required disabled={disabled}/></label>
          <label>Animation style <select value={style} disabled={disabled} onChange={e=>{const choice=styles.find(item=>item.id===e.target.value);if(choice)setStyle(choice.id);}}>
            {styles.map(option=><option key={option.id} value={option.id}>{option.label}</option>)}
          </select></label>
        </div>
        <p className="muted">{selected.detail}. Each nonblank line becomes one scene.</p>
        <label>Stickman script<textarea value={script} onChange={e=>setScript(e.target.value)} maxLength={MAX_LINES*(MAX_LINE+2)} rows={5} required disabled={disabled} placeholder={"This is the problem.\nHere’s what I changed.\nNow watch what happens."}/></label>
        <p className="muted">{parts.length}/{MAX_LINES} lines · {MAX_LINE} characters per line. The offline draft can use timing tones when no original demo narration matches.</p>
        {error&&<p role="alert">{error}</p>}
        <button className="primary" disabled={disabled} type="submit">Create stickman storyboard</button>
      </form>
    </details>
  </section>;
}
