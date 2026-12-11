"""Optional travel data and AI integrations for Raah."""
import json
import logging
import os
from functools import lru_cache
from threading import Lock
from time import monotonic
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

LOGGER = logging.getLogger(__name__)
AI_LOCK = Lock()
AI_INTERVAL = 15
last_ai_request = -AI_INTERVAL


def current_weather(raw_point):
    point = json.loads(raw_point)
    if (not isinstance(point, list) or len(point) != 2 or
            any(type(value) not in (float, int) for value in point) or
            not -180 <= point[0] <= 180 or not -90 <= point[1] <= 90):
        raise ValueError("Choose a destination with valid coordinates.")
    return fetch_weather(round(point[0], 3), round(point[1], 3), int(monotonic() // 600))


@lru_cache(maxsize=128)
def fetch_weather(lon, lat, cache_window):
    query = urlencode({
        "longitude": lon, "latitude": lat, "timezone": "auto",
        "current": "temperature_2m,weather_code,precipitation,wind_speed_10m",
        "daily": "temperature_2m_max,temperature_2m_min,precipitation_probability_max",
        "forecast_days": 5,
    })
    with urlopen("https://api.open-meteo.com/v1/forecast?" + query, timeout=8) as response:
        data = json.load(response)
    return {key: data[key] for key in ("current", "daily", "timezone")}


def travel_ai(payload):
    global last_ai_request
    if not isinstance(payload, dict):
        raise ValueError("Enter a travel question or itinerary request.")
    kind = payload.get("kind")
    context, prompt = payload.get("context"), payload.get("prompt")
    days = payload.get("days")
    if (kind not in ("assistant", "itinerary") or not isinstance(context, str) or
            not 1 <= len(context) <= 3500 or not isinstance(prompt, str) or len(prompt) > 500 or
            type(days) is not int or not 1 <= days <= 7 or (kind == "assistant" and not prompt.strip())):
        raise ValueError("Use a question of up to 500 characters and a trip of 1–7 days.")
    api_key = os.getenv("OPENAI_API_KEY")
    if not api_key:
        return 503, {"error": "AI is unavailable until the site owner configures it."}
    with AI_LOCK:
        now = monotonic()
        if now - last_ai_request < AI_INTERVAL:
            return 429, {"error": "AI is busy. Please wait 15 seconds and retry."}
        last_ai_request = now
    task = (f"Build a practical {days}-day itinerary. Label each day and include morning, afternoon and evening."
            if kind == "itinerary" else "Answer the traveller’s question in the language they used.")
    request = Request("https://api.openai.com/v1/responses", method="POST", headers={
        "Authorization": f"Bearer {api_key}", "Content-Type": "application/json",
    }, data=json.dumps({
        "model": os.getenv("OPENAI_MODEL", "gpt-4.1-mini"),
        "store": False,
        "instructions": (
            "You are Raah's travel assistant. Use plain text. " + task +
            " Use the supplied route facts. Label suggestions and estimates. Never invent fares, "
            "opening hours, road conditions, emergency information or live availability. "
            "If verified stops are limited, use generic activities and say what to confirm. "
            "Keep the plan geographically sensible. Decline requests unrelated to travel."
        ),
        "input": json.dumps({"trip": context, "traveller": prompt}, ensure_ascii=False),
        "max_output_tokens": 1300,
    }).encode())
    try:
        with urlopen(request, timeout=24) as response:
            data = json.load(response)
    except HTTPError as error:
        return ai_provider_error(error)
    except (TimeoutError, URLError):
        LOGGER.warning("Travel AI provider connection failed or timed out.")
        return 502, {"error": "The AI provider could not be reached. Try again in a moment."}
    except ValueError:
        return 502, {"error": "The AI provider returned an unreadable reply. Please retry."}
    answer = "\n".join(part["text"] for item in data.get("output", []) if item.get("type") == "message"
                       for part in item.get("content", []) if part.get("type") == "output_text").strip()
    if not answer or data.get("status") != "completed":
        raise OSError("No complete AI response.")
    return 200, {"answer": answer}


def ai_provider_error(error):
    with error:
        try:
            code = json.loads(error.read(8192)).get("error", {}).get("code")
        except (ValueError, AttributeError):
            code = None
    LOGGER.warning("Travel AI provider returned HTTP %s.", error.code)
    if code in ("insufficient_quota", "billing_hard_limit_reached"):
        return 503, {"error": "AI usage is paused. The site owner needs to check API credits or the spend limit."}
    if error.code == 401:
        return 503, {"error": "The AI provider rejected the API key. The site owner needs to update it in Render."}
    if error.code in (403, 404):
        return 503, {"error": "The AI model is unavailable to this project. The site owner needs to check model access and key permissions."}
    if error.code == 429:
        return 429, {"error": "The AI provider is busy. Wait a moment and try again."}
    return 502, {"error": "The AI provider couldn’t complete this request. Please try again."}
