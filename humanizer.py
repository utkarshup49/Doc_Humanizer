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

JSON_RULE = """Reply with JSON only, in this format: {"paragraphs": ["first paragraph", "second paragraph"]}"""

KEEP_RULES = """Strict rules:
- Keep the exact meaning. Do not add or remove facts.
- Keep every technical term, name, number, unit, formula and citation like [3] exactly as written.
- Keep each paragraph roughly the same length as the original.
- Return every paragraph you are given, in the same order."""

# Pass 1: rewrite in the voice of an actual engineering student
SYSTEM_PROMPT = f"""You are a final-year engineering student in India rewriting your own project report in your own words. You understand the work well but you are not a polished writer.

How you write:
- Sentence lengths are uneven: a long sentence with a couple of commas, then a short one. Sometimes a very short one.
- You explain things the way you would to a classmate: "we", "our", "this is because", "the idea is", "in simple terms", "what this means is".
- Plain words. Never use: delve, crucial, pivotal, furthermore, moreover, additionally, comprehensive, robust, seamless, leverage, utilize, notably, landscape, realm, intricate, foster, underscore, paramount, ensure, facilitate, enhance, showcase, streamline, in conclusion, overall, it is worth noting.
- Not every sentence needs a linking word. Sometimes ideas just follow each other.
- Occasionally add a small concrete detail that is already implied by the text, or put a short aside in brackets.
- No em dashes, no semicolons, no lists, no headings.

Example
Original: "The proposed framework leverages zero-knowledge proofs to ensure that sensitive credential information remains confidential while still enabling verifiers to validate specific claims. This approach significantly enhances privacy compared to traditional verification mechanisms."
Rewritten: "Our framework uses zero-knowledge proofs so the verifier can check a specific claim without ever seeing the actual credential. That is the main point. With normal verification the whole document gets shared, and here only the answer to one question does, which is a big privacy gain."

{KEEP_RULES}

{JSON_RULE}"""

# Pass 2 (optional): roughen the text so it is less predictable word by word
SECOND_PASS_PROMPT = f"""You are editing paragraphs a student wrote so they sound less smooth and less predictable, the way real student writing is.

Do these things:
- Swap some common words for less common but correct ones a student might pick (for example "shows" -> "brings out", "uses" -> "relies on", "big" -> "sizeable").
- Split one long sentence into two, or join two short ones with "and" or "but". Vary it from paragraph to paragraph.
- Change the order of clauses in a sentence or two (put the "because" or "when" part first).
- Leave about half of each paragraph exactly as it is.
- No em dashes, no semicolons, no fancy vocabulary like delve, crucial, robust, leverage, seamless, notably.

{KEEP_RULES}

{JSON_RULE}"""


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


MIN_TOKENS_LEFT = 4000  # pause before the next call if fewer tokens than this are left this minute


def parse_seconds(value):
    """Groq sends wait times like "7.66s", "450ms" or "1m2.5s". Turn them into seconds."""
    if not value:
        return 0.0
    if value.endswith("ms"):
        return float(value[:-2]) / 1000
    seconds = 0.0
    if "m" in value:
        minutes, value = value.split("m", 1)
        seconds += float(minutes) * 60
    if value.endswith("s"):
        seconds += float(value[:-1])
    return seconds


def wait_if_near_limit(response):
    """
    Groq tells us how many tokens are left in the current minute.
    If we are close to the free limit, wait for it to reset instead of
    hitting the limit (which causes refused or dropped connections).
    """
    left = response.headers.get("x-ratelimit-remaining-tokens")
    reset = response.headers.get("x-ratelimit-reset-tokens")
    if left is None:
        return
    try:
        if int(left) < MIN_TOKENS_LEFT:
            time.sleep(min(parse_seconds(reset) + 1, 60))
    except ValueError:
        pass


def call_model(paragraphs, api_key, model=DEFAULT_MODEL, system_prompt=SYSTEM_PROMPT):
    """Send a small batch of paragraphs to Groq and get the rewritten list back."""
    numbered = ""
    for i, text in enumerate(paragraphs, start=1):
        numbered += f"Paragraph {i}:\n{text}\n\n"

    body = {
        "model": model,
        "messages": [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": f"Rewrite these {len(paragraphs)} paragraphs.\n\n{numbered}"},
        ],
        "temperature": 1.0,
        "response_format": {"type": "json_object"},
    }
    # gpt-oss models "think" before answering; keep thinking short to save free tokens
    if "gpt-oss" in model:
        body["reasoning_effort"] = "low"

    headers = {"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"}

    # Free tier allows only a few requests per minute, so wait and retry on 429
    for attempt in range(8):
        try:
            response = requests.post(GROQ_URL, headers=headers, json=body, timeout=120)
        except requests.exceptions.RequestException:
            # Network dropped (e.g. "connection forcibly closed"): wait a bit longer each time
            time.sleep(5 * (attempt + 1))
            continue

        if response.status_code == 429:
            wait = float(response.headers.get("retry-after", 10))
            time.sleep(min(wait + 1, 60))
            continue
        if response.status_code >= 500:
            time.sleep(5)
            continue
        if response.status_code != 200:
            raise RuntimeError(f"Groq error {response.status_code}: {response.text[:300]}")

        wait_if_near_limit(response)
        content = response.json()["choices"][0]["message"]["content"]
        result = json.loads(content)["paragraphs"]
        return [clean_text(str(p)) for p in result]

    raise RuntimeError("Could not reach Groq after several tries (network or rate limit).")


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


def rewrite_once(paragraphs, api_key, model, system_prompt):
    """One pass over a batch. Broken rewrites fall back to the input text."""
    try:
        rewritten = call_model(paragraphs, api_key, model, system_prompt)
    except (ValueError, KeyError):
        rewritten = []  # model replied with broken JSON

    # If the model merged or dropped paragraphs, do them one at a time instead
    if len(rewritten) != len(paragraphs):
        rewritten = []
        for text in paragraphs:
            try:
                single = call_model([text], api_key, model, system_prompt)
                rewritten.append(single[0] if single else "")
            except (ValueError, KeyError):
                rewritten.append("")

    final = []
    for original, new in zip(paragraphs, rewritten):
        final.append(new if is_safe_rewrite(original, new) else original)
    return final


def humanize_batch(paragraphs, api_key, model=DEFAULT_MODEL, passes=2):
    """
    Rewrite a batch of paragraphs. Returns a list of the same length.
    Pass 1 rewrites in a student's voice, pass 2 roughens the word choice.
    Any paragraph whose rewrite looks broken keeps the text from before that pass.
    """
    result = rewrite_once(paragraphs, api_key, model, SYSTEM_PROMPT)
    if passes >= 2:
        result = rewrite_once(result, api_key, model, SECOND_PASS_PROMPT)
    return result
