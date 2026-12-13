"""
title: Katonic Agents
author: Katonic AI
author_url: https://www.katonic.ai
description: Chat with the agents published on your Katonic AI platform. Each agent appears as a model.
version: 0.1.0
license: Apache-2.0
required_open_webui_version: 0.6.0
"""

from typing import Optional

import httpx
from pydantic import BaseModel, Field


class KatonicError(Exception):
    """Raised so Open WebUI shows the text as an error on the message."""


class Pipe:
    class Valves(BaseModel):
        KATONIC_BASE_URL: str = Field(
            default="",
            description="Your Katonic platform address, for example https://ai.example.com",
        )
        KATONIC_API_KEY: str = Field(
            default="",
            description="Katonic API key. Needs the agents:read scope to list agents.",
            json_schema_extra={"input": {"type": "password"}},
        )
        AGENT_IDS: str = Field(
            default="",
            description="Optional comma-separated agent ids. When set, only these agents are shown.",
        )
        TIMEOUT_SECONDS: int = Field(
            default=120, ge=5, le=900, description="How long to wait for an agent's answer."
        )

    def __init__(self):
        self.valves = self.Valves()
        self.name = "Katonic: "
        # (agent id, Open WebUI chat id) -> Katonic session id, kept in memory only.
        self._sessions: dict = {}
        self._names: dict = {}

    # ---------- helpers ----------

    def _api(self, path: str) -> str:
        base = self.valves.KATONIC_BASE_URL.strip().rstrip("/")
        if base.endswith("/public/v1"):
            base = base[: -len("/public/v1")]
        return f"{base}/public/v1{path}"

    def _headers(self) -> dict:
        return {
            "Authorization": f"Bearer {self.valves.KATONIC_API_KEY.strip()}",
            "Content-Type": "application/json",
        }

    def _configured_ids(self) -> list:
        return [a.strip() for a in self.valves.AGENT_IDS.split(",") if a.strip()]

    @staticmethod
    def _detail(response: httpx.Response) -> str:
        try:
            data = response.json()
            if isinstance(data, dict):
                detail = data.get("detail") or data.get("message") or data.get("error")
                if detail:
                    return str(detail)
        except ValueError:
            pass
        return response.text[:200]

    def _error_text(self, response: httpx.Response, agent_id: str = "") -> str:
        status = response.status_code
        detail = self._detail(response)
        if status == 401:
            return f"Katonic rejected the API key (401: {detail}). Check the KATONIC_API_KEY valve."
        if status == 403:
            return (
                f"The Katonic API key is not allowed to do this (403: {detail}). "
                "Ask your Katonic admin to grant the key access to this agent."
            )
        if status == 404:
            if agent_id:
                return (
                    f"Katonic agent {agent_id} was not found (404: {detail}). "
                    "Check that it is published and that the key can see it."
                )
            return f"Katonic returned 404 ({detail}). Check the KATONIC_BASE_URL valve."
        if status == 429:
            retry = response.headers.get("retry-after")
            wait = f" Try again in {retry} seconds." if retry else " Try again shortly."
            return f"Katonic rate limit reached (429).{wait}"
        return f"Katonic returned an error ({status}: {detail})."

    @staticmethod
    def _text(content) -> str:
        if isinstance(content, str):
            return content
        if isinstance(content, list):
            return "\n".join(
                part.get("text", "")
                for part in content
                if isinstance(part, dict) and part.get("type") == "text"
            )
        return ""

    # ---------- model list ----------

    async def pipes(self) -> list:
        if not self.valves.KATONIC_BASE_URL or not self.valves.KATONIC_API_KEY:
            return [{"id": "not-configured", "name": "set the URL and API key in Valves"}]
        agents = []
        try:
            async with httpx.AsyncClient(timeout=30) as client:
                response = await client.get(self._api("/agents"), headers=self._headers())
            if response.status_code == 200:
                data = response.json()
                items = data.get("agents", data.get("data", [])) if isinstance(data, dict) else data
                for agent in items or []:
                    if isinstance(agent, dict) and agent.get("id"):
                        name = agent.get("name") or agent["id"]
                        self._names[agent["id"]] = name
                        agents.append({"id": agent["id"], "name": name})
        except (httpx.HTTPError, ValueError):
            agents = []
        configured = self._configured_ids()
        if configured:
            # When agent ids are set, show only those. The fetched list is used for names.
            return [{"id": a, "name": self._names.get(a, a)} for a in configured]
        return agents

    # ---------- chat ----------

    async def pipe(
        self,
        body: dict,
        __user__: Optional[dict] = None,
        __metadata__: Optional[dict] = None,
        __chat_id__: Optional[str] = None,
        __task__: Optional[str] = None,
    ) -> str:
        if not self.valves.KATONIC_BASE_URL or not self.valves.KATONIC_API_KEY:
            return "Katonic is not configured: set KATONIC_BASE_URL and KATONIC_API_KEY in this function's Valves."

        # Title, tag and follow-up generation would otherwise go to the agent and
        # enter its conversation; leave them to Open WebUI's defaults.
        if __task__:
            return ""

        model = body.get("model", "")
        agent_id = model.split(".", 1)[1] if "." in model else model
        if agent_id == "not-configured":
            return "Set KATONIC_BASE_URL and KATONIC_API_KEY in this function's Valves."

        metadata = __metadata__ or {}
        text = metadata.get("base_user_prompt") or ""
        if not text:
            for message in reversed(body.get("messages", [])):
                if message.get("role") == "user":
                    text = self._text(message.get("content"))
                    break
        if not text.strip():
            return "Katonic agents take text only; there was no text in the last message."

        chat_id = __chat_id__ or metadata.get("chat_id") or ""
        key = (agent_id, chat_id) if chat_id else None
        payload = {"agent_id": agent_id, "messages": [{"role": "user", "content": text}]}
        if key and key in self._sessions:
            payload["session_id"] = self._sessions[key]

        try:
            async with httpx.AsyncClient(timeout=self.valves.TIMEOUT_SECONDS) as client:
                response = await client.post(
                    self._api("/chat"), headers=self._headers(), json=payload
                )
        except httpx.TimeoutException:
            raise KatonicError(
                f"The Katonic agent did not answer within {self.valves.TIMEOUT_SECONDS} seconds. "
                "Try again, or raise TIMEOUT_SECONDS in Valves."
            )
        except httpx.HTTPError as exc:
            raise KatonicError(f"Could not reach Katonic at {self.valves.KATONIC_BASE_URL}: {type(exc).__name__}.")

        if response.status_code != 200:
            raise KatonicError(self._error_text(response, agent_id))

        try:
            data = response.json()
        except ValueError:
            raise KatonicError("Katonic returned a response that is not JSON.")
        session_id = data.get("session_id")
        if key and session_id:
            self._sessions[key] = session_id
        message = data.get("message") or {}
        content = message.get("content") if isinstance(message, dict) else None
        return content or "The Katonic agent returned an empty answer."
