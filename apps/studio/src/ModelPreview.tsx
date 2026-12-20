import {useEffect,useRef,useState} from "react";
import {Box3, Color, DirectionalLight, HemisphereLight, PerspectiveCamera, Scene, Vector3, WebGLRenderer, type Object3D} from "three";
import {OrbitControls} from "three/addons/controls/OrbitControls.js";
import {GLTFLoader} from "three/addons/loaders/GLTFLoader.js";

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
  const [status,setStatus]=useState("Loading model…");
  const [spinning,setSpinning]=useState(false);
  useEffect(()=>{
    const root=host.current;
    if(!root)return;
    let renderer:WebGLRenderer;
    try{renderer=new WebGLRenderer({antialias:true,alpha:true});}
    catch{setStatus("A WebGL-capable desktop browser is required to preview 3D.");return;}
    let stopped=false;
    const controller=new AbortController();
    const scene=new Scene(); scene.background=null;
    const camera=new PerspectiveCamera(36,1,0.01,1000);
    camera.position.set(2,1.3,3);
    const controls=new OrbitControls(camera,renderer.domElement); controls.enableDamping=true; controlsRef.current=controls;
    scene.add(new HemisphereLight(new Color(0xf2eeff),new Color(0x484a60),2.3));
    const lamp=new DirectionalLight(0xfff0da,3); lamp.position.set(1,3,4); scene.add(lamp);
    renderer.setPixelRatio(Math.min(2,window.devicePixelRatio)); root.append(renderer.domElement);
    const resize=new ResizeObserver(()=>{const {clientWidth:w,clientHeight:h}=root;if(!w||!h)return;camera.aspect=w/h;camera.updateProjectionMatrix();renderer.setSize(w,h);}); resize.observe(root);
    renderer.setAnimationLoop(()=>{if(mesh.current&&turn.current&&!window.matchMedia("(prefers-reduced-motion: reduce)").matches)mesh.current.rotation.y+=0.009;controls.update();renderer.render(scene,camera);});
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
        modelRoot=model.scene;scene.add(modelRoot);mesh.current=modelRoot;controls.saveState();setStatus("");
      }catch(e){if(!stopped)setStatus(e instanceof Error?e.message:"3D model is unavailable.");}
    }
    void load();
    return ()=>{stopped=true;controller.abort();resize.disconnect();renderer.setAnimationLoop(null);controls.dispose();if(modelRoot)dispose(modelRoot);mesh.current=null;controlsRef.current=null;renderer.dispose();renderer.domElement.remove();};
  },[url]);
  return <div className="model"><div className="model-canvas" ref={host} aria-label="Interactive 3D model preview" /><p role="status">{status}</p><div className="actions"><button onClick={()=>controlsRef.current?.reset()} disabled={!!status}>Fit / reset view</button><button aria-pressed={spinning} disabled={!!status} onClick={()=>{turn.current=!turn.current;setSpinning(turn.current);}}>{spinning?"Stop turntable":"Turntable"}</button></div></div>;
}
