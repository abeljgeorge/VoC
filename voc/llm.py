"""LLM adapter — one entry point, three backends, uniform behaviour.

    complete(prompt, schema, route=...) -> validated `schema` instance

Routes:
  'local'       -> Ollama (per-review work: stages 2, 3-naming, 5)
  'recommender' -> Groq   (stage 6)   [cloud]
  'critic'      -> Gemini (stage 7)   [cloud]

Guarantees (from DESIGN §5):
  - Output is parsed into the given Pydantic model or the call fails (I3).
  - Validation-aware retry: on a parse/validation error we retry once with the
    error echoed back into the prompt (materially lifts valid-JSON rate on small
    models).
  - Cloud routes are redaction-gated (I4): a cloud call must be marked
    `cloud_safe=True` by the caller, which only sends redacted theme summaries.
  - Cloud failure or missing key falls back to the local model.
  - Model fallback chain (local route, default model only): if the primary
    model can't produce a valid answer, the next model in VOC_FALLBACK_MODELS
    is tried (swapped in one-at-a-time, I6) before the call fails. A caller
    that names a model explicitly (the eval scorer) gets no fallback, so a
    model comparison is never contaminated by another model's answers.
  - Ollama unreachable: wait and retry (it may be restarting); no model
    fallback, since every local model runs in the same server.

Only the local route is wired here; the cloud routes currently fall back to
local with a warning. They get real Groq/Gemini clients when stages 6-7 land —
the call sites won't change.
"""
from __future__ import annotations

import os
import time
from typing import NamedTuple, TypeVar

from pydantic import BaseModel, ValidationError

T = TypeVar("T", bound=BaseModel)

LOCAL_MODEL = os.environ.get("VOC_LOCAL_MODEL", "phi4-mini")

_CLOUD_ROUTES = {"recommender", "critic"}
# Local stand-ins while a cloud route is not wired / has no key (D-112). The
# critic must be a DIFFERENT model family from the recommender, or it would be
# grading its own work: phi4-mini (Microsoft) recommends, qwen3 (Alibaba) critiques.
CRITIC_LOCAL_MODEL = os.environ.get("VOC_CRITIC_MODEL", "qwen3:4b")
_LOCAL_FOR_ROUTE = {"recommender": None, "critic": CRITIC_LOCAL_MODEL}

# A normal stage-2 answer is 200-400 tokens. Small models sometimes fall into a
# repetition loop and generate thousands, which takes minutes per item and can
# overflow the 4k context. Capped, the JSON comes back truncated, fails
# validation, gets one retry, and the item is dead-lettered if it loops again.
MAX_OUTPUT_TOKENS = int(os.environ.get("VOC_MAX_OUTPUT_TOKENS", "1024"))

# Tried in order after LOCAL_MODEL fails an item. Comma-separated; empty = none.
FALLBACK_MODELS = [m.strip() for m in
                   os.environ.get("VOC_FALLBACK_MODELS", "qwen3:4b").split(",") if m.strip()]

# Waits (seconds) before retrying when the Ollama server is unreachable.
_BACKEND_RETRY_WAITS = (10, 30)


class LLMError(RuntimeError):
    """Raised when a call cannot produce a valid `schema` instance."""


class BackendDown(LLMError):
    """The Ollama server itself is unreachable (not a model-specific failure)."""


class Completion(NamedTuple):
    result: BaseModel
    model: str          # the model that actually produced `result`


def complete(
    prompt: str,
    schema: type[T],
    *,
    route: str = "local",
    model: str | None = None,
    system: str | None = None,
    max_retries: int = 1,
    cloud_safe: bool = False,
) -> T:
    return complete_ex(prompt, schema, route=route, model=model, system=system,
                       max_retries=max_retries, cloud_safe=cloud_safe).result  # type: ignore[return-value]


def complete_ex(
    prompt: str,
    schema: type[T],
    *,
    route: str = "local",
    model: str | None = None,
    system: str | None = None,
    max_retries: int = 1,
    cloud_safe: bool = False,
) -> Completion:
    """Like complete(), but also says which model answered (for audit)."""
    if route in _CLOUD_ROUTES:
        if not cloud_safe:
            raise LLMError(
                f"route '{route}' is a cloud route; refusing to send a payload not "
                f"marked cloud_safe (redaction gate, invariant I4)"
            )
        # TODO(stages 6-7): wire Groq (recommender) and Gemini (critic). Until
        # then, degrade to local so the pipeline still runs end-to-end.
        stand_in = _LOCAL_FOR_ROUTE[route]
        route = "local"
        if model is None and stand_in is not None:
            # explicit stand-in model, made resident first (I6); no fallback
            # chain, so the critic never silently becomes the recommender's model
            _make_resident(stand_in)
            return Completion(_complete_local(prompt, schema, stand_in, system, max_retries,
                                              think=route == "critic"), stand_in)

    if route != "local":
        raise LLMError(f"unknown route '{route}'")

    if model is not None:  # explicit model: no fallback (evals compare models)
        return Completion(_complete_local(prompt, schema, model, system, max_retries), model)

    chain = [LOCAL_MODEL] + [m for m in FALLBACK_MODELS if m != LOCAL_MODEL]
    errors: list[str] = []
    for i, m in enumerate(chain):
        if i > 0:
            print(f"    [llm] {chain[i-1]} failed - falling back to {m}")
            _make_resident(m)
        try:
            return Completion(_complete_local(prompt, schema, m, system, max_retries), m)
        except BackendDown:
            raise  # a different model in the same server won't help
        except LLMError as exc:
            errors.append(f"{m}: {exc}")
        finally:
            if i > 0:
                _make_resident(LOCAL_MODEL)  # restore the stage's model (I6)
    raise LLMError(" | ".join(errors))


def _make_resident(model: str) -> None:
    from . import models  # lazy: models has no dependency on llm
    models.ensure(model)


def _complete_local(
    prompt: str, schema: type[T], model: str, system: str | None, max_retries: int,
    think: bool = False,
) -> T:
    """think=True lets a hybrid reasoning model reason before answering: only the
    critic uses it (D-119), with a larger output budget for the hidden trace."""
    try:
        import ollama
    except ImportError as exc:  # keep the message actionable
        raise LLMError(
            "ollama is not installed. `pip install ollama` and install the Ollama "
            "runtime, then `ollama pull " + model + "`."
        ) from exc

    json_schema = schema.model_json_schema()
    messages = []
    if system:
        messages.append({"role": "system", "content": system})
    messages.append({"role": "user", "content": prompt})

    last_err: Exception | None = None
    for attempt in range(max_retries + 1):
        try:
            resp = _chat_with_backend_retry(
                ollama,
                model=model,
                messages=messages,
                format=json_schema,          # Ollama structured output
                options={"temperature": 0,           # deterministic
                         "num_predict": MAX_OUTPUT_TOKENS * (4 if think else 1)},
                **({"think": True} if think else _thinking_off(model)),
            )
            content = _content_of(resp)
            return schema.model_validate_json(content)
        except (ValidationError, ValueError) as exc:
            last_err = exc
            if attempt < max_retries:
                # Echo the error so the model can correct its own output.
                messages.append({"role": "assistant", "content": _content_of(resp)})
                messages.append(
                    {
                        "role": "user",
                        "content": (
                            "That did not match the required schema. Error:\n"
                            f"{exc}\nReturn corrected JSON only."
                        ),
                    }
                )
        except BackendDown:
            raise
        except Exception as exc:  # model runtime error — not worth a schema retry
            raise LLMError(f"local LLM call failed: {type(exc).__name__}: {exc}") from exc

    raise LLMError(f"could not get valid {schema.__name__} after retries: {last_err}")


def _chat_with_backend_retry(ollama, **kwargs):
    """ollama.chat, retried with waits if the server can't be reached."""
    for wait in (*_BACKEND_RETRY_WAITS, None):
        try:
            return ollama.chat(**kwargs)
        except Exception as exc:
            if not _is_connection_error(exc):
                raise
            if wait is None:
                raise BackendDown(f"Ollama server unreachable: {type(exc).__name__}: {exc}") from exc
            print(f"    [llm] Ollama unreachable ({type(exc).__name__}) - retrying in {wait}s")
            time.sleep(wait)


def _is_connection_error(exc: Exception) -> bool:
    name = type(exc).__name__
    return isinstance(exc, ConnectionError) or name in {
        "ConnectError", "ConnectTimeout", "RemoteProtocolError", "ReadError"}


def _thinking_off(model: str) -> dict:
    """Hybrid reasoning models (qwen3, ...) write a long hidden reasoning trace
    before answering unless told not to: slow, and it can crowd the JSON out of
    the context. Extraction doesn't need it, so turn it off for those families.
    Other models get no `think` argument at all (some reject it)."""
    return {"think": False} if model.split(":")[0].lower() in _THINKING_FAMILIES else {}


_THINKING_FAMILIES = {"qwen3", "deepseek-r1", "magistral"}


def _content_of(resp: object) -> str:
    """Pull message content across ollama client versions."""
    try:
        return resp.message.content  # type: ignore[attr-defined]
    except AttributeError:
        return resp["message"]["content"]  # type: ignore[index]
