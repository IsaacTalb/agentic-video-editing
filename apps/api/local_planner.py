"""Opt-in proposal-only service for one owner-configured loopback model server."""
from functools import lru_cache
import os
import re
from threading import BoundedSemaphore

from fastapi import APIRouter
from pydantic import Field

from integrations.local_llm.planner import AllowedAssets, Planner, PlannerError
from . import settings
from .contract import Episode, Strict
from .store import Problem


router = APIRouter(prefix="/api")
_active_proposal = BoundedSemaphore(1)


class Proposal(Strict):
    idea: str = Field(min_length=1, max_length=5000)
    model: str = Field(min_length=1, max_length=240)


def enabled():
    return os.getenv("STUDIO_LOCAL_LLM_ENABLED") == "1"


def planner_for_owner():
    raw_port = os.getenv("STUDIO_LOCAL_LLM_PORT", "1234")
    if not re.fullmatch(r"[0-9]{4,5}", raw_port):
        raise PlannerError("Set STUDIO_LOCAL_LLM_PORT to the local model server port.")
    port = int(raw_port)
    if port == settings.port():
        raise PlannerError("The model server port must be different from Studio’s port.")
    token = os.getenv("STUDIO_LOCAL_LLM_TOKEN") or None
    if token and not re.fullmatch(r"[\x21-\x7e]{1,1024}", token):
        raise PlannerError("The local model token format is invalid.")
    return Planner(port, token=token, enabled=True)


@lru_cache(maxsize=1)
def known_assets():
    # Only bundled demonstration metadata is eligible. Never read user media or
    # project data, even if an idea or the model asks for it.
    demos = [Episode.model_validate_json((settings.REPO / "examples" / name).read_bytes())
             for name in ("space.json", "gear.json", "three-voices.json")]
    return AllowedAssets(
        characters=tuple(sorted({c.character for ep in demos for c in ep.cast})),
        environments=tuple(sorted({ep.environment for ep in demos})),
        cameras=tuple(sorted({shot.camera for ep in demos for shot in ep.shots})),
        actions=tuple(sorted({shot.action for ep in demos for shot in ep.shots})),
        props=tuple(sorted({shot.prop for ep in demos for shot in ep.shots if shot.prop})),
    )


@router.get("/local-models")
def local_models():
    if not enabled():
        return {"enabled": False, "status": "disabled", "models": [],
                "message": "Local planning is off. Manual writing and offline rendering still work."}
    try:
        models = planner_for_owner().models()
        if not models:
            return {"enabled": True, "status": "unavailable", "models": [], "message": "No models were advertised by the local model server."}
        return {"enabled": True, "status": "ready", "models": models}
    except PlannerError as error:
        return {"enabled": True, "status": "unavailable", "models": [], "message": str(error)}


@router.post("/proposals")
def propose(request: Proposal):
    if not enabled():
        raise Problem(503, "Local planning is disabled. Set STUDIO_LOCAL_LLM_ENABLED=1 in owner configuration first.")
    if not _active_proposal.acquire(blocking=False):
        raise Problem(429, "A local proposal is already in progress.")
    try:
        episode = planner_for_owner().propose(request.idea, request.model, known_assets())
        return {"episode": episode.model_dump()}
    except PlannerError as error:
        raise Problem(422, str(error)) from None
    finally:
        _active_proposal.release()
