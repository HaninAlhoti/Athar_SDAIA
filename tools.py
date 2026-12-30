"""The retrieval tools. They fetch facts; the agents (language model) do the thinking."""
import json
import math
import re
from pathlib import Path

# All data is FICTIONAL and exists only to demonstrate the idea.
DATA = json.loads((Path(__file__).parent / "data.json").read_text(encoding="utf-8"))

IGNORE = set("a an the to of in on for and or is be can it its after before when with from by as at".split())


def words(text):
    """Turns text into a set of simplified words."""
    result = set()
    for word in re.findall(r"[a-z]+", text.lower()):
        word = re.sub(r"(ation|ing|led|ed|s)$", "", word) if len(word) > 4 else word
        word = {"cancell": "cancel", "shipp": "ship", "shipment": "ship", "payment": "pay"}.get(word, word)
        if word not in IGNORE:
            result.add(word)
    return result


def search_requirements(query, limit=8):
    """RAG retrieval: the requirements that best match the query. Rare words count more."""
    requirements = DATA["requirements"]
    everything = [words(r["module"] + " " + r["text"]) for r in requirements]
    scored = []
    for requirement, terms in zip(requirements, everything):
        score = sum(math.log(1 + len(everything) / sum(w in t for t in everything))
                    for w in words(query) & terms)
        if score > 0:
            scored.append((score, requirement))
    scored.sort(key=lambda item: -item[0])
    return [requirement for _, requirement in scored[:limit]]


def requirements_of(module):
    return [r for r in DATA["requirements"] if r["module"] == module]


def module_links():
    """Which modules depend on which."""
    return DATA["module_links"]


def similar_changes(modules, limit=4):
    """Past changes that share modules with this one."""
    scored = []
    for change in DATA["past_changes"]:
        shared = set(modules) & set(change["modules"])
        if shared:
            scored.append((len(shared) / len(set(modules) | set(change["modules"])), change))
    scored.sort(key=lambda item: -item[0])
    return [change for _, change in scored[:limit]]
