"""OpenRouter client shared by every feature that uses the language model.

OpenRouter exposes an OpenAI-compatible chat completions API, so this talks
to it directly over httpx.
"""

import os
from collections.abc import Mapping
from dataclasses import dataclass, replace

import httpx

from flaskehals.domain.errors import OpenRouterError

API_KEY_ENV = "OPENROUTER_API_KEY"
MODEL_ENV = "OPENROUTER_MODEL"
BASE_URL_ENV = "OPENROUTER_BASE_URL"
FALLBACK_MODELS_ENV = "OPENROUTER_FALLBACK_MODELS"
REVIEW_AGENT_MODELS_ENV = "OPENROUTER_REVIEW_AGENT_MODELS"
DEFAULT_MODEL = "nvidia/nemotron-3-ultra-550b-a55b:free"
# One free model per review agent, in the order of the agents (Security,
# Correctness, Testing, Conventions, Simplicity). Different models make the
# agents' agreement mean more than one model asked five times; the strongest
# goes to Security, because Security alone can block a fast-track.
DEFAULT_REVIEW_AGENT_MODELS = (
    "nvidia/nemotron-3-ultra-550b-a55b:free",
    "google/gemma-4-31b-it:free",
    "meta/muse-ember-1.1:free",
    "recursive/flint-v1.1:free",
    "nvidia/nemotron-3.5-super-vl:free",
)
DEFAULT_BASE_URL = "https://openrouter.ai/api/v1"
REQUEST_TIMEOUT_SECONDS = 120.0


@dataclass(frozen=True)
class OpenRouterConfig:
    api_key: str
    model: str = DEFAULT_MODEL
    base_url: str = DEFAULT_BASE_URL
    fallback_models: tuple[str, ...] = ()


def load_openrouter_config(
    env: Mapping[str, str] | None = None,
) -> OpenRouterConfig | None:
    """Load OpenRouter settings, or None if the API key is missing.

    The base URL must use https so the API key is never sent in clear text.
    """
    if env is None:
        env = os.environ
    api_key = env.get(API_KEY_ENV, "").strip()
    if not api_key:
        return None
    model = env.get(MODEL_ENV, "").strip() or DEFAULT_MODEL
    base_url = env.get(BASE_URL_ENV, "").strip().rstrip("/") or DEFAULT_BASE_URL
    if not base_url.startswith("https://"):
        return None
    fallback_models = _model_list(env.get(FALLBACK_MODELS_ENV, ""))
    return OpenRouterConfig(api_key, model, base_url, fallback_models)


def load_review_agent_configs(
    count: int, env: Mapping[str, str] | None = None
) -> list[OpenRouterConfig] | None:
    """One configuration per review agent, or None if the API key is missing.

    The models come from OPENROUTER_REVIEW_AGENT_MODELS, else the free defaults.
    With fewer models than agents they are re-used from the start. Every agent
    keeps the same backup models.
    """
    if env is None:
        env = os.environ
    config = load_openrouter_config(env)
    if config is None:
        return None
    models = (
        _model_list(env.get(REVIEW_AGENT_MODELS_ENV, "")) or DEFAULT_REVIEW_AGENT_MODELS
    )
    return [replace(config, model=models[i % len(models)]) for i in range(count)]


def _model_list(text: str) -> tuple[str, ...]:
    return tuple(name.strip() for name in text.split(",") if name.strip())


def request_completion(
    config: OpenRouterConfig,
    messages: list[dict[str, str]],
    purpose: str,
    client: httpx.Client | None = None,
    timeout: float = REQUEST_TIMEOUT_SECONDS,
) -> str:
    """Send chat messages to OpenRouter and return the reply text.

    ``purpose`` only appears in error messages, e.g. "specification" or
    "recommendation". Tries the backup models in order if the primary model
    fails. Raises OpenRouterError (from the last model tried) with a message
    that is safe to show.
    """
    error: OpenRouterError | None = None
    for model in (config.model, *config.fallback_models):
        try:
            return _request_model(config, model, messages, purpose, client, timeout)
        except OpenRouterError as exc:
            error = exc
    assert error is not None  # the loop always runs for the primary model
    raise error


def _request_model(
    config: OpenRouterConfig,
    model: str,
    messages: list[dict[str, str]],
    purpose: str,
    client: httpx.Client | None,
    timeout: float,
) -> str:
    payload = {"model": model, "messages": messages}
    headers = {"Authorization": f"Bearer {config.api_key}"}
    url = f"{config.base_url}/chat/completions"

    owns_client = client is None
    http = client or httpx.Client(timeout=timeout)
    try:
        response = http.post(url, json=payload, headers=headers)
    except httpx.TimeoutException as exc:
        raise OpenRouterError(f"The {purpose} service timed out.") from exc
    except httpx.HTTPError as exc:
        raise OpenRouterError(f"The {purpose} service could not be reached.") from exc
    finally:
        if owns_client:
            http.close()

    if response.status_code == 429:
        raise OpenRouterError(
            f"The {purpose} service is rate limited. Try again shortly."
        )
    if response.status_code in (401, 403):
        raise OpenRouterError(
            f"The {purpose} service rejected the API key. Check OPENROUTER_API_KEY."
        )
    if response.status_code >= 400:
        raise OpenRouterError(
            f"The {purpose} service returned an error ({response.status_code})."
        )
    return _extract_content(response, purpose)


def _extract_content(response: httpx.Response, purpose: str) -> str:
    try:
        content = response.json()["choices"][0]["message"]["content"]
    except (ValueError, KeyError, IndexError, TypeError) as exc:
        raise OpenRouterError(
            f"The {purpose} service returned an unexpected response."
        ) from exc
    if not isinstance(content, str) or not content.strip():
        raise OpenRouterError(f"The {purpose} service returned an empty result.")
    return content.strip()
