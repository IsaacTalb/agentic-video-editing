import {useEffect,useRef,useState} from "react";
import {AnimationMixer, Box3, Color, DirectionalLight, Group, HemisphereLight, PerspectiveCamera, Scene, Vector3, WebGLRenderer, type AnimationClip, type Object3D} from "three";
import {OrbitControls} from "three/addons/controls/OrbitControls.js";
import {GLTFLoader} from "three/addons/loaders/GLTFLoader.js";

import {animationSeconds, canCaptureTurntable, captureTurntable} from "./TurntableExport";

const GLB_MAX = 48 * 1024 * 1024;
function validate(buffer:ArrayBuffer) {
  const view=new DataView(buffer);
  if(buffer.byteLength<20 || view.getUint32(0,true)!==0x46546c67 || view.getUint32(4,true)!==2 || view.getUint32(8,true)!==buffer.byteLength) throw new Error("Choose a valid GLB 2.0 model.");
  const len=view.getUint32(12,true);
  if(len>buffer.byteLength-20||len>4*1024*1024||view.getUint32(16,true)!==0x4e4f534a) throw new Error("GLB metadata is invalid or too large.");
  const doc=JSON.parse(new TextDecoder().decode(new Uint8Array(buffer,20,len)));
  if([...(doc.images??[]),...(doc.buffers??[])].some((item:{uri?:string})=>item.uri!==undefined)) throw new Error("Preview supports embedded images and buffers only.");
  if(doc.extensionsUsed?.some((name:string)=>!["KHR_materials_unlit","KHR_mesh_quantization"].includes(name))) throw new Error("This model uses extensions outside the local preview subset.");
}
export function ModelPreview({url}:{url:string}) {
  const host=useRef<HTMLDivElement>(null);
  const controlsRef=useRef<OrbitControls|null>(null);
  const turn=useRef(false);
  const mesh=useRef<Object3D|null>(null);
  const rendererRef=useRef<WebGLRenderer|null>(null);
  const resizeRef=useRef<(()=>void)|null>(null);
  const recording=useRef<AbortController|null>(null);
  const downloadUrl=useRef<string|null>(null);
  const motion=useRef<{mixer:AnimationMixer;clips:AnimationClip[];playing:boolean;last:number|null;redraw:()=>void}|null>(null);
  const [motions,setMotions]=useState<{name:string;duration:number}[]>([]);
  const [selectedMotion,setSelectedMotion]=useState(0);
  const [playing,setPlaying]=useState(false);
  const [clipType,setClipType]=useState<"turntable"|"animation">("turntable");
  const [clip,setClip]=useState<string|null>(null);
  const [recordingClip,setRecordingClip]=useState(false);
  const [recordingStatus,setRecordingStatus]=useState("");
  const [status,setStatus]=useState("Loading model…");
  const [spinning,setSpinning]=useState(false);
  useEffect(()=>{
    const root=host.current;
    if(!root)return;
    setStatus("Loading model…");
    setClip(null);setRecordingClip(false);setRecordingStatus("");
    setMotions([]);setSelectedMotion(0);setPlaying(false);turn.current=false;setSpinning(false);
    let renderer:WebGLRenderer;
    try{renderer=new WebGLRenderer({antialias:true,alpha:true});}
    catch{setStatus("A WebGL-capable desktop browser is required to preview 3D.");return;}
    rendererRef.current=renderer;
    let stopped=false;
    const controller=new AbortController();
    const scene=new Scene(); scene.background=null;
    const camera=new PerspectiveCamera(36,1,0.01,1000);
    camera.position.set(2,1.3,3);
    const controls=new OrbitControls(camera,renderer.domElement); controls.enableDamping=true; controlsRef.current=controls;
    let redraw=true;
    controls.addEventListener("change",()=>{redraw=true;});
    const reducedMotion=window.matchMedia("(prefers-reduced-motion: reduce)");
    scene.add(new HemisphereLight(new Color(0xf2eeff),new Color(0x484a60),2.3));
    const lamp=new DirectionalLight(0xfff0da,3); lamp.position.set(1,3,4); scene.add(lamp);
    renderer.setPixelRatio(Math.min(2,window.devicePixelRatio)); root.append(renderer.domElement);
    const fit=()=>{const {clientWidth:w,clientHeight:h}=root;if(!w||!h||recording.current)return;camera.aspect=w/h;camera.updateProjectionMatrix();renderer.setSize(w,h);redraw=true;};
    resizeRef.current=fit;
    const resize=new ResizeObserver(fit); resize.observe(root);
    renderer.setAnimationLoop(time=>{
      if(recording.current)return;
      const playback=motion.current;
      if(playback?.playing){
        if(playback.last!==null)playback.mixer.update(Math.min(.05,Math.max(0,(time-playback.last)/1000)));
        playback.last=time;redraw=true;
      }
      const active=mesh.current;
      if(active&&turn.current&&!reducedMotion.matches){active.rotation.y+=0.009;redraw=true;}
      controls.update();
      if(redraw){renderer.render(scene,camera);redraw=false;}
    });
    let modelRoot:Object3D|null=null;
    const dispose=(model:Object3D)=>model.traverse(o=>{const m=o as Object3D & {geometry?:{dispose:()=>void};material?:any}; m.geometry?.dispose(); const materials=Array.isArray(m.material)?m.material:[m.material]; for(const mat of materials){if(!mat)continue;for(const v of Object.values(mat)){const t=v as {isTexture?:boolean;dispose?:()=>void}|null; if(t?.isTexture)t.dispose?.();} mat.dispose();}});
    async function load() {
      try{
        const r=await fetch(url,{signal:controller.signal,credentials:"same-origin",redirect:"error"});
        if(!r.ok||!r.body)throw new Error("Model could not be read.");
        const reader=r.body.getReader(); const chunks:Uint8Array<ArrayBuffer>[]=[];let size=0;
        try{while(true){const part=await reader.read(); if(part.done)break; size+=part.value.byteLength;if(size>GLB_MAX){await reader.cancel();throw new Error("3D preview is limited to 48 MB.");}chunks.push(part.value as Uint8Array<ArrayBuffer>);}}
        finally{reader.releaseLock();}
        const buffer=await new Blob(chunks).arrayBuffer();validate(buffer);
        const model=await new GLTFLoader().parseAsync(buffer,"");
        if(stopped){dispose(model.scene);return;}
        const box=new Box3().setFromObject(model.scene),dims=box.getSize(new Vector3()), center=box.getCenter(new Vector3());
        const scale=Math.max(dims.x,dims.y,dims.z);
        if(!scale||!Number.isFinite(scale)){dispose(model.scene);throw new Error("Model has no visible, finite geometry.");}
        model.scene.position.copy(center).multiplyScalar(-1/scale); model.scene.scale.setScalar(1/scale);
        const pivot=new Group();pivot.add(model.scene);modelRoot=pivot;scene.add(pivot);mesh.current=pivot;
        const embedded=model.animations.filter(clip=>Number.isFinite(clip.duration)&&clip.duration>0&&clip.tracks.length>0).slice(0,32);
        if(embedded.length){
          motion.current={mixer:new AnimationMixer(pivot),clips:embedded,playing:false,last:null,redraw:()=>{redraw=true;}};
          setMotions(embedded.map((clip,index)=>({name:clip.name||`Motion ${index+1}`,duration:animationSeconds(clip)})));
        }
        controls.saveState();redraw=true;setStatus("");
      }catch(e){if(!stopped)setStatus(e instanceof Error?e.message:"3D model is unavailable.");}
    }
    void load();
    return ()=>{stopped=true;recording.current?.abort();recording.current=null;if(downloadUrl.current){URL.revokeObjectURL(downloadUrl.current);downloadUrl.current=null;}controller.abort();resize.disconnect();renderer.setAnimationLoop(null);controls.dispose();motion.current?.mixer.stopAllAction();if(modelRoot)motion.current?.mixer.uncacheRoot(modelRoot);motion.current=null;if(modelRoot)dispose(modelRoot);mesh.current=null;controlsRef.current=null;rendererRef.current=null;resizeRef.current=null;renderer.dispose();renderer.domElement.remove();};
  },[url]);
  function stopMotion() {
    const player=motion.current;
    if(player){player.playing=false;player.last=null;player.mixer.stopAllAction();player.redraw();}
    setPlaying(false);
  }
  function toggleMotion() {
    const player=motion.current;
    const selected=player?.clips[selectedMotion];
    if(!player||!selected)return;
    if(player.playing){stopMotion();return;}
    player.mixer.stopAllAction();
    player.mixer.clipAction(selected).reset().play();
    player.mixer.update(0);
    player.last=null;player.playing=true;
    turn.current=false;setSpinning(false);
    player.redraw();setPlaying(true);
  }
  async function makeClip(animation?:AnimationClip) {
    const renderer=rendererRef.current,model=mesh.current;
    if(recording.current||!renderer||!model)return;
    stopMotion();
    const type=animation?"animation":"turntable";
    const controller=new AbortController();
    recording.current=controller;
    setRecordingClip(true);setRecordingStatus("Rendering locally. Keep this tab visible.");
    try {
      // Allow the busy state to render before starting synchronous canvas setup.
      await new Promise(resolve=>window.setTimeout(resolve,60));
      controller.signal.throwIfAborted();
      const blob=await captureTurntable(renderer,model,controller.signal,(frames,total)=>{if(!controller.signal.aborted)setRecordingStatus(`Encoded ${frames} of ${total} frames locally.`);},animation);
      if(controller.signal.aborted)return;
      if(downloadUrl.current)URL.revokeObjectURL(downloadUrl.current);
      const url=URL.createObjectURL(blob);downloadUrl.current=url;
      setClipType(type);setClip(url);setRecordingStatus(animation?"Animation ready to preview or download.":"Turntable ready to preview or download.");
    } catch(error){if(!controller.signal.aborted)setRecordingStatus(error instanceof Error?error.message:"Could not record this 3D clip.");}
    finally {if(recording.current===controller){recording.current=null;resizeRef.current?.();setRecordingClip(false);}}
  }

  const canRecord=canCaptureTurntable();
  return <div className="model">
    <div className="model-canvas" ref={host} aria-label="Interactive 3D model preview" />
    <p role="status">{status}</p>
    <div className="actions">
      <button onClick={()=>controlsRef.current?.reset()} disabled={!!status}>Fit / reset view</button>
      <button aria-pressed={spinning} disabled={!!status||recordingClip} onClick={()=>{stopMotion();turn.current=!turn.current;setSpinning(turn.current);}}>{spinning?"Stop turntable":"Turntable"}</button>
      <button disabled={!!status||!canRecord||recordingClip} onClick={()=>void makeClip()}>Make turntable clip</button>
      {recordingClip&&<button onClick={()=>{recording.current?.abort();setRecordingStatus("Recording canceled.");}}>Cancel recording</button>}
    </div>
    {motions.length>0&&<div className="actions">
      <label>Embedded animation <select value={selectedMotion} disabled={recordingClip} onChange={e=>{stopMotion();setSelectedMotion(Number(e.target.value));}}>
        {motions.map((entry,index)=><option key={index} value={index}>{entry.name}</option>)}
      </select></label>
      <button aria-pressed={playing} disabled={recordingClip} onClick={toggleMotion}>{playing?"Stop animation":"Play animation"}</button>
      <button disabled={!canRecord||recordingClip} onClick={()=>{const selected=motion.current?.clips[selectedMotion];if(selected)void makeClip(selected);}}>Make animation clip</button>
      <small>Export: first {motions[selectedMotion]?.duration.toFixed(2)} s, portrait, silent.</small>
    </div>}
    {canRecord?<p role="status">{recordingStatus}</p>:<p>Turntable export requires a compatible desktop browser.</p>}
    {clip&&<div className="actions">
      <video controls playsInline preload="metadata" src={clip} aria-label={`Recorded ${clipType} clip`} />
      <a href={clip} download={`${clipType}.webm`}>Download {clipType} WebM</a>
    </div>}
  </div>;
}
