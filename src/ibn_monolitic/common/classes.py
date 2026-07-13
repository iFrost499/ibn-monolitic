from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field


class StrictModel(BaseModel):
    """Base model with strict schema handling for deterministic AI outputs."""

    model_config = ConfigDict(extra="forbid")


class ScenarioRecord(StrictModel):
    """Single scenario definition used to drive test and demo flows."""

    id: str = Field(description="Unique scenario identifier.")
    level: str = Field(description="Scenario difficulty or maturity level.")
    description: str = Field(description="Human-readable scenario summary.")
    intent: str = Field(description="Raw user intent associated with this scenario.")
    expected_behavior: str = Field(
        description="Expected agent behavior when this scenario is executed."
    )


class OntologyEntity(StrictModel):
    """Entity node in the Kubernetes network ontology graph."""

    entity_type: Literal["service", "database", "gateway", "cache", "unknown"] = Field(
        description="Canonical entity type from the controlled ontology vocabulary."
    )
    name: str | None = Field(
        default=None,
        description="Primary entity name if explicitly identified in the source intent.",
    )
    aliases: list[str] = Field(
        default_factory=list,
        description="Alternative names, labels, or references for the same entity.",
    )
    attributes: dict[str, Any] = Field(
        default_factory=dict,
        description="Structured key-value metadata extracted for this entity.",
    )
    role: str | None = Field(
        default=None,
        description="Optional semantic role in the architecture, e.g. producer or ingress.",
    )


class OntologyRelation(StrictModel):
    """Directed relation edge between ontology entities."""

    relation_type: Literal["talks_to", "exposes", "depends_on", "unknown"] = Field(
        description="Canonical relation type from the controlled ontology vocabulary."
    )
    source: str = Field(description="Identifier or name of the source entity.")
    target: str = Field(description="Identifier or name of the target entity.")
    qualifiers: dict[str, Any] = Field(
        default_factory=dict,
        description="Additional relation details such as protocol, ports, or conditions.",
    )


class OntologyConstraint(StrictModel):
    """Policy constraint linked to an entity, relation, or global scope."""

    constraint_type: Literal[
        "isolation", "encryption", "port_restriction", "unknown"
    ] = Field(description="Canonical constraint type from the controlled ontology vocabulary.")
    subject: str | None = Field(
        default=None,
        description="Target entity or scope this constraint applies to.",
    )
    operator: Literal["DENY_ALL", "ALLOW_ONLY", "MUST_ENCRYPT", "unknown"] | None = Field(
        default=None,
        description="Constraint operator that determines how the policy should be interpreted.",
    )
    value: Any | None = Field(
        default=None,
        description="Constraint payload, for example a CIDR, label selector, or port list.",
    )
    qualifiers: dict[str, Any] = Field(
        default_factory=dict,
        description="Additional modifiers that refine constraint interpretation.",
    )


class SemanticIntent(StrictModel):
    """Normalized intent graph extracted from natural language input."""

    raw_intent: str = Field(description="Original user text before normalization.")
    normalized_intent: str = Field(
        description="Canonical intent statement after terminology normalization."
    )
    intent_kind: Literal[
        "CREATE_INFRASTRUCTURE", "UPDATE_SECURITY", "DELETE_RESOURCES", "UNKNOWN"
    ] = Field(description="Primary intent category selected from a controlled label set.")
    entities: list[OntologyEntity] = Field(
        default_factory=list,
        description="Extracted ontology entities participating in the intent.",
    )
    relations: list[OntologyRelation] = Field(
        default_factory=list,
        description="Extracted directed relations between entities.",
    )
    constraints: list[OntologyConstraint] = Field(
        default_factory=list,
        description="Extracted policy or compliance constraints.",
    )
    semantic_tags: list[str] = Field(
        default_factory=list,
        description="Dictionary tags produced by the model, each prefixed with #.",
    )
    reasoning_log: str = Field(
        description="Short explanation of concept mapping and semantic interpretation."
    )
    scope: str | None = Field(
        default=None,
        description="Optional scope boundary, e.g. namespace, cluster, or environment.",
    )
    ambiguities: list[str] = Field(
        default_factory=list,
        description="Ambiguous phrases or unresolved references detected in the input.",
    )
    confidence: float = Field(
        ge=0.0,
        le=1.0,
        description="Model confidence score between 0.0 and 1.0 for this semantic mapping.",
    )


class TranslationResult(StrictModel):
    """Top-level translation output pairing source text and semantic representation."""

    source_text: str = Field(description="Original user text sent to the translator.")
    semantic_intent: SemanticIntent = Field(
        description="Structured semantic intent generated from the source text."
    )
    translator_version: str = Field(
        default="v1",
        description="Version label of the translation pipeline or prompt definition.",
    )
