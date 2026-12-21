// Render a fixed shot offline. Frame timestamps do not depend on GPU speed.
import {AnimationMixer, Color, DirectionalLight, Group, HemisphereLight, PerspectiveCamera, Scene, Vector2, type AnimationClip, type Skeleton, type Object3D, type WebGLRenderer} from "three";
import {clone as cloneSkeleton} from "three/addons/utils/SkeletonUtils.js";
import {ArrayBufferTarget, Muxer} from "webm-muxer";

const WIDTH=720, HEIGHT=1280, FPS=24;
export const animationSeconds=(clip:AnimationClip)=>Math.min(3,clip.duration);
const MAX_EXPORT_MS=180_000;
const encoderConfig:VideoEncoderConfig={codec:"vp8",width:WIDTH,height:HEIGHT,framerate:FPS,bitrate:4_000_000,hardwareAcceleration:"prefer-software",latencyMode:"realtime"};
const timestamp=(frame:number)=>Math.round(frame*1_000_000/FPS);
export function canCaptureTurntable() {
  return typeof VideoEncoder!=="undefined"&&typeof VideoFrame!=="undefined";
}

export async function captureTurntable(renderer:WebGLRenderer,model:Object3D,signal:AbortSignal,progress:(frames:number,total:number)=>void,animation?:AnimationClip) {
  const frames=animation?Math.max(1,Math.ceil(animationSeconds(animation)*FPS)):48;
  const label=animation?"animation":"turntable";
  if(!canCaptureTurntable()||!(await VideoEncoder.isConfigSupported(encoderConfig)).supported)
    throw new Error("This browser cannot encode a VP8 3D clip. Use desktop Chrome or Edge.");
  signal.throwIfAborted();
  if(document.hidden)throw new Error("Keep the Studio tab visible while exporting.");
  const canvas=renderer.domElement, oldSize=renderer.getSize(new Vector2()), oldRatio=renderer.getPixelRatio();
  const muxer=new Muxer({target:new ArrayBufferTarget(),video:{codec:"V_VP8",width:WIDTH,height:HEIGHT,frameRate:FPS}});
  let failure:unknown, outputFrames=0;
  const encoder=new VideoEncoder({
    output:(chunk,metadata)=>{
      if(failure||signal.aborted)return;
      try{muxer.addVideoChunk(chunk,metadata);progress(++outputFrames,frames);}
      catch(error){failure=error;}
    },
    error:error=>{failure=error;},
  });
  const stop=(error:unknown)=>{
    failure=error;
    if(encoder.state!=="closed")encoder.close();
  };
  const abort=()=>stop(signal.reason);
  const visibility=()=>{if(document.hidden)stop(new Error("Studio was hidden. Keep this tab visible and try again."));};
  const contextLost=()=>stop(new Error("WebGL was interrupted. Close other 3D views and retry."));
  signal.addEventListener("abort",abort,{once:true});
  document.addEventListener("visibilitychange",visibility);
  canvas.addEventListener("webglcontextlost",contextLost);
  const timeout=window.setTimeout(()=>stop(new Error(`The ${label} timed out after encoding ${outputFrames} of ${frames} frames.`)),MAX_EXPORT_MS);
  let cloned:Object3D|undefined;
  let mixer:AnimationMixer|null=null;
  try {
    encoder.configure(encoderConfig);
    renderer.setPixelRatio(1);
    renderer.setSize(WIDTH,HEIGHT,false);
    const scene=new Scene();
    scene.background=new Color(0x202738);
    const camera=new PerspectiveCamera(36,WIDTH/HEIGHT,0.01,50);
    camera.position.set(0,1.05,5.15);camera.lookAt(0,0,0);
    const carrier=new Group(), centered=cloneSkeleton(model);
    cloned=centered;
    mixer=animation?new AnimationMixer(centered):null;
    if(animation&&mixer){
      // GLTFLoader uses UUIDs for unnamed nodes. A skinned clone gets new
      // UUIDs, so preserve those otherwise-lost animation bindings by order.
      const originalIds:string[]=[], clonedIds:string[]=[];
      model.traverse(node=>originalIds.push(node.uuid));
      centered.traverse(node=>clonedIds.push(node.uuid));
      const nodeIds=new Map(originalIds.map((id,index)=>[id,clonedIds[index]]));
      const replay=animation.clone();
      for(const track of replay.tracks){
        const dot=track.name.indexOf(".");
        const replacement=dot>0?nodeIds.get(track.name.slice(0,dot)):undefined;
        if(replacement)track.name=replacement+track.name.slice(dot);
      }
      mixer.clipAction(replay).play();
    }
    // The tilt makes motion visible even for props rotationally symmetric around Y.
    centered.rotation.set(animation?0:0.55,0,0);
    carrier.add(centered);scene.add(carrier);
    scene.add(new HemisphereLight(0xdce5ff,0x686c85,2.25));
    const key=new DirectionalLight(0xffe0b6,3.1);key.position.set(2,4,3);scene.add(key);
    const rim=new DirectionalLight(0xabd4ff,2.2);rim.position.set(-3,1,-1);scene.add(rim);
    for(let frame=0;frame<frames;frame++){
      if(failure)throw failure;
      signal.throwIfAborted();
      if(mixer)mixer.setTime(frame/FPS);
      else carrier.rotation.y=2*Math.PI*frame/frames;
      renderer.render(scene,camera);
      const picture=new VideoFrame(canvas,{timestamp:timestamp(frame),duration:timestamp(frame+1)-timestamp(frame)});
      try{encoder.encode(picture,{keyFrame:frame%FPS===0});}
      finally{picture.close();}
      // Bound encoder work and yield to the cancel button between frames.
      do {
        await new Promise(resolve=>window.setTimeout(resolve,encoder.encodeQueueSize>=4?12:0));
      } while(!failure&&encoder.encodeQueueSize>=4);
    }
    await encoder.flush();
    if(failure)throw failure;
    if(outputFrames!==frames)throw new Error(`The browser encoded ${outputFrames} of ${frames} frames. The clip was not saved.`);
    muxer.finalize();
    return new Blob([muxer.target.buffer],{type:"video/webm"});
  } catch(error){throw failure??error;}
  finally {
    mixer?.stopAllAction();
    if(cloned){mixer?.uncacheRoot(cloned);cloned.traverse(part=>(part as Object3D & {skeleton?:Skeleton}).skeleton?.dispose());}
    clearTimeout(timeout);
    signal.removeEventListener("abort",abort);
    document.removeEventListener("visibilitychange",visibility);
    canvas.removeEventListener("webglcontextlost",contextLost);
    if(encoder.state!=="closed")encoder.close();
    // The preview owns the context and the shared source materials.
    if(!renderer.getContext().isContextLost()){
      renderer.setPixelRatio(oldRatio);
      renderer.setSize(oldSize.x,oldSize.y,false);
    }
  }
}
