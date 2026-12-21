import {StickmanDirector} from "./StickmanDirector";
import { lazy,Suspense,useEffect,useState,type ChangeEvent,type ReactNode } from "react";
import { createRoot } from "react-dom/client";
import { assetUrl,get,outputUrl,write,type Asset,type Capabilities,type Episode,type Job,type Project,type Shot,type Summary,type Version } from "./api";
import {Icon} from "./icons";
import {LocalPlanner} from "./LocalPlanner";
import {CaptionEditor} from "./CaptionEditor";
import "./style.css";

const ModelPreview=lazy(()=>import("./ModelPreview").then(x=>({default:x.ModelPreview})));
const views=[["Projects","grid"],["Script","script"],["Storyboard","board"],["Cast & Voices","cast"],["Media","media"],["Sound","sound"],["Editor","editor"],["Captions","caption"],["Renders","render"],["Settings","settings"]] as const;
type View=typeof views[number][0];
type ConstructorResult = Project;
const freshEpisode=(title:string):Episode=>({schemaVersion:1,title,format:"9:16",fps:24,cast:[{id:"narrator",name:"Narrator",voiceSlot:1,character:"demo-teal"}],environment:"demo-rooftop",shots:[{id:"scene_1",camera:"wide",action:"idle",lines:[]}]});
const uid=(prefix:string)=>`${prefix}_${crypto.randomUUID().slice(0,8)}`;
const msg=(e:unknown)=>e instanceof Error?e.message:String(e);
const when=(s:string)=>{const d=new Date(s);return Number.isNaN(d.valueOf())?s:d.toLocaleString(undefined,{dateStyle:"medium",timeStyle:"short"});};
const mediaKind=(name:string)=>name.toLowerCase().split(".").pop()??"";
const mediaTypes={mp4:"video",mov:"video",webm:"video",png:"image",jpg:"image",jpeg:"image",webp:"image",wav:"dialogue",mp3:"dialogue",ogg:"dialogue",flac:"dialogue",glb:"prop",srt:"caption",vtt:"caption"} as Record<string,string>;
const mediaAccept=Object.keys(mediaTypes).map(e=>"."+e).join(",");
const audioKinds=new Set(["wav","mp3","flac","ogg"]);
const audioCategories=[["dialogue","Dialogue"],["ambience","Ambience"],["foley","Foley"],["sfx","Effects"],["music","Music"]] as const;
const fileLabel=(n:string)=>n==="final.mp4"?"Review MP4":n;
const qualitySizes:Record<string,string>={draft:"360 × 640 · 12 fps",standard:"720 × 1280 · 24 fps",final:"1080 × 1920 · 24 fps"};
const lastVideo=(jobs:Job[],id:string)=>jobs.find(j=>j.projectId===id&&j.state==="succeeded"&&j.files.some(f=>f.endsWith(".mp4")));
const firstVideo=(j:Job)=>j.files.find(f=>f==="final.mp4")??j.files.find(f=>f.endsWith(".mp4"))??"";
const downloadJSON=(data:unknown,name:string)=>{const url=URL.createObjectURL(new Blob([JSON.stringify(data,null,2)+"\n"],{type:"application/json"}));const a=document.createElement("a");a.download=name;a.href=url;a.click();setTimeout(()=>URL.revokeObjectURL(url),1000);};
const downloadText=(data:string,name:string)=>{const url=URL.createObjectURL(new Blob([data],{type:"text/plain;charset=utf-8"}));const a=document.createElement("a");a.download=name;a.href=url;a.click();setTimeout(()=>URL.revokeObjectURL(url),1000);};
function Pill({children,kind=""}:{children:ReactNode;kind?:string}){return <span className={`pill ${kind}`}>{children}</span>;}
function Empty({icon,title,children}:{icon:string;title:string;children:ReactNode}){return <div className="empty"><span className="empty-icon"><Icon name={icon}/></span><h3>{title}</h3><div>{children}</div></div>;}
function Heading({eyebrow,title,description,actions}:{eyebrow:string;title:string;description:string;actions?:ReactNode}){return <header className="page-heading"><div><p className="eyebrow">{eyebrow}</p><h1>{title}</h1><p className="muted intro">{description}</p></div>{actions&&<div className="actions">{actions}</div>}</header>;}
function isValidView(s:string|null):s is View{return views.some(([v])=>v===s);}
function readRoute(){const q=new URLSearchParams(location.search); const v=q.get("view");return {id:q.get("project"),view:isValidView(v)?v:"Projects" as View};}

function App(){
  const initial=readRoute();
  const [view,setView]=useState<View>(initial.view);
  const [projects,setProjects]=useState<Summary[]>([]);
  const [project,setProject]=useState<Project|null>(null);
  const [draft,setDraft]=useState<Episode|null>(null);
  const [history,setHistory]=useState<Episode[]>([]);
  const [future,setFuture]=useState<Episode[]>([]);
  const [versions,setVersions]=useState<Version[]>([]);
  const [jobs,setJobs]=useState<Job[]>([]);
  const [media,setMedia]=useState<Asset[]>([]);
  const [caps,setCaps]=useState<Capabilities|null>(null);
  const [status,setStatus]=useState("Connecting");
  const [notice,setNotice]=useState("");
  const [error,setError]=useState("");
  const [busy,setBusy]=useState(false);
  const [captionDirty,setCaptionDirty]=useState(false);
  const [search,setSearch]=useState("");
  const [mediaSearch,setMediaSearch]=useState("");
  const [category,setCategory]=useState("auto");
  const [roleFilter,setRoleFilter]=useState("all");
  const [diff,setDiff]=useState<{changedLineIds:string[];changedShotIds:string[];shotOrderChanged:boolean;lockedShotConflicts:string[]}|null>(null);
  const [selectedAsset,setSelectedAsset]=useState<Asset|null>(null);
  const [quality,setQuality]=useState("draft");
  const [shot,setShot]=useState("");
  const [creation,setCreation]=useState(false);
  const [title,setTitle]=useState("");
  const [historyOpen,setHistoryOpen]=useState(false);
  const [dragging,setDragging]=useState(false);
  const [archived,setArchived]=useState(false);
  const [selectedJob,setSelectedJob]=useState("");
  const [openInspector,setOpenInspector]=useState(true);
  const [mobileNavigation,setMobileNavigation]=useState(false);
  const dirty=!!project&&!!draft&&JSON.stringify(project.episode)!==JSON.stringify(draft);
  const queued=jobs.filter(j=>["queued","waiting","running"].includes(j.state)).length;
  const completed=project?lastVideo(jobs,project.id):undefined;
  const chosenShot=draft?.shots.find(s=>s.id===shot)??draft?.shots[0];
  const filteredMedia=media.filter(asset=>{
    const allowedRole=view!=="Sound"||(audioKinds.has(mediaKind(asset.name))&&(roleFilter==="all"||asset.category===roleFilter));
    return allowedRole&&asset.name.toLocaleLowerCase().includes(mediaSearch.toLocaleLowerCase());
  });

  function route(next:View,id=project?.id??null){
    if(view==="Captions"&&next!==view&&captionDirty&&!window.confirm("Leave without saving your caption edits?"))return;
    if(next!==view&&(next==="Sound"||next==="Media")){
      setCategory("auto");setRoleFilter("all");setSelectedAsset(null);
    }
    setView(next);setMobileNavigation(false);
    const q=new URLSearchParams();if(id)q.set("project",id);if(next!=="Projects")q.set("view",next);
    window.history.replaceState(null,"",q.size?"?"+q.toString():location.pathname);
  }
  function useProject(p:Project, target:View="Script"){
    setProject(p);setDraft(p.episode);setHistory([]);setFuture([]);setShot(p.episode.shots[0]?.id??"");setVersions([]);setHistoryOpen(false);setSelectedJob("");setDiff(null);route(target,p.id);
  }
  const refreshProjects=async()=>setProjects((await get<{projects:Summary[]}>("/api/projects")).projects);
  const refreshJobs=async()=>setJobs((await get<{jobs:Job[]}>("/api/jobs")).jobs);
  const refreshMedia=async()=>setMedia((await get<{media:Asset[]}>("/api/media")).media);
  useEffect(()=>{
    let active=true;
    async function boot(){
      const [health,all,features]=await Promise.all([get<{service:string}>("/health"),get<{projects:Summary[]}>("/api/projects"),get<Capabilities>("/api/capabilities")]);
      if(!active)return;
      setStatus(health.service?"Local · Connected":"Local");setProjects(all.projects);setCaps(features);
      const initialRoute=readRoute();
      if(initialRoute.id){const p=await get<Project>("/api/projects/"+encodeURIComponent(initialRoute.id));if(active)useProject(p,initialRoute.view);}
      await Promise.all([refreshJobs(),refreshMedia()]);
    }
    void boot().catch(e=>{if(active){setError(msg(e));setStatus("Local · Unavailable");}});
    const timer=window.setInterval(()=>{if(active)void refreshJobs().catch(()=>{});},2200);
    return()=>{active=false;clearInterval(timer);};
  },[]);
  useEffect(()=>{
    if(!dirty&&!captionDirty)return;
    const protect=(e:BeforeUnloadEvent)=>{e.preventDefault();e.returnValue="";};
    window.addEventListener("beforeunload",protect);return()=>window.removeEventListener("beforeunload",protect);
  },[dirty,captionDirty]);
  useEffect(()=>{
    if(!dirty||!project||!draft||busy||project.archived)return;
    if(!draft.title.trim()||draft.shots.some(s=>s.lines.some(l=>!l.text.trim())))return;
    const id=window.setTimeout(()=>{void save(true);},6500);return()=>window.clearTimeout(id);
  },[dirty,project,draft]);

  async function perform<T>(fn:()=>Promise<T>,onSuccess:(value:T)=>void|Promise<void>,success?:string) {
    setBusy(true);setError("");setNotice("");
    try{const data=await fn();await onSuccess(data);if(success)setNotice(success);}
    catch(e){setError(msg(e));}
    finally{setBusy(false);}
  }
  function edit(next:Episode){
    if(!draft||project?.archived||busy)return;
    setHistory(h=>[...h.slice(-39),draft]);setFuture([]);setDraft(next);setDiff(null);
  }
  function undo(){
    if(!history.length||!draft)return;
    setFuture(f=>[draft,...f]);setDraft(history[history.length-1]);setHistory(h=>h.slice(0,-1));
  }
  function redo(){
    if(!future.length||!draft)return;
    setHistory(h=>[...h,draft]);setDraft(future[0]);setFuture(f=>f.slice(1));
  }
  function updateShot(id:string,change:(old:Shot)=>Shot){if(draft)edit({...draft,shots:draft.shots.map(s=>s.id===id?change(s):s)});}
  function moveShot(id:string,step:number){
    if(!draft)return;const rows=[...draft.shots],from=rows.findIndex(s=>s.id===id),to=from+step;if(from<0||to<0||to>=rows.length)return;
    [rows[from],rows[to]]=[rows[to],rows[from]];edit({...draft,shots:rows});
  }
  function save(auto=false){
    if(!project||!draft||!dirty||busy)return;
    return perform(()=>write<Project>("/api/projects/"+project.id,"PATCH",{revision:project.revision,episode:draft}),async p=>{
      setProject(p);setDraft(current=>current===draft?p.episode:current);await refreshProjects();
      if(historyOpen)await loadVersions(p.id);
    },auto?undefined:"Project saved.");
  }
  function confirmDiscard(){return !dirty||window.confirm("Discard the unsaved edits in this project?");}
  async function loadVersions(id:string){setVersions((await get<{versions:Version[]}>(`/api/projects/${id}/versions`)).versions);}
  function openProject(id:string){if(confirmDiscard())void perform(()=>get<Project>("/api/projects/"+id),p=>useProject(p));}
  function create(episode:Episode){if(confirmDiscard())void perform(()=>write<ConstructorResult>("/api/projects","POST",episode),async p=>{setCreation(false);setTitle("");useProject(p);await refreshProjects();},"Project created.");}
  function loadSample(key:"space"|"stickman"){
    if(busy||!confirmDiscard())return;
    void perform(async ()=>{
      const episode=await get<Episode>(`/api/examples/${key}`);
      return write<Project>("/api/projects","POST",episode);
    },async p=>{setCreation(false);useProject(p);await refreshProjects();},"Editable example created. Choose Render draft to try it.");
  }
  async function importProject(e:ChangeEvent<HTMLInputElement>){
    const file=e.target.files?.[0];e.target.value="";if(!file)return;
    if(file.size>2_000_000){setError("Choose an episode file under 2 MB.");return;}
    try{
      const input=(await file.text()).replace(/^\uFEFF/,"");
      if(file.name.toLowerCase().endsWith(".txt")){
        const episode=freshEpisode(file.name.replace(/\.txt$/i,""));
        episode.shots[0].lines=input.split(/\r?\n/).map(s=>s.trim()).filter(Boolean).map(text=>({id:uid("line"),speaker:"narrator",text}));
        if(!episode.shots[0].lines.length)throw new Error("The script file is empty.");
        create(episode);
      }else create(JSON.parse(input) as Episode);
    }catch(e){setError("Could not read the episode: "+msg(e));}
  }
  function queue(q:string){
    if(!project||busy||dirty||captionDirty)return;
    void perform(()=>write<Job>("/api/jobs","POST",{projectId:project.id,revision:project.revision,quality:q,idempotencyKey:crypto.randomUUID()}),async job=>{
      setSelectedJob(job.id);route("Renders");await refreshJobs();
    },"Render added to the local queue.");
  }
  function mutateJob(id:string,action:"cancel"|"resume"){void perform(()=>write<Job>(`/api/jobs/${id}/${action}`,"POST",{}),refreshJobs,action==="cancel"?"Cancellation requested.":"Job returned to the queue.");}
  async function importMedia(files:FileList|File[]){
    if(!files.length)return;
    setRoleFilter("all");setMediaSearch("");setBusy(true);setError("");setNotice("");
    const failed:string[]=[];let count=0;
    for(const file of Array.from(files)){
      const multipart=new FormData();multipart.append("file",file);multipart.append("category",category!=="auto"?category:view==="Sound"?(audioKinds.has(mediaKind(file.name))?"sfx":"unknown"):mediaTypes[mediaKind(file.name)]??"unknown");
      try{const asset = await write<Asset>("/api/media","POST",multipart);if(asset.id&&count===0)setSelectedAsset(asset);count++;}
      catch(e){failed.push(file.name+": "+msg(e));}
    }
    try{await refreshMedia();if(count)setNotice(`${count} original ${count===1?"file":"files"} imported.`);}
    catch(e){failed.push(msg(e));}
    finally{if(failed.length)setError(failed.join(" · "));setBusy(false);}
  }
  function toggleVersions(){
    if(!project)return;
    setHistoryOpen(!historyOpen);if(!historyOpen)void perform(()=>loadVersions(project.id),()=>{});
  }
  function archive(){if(!project)return;
    if(!confirmDiscard())return;
    void perform(()=>write<Project>(`/api/projects/${project.id}/archive`,"POST",{revision:project.revision,archived:!project.archived}),async p=>{useProject(p,"Projects");await refreshProjects();},project.archived?"Project returned to the workspace.":"Project archived.");
  }
  function duplicate(){if(!project)return;void perform(()=>write<Project>(`/api/projects/${project.id}/duplicate`,"POST",{}),async p=>{useProject(p);await refreshProjects();},"Project duplicated from the last saved revision.");}
  function restore(v:Version){if(!project||!window.confirm("Restore this version as a new revision? Your current version stays in history."))return;
    void perform(()=>write<Project>(`/api/projects/${project.id}/restore`,"POST",{revision:project.revision,sourceRevision:v.revision}),async p=>{useProject(p,view);await refreshProjects();},"Version restored as a new revision.");
  }

  const activeJobs=jobs.filter(j=>!project||j.projectId===project.id);
  const activeJob=activeJobs.find(j=>j.id===selectedJob)??activeJobs[0];
  const appName=<><span className="brand-icon"><Icon name="film"/></span><span><strong>Shorts Studio</strong><small>LOCAL PRODUCTION</small></span></>;
  const disabled=!draft||busy||!!project?.archived;
  const projectButton=<button type="button" className="primary" onClick={()=>setCreation(true)}><Icon name="plus"/>New project</button>;
  const preview=completed ? <video controls preload="metadata" src={outputUrl(completed.id,firstVideo(completed))} aria-label="Latest draft"/> : <div className="preview-empty"><Icon name="film" width="30" height="30"/><strong>{chosenShot?.camera??"Preview monitor"}</strong><small>{chosenShot?"Draft not rendered yet":"Select a scene to inspect"}</small></div>;
  const stageCard = <div className="panel monitor"><div className="panel-top"><span className="dot"/> <strong>Preview monitor</strong><Pill>{draft?.format??"9:16"}</Pill></div><div className="stage">{preview}</div><div className="monitor-meta"><span className="mono">{chosenShot?.id??"No scene selected"}</span><span>{completed?completed.revision===project?.revision?"Latest saved revision":"Earlier revision":`${draft?.fps??24} fps master`}</span></div></div>;
  const projectControls=project&&<div className="project-tools">
    <button disabled={busy||dirty} onClick={duplicate}>Duplicate</button>
    <button onClick={toggleVersions} disabled={busy} aria-expanded={historyOpen}>Version history</button>
    <button onClick={archive} disabled={busy}>{project.archived?"Return from archive":"Archive"}</button>
    <button onClick={()=>downloadJSON(draft,project.id+"-episode.json")}>Export episode JSON</button>
  </div>;
  const previewChanges=()=>{if(!project||!draft||!dirty)return;void perform(()=>write<{diff:NonNullable<typeof diff>}>("/api/projects/"+project.id,"PATCH",{revision:project.revision,episode:draft,dryRun:true}),result=>setDiff(result.diff));};
  const diffControls=diff&&<div className="panel edit-panel change-report"><h2>Unsaved changes</h2><p>{diff.changedLineIds.length} dialogue lines and {diff.changedShotIds.length} scenes changed.{diff.shotOrderChanged?" Scene order changed.":""}</p>{!!diff.lockedShotConflicts.length&&<p className="message error">Locked scenes cannot be changed: {diff.lockedShotConflicts.join(", ")}.</p>}</div>;
  const versionControls=historyOpen&&project&&<section className="panel versions"><h2>Version history</h2>{versions.length===0&&<p className="muted">No versions returned.</p>}{versions.map(v=><div className="row" key={v.revision}><span><strong>{v.title??project.title}</strong><small className="mono">{v.revision}{v.createdAt?" · "+when(v.createdAt):""}</small></span><button disabled={busy||dirty||v.revision===project.revision||project.archived} onClick={()=>restore(v)}>{v.revision===project.revision?"Current":"Restore"}</button></div>)}</section>;

  return <div className="app">
    <a className="skip" href="#workspace">Skip to workspace</a>
    <aside className={mobileNavigation?"rail mobile-open":"rail"} aria-label="Studio navigation">
      <button className="brand" aria-label="Go to Projects" onClick={()=>route("Projects")}>{appName}</button>
      <span className="nav-label">WORKSPACE</span>
      <nav>{views.map(([label,icon])=><button key={label} className={view===label?"nav-button selected":"nav-button"} onClick={()=>route(label)} aria-current={view===label?"page":undefined}><Icon name={icon}/>{label}{label==="Renders"&&queued>0&&<span className="badge">{queued}</span>}</button>)}</nav>
      <div className="rail-footer"><span className="dot"/><div><strong>{status}</strong><small>No cloud services enabled</small></div></div>
    </aside>
    <main id="workspace">
      <div className="topbar">
        <button className="mobile-menu" aria-expanded={mobileNavigation} onClick={()=>setMobileNavigation(x=>!x)}>Menu</button>
        <div className="breadcrumbs"><button onClick={()=>route("Projects")}>Workspace</button><Icon name="chevron" width="13" height="13"/><strong>{draft?.title||view}</strong></div>
        <div className="top-actions">{project&&<><span className="save-status" title={String(project.revision)}><i className={dirty||captionDirty?"status pending":"status"} />{busy?"Working…":project.archived?"Archived":dirty||captionDirty?"Unsaved edits":"Saved"}</span><button disabled={!dirty||disabled} onClick={()=>void save()}>Save</button><button className="primary" disabled={!caps?.renderer||disabled||dirty||captionDirty||!!project.hasOpenReel} onClick={()=>queue("draft")}><Icon name="play"/>Render draft</button></>}</div>
      </div>
      <div className="workspace">
        {(error||notice)&&<div className={error?"message error":"message"} role={error?"alert":"status"}>{error||notice}<button aria-label="Dismiss message" onClick={()=>{setError("");setNotice("");}}><Icon name="close"/></button></div>}
        {view==="Projects"&&<>
          <Heading eyebrow="LOCAL WORKSPACE" title="Projects" description="Write, assemble and render short videos without leaving this computer." actions={<><label className="button file-button"><input type="file" accept=".json,.txt" onChange={e=>void importProject(e)} disabled={busy}/><Icon name="render"/>Import episode</label>{projectButton}</>}/>
          {creation&&<form className="panel creation" onSubmit={e=>{e.preventDefault();if(title.trim())create(freshEpisode(title.trim()));}}><label htmlFor="new-title">Project title</label><div className="actions"><input id="new-title" autoFocus value={title} onChange={e=>setTitle(e.target.value)} maxLength={160} required placeholder="e.g. A Little Space"/><button className="primary" disabled={busy||!title.trim()}>Create project</button><button type="button" onClick={()=>setCreation(false)}>Cancel</button></div></form>}
          <div className="feature"><div className="feature-art" aria-hidden="true"><i/><i/><i/><i/></div><div><p className="eyebrow">STUDIO / OFFLINE WORKFLOW</p><h2>From first line<br/>to final frame.</h2><p>Start with a script. Keep every take, edit and export in your local project.</p></div><Pill kind="accent">STUDIO v0.1</Pill></div>
          <section className="studio-sample panel" aria-labelledby="sample-episode">
            <div>
              <p className="eyebrow">Featured offline example</p>
              <h2 id="sample-episode">A Little Space</h2>
              <p>Two rooftop robots. One falling star. One very big misunderstanding.</p>
              <button type="button" onClick={()=>loadSample("space")} disabled={busy}><Icon name="board"/>Open editable example</button>
            </div>
            <div className="sample-art" aria-hidden="true"><span /></div>
          </section>
          <StickmanDirector disabled={busy} onCreate={create} onExample={()=>loadSample("stickman")}/>
          <LocalPlanner onCreate={create} disabled={busy}/>
          <section className="project-list"><div className="section-heading"><div><p className="eyebrow">LIBRARY</p><h2>{archived?"Archived projects":"Recent projects"}</h2></div><div className="actions"><label className="search"><Icon name="search"/><input aria-label="Search projects" placeholder="Search projects" value={search} onChange={e=>setSearch(e.target.value)}/></label><button aria-pressed={archived} onClick={()=>setArchived(x=>!x)}>{archived?"Active projects":"Archive"}</button></div></div>
          {projects.filter(p=>p.archived===archived&&p.title.toLocaleLowerCase().includes(search.toLocaleLowerCase())).length ?
            <div className="project-grid">{projects.filter(p=>p.archived===archived&&p.title.toLocaleLowerCase().includes(search.toLocaleLowerCase())).map((p,i)=><button key={p.id} className="project-card" disabled={busy} onClick={()=>openProject(p.id)}><div className={`project-thumb theme-${i%3}`}><Icon name="film" width="26" height="26"/><small>{p.archived?"ARCHIVED":"EPISODE"}</small></div><div className="project-card-info"><strong>{p.title}</strong><small>{when(p.updatedAt)}</small><Icon name="arrow"/></div></button>)}</div>:
            <Empty icon="grid" title={search?"No matching projects":archived?"No archived projects":"Your workspace is ready"}>{search?"Try a different search.":archived?"Archived work stays in this library.":"Create an episode or import a saved script to get started."}</Empty>}</section>
        </>}
        {(view==="Script"||view==="Storyboard")&&(!draft||!project?<Empty icon="script" title="Open a project first"><button onClick={()=>route("Projects")}>Project library</button></Empty>:<>
          <Heading eyebrow={view==="Script"?"01 / WRITE":"02 / PLAN"} title={view} description={view==="Script"?"Write dialogue by scene. Save a revision, then render a draft.":"Set the camera, action, props and sound anchors for each scene."} actions={<><button onClick={previewChanges} disabled={!dirty||disabled}>Review changes</button><button onClick={undo} disabled={!history.length||disabled}>Undo</button><button onClick={redo} disabled={!future.length||disabled}>Redo</button>{view==="Script"&&<button onClick={()=>downloadText(draft.shots.flatMap(s=>s.lines.map(l=>`${draft.cast.find(c=>c.id===l.speaker)?.name??l.speaker}: ${l.text}`)).join("\n"),project.id+"-script.txt")}>Export TXT</button>}</>}/>
          {projectControls}{versionControls}{diffControls}
          <div className="work-grid">
            <aside className="panel scene-rail"><div className="panel-top"><strong>Scenes</strong><small>{draft.shots.length}</small></div>
              {draft.shots.map((s,i)=><button className={chosenShot?.id===s.id?"scene selected":"scene"} aria-pressed={chosenShot?.id===s.id} key={s.id} onClick={()=>setShot(s.id)}><span className="scene-num">{String(i+1).padStart(2,"0")}</span><span><strong>{s.camera} / {s.action}</strong><small>{s.lines.length} {s.lines.length===1?"line":"lines"}</small></span></button>)}
              <button className="add" disabled={disabled||draft.shots.length>=36} onClick={()=>{const id=uid("scene");edit({...draft,shots:[...draft.shots,{id,camera:"wide",action:"idle",lines:[]}]});setShot(id);}}><Icon name="plus"/>Add scene</button>
            </aside>
            <div className="writing">
              {view==="Storyboard"&&stageCard}
              <div className="panel edit-panel"><div className="section-heading"><h2>{view==="Script"?"Dialogue":"Scene details"}</h2><button aria-expanded={openInspector} onClick={()=>setOpenInspector(b=>!b)}>{openInspector?"Hide":"Show"} inspector</button></div>
                {chosenShot&&view==="Script"&&<><p className="muted">Write or paste directly into a line. Add speaker turns below.</p><div className="lines">{chosenShot.lines.map((line,i)=><div className="line" key={line.id}>
                  <div className="line-top"><span className="mono">{String(i+1).padStart(2,"0")}</span><select aria-label={`Speaker for line ${i+1}`} value={line.speaker} disabled={disabled||chosenShot.locked} onChange={e=>{const speaker=e.target.value;updateShot(chosenShot.id,s=>({...s,lines:s.lines.map(l=>l.id===line.id?{...l,speaker}:l)}));}}>{draft.cast.map(c=><option key={c.id} value={c.id}>{c.name}</option>)}</select><button className="icon-button" aria-label={`Remove line ${i+1}`} disabled={disabled||chosenShot.locked} onClick={()=>updateShot(chosenShot.id,s=>({...s,lines:s.lines.filter(l=>l.id!==line.id)}))}><Icon name="close"/></button></div>
                  <textarea rows={2} maxLength={1000} aria-label={`Line ${i+1}`} placeholder="Type dialogue…" disabled={disabled||chosenShot.locked} value={line.text} onChange={e=>{const text=e.target.value;updateShot(chosenShot.id,s=>({...s,lines:s.lines.map(l=>l.id===line.id?{...l,text}:l)}));}}/>
                  <label className="inline-field">Pause after, ms <input type="number" aria-label={`Pause after line ${i+1}, milliseconds`} value={line.pauseAfterMs??0} min={0} max={10000} disabled={disabled||chosenShot.locked} onChange={e=>{const pauseAfterMs=Number(e.target.value);updateShot(chosenShot.id,s=>({...s,lines:s.lines.map(l=>l.id===line.id?{...l,pauseAfterMs}:l)}));}}/></label>
                </div>)}</div><button className="add" disabled={disabled||!draft.cast.length||chosenShot.lines.length>=30||chosenShot.locked} onClick={()=>updateShot(chosenShot.id,s=>({...s,lines:[...s.lines,{id:uid("line"),speaker:draft.cast[0].id,text:""}]}))}><Icon name="plus"/>Add line</button></>}
                {chosenShot&&view==="Storyboard"&&<><div className="form-grid">{(["camera","action","expression","prop"] as const).map(key=><label key={key}>{key==="prop"?"Prop ID":key}<input value={chosenShot[key]??""} disabled={disabled||chosenShot.locked} placeholder={key==="prop"?"No prop":key} onChange={e=>{const value=e.target.value;updateShot(chosenShot.id,s=>({...s,[key]:(key==="prop"||key==="expression")&&!value?null:value}));}}/></label>)}</div><div className="actions"><label className="inline-field"><input type="checkbox" checked={!!chosenShot.locked} disabled={disabled} onChange={e=>{const locked=e.target.checked;updateShot(chosenShot.id,s=>({...s,locked}));}}/>Lock saved scene</label><button disabled={disabled||chosenShot.locked||draft.shots[0]?.id===chosenShot.id} onClick={()=>moveShot(chosenShot.id,-1)}>Move earlier</button><button disabled={disabled||chosenShot.locked||draft.shots.at(-1)?.id===chosenShot.id} onClick={()=>moveShot(chosenShot.id,1)}>Move later</button>{draft.shots.length>1&&<button disabled={disabled||chosenShot.locked} onClick={()=>{if(window.confirm("Remove this scene from the working script?"))edit({...draft,shots:draft.shots.filter(s=>s.id!==chosenShot.id)});}}>Remove scene</button>}</div>
                  <h3>Sound cues</h3><p className="muted">These notes mark sound intent for editing. They do not add audio to the native timeline.</p>
                  {chosenShot.cues?.map((cue,index)=><div className="line" key={cue.id}><div className="form-grid">
                    <label>Event<input aria-label={`Cue ${index+1} event`} disabled={disabled||chosenShot.locked||cue.locked} maxLength={80} value={cue.event} onChange={e=>{const event=e.target.value;updateShot(chosenShot.id,s=>({...s,cues:s.cues?.map(c=>c.id===cue.id?{...c,event}:c)}));}}/></label>
                    <label>Search hint<input aria-label={`Cue ${index+1} search hint`} disabled={disabled||chosenShot.locked||cue.locked} maxLength={180} value={cue.query} onChange={e=>{const query=e.target.value;updateShot(chosenShot.id,s=>({...s,cues:s.cues?.map(c=>c.id===cue.id?{...c,query}:c)}));}}/></label>
                    <label>Frame offset<input aria-label={`Cue ${index+1} frame offset`} type="number" min={-240} max={240} disabled={disabled||chosenShot.locked||cue.locked} value={cue.offsetFrames} onChange={e=>{const offsetFrames=Number(e.target.value);updateShot(chosenShot.id,s=>({...s,cues:s.cues?.map(c=>c.id===cue.id?{...c,offsetFrames}:c)}));}}/></label></div>
                    <button disabled={disabled||chosenShot.locked||cue.locked} onClick={()=>updateShot(chosenShot.id,s=>({...s,cues:s.cues?.filter(c=>c.id!==cue.id)}))}>Remove cue {index+1}</button>
                  </div>)}
                  <button className="add" disabled={disabled||chosenShot.locked||(chosenShot.cues?.length??0)>=20} onClick={()=>updateShot(chosenShot.id,s=>({...s,cues:[...(s.cues??[]),{id:uid("cue"),event:"impact",query:"soft impact",offsetFrames:0}]}))}><Icon name="plus"/>Add cue</button></>}
              </div>
            </div>
            {openInspector&&<aside className="panel inspector"><div className="panel-top"><strong>Inspector</strong><small>Episode</small></div><div className="fields">
              <label>Project title<input disabled={disabled} value={draft.title} onChange={e=>edit({...draft,title:e.target.value})}/></label>
              <label>Aspect ratio<select disabled={disabled} value={draft.format} onChange={e=>edit({...draft,format:e.target.value as Episode["format"]})}><option>9:16</option><option>16:9</option><option>1:1</option></select></label>
              <label>Set ID<input disabled={disabled} value={draft.environment} onChange={e=>edit({...draft,environment:e.target.value})}/></label>
              <div className="divider"/><span className="eyebrow">ESTIMATED DURATION</span><strong className="measure">{Math.max(1,Math.round(draft.shots.flatMap(s=>s.lines).reduce((time,l)=>time+l.text.trim().split(/\s+/).filter(Boolean).length/2.6+(l.pauseAfterMs??0)/1000,0)))} s</strong><small className="muted">Dialogue reading estimate, not measured audio.</small>
            </div></aside>}
          </div>
        </>)}
        {view==="Cast & Voices"&&<>
          <Heading eyebrow="03 / CAST" title="Cast & Voices" description="Use up to three voice slots. Reuse a slot across characters when needed."/>
          {!draft?<Empty icon="cast" title="Open a project first"><button onClick={()=>route("Projects")}>Project library</button></Empty>:<div className="panel edit-panel form-list"><p className="muted">These are planning assignments. Use the opt-in Gemini voice command to make WAV takes, or import your own under Sound → Dialogue.</p>{draft.cast.map(c=><div className="form-grid" key={c.id}><label>Character name<input disabled={disabled} value={c.name} onChange={e=>{const name=e.target.value;edit({...draft,cast:draft.cast.map(p=>p.id===c.id?{...p,name}:p)});}}/></label><label>Character asset ID<input disabled={disabled} value={c.character} onChange={e=>{const character=e.target.value;edit({...draft,cast:draft.cast.map(p=>p.id===c.id?{...p,character}:p)});}}/></label><label>Voice slot<select disabled={disabled} value={c.voiceSlot} onChange={e=>{const voiceSlot=Number(e.target.value) as 1|2|3;edit({...draft,cast:draft.cast.map(p=>p.id===c.id?{...p,voiceSlot}:p)});}}><option value={1}>Voice 1</option><option value={2}>Voice 2</option><option value={3}>Voice 3</option></select></label></div>)}<button className="add" disabled={disabled||draft.cast.length>=12} onClick={()=>edit({...draft,cast:[...draft.cast,{id:uid("actor"),name:"New character",character:"demo-teal",voiceSlot:1}]})}><Icon name="plus"/>Add character</button></div>}
        </>}
        {(view==="Media"||view==="Sound")&&<>
          <Heading eyebrow={view==="Sound"?"05 / AUDIO":"04 / ASSETS"} title={view} description={view==="Sound"?"Audition dialogue and short transition effects. Filter by production role.":"Import reusable video, audio, images and embedded GLB assets."}/>
          <div className="panel edit-panel production-tip">
            {view==="Sound"?<><strong>Make a transition or bring your own takes</strong><p className="muted">Run <code>studio.cmd sfx list</code> offline. Import generated WAVs as Effects, or voice takes as Dialogue. Place cues against the edit in your timeline; importing alone doesn’t mix them into a render.</p></>:<><strong>Sculta-first prop workflow</strong><p className="muted">Run <code>studio.cmd props --help</code> for reusable models. Import the resulting self-contained GLB and orbit the preview here. A 3D prop isn’t a rigged actor or an automatic render.</p></>}
          </div>
          <div className={dragging?"dropzone dragging":"dropzone"} onDragOver={e=>{e.preventDefault();setDragging(true);}} onDragLeave={()=>setDragging(false)} onDrop={e=>{e.preventDefault();setDragging(false);if(!busy)void importMedia(e.dataTransfer.files);}}>
            <strong>Drop original files here</strong><small>Originals stay unchanged. Large media is streamed for preview.</small><div className="actions"><select aria-label="Import category" value={category} onChange={e=>setCategory(e.target.value)} disabled={busy}><option value="auto">Auto-detect</option>{view!=="Sound"&&<><option value="video">Video</option><option value="image">Image</option><option value="prop">3D prop</option><option value="caption">Captions</option></>}{audioCategories.map(([value,label])=><option key={value} value={value}>{label}</option>)}</select><label className="button file-button"><input type="file" accept={view==="Sound"?".wav,.mp3,.ogg,.flac":mediaAccept} multiple disabled={busy} onChange={e=>{if(e.target.files)void importMedia(e.target.files);e.target.value="";}}/><Icon name="plus"/>Choose files</label></div>
          </div>
          <div className="media-grid">
            <section className="panel"><div className="panel-top"><strong>{view==="Sound"?"Sound library":"Media library"}</strong><label className="search"><Icon name="search"/><input aria-label="Search media" placeholder="Find media" value={mediaSearch} onChange={e=>setMediaSearch(e.target.value)}/></label></div>
              {view==="Sound"&&<div className="padded"><label>Sound category <select aria-label="Sound category" value={roleFilter} onChange={e=>{setRoleFilter(e.target.value);setSelectedAsset(null);}}><option value="all">All sounds</option>{audioCategories.map(([value,label])=><option key={value} value={value}>{label}</option>)}</select></label></div>}
              {filteredMedia.map(a=><button key={a.id} className={selectedAsset?.id===a.id?"media-row selected":"media-row"} aria-pressed={selectedAsset?.id===a.id} onClick={()=>setSelectedAsset(a)}><Icon name={view==="Sound"?"sound":"media"}/><span><strong>{a.name}</strong><small>{a.category} · {(a.size/1024).toFixed(1)} KB</small></span></button>)}
              {!filteredMedia.length&&<p className="padded muted">No matching assets. Import a local file or change the filter.</p>}
            </section>
            <section className="panel edit-panel media-preview"><h2>Asset preview</h2>{selectedAsset?<><strong className="asset-title">{selectedAsset.name}</strong><AssetPreview key={selectedAsset.id} asset={selectedAsset}/><a className="button" href={assetUrl(selectedAsset.id)} download={selectedAsset.name}>Download original</a><small className="mono muted break-word">SHA-256 · {selectedAsset.sha256}</small></>:<p className="muted">Select an item to see or audition the original.</p>}</section>
          </div>
        </>}
        {view==="Editor"&&<>
          <Heading eyebrow="06 / ASSEMBLE" title="Editor" description="OpenReel is the only timeline editor. It runs locally and can import your draft footage and audio."/>
          <div className="media-grid">{stageCard}<section className="panel edit-panel"><h2>OpenReel</h2>
            {caps?.editor?<><p>{project&&caps?.nativePackageSaveAvailable?"Open this project, then use the Studio controls in OpenReel to load or save its native timeline. Reopen from this tab to see the latest revision.":"Import your rendered footage and audio in OpenReel. Open an episode first to link a native timeline to the studio when supported."}</p><a className="button primary" href={project&&caps?.nativePackageSaveAvailable?`/editor/?project=${encodeURIComponent(project.id)}`:"/editor/"} target="_blank" rel="noreferrer"><Icon name="arrow"/>Open local editor</a><p className="muted">The editor opens in a new tab so this workspace stays open.</p></>:<><p>OpenReel is not built in this installation.</p><p className="muted">Follow the repository’s OpenReel setup instructions. No substitute timeline is provided.</p></>}</section></div>
        </>}
        {view==="Captions"&&<>
          <Heading eyebrow="07 / ACCESSIBILITY" title="Captions" description="Edit, time and export subtitles for the current saved episode."/>
          {project?<CaptionEditor key={project.id} project={project} readOnly={dirty||busy} onDirty={setCaptionDirty} onSave={p=>{setProject(p);setDraft(p.episode);setHistory([]);setFuture([]);setDiff(null);void refreshProjects();if(historyOpen)void loadVersions(p.id);}}/>:
            <Empty icon="caption" title="No project open">Open a project to edit its subtitle track.</Empty>}
          {completed&&<div className="panel edit-panel"><h2>Previous render · revision {completed.revision}</h2>{completed.files.filter(f=>/\.(srt|vtt)$/i.test(f)).map(f=><a className="download-row" key={f} href={outputUrl(completed.id,f)} download={f}><Icon name="render"/>{f}</a>)}</div>}
        </>}
        {view==="Renders"&&<>
          <Heading eyebrow="08 / OUTPUT" title="Renders" description="Local render jobs, saved exports and QA files. Work continues when this browser tab closes." actions={project&&<><select aria-label="Render quality" value={quality} onChange={e=>setQuality(e.target.value)}><option value="draft">Draft</option><option value="standard">Standard</option><option value="final">Full HD</option></select><button className="primary" disabled={dirty||busy||!caps?.renderer||project.archived||!!project.hasOpenReel} onClick={()=>queue(quality)}><Icon name="play"/>Queue render</button></>}/>
          {project&&<p className="muted">{qualitySizes[quality]} for vertical projects. {dirty?"Save your latest edits before you queue a render.":project.hasOpenReel?"This revision contains native timeline edits. Use OpenReel export to preserve them.":!caps?.renderer?"FFmpeg is required for offline renders.":""}</p>}
          <div className="media-grid">
            <section className="panel"><div className="panel-top"><strong>{project?"Project jobs":"All jobs"}</strong><Pill>{activeJobs.length}</Pill></div>{activeJobs.map(j=><button className={activeJob?.id===j.id?"media-row selected":"media-row"} key={j.id} aria-pressed={activeJob?.id===j.id} onClick={()=>setSelectedJob(j.id)}><Icon name="render"/><span><strong>{j.quality} export</strong><small>{when(j.updatedAt)}</small></span><Pill kind={j.state==="succeeded"?"success":""}>{j.state}</Pill></button>)}{!activeJobs.length&&<p className="padded muted">No render jobs yet.</p>}</section>
            {activeJob&&<section className="panel edit-panel media-preview"><div className="section-heading"><h2>{activeJob.quality} export</h2><Pill>{activeJob.state}</Pill></div><small className="mono muted">Revision {activeJob.revision}</small>
              {typeof activeJob.progress==="string"&&<p>{activeJob.progress}</p>}{activeJob.error&&<p className="message error">{activeJob.error}</p>}
              {firstVideo(activeJob)&&<video controls preload="metadata" aria-label="Render preview" src={outputUrl(activeJob.id,firstVideo(activeJob))}/>}
              <div className="actions">{["queued","waiting","running"].includes(activeJob.state)&&<button disabled={busy} onClick={()=>mutateJob(activeJob.id,"cancel")}>Cancel</button>}{["interrupted","failed","canceled"].includes(activeJob.state)&&<button disabled={busy} onClick={()=>mutateJob(activeJob.id,"resume")}>Retry / resume</button>}</div>
              {activeJob.files.map(f=><a className="download-row" key={f} href={outputUrl(activeJob.id,f)} download={f}><Icon name="render"/>{fileLabel(f)}</a>)}
            </section>}
          </div>
        </>}
        {view==="Settings"&&<>
          <Heading eyebrow="09 / CONFIGURATION" title="Settings" description="Check what is available on this machine. Studio never needs the OpenClaw gateway token."/>
          <div className="panel edit-panel"><h2>Local capabilities</h2><div className="row"><span><strong>Offline FFmpeg renderer</strong><small>Local media inspection and rendering</small></span><Pill>{caps?.renderer?"Available":caps?"Missing":"Checking"}</Pill></div><div className="row"><span><strong>OpenReel editor</strong><small>Native timeline in your local browser</small></span><Pill>{caps?.editor?"Available":caps?"Not built":"Checking"}</Pill></div><div className="row"><span><strong>Live speech and sound providers</strong><small>No network calls will be made by the offline path</small></span><Pill>{caps?.liveProviders?.length?caps.liveProviders.join(", "):"Disabled"}</Pill></div><p className="muted">Run <code>doctor.cmd</code> from the project checkout to see installed versions and setup guidance.</p></div>
        </>}
      </div>
    </main>
  </div>;
}

function AudioAudition({url,name}:{url:string;name:string}){
  const [duration,setDuration]=useState<number|null>(null);
  const [failed,setFailed]=useState(false);
  return <><audio controls preload="metadata" src={url} aria-label={"Audition "+name} onError={()=>setFailed(true)}
    onLoadedMetadata={e=>{const seconds=e.currentTarget.duration;if(Number.isFinite(seconds))setDuration(seconds);}}/>
    {duration!==null&&<small className="muted" aria-label="Audio duration">{duration.toFixed(2)} s</small>}
    {failed&&<small className="muted">This browser couldn’t play the file. The original is still available to download.</small>}</>;
}
function AssetPreview({asset}:{asset:Asset}){
  const kind=mediaKind(asset.name),url=assetUrl(asset.id);
  if(audioKinds.has(kind))return <AudioAudition url={url} name={asset.name}/>;
  if(["mp4","webm","mov"].includes(kind))return <video controls preload="metadata" src={url} aria-label={asset.name}/>;
  if(["jpg","jpeg","png","webp","gif","avif"].includes(kind))return <img src={url} alt={asset.name}/>;
  if(kind==="glb")return <Suspense fallback={<p>Loading 3D tools…</p>}><ModelPreview url={url}/></Suspense>;
  return <a className="button" href={url} download={asset.name}>Download original</a>;
}

const root=document.getElementById("root");
if(!root)throw new Error("Studio root missing.");
createRoot(root).render(<App/>);
