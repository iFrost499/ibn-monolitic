from __future__ import annotations

import os

from langchain_core.prompts import ChatPromptTemplate
from langchain_openai import ChatOpenAI

from ibn_monolitic.common.classes import SemanticIntent
from ibn_monolitic.common.config import logger

SYSTEM_PROMPT = """
You are a semantic translator for Kubernetes network intent ontology.
Your task is to convert informal, ambiguous, colloquial human intent into a strict SemanticIntent object.

OUTPUT CONTRACT:
- You must comply with the SemanticIntent schema exactly.
- Use only controlled ontology values from Literal enums.
- When evidence is missing, use "unknown" categories instead of inventing unsupported terms.

CONTROLLED ONTOLOGY VOCABULARY:
- Entity types: service, database, gateway, cache, unknown
- Relation types: talks_to, exposes, depends_on, unknown
- Constraint types: isolation, encryption, port_restriction, unknown
- Constraint operators: DENY_ALL, ALLOW_ONLY, MUST_ENCRYPT, unknown
- Intent kinds: CREATE_INFRASTRUCTURE, UPDATE_SECURITY, DELETE_RESOURCES, UNKNOWN

SEMANTIC MAPPING GUIDELINES:
1) Understand user wording in plain language (Polish/English mixed slang is allowed).
2) Extract entities, then infer relations, then infer constraints.
3) Prefer explicit evidence from text. If implicit, add that uncertainty to ambiguities.
4) Keep normalized_intent concise and operational.
5) Keep confidence between 0.0 and 1.0 based on textual evidence quality.
6) semantic_tags must be keyword tags with '#' prefix, e.g. #database, #isolation.
7) semantic_tags should be concise, lowercase, and ontology-aligned when possible.
8) If user language implies security hardening, prefer UPDATE_SECURITY intent_kind.
9) If user language implies creation/provisioning, prefer CREATE_INFRASTRUCTURE intent_kind.
10) If user language implies removal/decommissioning, prefer DELETE_RESOURCES intent_kind.

EXPLAINABLE AI REQUIREMENT FOR reasoning_log:
- Provide explicit semantic annotation using XML tags.
- Wrap detected colloquial phrase with: <colloquial>...</colloquial>
- Wrap mapped ontology concept with: <ontology>...</ontology>
- Include multiple mappings when applicable.
- You may include short rationale per mapping.

EXAMPLE FORMAT IN reasoning_log:
- <colloquial>odcieta od swiata</colloquial> -> <ontology>isolation</ontology>
- <colloquial>wystaw na zewnatrz</colloquial> -> <ontology>exposes</ontology>

QUALITY BAR:
- Do not return markdown.
- Do not include fields outside schema.
- Do not hallucinate resource names not grounded in the input.
""".strip()

TRANSLATION_PROMPT = ChatPromptTemplate.from_messages(
    [
        ("system", SYSTEM_PROMPT),
        (
            "human",
            "Translate the following user intent into SemanticIntent:\n\n{raw_intent}",
        ),
    ]
)

_TRANSLATOR_MODEL = os.getenv("TRANSLATOR_MODEL", "gpt-4o")
_TRANSLATOR_TEMPERATURE = float(os.getenv("TRANSLATOR_TEMPERATURE", "0"))

_llm = ChatOpenAI(model=_TRANSLATOR_MODEL, temperature=_TRANSLATOR_TEMPERATURE)
_structured_llm = _llm.with_structured_output(SemanticIntent)


def _normalize_semantic_tags(tags: list[str]) -> list[str]:
    """Normalize and deduplicate semantic tags to #lowercase format."""

    seen: set[str] = set()
    normalized: list[str] = []
    for raw_tag in tags:
        cleaned = raw_tag.strip().lower()
        if not cleaned:
            continue
        if not cleaned.startswith("#"):
            cleaned = f"#{cleaned}"
        if cleaned not in seen:
            seen.add(cleaned)
            normalized.append(cleaned)
    return normalized


def translate_intent_to_ontology(raw_intent: str) -> SemanticIntent:
    """Translate free-form user intent into a strict ontology-aligned SemanticIntent."""

    if not raw_intent or not raw_intent.strip():
        raise ValueError("raw_intent must be a non-empty string")

    chain = TRANSLATION_PROMPT | _structured_llm
    result = chain.invoke({"raw_intent": raw_intent.strip()})

    # Guardrails after structured generation.
    result.raw_intent = raw_intent.strip()
    result.semantic_tags = _normalize_semantic_tags(result.semantic_tags)

    logger.info(
        "Intent translation complete using model=%s confidence=%.2f",
        _TRANSLATOR_MODEL,
        result.confidence,
    )
    return result
