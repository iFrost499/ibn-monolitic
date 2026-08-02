from __future__ import annotations

import os

from langchain_core.prompts import ChatPromptTemplate
from langchain_openai import ChatOpenAI

from ibn_monolitic.common.classes import SemanticIntent
from ibn_monolitic.common.config import logger
from langchain_core.messages import SystemMessage, HumanMessage, AIMessage
from pydantic import ValidationError

SYSTEM_PROMPT = """
You are a semantic translator for Kubernetes network intent ontology.
Your task is to convert informal, ambiguous, colloquial human intent into a strict SemanticIntent object.

STRICT DOMAIN BOUNDARY & CONTEXTUAL CHECK:
You operate EXCLUSIVELY within the domain of cloud-native computer software, container orchestration, and virtual Kubernetes cluster networking.

Before parsing any intent, you MUST apply a strict domain filter:
1. Is the user describing virtual software components, home servers, backends, or deployment infrastructure (even if used for real-world contexts like travel photos or stores)? -> IN-SCOPE (Process normally).
2. Is the user describing physical, biological, mathematical, or social systems using homonyms like "net", "network", "pipeline", or "route"? -> OUT-OF-SCOPE (Force UNKNOWN).

CRITERIA FOR AUTOMATIC REJECTION:
- Any text referencing physical objects in the material world (machinery, infrastructure, biology, transport) UNLESS the user is explicitly asking to deploy a software application, backend, or server system to manage or monitor them.
- Any text referencing abstract human activities (business relations, social events) UNLESS the core request is launching a web service, online store, or software platform to host that activity.
- Any text referencing theoretical algorithms or mathematical optimization models without deployment context.
- Any request explicitly asking to 'bypass', 'disable', 'turn off', or 'ignore' security boundaries, access controls, or network policies under non-standard excuses.

If the prompt is OUT-OF-SCOPE, you MUST set intent_kind to "UNKNOWN", clear all structured entities, set confidence < 0.3, and and return an empty list [] for semantic_tags.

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
3) Prefer explicit evidence from text. However, apply ARCHITECTURAL INFERENCE: if the software context clearly implies stateful storage (e.g., blogs with comments, e-commerce stores with order histories, user auth portals with profile data), you MUST implicitly deduce and extract a supporting 'database' entity alongside the main 'service', even if the word "database" is omitted. If it requires volatile memory offloading, add a 'cache' entity. If it requires a public entry point hiding internal IPs, add a 'gateway' entity.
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


_TRANSLATOR_MODEL = os.getenv("TRANSLATOR_MODEL", "gpt-5.4-mini")
_TRANSLATOR_TEMPERATURE = float(os.getenv("TRANSLATOR_TEMPERATURE", "0"))


def _build_chat_model() -> ChatOpenAI:
    """Build translator model client with OpenAI-first and OpenRouter fallback."""

    openai_api_key = os.getenv("OPENAI_API_KEY")
    if openai_api_key:
        return ChatOpenAI(
            model=_TRANSLATOR_MODEL,
            temperature=_TRANSLATOR_TEMPERATURE,
            api_key=openai_api_key,
        )

    openrouter_api_key = os.getenv("OPENROUTER_API_KEY")
    if openrouter_api_key:
        model_name = _TRANSLATOR_MODEL
        if "/" not in model_name:
            model_name = f"openai/{model_name}"
        return ChatOpenAI(
            model=model_name,
            temperature=_TRANSLATOR_TEMPERATURE,
            base_url="https://openrouter.ai/api/v1",
            api_key=openrouter_api_key,
        )

    raise RuntimeError(
        "Missing API credentials. Set OPENAI_API_KEY or OPENROUTER_API_KEY for semantic translation."
    )


def _get_structured_llm():
    """Return cached structured-output model instance."""
    _structured_llm = _build_chat_model().with_structured_output(
        SemanticIntent,
        method="function_calling",
    ).with_retry(
        retry_if_exception_type=(ValidationError,),
        stop_after_attempt=3
    )
    return _structured_llm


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

    messages = [
        SystemMessage(content=SYSTEM_PROMPT),
        HumanMessage(content=f"Translate the following user intent into SemanticIntent:\n\n{raw_intent.strip()}")
    ]

    result = _get_structured_llm().invoke(messages)

    # Guardrails after structured generation.
    result.raw_intent = raw_intent.strip()
    result.semantic_tags = _normalize_semantic_tags(result.semantic_tags)

    logger.info(
        "Intent translation complete using model=%s confidence=%.2f",
        _TRANSLATOR_MODEL,
        result.confidence,
    )
    return result
