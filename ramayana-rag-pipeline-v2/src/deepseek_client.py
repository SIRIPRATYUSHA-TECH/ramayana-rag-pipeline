"""
Minimal DeepSeek API client — maximum reliability version.

- 180s timeout (long chapters need time)
- Retries on HTTP 429/5xx, empty responses, and connection errors
- Exponential backoff capped at 60s
- Per the assignment constraint: ONLY LLM API used for content generation
"""
from __future__ import annotations

import time

import requests

from config import DeepSeekConfig


class DeepSeekAPIError(RuntimeError):
    pass


class DeepSeekClient:
    def __init__(self, cfg: DeepSeekConfig):
        if not cfg.api_key:
            raise DeepSeekAPIError(
                "DEEPSEEK_API_KEY is not set. Copy .env.example to .env and "
                "fill in your own key (see README.md)."
            )
        self.cfg = cfg
        self._endpoint = f"{cfg.base_url}/chat/completions"
        self._session = requests.Session()
        self._session.headers.update({
            "Authorization": f"Bearer {cfg.api_key}",
            "Content-Type": "application/json",
        })

    def chat(self, system_prompt: str, user_prompt: str) -> str:
        payload = {
            "model": self.cfg.model,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
            "temperature": self.cfg.temperature,
            "max_tokens": self.cfg.max_tokens,
            "stream": False,
        }

        last_error: Exception | None = None
        for attempt in range(1, self.cfg.max_retries + 1):
            try:
                resp = self._session.post(self._endpoint, json=payload, timeout=180)
            except requests.RequestException as exc:
                last_error = exc
                self._backoff(attempt)
                continue

            if resp.status_code == 200:
                data = resp.json()
                try:
                    content = data["choices"][0]["message"]["content"]
                except (KeyError, IndexError) as exc:
                    raise DeepSeekAPIError(f"Unexpected response shape: {data}") from exc

                if not content or not content.strip():
                    last_error = DeepSeekAPIError("DeepSeek returned empty content")
                    self._backoff(attempt)
                    continue

                time.sleep(self.cfg.request_delay_seconds)
                return content

            if resp.status_code == 429 or resp.status_code >= 500:
                last_error = DeepSeekAPIError(
                    f"HTTP {resp.status_code}: {resp.text[:300]}"
                )
                self._backoff(attempt)
                continue

            raise DeepSeekAPIError(
                f"DeepSeek request failed ({resp.status_code}): {resp.text[:500]}"
            )

        raise DeepSeekAPIError(
            f"Failed after {self.cfg.max_retries} attempts: {last_error}"
        )

    @staticmethod
    def _backoff(attempt: int) -> None:
        time.sleep(min(2 ** attempt, 60))
