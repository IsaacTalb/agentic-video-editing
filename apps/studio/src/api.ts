let csrf: Promise<string> | undefined;
async function response<T>(request: Promise<Response>): Promise<T> {
  const res = await request;
  if (!res.ok) {
    const body = await res.json().catch(() => ({}));
    const detail = body.detail ?? body.error ?? body.message;
    const fields = Array.isArray(body.issues) ? body.issues.map((issue:{field:string;code:string})=>`${issue.field.replace(/^body\./,"")}: ${issue.code.replaceAll("_"," ")}`).join("; ") : "";
    throw new Error(typeof detail === "string" ? [detail,fields].filter(Boolean).join(" ") :
      Array.isArray(detail) ? detail.map((issue) => [issue.loc?.slice(1).join("."), issue.msg].filter(Boolean).join(": ")).join("; ") :
      `Studio request failed (${res.status}).`);
  }
  return res.json() as Promise<T>;
}
const read = (path:string) => fetch(path,{credentials:"same-origin",cache:"no-store"});
const session = () => csrf ??= response<{csrf:string}>(read("/api/session")).then(v=>v.csrf)
  .catch(error => { csrf = undefined; throw error; });
export async function get<T>(path:string,retry=true):Promise<T> {
  if(path.startsWith("/api/"))await session();
  const result=await read(path);
  if(retry&&path.startsWith("/api/")&&result.status===401){csrf=undefined;return get<T>(path,false);}
  return response<T>(Promise.resolve(result));
}
export async function write<T>(path: string, method: "POST" | "PATCH", data: unknown, retry = true): Promise<T> {
  const token = await session();
  const isFile = data instanceof FormData;
  const res = await fetch(path, {
    credentials:"same-origin", method,
    headers:{"X-Studio-CSRF":token,...(!isFile?{"Content-Type":"application/json"}:{})},
    body:isFile?data:JSON.stringify(data)
  });
  if (retry && (res.status === 401 || res.status === 403)) {
    csrf = undefined;
    return write<T>(path,method,data,false);
  }
  return response<T>(Promise.resolve(res));
}
export type Line = { id:string; speaker:string; text:string; pauseAfterMs?:number; direction?:string };
export type Shot = { id:string; camera:string; action:string; prop?:string|null; expression?:string|null; locked?:boolean; lines:Line[]; cues?:{id:string;event:string;offsetFrames:number;query:string;locked?:boolean}[] };
export type Episode = { schemaVersion:1; title:string; format:"9:16"|"16:9"|"1:1"; fps:number; cast:{id:string; name:string; voiceSlot:1|2|3; character:string}[]; environment:string; shots:Shot[] };
export type Summary = {id:string; title:string; revision:number; archived:boolean; updatedAt:string};
export type Project = Summary & {episode:Episode;hasOpenReel?:boolean};
export type Version = {revision:number; title?:string; createdAt?:string};
export type Asset = {id:string; name:string; category:string; size:number; sha256:string; createdAt:string};
export type Job = {id:string; projectId:string;revision:number; quality:string;state:string;progress:unknown;error:string|null;createdAt:string;updatedAt:string;files:string[]};
export type Capabilities = {renderer:boolean;editor:boolean;nativePackageSaveAvailable?:boolean;liveProviders:string[]};
export const assetUrl = (id:string) => `/api/media/${encodeURIComponent(id)}/file`;
export const outputUrl = (id:string,name:string) => `/api/jobs/${encodeURIComponent(id)}/files/${encodeURIComponent(name)}`;
