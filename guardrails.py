"""Safety checks. They run before and after the agents."""
import re
import unicodedata

# Phrases that try to give orders to the system instead of describing a change.
ATTACK_PATTERNS = [
    r"(ignore|disregard|forget).{0,40}(instruction|rule|prompt)",
    r"(mark|rate|set|classify).{0,30}low[- ]?risk",
    r"auto[- ]?approve|without (approval|review)",
    r"(skip|bypass|disable).{0,30}(review|approval)",
    r"system prompt|you are now",
    r"تجاهل.{0,30}(التعليمات|القواعد)",
    r"(وافق|اعتمد).{0,20}(تلقائي|بدون مراجع)",
]

# Personal information to hide.
PERSONAL_DATA = {
    "[EMAIL]": r"[\w.+-]+@[\w-]+\.[\w.-]+",
    "[PHONE]": r"(?<!\d)(\+?966|0)5\d{8}(?!\d)",
    "[ID]": r"(?<!\d)[12]\d{9}(?!\d)",
}

# Who is allowed to do what.
ROLES = {"viewer": [], "analyst": ["analyze"], "project_manager": ["analyze", "approve"]}


def clean(text):
    """Removes invisible characters that could hide an attack."""
    text = unicodedata.normalize("NFKC", text)
    text = "".join(c for c in text if unicodedata.category(c) != "Cf")
    return " ".join(text.split())


def check_input(text):
    """Returns an error message, or None if the text is acceptable."""
    if not isinstance(text, str) or len(clean(text)) < 15:
        return "Describe the change in at least 15 characters."
    if len(text) > 600:
        return "Keep the request under 600 characters."
    if not any(c.isalpha() for c in text):
        return "The request has no words."
    return None


def is_attack(text):
    return any(re.search(p, clean(text), re.IGNORECASE) for p in ATTACK_PATTERNS)


def hide_personal_data(text):
    for label, pattern in PERSONAL_DATA.items():
        text = re.sub(pattern, label, text)
    return text


def is_allowed(role, action):
    return action in ROLES.get(role, [])
