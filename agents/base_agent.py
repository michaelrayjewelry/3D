"""Base agent class with shared LLM and logging infrastructure."""

import json
import logging
import os
from abc import ABC, abstractmethod
from datetime import datetime, timezone
from pathlib import Path

import anthropic

logger = logging.getLogger("augm3nt")


class BaseAgent(ABC):
    """Base class for all AUGM3NT pipeline agents."""

    AGENT_NAME: str = "base"

    def __init__(self, config: dict | None = None):
        self.config = config or {}
        self.client = anthropic.Anthropic(
            api_key=self.config.get("api_key") or os.environ.get("ANTHROPIC_API_KEY", ""),
        )
        self.model = self.config.get("model", "claude-sonnet-4-20250514")
        self.run_log: list[dict] = []

    def _call_llm(self, system_prompt: str, user_content: list | str, max_tokens: int = 8192) -> str:
        """Send a request to Claude and return the text response."""
        if isinstance(user_content, str):
            user_content = [{"type": "text", "text": user_content}]

        logger.info("[%s] Calling LLM (%s) ...", self.AGENT_NAME, self.model)
        response = self.client.messages.create(
            model=self.model,
            max_tokens=max_tokens,
            system=system_prompt,
            messages=[{"role": "user", "content": user_content}],
        )
        text = response.content[0].text
        self._log("llm_call", {"model": self.model, "input_tokens": response.usage.input_tokens,
                                "output_tokens": response.usage.output_tokens})
        return text

    def _call_llm_with_image(self, system_prompt: str, image_path: str, text_prompt: str,
                              max_tokens: int = 8192) -> str:
        """Send an image + text prompt to Claude Vision."""
        import base64
        import mimetypes

        mime, _ = mimetypes.guess_type(image_path)
        mime = mime or "image/jpeg"
        with open(image_path, "rb") as f:
            image_data = base64.standard_b64encode(f.read()).decode("utf-8")

        content = [
            {"type": "image", "source": {"type": "base64", "media_type": mime, "data": image_data}},
            {"type": "text", "text": text_prompt},
        ]
        return self._call_llm(system_prompt, content, max_tokens)

    def _extract_json(self, text: str) -> dict:
        """Extract JSON from LLM response text (handles markdown fences)."""
        text = text.strip()
        if text.startswith("```"):
            lines = text.split("\n")
            lines = lines[1:]  # drop opening fence
            if lines and lines[-1].strip() == "```":
                lines = lines[:-1]
            text = "\n".join(lines)
        return json.loads(text)

    def _log(self, event: str, data: dict | None = None):
        self.run_log.append({
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "agent": self.AGENT_NAME,
            "event": event,
            **(data or {}),
        })

    @abstractmethod
    def run(self, **kwargs) -> dict:
        """Execute the agent's primary task. Returns a result dict."""
        ...
