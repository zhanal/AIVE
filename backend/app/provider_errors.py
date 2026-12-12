"""Actionable provider failures without echoing private response text."""


def openai_error_message(error: Exception, action: str) -> str:
    status = getattr(error, "status_code", None)
    status = status if type(status) is int and 100 <= status <= 599 else None
    code = getattr(error, "code", None)
    code = code if isinstance(code, str) else None
    explanations = {
        "credit_balance_exhausted": "OpenAI API credits are exhausted. Check the API billing balance before retrying.",
        "insufficient_quota": "OpenAI API quota is unavailable. Check API credits and account limits before retrying.",
        "organization_spend_limit_exceeded": "The OpenAI organization spending limit was reached. Review that limit before retrying.",
        "project_spend_limit_exceeded": "The OpenAI project spending limit was reached. Review that project's limit before retrying.",
        "api_key_spend_limit_exceeded": "This OpenAI API key reached its spending limit. Review the key's limit before retrying.",
        "organization_usage_limit_exceeded": "The OpenAI organization usage allowance was reached. Review account limits before retrying.",
        "rate_limit_exceeded": "OpenAI temporarily rate-limited the request. Wait before retrying; repeated requests can prolong the limit.",
        "slow_down": "OpenAI requested a slower request rate. Wait before retrying.",
    }
    explanation = explanations.get(code)
    if explanation is None:
        if status == 429:
            explanation = "OpenAI blocked the request because of a rate or quota limit. Check API credits and project Limits before retrying."
        elif status in (401, 403):
            explanation = "Check the OpenAI API key, its permissions, and your project's model access."
        else:
            explanation = "Check the OpenAI key, model access, quota, and network before retrying."
    http = f" (HTTP {status})" if status else ""
    return f"OpenAI {action} failed{http}. {explanation} No automatic retry was made."


def elevenlabs_error_message(error: Exception) -> str:
    status = getattr(getattr(error, "response", None), "status_code", None)
    status = status if type(status) is int and 100 <= status <= 599 else None
    if status == 402:
        explanation = "ElevenLabs requires payment or an eligible plan for this request. Check API credits and the selected voice's eligibility. Voice Library voices cannot be used through the API on the Free plan, even with credits remaining. Choose an eligible voice or review your subscription before retrying."
    elif status in (401, 403):
        explanation = "Check the ElevenLabs API key, text-to-speech permission, and access to the selected voice."
    elif status == 429:
        explanation = "ElevenLabs limited the request rate or concurrency. Wait before retrying."
    else:
        explanation = "Check your ElevenLabs key, voice access, quota, and network before retrying."
    http = f" (HTTP {status})" if status else ""
    return f"ElevenLabs narration failed{http}. {explanation} No automatic retry was made."
