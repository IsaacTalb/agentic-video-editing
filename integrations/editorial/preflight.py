"""Read-only production brief validation and editorial preflight for 24 fps short-form video."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import re
import sys
from typing import Literal

from pydantic import Field, ValidationError

from apps.api.contract import Strict

FPS = 24
MAX_BYTES = 256 * 1024
ID = r"^[a-z][a-z0-9_-]{0,39}$"
Platform = Literal["youtube_shorts", "instagram_reels", "facebook_reels", "tiktok"]


class Hook(Strict):
    id: str = Field(pattern=ID)
    firstFrame: str = Field(min_length=8, max_length=300)
    onScreenText: str = Field(default="", max_length=90)
    firstLine: str = Field(default="", max_length=160)
    question: str = Field(min_length=5, max_length=200)
    showByFrame: int = Field(ge=0, le=FPS * 60)
    variable: Literal["opening_image", "first_line", "opening_text"]


class Beat(Strict):
    id: str = Field(pattern=ID)
    purpose: Literal["hook", "setup", "progress", "payoff", "loop"]
    start: int = Field(ge=0, le=FPS * 180)
    end: int = Field(gt=0, le=FPS * 180)
    visual: str = Field(min_length=4, max_length=500)
    audio: str = Field(default="", max_length=350)
    spoken: bool = False
    caption: str = Field(default="", max_length=150)
    assetIds: list[str] = Field(default_factory=list, max_length=12)


class Claim(Strict):
    statement: str = Field(min_length=4, max_length=450)
    evidence: str = Field(default="", max_length=600)
    status: Literal["unverified", "reviewed"]


class Asset(Strict):
    id: str = Field(pattern=ID)
    label: str = Field(min_length=3, max_length=120)
    path: Literal["stock", "imported", "native_editor", "external_render"]
    ready: bool
    rights: Literal["owned", "licensed", "public_domain", "unknown", "restricted"]
    evidence: str = Field(default="", max_length=600)
    attributionRequired: bool = False
    credit: str = Field(default="", max_length=400)


class Review(Strict):
    firstFrameWorksMuted: bool = False
    payoffMatchesPromise: bool = False
    captionsAndSafeAreaReviewed: bool = False
    audioAndCutsReviewed: bool = False
    sourceAndRightsReviewed: bool = False


class EditorialBrief(Strict):
    schemaVersion: Literal[1] = 1
    topic: str = Field(min_length=4, max_length=240)
    audience: str = Field(min_length=4, max_length=240)
    promise: str = Field(min_length=8, max_length=300)
    payoff: str = Field(min_length=8, max_length=300)
    format: Literal["explainer", "story", "tutorial", "clip"]
    platforms: list[Platform] = Field(min_length=1, max_length=4)
    language: str = Field(pattern=r"^[a-z]{2,3}(?:-[A-Za-z0-9]{2,8})*$", max_length=32)
    durationFrames: int = Field(ge=FPS, le=FPS * 180)
    hookVariants: list[Hook] = Field(min_length=2, max_length=3)
    chosenHook: str = Field(pattern=ID)
    beats: list[Beat] = Field(min_length=2, max_length=36)
    claims: list[Claim] = Field(default_factory=list, max_length=25)
    assets: list[Asset] = Field(min_length=1, max_length=40)
    engagementPrompt: str = Field(default="", max_length=170)
    review: Review = Field(default_factory=Review)


def check(brief: EditorialBrief) -> dict:
    findings = []

    def note(severity, code, message, field):
        findings.append({"severity": severity, "code": code, "message": message, "field": field})

    def block(code, message, field):
        note("blocker", code, message, field)

    def warn(code, message, field):
        note("review", code, message, field)

    for field, values in (
        ("platforms", brief.platforms),
        ("beats", [b.id for b in brief.beats]),
        ("hookVariants", [h.id for h in brief.hookVariants]),
        ("assets", [a.id for a in brief.assets]),
    ):
        if len(set(values)) != len(values):
            block("duplicate_id", "Use each platform or ID only once.", field)

    hooks = {h.id: h for h in brief.hookVariants}
    if brief.chosenHook not in hooks:
        block("unknown_hook", "Choose one of the prepared openings.", "chosenHook")

    # A house production target for the first visible beat, not an algorithm claim.
    if len({h.variable for h in brief.hookVariants}) != 1:
        warn("mixed_hook_test", "Change one kind of opening element so the results are interpretable.", "hookVariants")
    hook_fields = {"opening_image": "firstFrame", "first_line": "firstLine", "opening_text": "onScreenText"}
    if len({h.variable for h in brief.hookVariants}) == 1:
        varied_field = hook_fields[brief.hookVariants[0].variable]
        values = {" ".join(getattr(h, varied_field).casefold().split()) for h in brief.hookVariants}
        if len(values) != len(brief.hookVariants):
            warn("duplicate_hook", "Give each variant a different value for the opening element under test.", "hookVariants")
        fixed_fields = {"firstFrame", "firstLine", "onScreenText", "question"} - {varied_field}
        if any(len({getattr(h, fixed) for h in brief.hookVariants}) > 1 for fixed in fixed_fields):
            warn("multiple_hook_changes", "Keep the other opening elements unchanged for a one-variable comparison.", "hookVariants")
    for i, hook in enumerate(brief.hookVariants):
        if hook.showByFrame >= brief.durationFrames:
            block("hook_outside_video", "The hook must occur before the video ends.", f"hookVariants.{i}")
        elif hook.showByFrame > 36:
            warn("late_hook", "Try delivering the first meaningful visual or line within 1.5 seconds.", f"hookVariants.{i}")
        if len(hook.onScreenText.split()) > 8:
            warn("dense_opening_text", "Read the hook on a phone. Try a shorter opening overlay.", f"hookVariants.{i}")

    cursor = 0
    used = set()
    known = {a.id for a in brief.assets}
    if brief.beats[0].purpose != "hook":
        block("no_opening_beat", "Start the timeline with a hook beat, not a logo or setup.", "beats.0")
    elif (lead := hooks.get(brief.chosenHook)) and lead.showByFrame >= brief.beats[0].end:
        block("hook_not_in_opening", "The selected hook must be visible before the opening beat ends.", "chosenHook")

    payoff_positions = [i for i, b in enumerate(brief.beats) if b.purpose == "payoff"]
    if len(payoff_positions) != 1:
        block("payoff_count", "Plan exactly one beat that delivers the stated promise.", "beats")
    elif any(b.purpose != "loop" for b in brief.beats[payoff_positions[0]+1:]):
        warn("ending_diluted", "Cut explanation after the payoff, or use one short beat to close the loop.", "beats")

    for i, beat in enumerate(brief.beats):
        field = f"beats.{i}"
        if beat.start != cursor or beat.end <= beat.start or beat.end > brief.durationFrames:
            block("invalid_timeline", "Beats must cover the master timeline in order, without gaps or overlaps.", field)
        cursor = beat.end
        unknown = set(beat.assetIds) - known
        if unknown:
            block("unknown_asset", "A beat refers to an undeclared asset.", field + ".assetIds")
        used.update(beat.assetIds)
        if beat.spoken and not beat.caption:
            warn("caption_check", "This beat has speech but no planned captions. Add text and review it on a phone.", field)
        if beat.caption:
            rows = beat.caption.splitlines()
            if len(rows) > 2 or any(len(row) > 38 for row in rows):
                warn("dense_caption", "Try two short lines or fewer. These bounds are an editorial heuristic.", field + ".caption")
            if beat.end > beat.start and len(beat.caption) * FPS / (beat.end-beat.start) > 27:
                warn("fast_caption", "Check the caption is readable at the planned pace.", field + ".caption")

    if cursor != brief.durationFrames:
        block("invalid_total", "The last beat must reach the declared runtime exactly.", "durationFrames")
    for i, asset in enumerate(brief.assets):
        if asset.id not in used:
            warn("unused_asset", "Skip unused assets or attach them intentionally to a beat.", f"assets.{i}")
            continue
        field = f"assets.{i}"
        if not asset.ready:
            block("missing_asset", "This required shot or asset is not ready for this edit.", field + ".ready")
        if asset.rights in ("unknown", "restricted") or not asset.evidence:
            block("unresolved_rights", "Record the source and permission for this asset before export.", field + ".rights")
        if asset.attributionRequired and not asset.credit:
            block("missing_attribution", "Enter the required attribution before export.", field + ".credit")

    for i, claim in enumerate(brief.claims):
        if claim.status != "reviewed" or not claim.evidence:
            block("unverified_claim", "Check the factual claim and record the supporting source or demonstration.", f"claims.{i}")

    prompt = brief.engagementPrompt.casefold()
    if re.search(r"\b(?:comment|type|reply)\s+['\"]?(?:yes|done|part\s*2)\b|\blike\s+(?:and|for)\b", prompt):
        warn("generic_engagement_bait", "Try a genuine question tied to the ending, or leave the prompt blank.", "engagementPrompt")

    manual = [field for field, done in brief.review.model_dump().items() if not done]
    status = "blocked" if any(i["severity"] == "blocker" for i in findings) else (
        "review_required" if findings or manual else "checks_passed"
    )
    kinds = {a.path for a in brief.assets if a.id in used}
    route = (
        "import_external_renders_then_edit" if "external_render" in kinds else
        "native_editor" if kinds & {"imported", "native_editor"} else "stock_draft_if_recipe_supported"
    )
    return {"schemaVersion": 1, "status": status, "frames": brief.durationFrames,
            "durationSeconds": round(brief.durationFrames / FPS, 4),
            "suggestedRoute": route, "findings": findings, "manualReviewNeeded": manual,
            "limits": ["This checks a brief, not the rendered video, originality, licenses, or factual accuracy.",
                       "Never predicts views, auto-approves, renders or publishes."]}


def read_brief(path: str) -> EditorialBrief:
    stream = sys.stdin.buffer if path == "-" else None
    if stream is None:
        with Path(path).open("rb") as file:
            data = file.read(MAX_BYTES + 1)
    else:
        data = stream.read(MAX_BYTES + 1)
    if len(data) > MAX_BYTES:
        raise ValueError("Brief exceeds 256 KiB.")
    return EditorialBrief.model_validate_json(data.decode("utf-8-sig"))


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="studio editorial", description="Read-only editorial preflight; no server required.")
    actions = parser.add_subparsers(dest="action", required=True)
    brief = actions.add_parser("check")
    brief.add_argument("--file", required=True, help="UTF-8 production brief JSON, or - for stdin.")
    brief.add_argument("--json", action="store_true")
    schema = actions.add_parser("schema")
    schema.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)
    if args.action == "schema":
        print(json.dumps(EditorialBrief.model_json_schema(), indent=2, ensure_ascii=True))
        return 0
    def emit(result: dict):
        print(json.dumps(result, ensure_ascii=True, indent=None if args.json else 2))
    try:
        result = check(read_brief(args.file))
    except ValidationError as exc:
        emit({"status": "invalid_input", "issues": [{"field": ".".join(map(str, issue["loc"])),
              "code": issue["type"]} for issue in exc.errors(include_input=False, include_context=False, include_url=False)[:24]]})
        return 2
    except (OSError, ValueError):
        emit({"status": "invalid_input", "message": "Provide a readable UTF-8 JSON brief no larger than 256 KiB."})
        return 2
    emit(result)
    return 1 if result["status"] == "blocked" else 0


if __name__ == "__main__":
    raise SystemExit(main())
