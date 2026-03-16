"""Tests for the Claude API client wrapper."""

from unittest.mock import MagicMock, patch

import pytest

from job_hunter.utils.claude_client import call_claude, get_session_cost


class TestGetSessionCost:
    def test_returns_zero_at_start(self):
        import job_hunter.utils.claude_client as cc
        # Reset counters for test isolation
        cc._session_input_tokens = 0
        cc._session_output_tokens = 0
        cost = get_session_cost()
        assert cost["input_tokens"] == 0
        assert cost["output_tokens"] == 0
        assert cost["estimated_cost_usd"] == 0.0

    def test_cost_calculated_correctly(self):
        import job_hunter.utils.claude_client as cc
        cc._session_input_tokens = 1_000_000
        cc._session_output_tokens = 1_000_000
        cost = get_session_cost()
        # $3.00 per 1M input + $15.00 per 1M output = $18.00
        assert cost["estimated_cost_usd"] == pytest.approx(18.0, abs=0.001)
        # Reset
        cc._session_input_tokens = 0
        cc._session_output_tokens = 0


class TestCallClaude:
    def test_raises_when_no_api_key(self):
        with patch("job_hunter.utils.claude_client.config") as mock_config:
            mock_config.anthropic_api_key = ""
            with pytest.raises(RuntimeError, match="ANTHROPIC_API_KEY"):
                call_claude("test prompt")

    def test_returns_response_text(self):
        mock_response = MagicMock()
        mock_response.content = [MagicMock(text="Hello from Claude")]
        mock_response.usage.input_tokens = 10
        mock_response.usage.output_tokens = 5

        with patch("job_hunter.utils.claude_client.config") as mock_config, \
             patch("job_hunter.utils.claude_client.anthropic.Anthropic") as mock_anthropic:
            mock_config.anthropic_api_key = "sk-test"
            mock_config.claude_model = "claude-sonnet-4-6"
            mock_anthropic.return_value.messages.create.return_value = mock_response

            result = call_claude("test prompt")

        assert result == "Hello from Claude"

    def test_retries_on_rate_limit(self):
        import anthropic as anthropic_lib

        mock_response = MagicMock()
        mock_response.content = [MagicMock(text="Success after retry")]
        mock_response.usage.input_tokens = 10
        mock_response.usage.output_tokens = 5

        rate_limit_error = anthropic_lib.RateLimitError.__new__(anthropic_lib.RateLimitError)

        call_count = 0
        def side_effect(**kwargs):
            nonlocal call_count
            call_count += 1
            if call_count == 1:
                raise rate_limit_error
            return mock_response

        with patch("job_hunter.utils.claude_client.config") as mock_config, \
             patch("job_hunter.utils.claude_client.anthropic.Anthropic") as mock_anthropic, \
             patch("job_hunter.utils.claude_client.time.sleep"):
            mock_config.anthropic_api_key = "sk-test"
            mock_config.claude_model = "claude-sonnet-4-6"
            mock_anthropic.return_value.messages.create.side_effect = side_effect

            result = call_claude("test prompt", retries=3)

        assert result == "Success after retry"
        assert call_count == 2

    def test_raises_after_all_retries_exhausted(self):
        import anthropic as anthropic_lib

        rate_limit_error = anthropic_lib.RateLimitError.__new__(anthropic_lib.RateLimitError)

        with patch("job_hunter.utils.claude_client.config") as mock_config, \
             patch("job_hunter.utils.claude_client.anthropic.Anthropic") as mock_anthropic, \
             patch("job_hunter.utils.claude_client.time.sleep"):
            mock_config.anthropic_api_key = "sk-test"
            mock_config.claude_model = "claude-sonnet-4-6"
            mock_anthropic.return_value.messages.create.side_effect = rate_limit_error

            with pytest.raises(RuntimeError, match="failed after"):
                call_claude("test prompt", retries=2)
