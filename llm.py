"""The language model. Every agent thinks with it.
Works with a Google Gemini key, an OpenRouter key, or both (Gemini first, OpenRouter as backup)."""
import copy
import json
import os
import time

import requests

GEMINI_URL = "https://generativelanguage.googleapis.com/v1beta/openai/chat/completions"
OPENROUTER_URL = "https://openrouter.ai/api/v1/chat/completions"
used_models = []  # which models actually answered
memory = {}  # answers already received, so repeating a request is instant


class ModelError(Exception):
    pass


def options():
    """The models to try, in order: (name of the key, address, model)."""
    result = []
    if os.getenv("GEMINI_API_KEY"):
        result.append(("GEMINI_API_KEY", GEMINI_URL, os.getenv("GEMINI_MODEL", "gemini-3.5-flash-lite")))
    if os.getenv("OPENROUTER_API_KEY"):
        result.append(("OPENROUTER_API_KEY", OPENROUTER_URL, os.getenv("ATHAR_MODEL", "google/gemma-4-31b-it:free")))
        result.append(("OPENROUTER_API_KEY", OPENROUTER_URL, "openrouter/free"))
    return result


def has_key():
    return bool(options())


def call(key, url, model, messages):
    """One request to one model."""
    body = {"model": model, "temperature": 0, "max_tokens": 2000, "messages": messages}
    return requests.post(url, json=body, timeout=30, headers={"Authorization": f"Bearer {os.environ[key].strip()}"})


def explain(key, response):
    """Turns an error reply into a sentence a person can act on."""
    service = "Gemini" if key == "GEMINI_API_KEY" else "OpenRouter"
    details = response.text.lower()
    if response.status_code == 429:
        if "per-day" in details or "per_day" in details or "perday" in details:
            return f"{service}: today's free requests are used up"
        if "per-min" in details or "per_min" in details or "permin" in details:
            return f"{service}: too many requests this minute, wait one minute"
        return f"{service}: the model is busy or a limit was reached"
    if response.status_code in (401, 403) or "api key not valid" in details:
        return f"{service}: the key was refused, check {key}"
    if response.status_code == 402:
        return f"{service}: the account needs credit"
    return f"{service}: error {response.status_code}"


def ask(instructions, content):
    """Sends a prompt and returns the reply as a dictionary. The same prompt is answered from memory."""
    if not has_key():
        raise ModelError("No API key. Set GEMINI_API_KEY or OPENROUTER_API_KEY first.")
    question = (instructions, content)
    if question in memory:
        reply, model = memory[question]
        used_models.append(model + " (saved answer)")
        return copy.deepcopy(reply)

    messages = [{"role": "system", "content": instructions}, {"role": "user", "content": content}]
    problems = []
    for key, url, model in options():
        for attempt in (1, 2):
            try:
                response = call(key, url, model, messages)
                if response.status_code == 200:
                    text = response.json()["choices"][0]["message"]["content"]
                    reply = json.loads(text[text.index("{"):text.rindex("}") + 1])
                    memory[question] = (reply, model)
                    used_models.append(model)
                    return copy.deepcopy(reply)
                problem = explain(key, response)
                again = response.status_code >= 500  # a limit or a bad key will not fix itself
            except requests.RequestException as error:
                problem, again = f"{model}: no connection ({type(error).__name__})", False
            except (KeyError, IndexError, TypeError, ValueError):
                problem, again = f"{model}: unreadable answer", True
            if not again:
                break
            time.sleep(1)
        if problem not in problems:
            problems.append(problem)
        if "used up" in problem and key == "OPENROUTER_API_KEY":
            break  # the daily limit covers all free OpenRouter models
    raise ModelError("The language model did not answer. " + ". ".join(problems) + ".")
