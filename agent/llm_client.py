"""
LLM Client abstraction — routes to the correct SDK based on environment config.

Environment variables:
    LLM_PROVIDER  : openai | anthropic | groq | ollama | nvidia  (default: openai)
    LLM_MODEL     : model name  (default: gpt-4o-mini)
    LLM_API_KEY   : API key (required for all except ollama)
    LLM_BASE_URL  : base URL override (required for ollama; optional for openai-compatible)
"""

from __future__ import annotations

import logging
import os
import time

logger = logging.getLogger(__name__)

_SUPPORTED_PROVIDERS = {"openai", "anthropic", "groq", "ollama", "nvidia"}

# NVIDIA NIM / OpenAI-compatible base URL
_NVIDIA_BASE_URL = "https://integrate.api.nvidia.com/v1"

# Max tokens for all completions — prevents empty responses on smaller models
_MAX_TOKENS = 1024


class LLMClient:
    """
    Provider-agnostic LLM client.  All agent LLM calls go through this class.
    No provider SDK is imported anywhere else in the codebase.
    """

    def __init__(self) -> None:
        self.provider = os.getenv("LLM_PROVIDER", "openai").lower().strip()
        self.model = os.getenv("LLM_MODEL", "gpt-4o-mini")
        self.api_key = os.getenv("LLM_API_KEY")
        self.base_url = os.getenv("LLM_BASE_URL")

        if self.provider not in _SUPPORTED_PROVIDERS:
            raise ValueError(
                f"Unsupported LLM_PROVIDER '{self.provider}'. "
                f"Must be one of: {', '.join(sorted(_SUPPORTED_PROVIDERS))}"
            )

        if self.provider != "ollama" and not self.api_key:
            raise ValueError(
                f"LLM_API_KEY is required for provider '{self.provider}'. "
                "Set it in your environment or .env file."
            )

        logger.info(
            "LLMClient initialised: provider=%s model=%s", self.provider, self.model
        )

    # ------------------------------------------------------------------
    # Public interface
    # ------------------------------------------------------------------

    def chat(self, system: str, user: str, max_retries: int = 3) -> str:
        """
        Send a system + user message and return the assistant's text response.
        Retries up to max_retries times on empty or error responses,
        using exponential back-off (2s, 4s, 8s).

        Args:
            system:      System prompt content.
            user:        User prompt content.
            max_retries: Number of retry attempts on empty/error response.

        Returns:
            The model's response as a plain string.

        Raises:
            ValueError:   If the provider is not recognised.
            RuntimeError: If all retries are exhausted.
        """
        last_exc: Exception | None = None

        for attempt in range(1, max_retries + 1):
            try:
                if self.provider in ("openai", "groq", "ollama", "nvidia"):
                    result = self._chat_openai_compat(system, user)
                elif self.provider == "anthropic":
                    result = self._chat_anthropic(system, user)
                else:
                    raise ValueError(f"Unsupported provider: {self.provider}")

                if result.strip():
                    return result

                # Empty response — treat as a soft failure and retry
                logger.warning(
                    "Attempt %d/%d: model returned empty response, retrying...",
                    attempt, max_retries,
                )
                last_exc = RuntimeError("Model returned empty response")

            except Exception as exc:
                logger.warning(
                    "Attempt %d/%d: LLM call failed (%s), retrying...",
                    attempt, max_retries, exc,
                )
                last_exc = exc

            if attempt < max_retries:
                backoff = 2 ** attempt  # 2s, 4s, 8s
                logger.info("Back-off: waiting %ds before retry...", backoff)
                time.sleep(backoff)

        raise RuntimeError(
            f"LLM call failed after {max_retries} attempts. "
            f"Last error: {last_exc}"
        )

    # ------------------------------------------------------------------
    # Private implementations
    # ------------------------------------------------------------------

    def _chat_openai_compat(self, system: str, user: str) -> str:
        """Handles openai, groq (openai-compatible), ollama, and nvidia providers."""
        try:
            from openai import OpenAI  # imported locally — no top-level SDK import
        except ImportError as exc:
            raise RuntimeError(
                "The 'openai' package is not installed. "
                "Run: pip install openai"
            ) from exc

        client_kwargs: dict = {}

        if self.provider == "groq":
            client_kwargs["base_url"] = self.base_url or "https://api.groq.com/openai/v1"
            client_kwargs["api_key"] = self.api_key
        elif self.provider == "nvidia":
            client_kwargs["base_url"] = self.base_url or _NVIDIA_BASE_URL
            client_kwargs["api_key"] = self.api_key
        elif self.provider == "ollama":
            if not self.base_url:
                raise ValueError(
                    "LLM_BASE_URL must be set for the ollama provider "
                    "(e.g. http://localhost:11434/v1)"
                )
            client_kwargs["base_url"] = self.base_url
            client_kwargs["api_key"] = self.api_key or "ollama"  # ollama accepts any key
        else:  # openai
            client_kwargs["api_key"] = self.api_key
            if self.base_url:
                client_kwargs["base_url"] = self.base_url

        openai_client = OpenAI(**client_kwargs)

        response = openai_client.chat.completions.create(
            model=self.model,
            messages=[
                {"role": "system", "content": system},
                {"role": "user", "content": user},
            ],
            temperature=0.2,
            max_tokens=_MAX_TOKENS,
        )
        return response.choices[0].message.content or ""

    def _chat_anthropic(self, system: str, user: str) -> str:
        """Handles the anthropic provider via the official Anthropic SDK."""
        try:
            import anthropic  # imported locally — no top-level SDK import
        except ImportError as exc:
            raise RuntimeError(
                "The 'anthropic' package is not installed. "
                "Run: pip install anthropic"
            ) from exc

        client = anthropic.Anthropic(api_key=self.api_key)

        message = client.messages.create(
            model=self.model,
            max_tokens=_MAX_TOKENS,
            system=system,
            messages=[{"role": "user", "content": user}],
            temperature=0.2,
        )
        return message.content[0].text if message.content else ""
