"""Run one immutable offline job at a time inside the single Studio server."""
import logging
from threading import Event, Thread

from apps.api.store import Store


log = logging.getLogger(__name__)


class Queue:
    def __init__(self, store: Store):
        self.store = store
        self.stop = Event()
        self.thread = Thread(target=self.run, name="studio-render-queue", daemon=True)

    def run(self):
        self.store.recover()
        try:
            from integrations.ffmpeg.render import RenderCancelled, render_episode
        except ImportError:
            log.warning("Offline renderer is not installed. Render jobs are disabled.")
            return
        while not self.stop.is_set():
            job = self.store.claim()
            if not job:
                self.stop.wait(0.25)
                continue
            jid = job["id"]
            try:
                render_episode(
                    job["episode"], job["quality"], self.store.output(jid),
                    cancelled=lambda: self.stop.is_set() or self.store.job_cancelled(jid),
                    progress=lambda update: self.store.job_progress(jid, update),
                )
                self.store.finish(jid, "succeeded")
            except RenderCancelled:
                self.store.finish(jid, "interrupted" if self.stop.is_set() else "canceled")
            except Exception as error:
                # Display only renderer-authored safe messages, never arbitrary paths or tracebacks.
                code = type(error).__name__
                self.store.finish(jid, "failed", f"Offline render failed ({code}). Check that FFmpeg/ffprobe are installed and the episode uses supported offline assets.")
