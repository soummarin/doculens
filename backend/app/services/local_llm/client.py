"""Client for an Ollama server on this computer.

Three rules keep documents local: the address must be loopback (checked in the
configuration and again here), proxies from the environment are ignored, and
models that Ollama would run remotely are never listed or used.
"""

import logging
import re
import shutil
from dataclasses import dataclass, field
from typing import Any, TypeVar

import httpx
from pydantic import BaseModel, ValidationError

from app.core.security import require_loopback_url

logger = logging.getLogger("doculens.local_model")
Answer = TypeVar("Answer", bound=BaseModel)


class LocalModelError(Exception):
    """The local model could not give a usable answer. Rules-based results still stand."""


@dataclass
class LocalModel:
    name: str
    size_bytes: int | None = None
    parameters: str | None = None


@dataclass
class LocalModelStatus:
    installed: bool
    running: bool
    version: str | None = None
    models: list[LocalModel] = field(default_factory=list)
    message: str | None = None


def _runs_locally(entry: dict) -> bool:
    name = str(entry.get("name", ""))
    if entry.get("remote_host") or entry.get("remote_model"):
        return False
    return not (name.endswith("-cloud") or name.endswith(":cloud"))


def _can_chat(entry: dict) -> bool:
    families = (entry.get("details") or {}).get("families") or []
    return "embed" not in str(entry.get("name", "")) and not any("bert" in str(f) for f in families)


def answer_schema(answer: type[BaseModel]) -> dict[str, Any]:
    """A self-contained JSON schema with every property required.

    Ollama ignores the whole schema when it meets a ``$ref``, and small models skip
    anything optional, so both are resolved here.
    """
    schema = answer.model_json_schema()
    definitions = schema.pop("$defs", {})

    def resolve(node: Any) -> Any:
        if isinstance(node, list):
            return [resolve(item) for item in node]
        if not isinstance(node, dict):
            return node
        if "$ref" in node:
            node = {**definitions[node["$ref"].rsplit("/", 1)[-1]], **{k: v for k, v in node.items() if k != "$ref"}}
        cleaned = {k: resolve(v) for k, v in node.items() if k not in {"default", "title", "maxLength", "properties"}}
        if isinstance(node.get("properties"), dict):
            # Property names are field names, so one called "title" must survive.
            cleaned["properties"] = {name: resolve(value) for name, value in node["properties"].items()}
            cleaned["required"] = list(node["properties"])
        return cleaned

    return resolve(schema)


def _strip_fence(content: str) -> str:
    match = re.fullmatch(r"\s*```(?:json)?\s*(.*?)\s*```\s*", content, re.DOTALL)
    return match.group(1) if match else content


class OllamaClient:
    def __init__(self, base_url: str, timeout: float = 120, transport: httpx.BaseTransport | None = None) -> None:
        self.base_url = require_loopback_url(base_url)
        self.timeout = timeout
        self._transport = transport

    def _http(self, timeout: float) -> httpx.Client:
        return httpx.Client(
            base_url=self.base_url, timeout=timeout, trust_env=False, follow_redirects=False, transport=self._transport
        )

    def status(self) -> LocalModelStatus:
        installed = shutil.which("ollama") is not None
        try:
            with self._http(2.5) as http:
                version = http.get("/api/version").raise_for_status().json().get("version")
                tags = http.get("/api/tags").raise_for_status().json().get("models") or []
        except (httpx.HTTPError, ValueError):
            hint = (
                "Ollama is installed but not running. Start it with “ollama serve”."
                if installed
                else "Ollama is not installed. It is optional."
            )
            return LocalModelStatus(installed, False, message=hint)
        models = [
            LocalModel(entry["name"], entry.get("size"), (entry.get("details") or {}).get("parameter_size"))
            for entry in tags
            if entry.get("name") and _runs_locally(entry) and _can_chat(entry)
        ]
        message = (
            None if models else "Ollama is running but has no local models. Download one with: ollama pull gemma3:1b"
        )
        return LocalModelStatus(True, True, version, models, message)

    def ask(self, model: str, system: str, prompt: str, answer: type[Answer]) -> Answer:
        """Ask for JSON that matches a schema, and validate it before anyone uses it."""
        payload = {
            "model": model,
            "stream": False,
            "format": answer_schema(answer),
            "options": {"temperature": 0, "num_ctx": 8192},
            "messages": [{"role": "system", "content": system}, {"role": "user", "content": prompt}],
        }
        try:
            with self._http(self.timeout) as http:
                response = http.post("/api/chat", json=payload)
                response.raise_for_status()
                content = response.json()["message"]["content"]
        except httpx.TimeoutException as exc:
            raise LocalModelError(f"The local model did not answer within {round(self.timeout)} seconds.") from exc
        except httpx.HTTPStatusError as exc:
            missing = exc.response.status_code == 404
            raise LocalModelError(
                f"The model {model} is not installed in Ollama." if missing else "Ollama returned an error."
            ) from exc
        except (httpx.HTTPError, KeyError, TypeError, ValueError) as exc:
            raise LocalModelError("The local model could not be reached.") from exc
        try:
            return answer.model_validate_json(_strip_fence(content))
        except ValidationError as exc:
            raise LocalModelError("The local model returned an answer in the wrong format.") from exc
