/** Thin local bridge compiled inside the pinned OpenReel build. */
import { useEffect, useRef, useState, type ReactNode } from "react";
import { createProjectPackage, readProjectPackageContents } from "./services/project-package";
import { createEditorProject } from "./services/project-creation";
import { loadEngineModules } from "./services/lazy-engines";
import { loadMediaBlob } from "./services/media-storage";
import { saveCurrentProjectForReplacement } from "./services/project-replacement";
import { flushEditorFieldDrafts } from "./services/editor-field-drafts";
import { registerPackagedFonts } from "./services/font-embedding";
import { createCustomFontReader, compareRegisteredFont, registerEmbeddedFont } from "./components/editor/inspector/font-options";
import { useProjectStore } from "./stores/project-store";
import { useTimelineStore } from "./stores/timeline-store";
import { useUIStore } from "./stores/ui-store";

const MAX_PACKAGE_BYTES = 256 * 1024 * 1024;
const ID = /^[a-zA-Z0-9_-]{1,80}$/;
type StudioProject = {
  id: string; title: string; revision: number; hasOpenReel: boolean; archived: boolean;
  episode: { format: "9:16" | "16:9" | "1:1"; fps: number };
};

function parseProject(value: unknown, id: string): StudioProject {
  if (!value || typeof value !== "object") throw new Error("Studio returned an invalid project.");
  const v = value as StudioProject;
  if (v.id !== id || typeof v.title !== "string" || !Number.isSafeInteger(v.revision) ||
      v.revision < 1 || typeof v.hasOpenReel !== "boolean" || typeof v.archived !== "boolean" ||
      !v.episode || !["9:16", "16:9", "1:1"].includes(v.episode.format) ||
      typeof v.episode.fps !== "number" || !Number.isFinite(v.episode.fps) ||
      v.episode.fps < 1 || v.episode.fps > 240) throw new Error("Studio returned an invalid project.");
  return v;
}

async function studioSession(): Promise<string> {
  const response = await fetch("/api/session", { cache: "no-store", credentials: "same-origin" });
  if (!response.ok) throw new Error("Cannot establish the local Studio session.");
  const session: unknown = await response.json();
  const csrf = (session as { csrf?: unknown } | null)?.csrf;
  if (typeof csrf !== "string" || !csrf) throw new Error("Invalid local Studio session.");
  return csrf;
}

function storySettings({ format, fps }: StudioProject["episode"]) {
  const [width, height] = format === "16:9" ? [1920, 1080] : format === "1:1" ? [1080, 1080] : [1080, 1920];
  return { width, height, frameRate: fps };
}

function StudioProjectEditor({ id, children }: { id: string; children: ReactNode }) {
  const [status, setStatus] = useState("Open the timeline belonging to this Studio project.");
  const [busy, setBusy] = useState(false);
  const [revision, setRevision] = useState<number | null>(null);
  const [changed, setChanged] = useState(false);
  const expectedEditorId = useRef<string | null>(null);
  const pending = useRef(false);
  const url = `/api/projects/${encodeURIComponent(id)}`;

  useEffect(() => {
    if (revision === null) return;
    const unsubscribe = useProjectStore.subscribe((now, previous) => {
      if (now.project !== previous.project) setChanged(true);
    });
    return unsubscribe;
  }, [revision]);

  useEffect(() => {
    if (!changed) return;
    const protect = (event: BeforeUnloadEvent) => {
      event.preventDefault();
      event.returnValue = "";
    };
    window.addEventListener("beforeunload", protect);
    return () => window.removeEventListener("beforeunload", protect);
  }, [changed]);

  async function open() {
    if (pending.current) return;
    pending.current = true;
    setBusy(true);
    setStatus("Opening Studio project…");
    try {
      // A bookmarked editor can be opened before Studio itself, including
      // after a server restart invalidates the previous in-memory session.
      await studioSession();
      const response = await fetch(url, { cache: "no-store", credentials: "same-origin" });
      if (response.status === 404) throw new Error("This Studio project was not found.");
      if (!response.ok) throw new Error(`This Studio project could not be opened (HTTP ${response.status}).`);
      const info = parseProject(await response.json(), id);
      if (info.archived) throw new Error("Restore this project in Studio before editing.");
      await loadEngineModules();
      const before = useProjectStore.getState();
      if (info.hasOpenReel) {
        const native = await fetch(`${url}/openreel`, { cache: "no-store" });
        if (native.status === 404) throw new Error("Timeline is missing. No new timeline was created.");
        if (!native.ok || native.headers.get("X-Studio-Revision") !== String(info.revision)) {
          throw new Error("Project changed while opening. Try again to load the latest timeline.");
        }
        if (Number(native.headers.get("Content-Length")) > MAX_PACKAGE_BYTES) {
          throw new Error("OpenReel package exceeds the Studio size limit.");
        }
        const contents = await readProjectPackageContents(await native.blob());
        if (before.hasOpenProject) await saveCurrentProjectForReplacement(before.project.id);
        const fonts = await registerPackagedFonts(contents.fonts, {
          compare: compareRegisteredFont,
          register: (family, data, options) => registerEmbeddedFont(family, data, { readOnly: options.readOnly }),
        });
        useTimelineStore.getState().stop();
        useTimelineStore.getState().seekToStart();
        useTimelineStore.getState().clearLoopRange();
        useUIStore.getState().clearSelection();
        useProjectStore.getState().loadProject(contents.project);
        useTimelineStore.getState().zoomToFit(contents.project.timeline.duration || 5);
        setStatus(fonts.failed.length ? `Opened revision ${info.revision}; some fonts could not load.` : `Opened revision ${info.revision}.`);
      } else {
        await createEditorProject({ name: info.title, settings: storySettings(info.episode) });
        setStatus("New timeline. Import your media, edit and click Save to Studio.");
      }
      expectedEditorId.current = useProjectStore.getState().project.id;
      window.location.hash = "#/editor";
      setRevision(info.revision);
    } catch (error) {
      setStatus(error instanceof Error ? error.message : "Could not open the timeline.");
    } finally {
      pending.current = false;
      setBusy(false);
    }
  }

  async function save() {
    if (revision === null || pending.current) return;
    const before = useProjectStore.getState();
    if (before.project.id !== expectedEditorId.current) {
      setStatus("This is a different OpenReel project. Return to Studio and reopen the intended timeline before saving.");
      return;
    }
    pending.current = true;
    setBusy(true);
    setStatus("Packaging the native timeline and its media…");
    try {
      await flushEditorFieldDrafts({ projectId: before.project.id, history: before.actionHistory });
      const state = useProjectStore.getState();
      if (state.project.id !== expectedEditorId.current) throw new Error("The open project changed.");
      const reader = await createCustomFontReader();
      const pkg = await createProjectPackage(state.getFullProject(), {
        resolveMedia: (item) => loadMediaBlob(item.id),
        resolveFont: reader.read,
        isUserFont: reader.isUserFont,
      });
      if (pkg.size > MAX_PACKAGE_BYTES) {
        throw new Error("This package exceeds 256 MiB. Use the OpenReel backup dialog to save it locally.");
      }
      const csrf = await studioSession();
      if (useProjectStore.getState().project.id !== expectedEditorId.current) throw new Error("The open project changed.");
      const result = await fetch(`${url}/openreel`, {
        method: "PUT",
        credentials: "same-origin",
        headers: { "Content-Type": "application/octet-stream", "X-Studio-Revision": String(revision), "X-Studio-CSRF": csrf },
        body: pkg,
      });
      if (result.status === 409) {
        throw new Error("Another tab changed this revision. Your edits remain open: save an OpenReel backup, then reopen from Studio.");
      }
      if (!result.ok) throw new Error(`Save to Studio failed (HTTP ${result.status}). Keep this tab open and retry or save a backup.`);
      const saved = parseProject(await result.json(), id);
      if (saved.revision <= revision || result.headers.get("X-Studio-Revision") !== String(saved.revision)) {
        throw new Error("Could not confirm the saved revision. Check the project in Studio before retrying.");
      }
      setRevision(saved.revision);
      const stillChanged = useProjectStore.getState().project !== state.project;
      setChanged(stillChanged);
      setStatus(stillChanged ? `Saved revision ${saved.revision}; newer edits are not saved.` : `Saved Studio revision ${saved.revision}.`);
    } catch (error) {
      setStatus(error instanceof Error ? error.message : "Could not save the OpenReel project.");
    } finally {
      pending.current = false;
      setBusy(false);
    }
  }

  return revision === null ? (
    <main className="fixed inset-0 grid place-items-center bg-[#15151a] p-6 text-white">
      <section className="w-full max-w-md space-y-5 rounded-xl border border-zinc-700 bg-zinc-900 p-6">
        <h1 className="text-2xl font-semibold">OpenReel Timeline</h1>
        <p aria-live="polite" className="text-sm text-zinc-200">{status}</p>
        <button type="button" disabled={busy} onClick={open} className="rounded bg-indigo-600 px-4 py-2 text-sm font-medium disabled:opacity-50">Open Studio timeline</button>
      </section>
    </main>
  ) : (
    <>
      {children}
      <aside aria-label="Studio timeline storage" className="fixed bottom-2 right-32 z-[9000] flex max-w-[55vw] items-center gap-2 rounded border border-zinc-700 bg-zinc-950 px-2 py-1 text-xs text-white">
        <span aria-live="polite" className="break-words">{status}{changed && !busy ? " Unsaved changes." : ""}</span>
        <button type="button" disabled={busy} onClick={save} className="shrink-0 rounded bg-indigo-700 px-2 py-1 font-medium disabled:opacity-50">Save to Studio</button>
      </aside>
    </>
  );
}

export function StudioBridge({ children }: { children: ReactNode }) {
  const id = new URLSearchParams(window.location.search).get("project");
  if (!id) return children;
  if (!ID.test(id)) return <p role="alert">Invalid Studio project address.</p>;
  return <StudioProjectEditor id={id}>{children}</StudioProjectEditor>;
}
