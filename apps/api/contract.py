"""Local studio input contract and deterministic script change summaries."""
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

ID = r"^[A-Za-z0-9][A-Za-z0-9_-]{0,63}$"


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True, strict=True)


class Character(Strict):
    id: str = Field(pattern=ID)
    name: str = Field(min_length=1, max_length=80)
    voiceSlot: int = Field(ge=1, le=3)
    character: str = Field(pattern=ID)


class Line(Strict):
    id: str = Field(pattern=ID)
    speaker: str = Field(pattern=ID)
    text: str = Field(min_length=1, max_length=1000)
    pauseAfterMs: int = Field(default=0, ge=0, le=10000)
    direction: str = Field(default="", max_length=300)


class Cue(Strict):
    id: str = Field(pattern=ID)
    event: str = Field(min_length=1, max_length=80)
    offsetFrames: int = Field(ge=-240, le=240)
    query: str = Field(min_length=1, max_length=180)
    locked: bool = False


class Shot(Strict):
    id: str = Field(pattern=ID)
    camera: str = Field(pattern=ID)
    action: str = Field(pattern=ID)
    expression: str | None = Field(default=None, pattern=ID)
    prop: str | None = Field(default=None, pattern=ID)
    lines: list[Line] = Field(default_factory=list, max_length=30)
    cues: list[Cue] = Field(default_factory=list, max_length=20)
    locked: bool = False


class CaptionCue(Strict):
    id: str = Field(pattern=ID)
    startFrame: int = Field(ge=0, lt=7200)
    endFrame: int = Field(ge=1, le=7200)
    text: str = Field(min_length=1, max_length=1000)

    @model_validator(mode="after")
    def check_text(self):
        lines = self.text.split("\n")
        if len(lines) > 2 or any(not line.strip() for line in lines):
            raise ValueError("Each caption must contain one or two nonempty lines")
        if any(ord(c) < 32 and c != "\n" or 0xD800 <= ord(c) <= 0xDFFF for c in self.text):
            raise ValueError("Caption text contains an invalid character")
        return self


class CaptionTrack(Strict):
    sourceHash: str = Field(pattern=r"^[0-9a-f]{64}$")
    cues: list[CaptionCue] = Field(max_length=1500)

    @model_validator(mode="after")
    def check_order(self):
        end = 0
        ids = set()
        for cue in self.cues:
            if cue.id in ids or not end <= cue.startFrame < cue.endFrame:
                raise ValueError("Caption IDs must be unique and times must be ordered without overlap")
            end = cue.endFrame
            ids.add(cue.id)
        return self


class CaptionEdit(Strict):
    revision: int = Field(ge=1)
    track: CaptionTrack | None


class Episode(Strict):
    schemaVersion: Literal[1]
    title: str = Field(min_length=1, max_length=160)
    format: Literal["9:16", "16:9", "1:1"]
    fps: Literal[24]
    cast: list[Character] = Field(min_length=1, max_length=12)
    environment: str = Field(pattern=ID)
    shots: list[Shot] = Field(min_length=1, max_length=36)
    captionTrack: CaptionTrack | None = None

    @model_validator(mode="after")
    def check_relationships(self):
        speakers = {c.id for c in self.cast}
        lines = [line for shot in self.shots for line in shot.lines]
        cues = [cue for shot in self.shots for cue in shot.cues]
        for group in (self.cast, self.shots, lines, cues):
            if len({item.id for item in group}) != len(group):
                raise ValueError("IDs must be unique within each episode entity type")
        if any(line.speaker not in speakers for line in lines):
            raise ValueError("A line has an unknown cast member")
        if sum(len(line.text) for line in lines) > 14000:
            raise ValueError("Total script text exceeds 14,000 characters")
        return self


class Edit(Strict):
    revision: int = Field(ge=1)
    episode: Episode
    dryRun: bool = False


class Restore(Strict):
    revision: int = Field(ge=1)
    sourceRevision: int = Field(ge=1)


class Duplicate(Strict):
    title: str | None = Field(default=None, min_length=1, max_length=160)


class Archive(Strict):
    revision: int = Field(ge=1)
    archived: bool


class JobRequest(Strict):
    projectId: str = Field(pattern=ID)
    revision: int = Field(ge=1)
    quality: Literal["draft", "standard", "final"] = "draft"
    idempotencyKey: str = Field(pattern=ID)


CATEGORIES = {"video", "image", "dialogue", "sfx", "ambience", "foley", "music", "prop", "caption"}
MEDIA_EXTENSIONS = {
    "video": {".mp4", ".mov", ".webm"}, "image": {".png", ".jpg", ".jpeg", ".webp"},
    "dialogue": {".wav", ".mp3", ".ogg", ".flac"}, "prop": {".glb"}, "caption": {".srt", ".vtt"},
}
for _category in ("sfx", "ambience", "foley", "music"):
    MEDIA_EXTENSIONS[_category] = MEDIA_EXTENSIONS["dialogue"]


def episode_diff(old: dict, new: dict) -> dict:
    before = {shot["id"]: shot for shot in old["shots"]}
    after = {shot["id"]: shot for shot in new["shots"]}
    before_cast = {entry["id"]: entry for entry in old["cast"]}
    after_cast = {entry["id"]: entry for entry in new["cast"]}
    old_lines = {line["id"]: (line, before_cast[line["speaker"]]) for shot in before.values() for line in shot["lines"]}
    new_lines = {line["id"]: (line, after_cast[line["speaker"]]) for shot in after.values() for line in shot["lines"]}
    changed_lines = sorted(key for key in old_lines.keys() | new_lines.keys() if old_lines.get(key) != new_lines.get(key))
    characters_changed = {key for key in before_cast.keys() | after_cast.keys() if before_cast.get(key) != after_cast.get(key)}
    global_render_change = any(old[k] != new[k] for k in ("format", "fps", "environment"))
    changed_shots = sorted(
        key for key in before.keys() | after.keys()
        if global_render_change or before.get(key) != after.get(key)
        or any(line["speaker"] in characters_changed for line in after.get(key, {}).get("lines", []))
    )
    old_order, new_order = list(before), list(after)
    locked_positions = {k: old_order.index(k) for k, shot in before.items() if shot.get("locked")}
    return {
        "changedLineIds": changed_lines,
        "changedShotIds": changed_shots,
        "shotOrderChanged": old_order != new_order,
        "lockedShotConflicts": sorted(
            k for k, idx in locked_positions.items()
            if k not in after or new_order.index(k) != idx or global_render_change
            or {f: v for f, v in before[k].items() if f != "locked"}
            != {f: v for f, v in after[k].items() if f != "locked"}
            or any(line["speaker"] in characters_changed for line in after[k]["lines"])
        ),
    }
