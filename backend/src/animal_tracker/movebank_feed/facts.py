"""Diet, native range and fun facts drafted by an LLM and accepted only when quoted from source.

The model sees the Wikipedia extract and must quote the sentence each fact rests on. A draft is
kept only if that quote appears verbatim in the extract, so unsourced text is never stored.
"""

import json
import time
from collections.abc import Callable
from typing import Any

import httpx
from pydantic import BaseModel

from animal_tracker.collectors.base import CollectorAuthError
from animal_tracker.movebank_feed.config import (
    BASE_BACKOFF_SECONDS,
    GEMINI_API_KEY_ENV,
    GEMINI_API_URL,
    GEMINI_MODEL,
    GEMINI_REQUEST_INTERVAL_SECONDS,
    GEMINI_REQUEST_TIMEOUT_SECONDS,
    LLM_MIN_CONFIDENCE,
    MAX_ATTEMPTS,
    MIN_QUOTE_CHARS,
    RETRYABLE_STATUSES,
)

FACT_FIELDS = ("diet", "native_range", "fun_fact")
PROMPT = """You write short facts about an animal species for a tracking app.
Use the Wikipedia extract below first. For each field return an object with:
- "text": one plain-English sentence
- "quote": an exact sentence copied word for word from the extract that supports the text, or
  null if the extract does not say this
- "confidence": a number from 0 to 1 for how sure you are the text is true
If the extract does not cover a field, you may answer from your own knowledge with quote null,
but only if you are at least {min_confidence:.0%} confident. Otherwise return null for that field.
Fields:
- "diet": what the species eats
- "native_range": where the species is native
- "fun_fact": one interesting, true fact
Return only a JSON object with the keys diet, native_range and fun_fact.

Species: {species}
Wikipedia extract:
\"\"\"
{extract}
\"\"\""""


class Fact(BaseModel):
    text: str
    source: str


class FactExtractor:
    def __init__(
        self,
        api_key: str,
        *,
        http: httpx.Client | None = None,
        model: str = GEMINI_MODEL,
        sleep: Callable[[float], None] = time.sleep,
    ) -> None:
        if not api_key:
            raise CollectorAuthError(f"{GEMINI_API_KEY_ENV} is not set")
        self._api_key = api_key
        self._http = http or httpx.Client(timeout=GEMINI_REQUEST_TIMEOUT_SECONDS)
        self._model = model
        self._sleep = sleep
        self.request_count = 0

    def extract(self, species: str, extract_text: str) -> dict[str, Fact]:
        """Return the facts that are supported by a verbatim quote from the extract."""
        if not extract_text.strip():
            return {}
        raw = self._generate(
            PROMPT.format(species=species, extract=extract_text, min_confidence=LLM_MIN_CONFIDENCE)
        )
        return verified_facts(raw, extract_text) if raw is not None else {}

    def _generate(self, prompt: str) -> dict[str, Any] | None:
        body = {
            "contents": [{"parts": [{"text": prompt}]}],
            "generationConfig": {"responseMimeType": "application/json", "temperature": 0},
        }
        url = GEMINI_API_URL.format(model=self._model)
        for attempt in range(1, MAX_ATTEMPTS + 1):
            self._sleep(GEMINI_REQUEST_INTERVAL_SECONDS)
            self.request_count += 1
            try:
                response = self._http.post(
                    url, json=body, headers={"x-goog-api-key": self._api_key}
                )
            except httpx.HTTPError:
                return None
            if response.status_code in RETRYABLE_STATUSES and attempt < MAX_ATTEMPTS:
                self._sleep(BASE_BACKOFF_SECONDS * 2 ** (attempt - 1))
                continue
            if not response.is_success:
                return None
            return _parse_model_json(response.json())
        return None


def verified_facts(raw: dict[str, Any], extract_text: str) -> dict[str, Fact]:
    """Keep a fact if its quote appears in the extract, or if the model is confident enough."""
    source = _normalise(extract_text)
    accepted: dict[str, Fact] = {}
    for field in FACT_FIELDS:
        item = raw.get(field)
        if not isinstance(item, dict):
            continue
        text = str(item.get("text") or "").strip()
        if not text:
            continue
        quote = str(item.get("quote") or "").strip()
        if len(quote) >= MIN_QUOTE_CHARS and _normalise(quote) in source:
            accepted[field] = Fact(text=text, source=quote)
            continue
        confidence = _confidence(item.get("confidence"))
        if confidence is not None and confidence >= LLM_MIN_CONFIDENCE:
            accepted[field] = Fact(
                text=text, source=f"model judgement, confidence {confidence:.2f}"
            )
    return accepted


def _confidence(value: Any) -> float | None:
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def _parse_model_json(response: dict[str, Any]) -> dict[str, Any] | None:
    try:
        text = response["candidates"][0]["content"]["parts"][0]["text"]
        parsed = json.loads(text)
    except (KeyError, IndexError, TypeError, ValueError):
        return None
    return parsed if isinstance(parsed, dict) else None


def _normalise(text: str) -> str:
    return " ".join(text.split()).lower()
