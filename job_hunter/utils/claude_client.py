"""Thin Claude API wrapper with retry logic and cost tracking."""

import time
import logging
from typing import Optional
import anthropic
from job_hunter.config import config

logger = logging.getLogger(__name__)

# Approximate cost per 1M tokens (claude-sonnet-4-6 pricing)
_COST_PER_1M_INPUT = 3.00
_COST_PER_1M_OUTPUT = 15.00

_session_input_tokens = 0
_session_output_tokens = 0


def get_session_cost() -> dict:
    """Return cumulative token usage and estimated cost for this session."""
    input_cost = (_session_input_tokens / 1_000_000) * _COST_PER_1M_INPUT
    output_cost = (_session_output_tokens / 1_000_000) * _COST_PER_1M_OUTPUT
    return {
        "input_tokens": _session_input_tokens,
        "output_tokens": _session_output_tokens,
        "estimated_cost_usd": round(input_cost + output_cost, 4),
    }


def call_claude(
    prompt: str,
    system: Optional[str] = None,
    max_tokens: int = 4096,
    retries: int = 3,
    retry_delay: float = 2.0,
) -> str:
    """
    Send a prompt to Claude and return the response text.

    Args:
        prompt: User message content.
        system: Optional system prompt.
        max_tokens: Maximum tokens in the response.
        retries: Number of retry attempts on transient errors.
        retry_delay: Seconds to wait between retries.

    Returns:
        Response text from Claude.

    Raises:
        RuntimeError: If all retries are exhausted.
    """
    global _session_input_tokens, _session_output_tokens

    if not config.anthropic_api_key:
        raise RuntimeError("ANTHROPIC_API_KEY is not set. Check your .env file.")

    client = anthropic.Anthropic(api_key=config.anthropic_api_key)

    messages = [{"role": "user", "content": prompt}]
    kwargs = {
        "model": config.claude_model,
        "max_tokens": max_tokens,
        "messages": messages,
    }
    if system:
        kwargs["system"] = system

    last_error: Optional[Exception] = None
    for attempt in range(1, retries + 1):
        try:
            response = client.messages.create(**kwargs)
            _session_input_tokens += response.usage.input_tokens
            _session_output_tokens += response.usage.output_tokens
            logger.debug(
                "Claude call ok | in=%d out=%d | session_cost=$%.4f",
                response.usage.input_tokens,
                response.usage.output_tokens,
                get_session_cost()["estimated_cost_usd"],
            )
            return response.content[0].text
        except anthropic.RateLimitError as exc:
            logger.warning("Rate limit hit (attempt %d/%d). Retrying in %ss…", attempt, retries, retry_delay * attempt)
            last_error = exc
            time.sleep(retry_delay * attempt)
        except anthropic.APIStatusError as exc:
            logger.error("Claude API error (attempt %d/%d): %s", attempt, retries, exc)
            last_error = exc
            time.sleep(retry_delay)
        except Exception as exc:
            logger.error("Unexpected error calling Claude: %s", exc)
            raise

    raise RuntimeError(f"Claude API failed after {retries} retries. Last error: {last_error}")
