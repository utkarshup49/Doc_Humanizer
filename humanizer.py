"""
Rewrites paragraphs so they read like a person wrote them.

Uses Groq's free API (console.groq.com). To switch to a paid humanizer
later, only the function `call_model` needs to change.
"""

import json
import os
import re
import time

import requests

GROQ_URL = "https://api.groq.com/openai/v1/chat/completions"
DEFAULT_MODEL = "openai/gpt-oss-120b"

SYSTEM_PROMPT = """You rewrite paragraphs from a student's academic report so they read like a real student wrote them by hand.

How to write:
- Mix short sentences with longer ones. Do not make every sentence the same length.
- Use plain, everyday academic words. Avoid words like: delve, crucial, pivotal, furthermore, moreover, additionally, comprehensive, robust, seamless, leverage, utilize, notably, landscape, realm, intricate, foster, underscore, paramount, in conclusion.
- Do not start sentences with the same word again and again.
- Sometimes start a sentence with "This", "It", "But", "So" or "Also" like a student would.
- Prefer active voice ("we tested the model") over passive voice when it sounds natural.
- No bullet points, no headings, no bold text, no em dashes.

Strict rules:
- Keep the exact meaning. Do not add new facts or remove facts.
- Keep every technical term, name, number, unit, formula and citation like [3] exactly as written.
- Keep each paragraph roughly the same length as the original.
- Rewrite every paragraph you are given, and return them in the same order.

Reply with JSON only, in this format: {"paragraphs": ["first rewritten paragraph", "second rewritten paragraph"]}"""


def load_api_key():
    """Read GROQ_API_KEY from the environment, or from a .env file next to this script."""
    key = os.environ.get("GROQ_API_KEY", "")
    if key:
        return key

    env_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), ".env")
    if os.path.exists(env_path):
        with open(env_path, encoding="utf-8") as f:
            for line in f:
                if line.strip().startswith("GROQ_API_KEY="):
                    return line.split("=", 1)[1].strip().strip('"').strip("'")
    return ""


def call_model(paragraphs, api_key, model=DEFAULT_MODEL):
    """Send a small batch of paragraphs to Groq and get the rewritten list back."""
    numbered = ""
    for i, text in enumerate(paragraphs, start=1):
        numbered += f"Paragraph {i}:\n{text}\n\n"

    body = {
        "model": model,
        "messages": [
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": f"Rewrite these {len(paragraphs)} paragraphs.\n\n{numbered}"},
        ],
        "temperature": 0.9,
        "response_format": {"type": "json_object"},
    }
    # gpt-oss models "think" before answering; keep thinking short to save free tokens
    if "gpt-oss" in model:
        body["reasoning_effort"] = "low"

    headers = {"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"}

    # Free tier allows only a few requests per minute, so wait and retry on 429
    for attempt in range(6):
        response = requests.post(GROQ_URL, headers=headers, json=body, timeout=120)

        if response.status_code == 429:
            wait = float(response.headers.get("retry-after", 10))
            time.sleep(min(wait + 1, 60))
            continue
        if response.status_code >= 500:
            time.sleep(5)
            continue
        if response.status_code != 200:
            raise RuntimeError(f"Groq error {response.status_code}: {response.text[:300]}")

        content = response.json()["choices"][0]["message"]["content"]
        result = json.loads(content)["paragraphs"]
        return [clean_text(str(p)) for p in result]

    raise RuntimeError("Groq kept rate-limiting us. Try again in a minute.")


def clean_text(text):
    """
    Remove typing habits of AI models that a student never types on a keyboard.
    gpt-oss writes "non-breaking hyphens" (‑) and em dashes (—) a lot.
    """
    text = text.replace("‑", "-")          # non-breaking hyphen -> normal hyphen
    text = text.replace(" ", " ")          # non-breaking space -> normal space
    text = text.replace(" — ", ", ")       # " — " -> ", "
    text = text.replace("—", ", ")         # "—" -> ", "
    text = re.sub(r"\s+,", ",", text)
    text = re.sub(r",\s*,", ",", text)
    text = re.sub(r" {2,}", " ", text)
    return text.strip()


def important_tokens(text):
    """Numbers and citations like [3] or [2, 5] that must survive the rewrite."""
    citations = re.findall(r"\[\d+(?:\s*[,\-–]\s*\d+)*\]", text)
    numbers = re.findall(r"\d+(?:\.\d+)?", text)
    return set(citations + numbers)


def is_safe_rewrite(original, rewritten):
    """Reject a rewrite that lost a number/citation or changed length too much."""
    if not rewritten:
        return False
    if not important_tokens(original).issubset(important_tokens(rewritten)):
        return False
    ratio = len(rewritten.split()) / max(len(original.split()), 1)
    return 0.6 <= ratio <= 1.6


def humanize_batch(paragraphs, api_key, model=DEFAULT_MODEL):
    """
    Rewrite a batch of paragraphs. Returns a list of the same length.
    Any paragraph whose rewrite looks broken keeps its original text.
    """
    try:
        rewritten = call_model(paragraphs, api_key, model)
    except (ValueError, KeyError):
        rewritten = []  # model replied with broken JSON

    # If the model merged or dropped paragraphs, do them one at a time instead
    if len(rewritten) != len(paragraphs):
        rewritten = []
        for text in paragraphs:
            try:
                single = call_model([text], api_key, model)
                rewritten.append(single[0] if single else "")
            except (ValueError, KeyError):
                rewritten.append("")

    final = []
    for original, new in zip(paragraphs, rewritten):
        final.append(new if is_safe_rewrite(original, new) else original)
    return final
