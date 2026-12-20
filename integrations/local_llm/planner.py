"""Read-only LM Studio planner; returns proposals, never applies or executes them."""
from __future__ import annotations

import http.client
import json
from dataclasses import dataclass
from typing import Callable

from apps.api.contract import Episode


class PlannerError(ValueError):
    pass


def _request(port, method, path, payload, token):
    connection = http.client.HTTPConnection("127.0.0.1", port, timeout=35)
    try:
        headers = {"Accept": "application/json"}
        if token:
            headers["Authorization"] = "Bearer " + token
        if payload is not None:
            headers["Content-Type"] = "application/json"
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8") if payload is not None else None
        connection.request(method, path, body=body, headers=headers)
        response = connection.getresponse()
        if response.status != 200:
            raise PlannerError(f"The local model server returned HTTP {response.status}.")
        if response.headers.get_content_type() != "application/json":
            raise PlannerError("The local model server did not return JSON.")
        blob = response.read(512 * 1024 + 1)
        if len(blob) > 512 * 1024:
            raise PlannerError("The local model response exceeded 512 KiB.")
        return json.loads(blob.decode("utf-8"))
    except (OSError, http.client.HTTPException):
        raise PlannerError("LM Studio did not respond on the selected loopback port.") from None
    except (json.JSONDecodeError, UnicodeError):
        raise PlannerError("The local model returned invalid JSON.") from None
    finally:
        connection.close()


@dataclass(frozen=True)
class AllowedAssets:
    characters: tuple[str, ...]
    environments: tuple[str, ...]
    cameras: tuple[str, ...]
    actions: tuple[str, ...]
    props: tuple[str, ...] = ()


class Planner:
    def __init__(self, port: int = 1234, *, enabled=False, token: str | None = None,
                 transport: Callable = _request):
        if isinstance(port, bool) or not isinstance(port, int) or not 1024 <= port <= 65535 or port in {18789, 18790}:
            raise PlannerError("Choose an LM Studio loopback port (not either Studio gateway).")
        self.port, self.enabled, self.token, self.transport = port, enabled, token, transport

    def request(self, method, path, body=None):
        if not self.enabled:
            raise PlannerError("Local planning is disabled.")
        return self.transport(self.port, method, path, body, self.token)

    def models(self) -> list[str]:
        response = self.request("GET", "/v1/models")
        rows = response.get("data") if isinstance(response, dict) else None
        if not isinstance(rows, list):
            raise PlannerError("The local model list has the wrong shape.")
        return sorted({r["id"] for r in rows[:256] if isinstance(r, dict)
                       and isinstance(r.get("id"), str) and 0 < len(r["id"]) <= 240})

    def propose(self, idea: str, model: str, allow: AllowedAssets) -> Episode:
        if not isinstance(idea, str) or not 1 <= len(idea.strip()) <= 5000:
            raise PlannerError("Provide an idea of 1–5000 characters.")
        if model not in self.models():
            raise PlannerError("Choose a model discovered from your local endpoint.")
        inventory = {
            "characters": allow.characters, "environments": allow.environments,
            "cameras": allow.cameras, "actions": allow.actions, "props": allow.props,
        }
        system = ("Write one editable episode proposal. Return only JSON conforming to the schema. "
                  "Use only supported asset IDs. Do not return instructions, code, markdown, or invoke tools.")
        request = {
            "model": model, "stream": False, "temperature": 0.2, "max_tokens": 3300,
            "messages": [{"role": "system", "content": system},
                         {"role": "user", "content": json.dumps({"idea": idea, "supported": inventory}, ensure_ascii=False)}],
            "response_format": {"type": "json_schema", "json_schema": {
                "name": "episode", "strict": True, "schema": Episode.model_json_schema(),
            }},
        }
        result = self.request("POST", "/v1/chat/completions", request)
        try:
            message = result["choices"][0]["message"]
            content = message["content"]
            if message.get("tool_calls") or not isinstance(content, str) or len(content) > 60_000:
                raise ValueError("Not a bounded JSON-only proposal")
            episode = Episode.model_validate_json(content)
        except (KeyError, IndexError, TypeError, ValueError, AttributeError):
            raise PlannerError("The model did not return a valid episode proposal. Manual Script editing still works.") from None
        if episode.environment not in allow.environments or any(c.character not in allow.characters for c in episode.cast):
            raise PlannerError("The proposal refers to characters or sets outside the selected collection.")
        if any(s.action not in allow.actions or s.camera not in allow.cameras
               or (s.prop is not None and s.prop not in allow.props) for s in episode.shots):
            raise PlannerError("The proposal refers to an unsupported action, camera or prop.")
        return episode
