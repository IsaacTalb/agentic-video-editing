"""Bounded offline renderer for the supported stock illustration recipes.

A native editor revision must not be passed here. Episode input is creative intent,
not an OpenReel document; this module cannot render native effects.
"""
from __future__ import annotations

from array import array
import hashlib
import json
import math
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import threading
import time
import wave

from .illustrate import draw_frame
from .stock_captions import stock_captions, subtitle_text
from .stickman import ACTIONS as STICKMAN_ACTIONS, CUE_ANCHORS as STICKMAN_CUES, STYLES as STICKMAN_STYLES

MASTER = 24
RATE = 48_000
SAMPLES_PER_FRAME = RATE // MASTER
RENDERER_VERSION = 2
QUALITIES = {"draft": (360, 640, 12), "standard": (720, 1280, 24), "final": (1080, 1920, 24)}
ARTIFACTS = ("final.mp4", "captions.srt", "captions.vtt", "mix.wav", "dialogue.wav", "sfx.wav", "poster.jpg", "credits.txt", "qa.json")
MAX_MASTER_FRAMES = 24 * 60 * 5


class RenderError(RuntimeError):
    """The offline renderer cannot safely produce the requested export."""


class RenderCancelled(RenderError):
    """The job was canceled; validated finished shot clips remain reusable."""


def _hash(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(",", ":")).encode("utf-8")).hexdigest()


def _file_hash(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def _check(cancelled):
    if cancelled and cancelled():
        raise RenderCancelled("Render stopped. Valid completed shots can be reused.")


def _stop(process):
    if process.poll() is None:
        process.terminate()
        try:
            process.wait(timeout=2)
        except subprocess.TimeoutExpired:
            process.kill()
            process.wait(timeout=3)


def _run(args, *, cwd, cancelled, label, timeout=600):
    _check(cancelled)
    with tempfile.TemporaryFile() as result, tempfile.TemporaryFile() as err:
        process = subprocess.Popen(args, cwd=cwd, stdin=subprocess.DEVNULL, stdout=result, stderr=err)
        deadline = time.monotonic() + timeout
        try:
            while process.poll() is None:
                _check(cancelled)
                if time.monotonic() >= deadline:
                    raise RenderError(f"{label} timed out.")
                time.sleep(.08)
        finally:
            _stop(process)
        if process.returncode != 0:
            err.seek(0, os.SEEK_END)
            err.seek(max(0, err.tell() - 480))
            raise RenderError(f"{label} failed: {err.read(480).decode('utf-8', 'replace').strip()}")
        result.seek(0)
        return result.read(1_000_000)


def _dimensions(aspect, quality):
    if quality not in QUALITIES:
        raise RenderError("Choose draft, standard, or final quality.")
    w, h, fps = QUALITIES[quality]
    if aspect == "9:16":
        return w, h, fps
    if aspect == "16:9":
        return h, w, fps
    if aspect == "1:1":
        return w, w, fps
    raise RenderError("Unsupported aspect ratio.")


def build_plan(episode):
    """Convert approved stock recipes to frame-based, non-overlapping intervals."""
    if episode.get("editorRevision") or episode.get("nativeTimeline") or episode.get("openreel"):
        raise RenderError("The offline renderer cannot export a native editor revision.")
    if episode.get("fps") != MASTER or episode.get("schemaVersion") != 1:
        raise RenderError("The offline renderer requires episode schema 1 and 24 fps.")
    environment = episode.get("environment")
    stickman = environment in STICKMAN_STYLES
    if not stickman and environment not in {"demo-rooftop", "demo-indoor"}:
        raise RenderError("Choose a bundled rooftop, indoor, or stickman style for offline rendering.")
    supported_cast = {"stickman", "offscreen"} if stickman else {"demo-teal", "demo-orange", "offscreen"}
    cast = {}
    for member in episode.get("cast", []):
        if member.get("character") not in supported_cast:
            raise RenderError("Choose the bundled characters for this environment; custom assets are not supported.")
        if member.get("voiceSlot") not in (1, 2, 3):
            raise RenderError("Voice slots are limited to 1–3.")
        cast[member["id"]] = member
    if sum(c.get("character") != "offscreen" for c in cast.values()) > 2:
        raise RenderError("The offline recipe supports two visible characters; extra speakers must be off-screen.")
    if stickman and not any(c["character"] == "stickman" for c in cast.values()):
        raise RenderError("Stickman scenes require one or two on-screen stick figures.")
    result = []
    current = 0
    actions = STICKMAN_ACTIONS if stickman else {"idle", "drop", "grow", "wave"}
    props = {None} if stickman else {None, "demo-star", "demo-token", "demo-table", "demo-gears"}
    for shot in episode.get("shots", []):
        if (shot.get("camera") not in {"wide", "detail"}
                or shot.get("action") not in actions
                or shot.get("prop") not in props):
            raise RenderError("A shot uses an unsupported camera, action, or prop.")
        if shot.get("prop") == "demo-gears" and shot["action"] != "idle":
            raise RenderError("The stylized gear demonstrator supports idle rotation only.")
        if shot["action"] in {"drop", "grow"} and not shot.get("prop"):
            raise RenderError("The drop and grow recipes require a prop.")
        start = current
        cue_end = 0
        lines = []
        cues = []
        # Keep a little room before each scene's dialogue; pads advance in master frames.
        t = start + 6
        for line in shot.get("lines", []):
            speaker = cast.get(line.get("speaker"))
            if not speaker:
                raise RenderError("A line references a missing cast member.")
            txt = str(line.get("text", "")).strip()
            if not txt:
                continue
            # Timing is a transparent estimate, never claimed as ASR or voice alignment.
            duration = max(24, math.ceil(max(len(txt.split())*.29, len(txt)*.028) * MASTER))
            lines.append({"id": line["id"], "text": txt, "start": t, "end": t+duration,
                          "speaker": speaker["id"], "slot": speaker["voiceSlot"], "name": speaker["name"]})
            t += duration + math.ceil(line.get("pauseAfterMs", 180)/1000*MASTER)
        for cue in shot.get("cues", []):
            event = cue.get("event")
            if stickman:
                local_anchor = STICKMAN_CUES.get(event, {}).get(shot["action"])
                if local_anchor is None:
                    raise RenderError("Use pop with wave/point, or land with jump.")
            elif event == "impact" and shot["action"] == "drop":
                local_anchor = 12
            else:
                raise RenderError("Only the stock drop impact cue is supported by the offline recipe.")
            anchor = start + local_anchor
            when = anchor + cue.get("offsetFrames", 0)
            if when < start:
                raise RenderError("A cue would occur before the start of its shot.")
            cues.append({"id": cue["id"], "at": when, **({"event": event} if stickman else {})})
            cue_end = max(cue_end, when + 13)
        current = max(start+48, t+9, cue_end)
        current += current % 2  # Exactly representable at both 12 and 24 fps.
        if current > MAX_MASTER_FRAMES:
            raise RenderError("Offline sample renders are capped at five minutes.")
        result.append({"id": shot["id"], "start": start, "end": current, "lines": lines, "cues": cues,
                       "impactFrame": start+12 if shot["action"] == "drop" else None})
    if not result:
        raise RenderError("Add a shot before rendering.")
    return result


def _wave(path, clip):
    if os.sys.byteorder == "big":
        clip.byteswap()
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(RATE)
        w.writeframes(clip.tobytes())
    if os.sys.byteorder == "big":
        clip.byteswap()


def _has_flite(ffmpeg, work, cancelled):
    try:
        filters = _run([ffmpeg, "-nostdin", "-hide_banner", "-filters"], cwd=work,
                       cancelled=cancelled, label="Local speech capability check", timeout=8)
    except RenderCancelled:
        raise
    except (OSError, RenderError):
        return False
    return any(row.split()[1:2] == [b"flite"] for row in filters.splitlines())


def _stickman_speech(ffmpeg, work, line, sample_limit, cancelled):
    # Fixed repository-controlled filter graph and safe relative input filename.
    # Script content is only ever written as plain text, never part of the graph.
    text = " ".join(line["text"].split())
    if (not text.isascii() or not 0 < len(text) <= 280 or
            not any(c.isalpha() for c in text) or any(ord(c) < 32 or ord(c) == 127 for c in text)):
        return None
    duration_cap = min(8.0, sample_limit/RATE + .12)
    voice = ("slt", "rms", "kal")[line["slot"]-1]
    (work/"voice-text.txt").write_text(text, encoding="ascii")
    try:
        pcm = _run([ffmpeg, "-nostdin", "-hide_banner", "-v", "error", "-f", "lavfi",
                    "-i", "flite=textfile=voice-text.txt:voice="+voice,
                    "-af", "atempo=1.25,highpass=f=140,lowpass=f=4900,"
                           "silenceremove=start_periods=1:start_duration=0.02:start_threshold=-40dB,"
                           "areverse,silenceremove=start_periods=1:start_duration=0.02:start_threshold=-40dB,areverse,"
                           "alimiter=limit=0.67",
                    "-t", f"{duration_cap:.4f}", "-ar", str(RATE), "-ac", "1", "-f", "s16le", "pipe:1"],
                   cwd=work, cancelled=cancelled, label="Optional local English speech", timeout=12)
    except RenderCancelled:
        raise
    except (OSError, RenderError):
        return None
    samples = len(pcm)//2
    if len(pcm) % 2 or not 480 <= samples <= sample_limit or samples >= int(duration_cap*RATE)-480:
        return None  # Do not use a truncated or non-fitting utterance.
    return pcm


def _audio(work, plans, cancelled, episode, ffmpeg, flite=False):
    from .bundled_voice import bundled_line_pcm

    n = plans[-1]["end"] * SAMPLES_PER_FRAME
    dialogue = array("h",[0])*n
    sfx = array("h",[0])*n
    voiced = 0
    local_speech = 0
    attempted = 0
    timing_tones = 0

    def add(start, seconds, waveform):
        count = max(0,min(round(seconds*RATE),n-start))
        for j in range(count):
            if j%(RATE//2)==0:
                _check(cancelled)
            i=start+j
            sfx[i]=max(-32768,min(32767,sfx[i]+int(waveform(j/RATE))))

    for shot, plan in zip(episode["shots"],plans,strict=True):
        action=shot["action"]
        if episode["environment"]=="demo-rooftop":
            # Low city-bed follows every cut with a gentle fade. The generated
            # sound lives in SFX, not in the independent dialogue stem.
            seconds=(plan["end"]-plan["start"])/MASTER
            def city(t):
                u=plan["start"]/MASTER+t
                envelope=min(1,t*8,max(0,seconds-t)*8)
                return envelope*(145*math.sin(2*math.pi*55*u)+87*math.sin(2*math.pi*82.41*u)
                   +40*math.sin(2*math.pi*(192*u+math.sin(1.7*u)*.2)))
            add(plan["start"]*SAMPLES_PER_FRAME,seconds,city)
            if action=="drop":
                def whirr(t):
                    return 650*math.sin(math.pi*t/.5)**2*math.sin(2*math.pi*(640*t-270*t*t))
                add(plan["start"]*SAMPLES_PER_FRAME,.50,whirr)
            elif action=="grow":
                def bloom(t):
                    u=min(1,t/.85)
                    return 1400*math.sin(math.pi*u)**2*(math.sin(2*math.pi*(290*t+115*t*t))+.5*math.sin(2*math.pi*(440*t+168*t*t)))
                add(plan["start"]*SAMPLES_PER_FRAME,.85,bloom)
                # Rustle when the tiny receipt drops into the reaction shot.
                import random
                noise=random.Random(267)
                add((plan["start"]+29)*SAMPLES_PER_FRAME,.32,lambda t:740*math.sin(math.pi*t/.32)**2
                   *noise.uniform(-1,1)*(.55+.45*abs(math.sin(t*83))))
        for line in plan["lines"]:
            _check(cancelled)
            length = (line["end"] - line["start"]) * SAMPLES_PER_FRAME
            start = line["start"] * SAMPLES_PER_FRAME
            pcm = bundled_line_pcm(line["text"],line["slot"],stickman=episode["environment"] in STICKMAN_STYLES)
            if not pcm and flite and attempted < 24:
                attempted += 1
                pcm = _stickman_speech(ffmpeg,work,line,length,cancelled)
                local_speech += int(pcm is not None)
            if pcm:
                voice=array("h")
                voice.frombytes(pcm)
                if os.sys.byteorder=="big":
                    voice.byteswap()
                count=min(length,len(voice))
                for j in range(count):
                    env=min(1,j/240,(count-j)/480)
                    dialogue[start+j]=int(voice[j]*env*.54)
                voiced+=1
                continue
            # Original pitched timing fixtures for missing/changed stock lines.
            timing_tones += 1
            base = (234,312,392)[line["slot"]-1]
            for j in range(length):
                if j % (RATE//2) == 0:
                    _check(cancelled)
                t = j / RATE
                beat = t % .16
                env = min(1,beat/.015,max(0,(.125-beat)/.033), (length-j)/960)
                dialogue[start+j] = int(env*(3800*math.sin(2*math.pi*base*t)+900*math.sin(4*math.pi*base*t)))
        for cue in plan["cues"]:
            event = cue.get("event")
            if event == "pop":
                add(cue["at"]*SAMPLES_PER_FRAME, .19, lambda t: 3350*min(t/.006,1)*math.exp(-24*t)
                    *math.sin(2*math.pi*(845*t-690*t*t)))
                continue
            if event == "land":
                add(cue["at"]*SAMPLES_PER_FRAME, .26, lambda t: 4100*min(t/.005,1)*math.exp(-18*t)
                    *math.sin(2*math.pi*(145*t-155*t*t)))
                continue
            # The literal impact marker remains the only trigger for the chime.
            def bell(t):
                return 5100*min(1,t/.002)*math.exp(-t*12)*(math.sin(2*math.pi*1025*t)
                   +.39*math.sin(2*math.pi*1690*t)+.24*math.sin(2*math.pi*2460*t))
            add(cue["at"]*SAMPLES_PER_FRAME,.53,bell)
    mix = array("h",(max(-32768,min(32767,a+b)) for a,b in zip(dialogue,sfx)))
    for name, buffer in (("dialogue.wav",dialogue),("sfx.wav",sfx),("mix.wav",mix)):
        _check(cancelled)
        _wave(work/name,buffer)
    return 20*math.log10(max(1,max(map(abs,mix),default=0))/32768),voiced,local_speech,timing_tones


def _probe(ffprobe, name, path, cancelled):
    raw = _run([ffprobe,"-v","error","-show_streams","-show_format","-of","json",name],
               cwd=path,cancelled=cancelled,label="ffprobe",timeout=25)
    return json.loads(raw)


def _clip_valid(ffprobe, path, w, h, fps, samples, cancelled):
    try:
        p = _probe(ffprobe,path.name,path.parent,cancelled)
        v = next(x for x in p["streams"] if x.get("codec_type")=="video")
        return (v["width"],v["height"],v["r_frame_rate"],int(v["nb_frames"]))==(w,h,f"{fps}/1",samples)
    except RenderCancelled:
        raise
    except (RenderError, OSError, ValueError, KeyError, StopIteration):
        return False


def _render_clip(ffmpeg, path, episode, shot, plan, w, h, fps, cancelled, report):
    tmp = path.with_suffix(".partial.mp4")
    args = [ffmpeg,"-nostdin","-hide_banner","-loglevel","error","-y","-f","rawvideo","-pix_fmt","rgb24",
            "-s",f"{w}x{h}","-r",str(fps),"-i","-","-an","-pix_fmt","yuv420p","-c:v","libx264",
            "-threads","2","-preset","veryfast","-crf","20","-movflags","+faststart",str(tmp)]
    try:
        with tempfile.TemporaryFile() as err:
            with subprocess.Popen(args,stdin=subprocess.PIPE,stderr=err,stdout=subprocess.DEVNULL) as process:
                # A blocked pipe write shouldn't prevent canceling the owned encoder.
                stop_monitor = threading.Event()
                failure = []
                def monitor():
                    deadline = time.monotonic() + 420
                    while process.poll() is None and not stop_monitor.wait(.1):
                        try:
                            _check(cancelled)
                            if time.monotonic() >= deadline:
                                raise RenderError("Shot encoder timed out.")
                        except Exception as e:
                            failure.append(e)
                            _stop(process)
                            return
                thread = threading.Thread(target=monitor, daemon=True)
                thread.start()
                try:
                    frames = range(0, plan["end"]-plan["start"], MASTER//fps)
                    for index, f in enumerate(frames):
                        if failure:
                            raise failure[0]
                        frame = draw_frame(episode, shot, plan, f, w, h)
                        process.stdin.write(frame.tobytes())
                        if index%fps == 0 or index+1==len(frames):
                            report({"stage":"shots","shot":plan["id"],"frames":index+1,"totalFrames":len(frames)})
                    process.stdin.close()
                    process.wait(timeout=30)
                    if failure:
                        raise failure[0]
                    _check(cancelled)
                    if process.returncode:
                        raise BrokenPipeError
                except subprocess.TimeoutExpired as e:
                    raise RenderError("Shot completion timed out.") from e
                except BrokenPipeError as e:
                    if failure:
                        raise failure[0] from e
                    _check(cancelled)
                    err.seek(0)
                    raise RenderError("Shot encoder failed: "+err.read(480).decode("utf-8","replace")) from e
                finally:
                    stop_monitor.set()
                    _stop(process)
                    thread.join(timeout=3)
        tmp.replace(path)
    finally:
        tmp.unlink(missing_ok=True)


def render_episode(episode: dict, quality: str, output: Path, *, cancelled=None, progress=None) -> dict:
    """Render stock recipes. Keep validated checkpoint clips in the job folder."""
    report = progress or (lambda value: None)
    _check(cancelled)
    if shutil.which("ffmpeg") is None or shutil.which("ffprobe") is None:
        raise RenderError("Install FFmpeg and ffprobe on PATH to render this project.")
    ffmpeg, ffprobe = shutil.which("ffmpeg"), shutil.which("ffprobe")
    w,h,fps = _dimensions(episode.get("format"),quality)
    plans = build_plan(episode)
    captions = stock_captions(plans, episode.get("captionTrack"))
    if captions["needsReview"]:
        raise RenderError("Review the saved captions against the new script timing before rendering.")
    root = Path(output).resolve()
    root.mkdir(parents=True,exist_ok=True)
    complete = root/"qa.json"
    stickman = episode["environment"] in STICKMAN_STYLES
    flite = stickman and _has_flite(ffmpeg, root, cancelled)
    identity = _hash([RENDERER_VERSION, quality, episode, "stickman-v1", flite] if stickman
                     else [RENDERER_VERSION, quality, episode])
    if complete.exists():
        try:
            cached = json.loads(complete.read_text(encoding="utf-8"))
            files = cached["hashes"]
            if (cached["inputHash"] == identity
                    and all((root/name).is_file() and (_file_hash(root/name)==files[name]) for name in ARTIFACTS if name!="qa.json")):
                return cached
        except (ValueError,KeyError,TypeError,OSError):
            pass
        raise RenderError("This output folder contains a different or unverified export; create a new job.")
    checkpoints = root/"checkpoints"
    checkpoints.mkdir(exist_ok=True)
    names = []
    reused = 0
    for shot, plan in zip(episode["shots"],plans,strict=True):
        _check(cancelled)
        key = _hash([RENDERER_VERSION,quality,episode["format"],episode["title"],episode["environment"],episode["cast"],shot,plan])
        clip = checkpoints/f"{key}.mp4"
        checksum = clip.with_suffix(".sha256")
        samples = (plan["end"]-plan["start"])*fps//MASTER
        if (clip.is_file() and checksum.is_file()
                and checksum.read_text(encoding="ascii").strip() == _file_hash(clip)
                and _clip_valid(ffprobe,clip,w,h,fps,samples,cancelled)):
            reused += 1
            report({"stage":"shots","shot":plan["id"],"frames":samples,"totalFrames":samples,"cached":True})
        else:
            _render_clip(ffmpeg,clip,episode,shot,plan,w,h,fps,cancelled,report)
            if not _clip_valid(ffprobe,clip,w,h,fps,samples,cancelled):
                raise RenderError("The shot checkpoint did not contain the expected frames.")
            checksum.write_text(_file_hash(clip),encoding="ascii")
        names.append(clip.name)
    duration = plans[-1]["end"]/MASTER
    with tempfile.TemporaryDirectory(dir=root,prefix="assemble-") as temp:
        work = Path(temp)
        report({"stage":"audio"})
        for file_format in ("srt", "vtt"):
            (work/f"captions.{file_format}").write_text(subtitle_text(captions, file_format), encoding="utf-8")
        n_cues = len(captions["generated"] if captions["track"] is None else captions["track"]["cues"])
        peak, voiced, local_speech, timing_tones = _audio(work,plans,cancelled,episode,ffmpeg,flite)
        use_clip = ["file '../checkpoints/"+key+"'" for key in names]
        (work/"clips.txt").write_text("\n".join(use_clip)+"\n",encoding="ascii")
        report({"stage":"encode"})
        inputs = [ffmpeg,"-nostdin","-v","error","-f","concat","-safe","0","-i","clips.txt","-i","mix.wav"]
        maps = ["-map","0:v:0","-map","1:a:0"]
        if n_cues:
            inputs += ["-i","captions.srt"]
            maps += ["-map","2:s:0","-c:s","mov_text"]
        _run(inputs+maps+["-c:v","copy","-c:a","aac","-ar",str(RATE),"-movflags","+faststart","final.mp4"],
             cwd=work,cancelled=cancelled,label="MP4 encoding")
        _run([ffmpeg,"-nostdin","-v","error","-i","final.mp4","-frames:v","1","poster.jpg"],
             cwd=work,cancelled=cancelled,label="Poster extraction")
        credit = (
            "Original offline stick-figure visuals, captions and effects by Agentic Video Editing.\n"
            f"Bundled synthetic lines: {voiced-local_speech}; local English Flite lines: {local_speech}; timing-tone lines: {timing_tones}.\n"
            "No online speech or video generator was used.\n"
        ) if stickman else (
            "Original stock illustrations and synthetic timing tones by Agentic Video Editing.\n"
            "The dialogue stem uses bundled synthesized stock takes where available; other lines use timing tones.\n"
            "The gear motion is a stylized ratio demonstration, not a physics simulation.\n"
        )
        (work/"credits.txt").write_text(credit, encoding="utf-8")
        report({"stage":"verify"})
        measurement = _probe(ffprobe,"final.mp4",work,cancelled)
        video = next((s for s in measurement["streams"] if s["codec_type"]=="video"),{})
        audio = next((s for s in measurement["streams"] if s["codec_type"]=="audio"),{})
        measured = float(measurement["format"].get("duration",0))
        frames = int(video.get("nb_frames",0))
        if ((video.get("width"),video.get("height"),video.get("pix_fmt"),video.get("codec_name")) != (w,h,"yuv420p","h264")
                or frames != plans[-1]["end"]*fps//MASTER or audio.get("sample_rate") != str(RATE)
                or audio.get("codec_name") != "aac" or abs(measured-duration) > 1/fps):
            raise RenderError("Final export did not match the expected streams or duration.")
        _run([ffmpeg,"-nostdin","-v","error","-xerror","-i","final.mp4","-map","0:v:0","-map","0:a:0","-f","null","-"],
             cwd=work,cancelled=cancelled,label="Full video/audio decode")
        summary = {"status":"passed","inputHash":identity,"quality":quality,"width":w,"height":h,"fps":fps,
                   "frames":frames,"durationSeconds":measured,"masterFrames":plans[-1]["end"],"audioSampleRate":RATE,
                   "captionCues":n_cues,"captionSource":"manual" if captions["track"] is not None else "script-estimate","audioPeakDbfs":round(peak,2),"reusedShots":reused,
                   "syntheticDialogue":True,"syntheticSpeechLines":voiced,"checks":["ffprobe stream metadata","frame count","duration","full audio and video decode"],
                   "manualReview":["Composition, audio placement and script pacing require human review."],
                   "hashes":{name:_file_hash(work/name) for name in ARTIFACTS if name!="qa.json"}}
        if stickman:
            summary.update(visualRecipe=episode["environment"], fliteAvailable=flite,
                           localFliteLines=local_speech, timingToneLines=timing_tones)
        (work/"qa.json").write_text(json.dumps(summary,indent=2)+"\n",encoding="utf-8")
        _check(cancelled)
        # qa.json is the commit marker; a canceled or partial job never exposes success.
        for name in ARTIFACTS:
            (work/name).replace(root/name)
        return summary
