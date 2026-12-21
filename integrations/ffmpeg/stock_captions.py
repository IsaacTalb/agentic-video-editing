"""Native editor captions are separate. These cues belong only to the stock renderer."""
import hashlib
import json

from integrations.whisper.captions import Cue, export

MASTER_FPS = 24


def stock_captions(plans, track=None):
    generated = []
    for plan in plans:
        for line in plan["lines"]:
            text = " ".join(line["text"].split())
            words = text.split()
            if not words:
                continue
            chunks = [" ".join(words[i:i+5]) for i in range(0, len(words), 5)]
            step = (line["end"] - line["start"]) // len(chunks)
            if step < 8:
                chunks = [text]
                step = line["end"] - line["start"]
            for i, chunk in enumerate(chunks):
                start = line["start"] + i * step
                end = line["end"] if i == len(chunks) - 1 else start + step
                generated.append({"id": f"cue-{len(generated) + 1}", "text": chunk,
                                  "startFrame": start, "endFrame": end})
    duration = plans[-1]["end"]
    dialogue = [[line[key] for key in ("id", "speaker", "slot", "text", "start", "end")]
                for plan in plans for line in plan["lines"]]
    # A picture edit or effect rename alone does not change subtitle timing.
    source = json.dumps([1, duration, dialogue], ensure_ascii=True, separators=(",", ":")).encode()
    digest = hashlib.sha256(source).hexdigest()
    review = bool(track and (track["sourceHash"] != digest
                            or any(cue["endFrame"] > duration for cue in track["cues"])))
    return {"sourceHash": digest, "durationFrames": duration, "fps": MASTER_FPS,
            "generated": generated, "track": track, "needsReview": review}


def _ms(frames):
    return (frames * 1000 + MASTER_FPS // 2) // MASTER_FPS


def subtitle_text(captions, file_format):
    track = captions["track"]
    rows = captions["generated"] if track is None else track["cues"]
    # VTT escapes markup itself; remove SRT tags, preserving readability.
    cues = [Cue(_ms(row["startFrame"]), _ms(row["endFrame"]),
                row["text"] if file_format != "srt" else row["text"].replace("<", "‹").replace(">", "›"))
            for row in rows]
    return export(cues, _ms(captions["durationFrames"]), approximate=track is None, format=file_format)
