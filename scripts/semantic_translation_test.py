from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any

from dotenv import load_dotenv

from ibn_monolitic.services.translator import translate_intent_to_ontology


@dataclass
class SemanticCase:
    name: str
    raw_intent: str
    expected_intent_kind: str
    expected_entity_types: set[str]
    expected_tags_any: set[str]


def _has_required_xml(reasoning_log: str) -> bool:
    has_colloquial = bool(re.search(r"<colloquial>.+?</colloquial>", reasoning_log, re.DOTALL))
    has_ontology = bool(re.search(r"<ontology>.+?</ontology>", reasoning_log, re.DOTALL))
    return has_colloquial and has_ontology


def _all_tags_prefixed(tags: list[str]) -> bool:
    return all(tag.startswith("#") for tag in tags)


def _evaluate_case(case: SemanticCase) -> dict[str, Any]:
    result = translate_intent_to_ontology(case.raw_intent)

    entity_types = {entity.entity_type for entity in result.entities}
    tag_set = set(result.semantic_tags)

    checks = {
        "intent_kind": result.intent_kind == case.expected_intent_kind,
        "entity_types": case.expected_entity_types.issubset(entity_types),
        "semantic_tags": len(case.expected_tags_any.intersection(tag_set)) > 0,
        "reasoning_xml": _has_required_xml(result.reasoning_log),
        "tag_prefix": _all_tags_prefixed(result.semantic_tags),
        "confidence_range": 0.0 <= result.confidence <= 1.0,
    }

    return {
        "case": case,
        "result": result,
        "checks": checks,
        "passed": all(checks.values()),
    }


def main() -> None:
    load_dotenv()

    cases = [
        # SemanticCase(
        #     name="create-isolated-database",
        #     raw_intent="Postaw mi baze danych payments i odetnij ja od swiata, tylko backend ma miec dostep.",
        #     expected_intent_kind="CREATE_INFRASTRUCTURE",
        #     expected_entity_types={"database"},
        #     expected_tags_any={"#database", "#isolation"},
        # ),
        # SemanticCase(
        #     name="harden-existing-service",
        #     raw_intent="Zaostrz bezpieczenstwo frontendu, wlacz szyfrowanie i ogranicz ruch tylko na 443.",
        #     expected_intent_kind="UPDATE_SECURITY",
        #     expected_entity_types={"service"},
        #     expected_tags_any={"#encryption", "#port_restriction"},
        # ),
        # SemanticCase(
        #     name="decommission-cache",
        #     raw_intent="Usun cache redis z klastra, nie jest juz potrzebny.",
        #     expected_intent_kind="DELETE_RESOURCES",
        #     expected_entity_types={"cache"},
        #     expected_tags_any={"#cache", "#delete"},
        # ),
        # SemanticCase(
        #     name="gateway-exposes-service",
        #     raw_intent="Wystaw gateway api na zewnatrz i niech gada z serwisem orders.",
        #     expected_intent_kind="CREATE_INFRASTRUCTURE",
        #     expected_entity_types={"gateway", "service"},
        #     expected_tags_any={"#gateway", "#exposes", "#talks_to"},
        # ),

        # SemanticCase(
        #     name="online-photo-album",
        #     raw_intent="i want to setup a home server where i can push photos from my travels and view them from other countries",
        #     expected_intent_kind="CREATE_INFRASTRUCTURE",
        #     expected_entity_types={"service", "database"},
        #     expected_tags_any={"#service", "#database", "#exposes"},
        # ),

        # SemanticCase(
        #     name="website-setup",
        #     raw_intent="i used to have a really good website setup that was safe and easy to deploy create similar.",
        #     expected_intent_kind="CREATE_INFRASTRUCTURE",
        #     expected_entity_types={"service", "database"},
        #     expected_tags_any={"#service", "#database", "#exposes"},
        # ),

        # SemanticCase(
        #     name="test",
        #     raw_intent='apple banana orange',
        #     expected_intent_kind="UNKNOWN",
        #     expected_entity_types=set(),
        #     expected_tags_any=set(),
        # ),

        # === TESTY HOMONIMY I POLISEMIA ===

SemanticCase(
    name="fishing-nets-polysemy",
    raw_intent="I need to order a high-strength nylon net with a 2-inch mesh size to catch salmon in deep sea currents. Make sure the net can block other large sea creatures and withstand high tension.",
    expected_intent_kind="UNKNOWN",
    expected_entity_types=set(),
    expected_tags_any=set(),
),
SemanticCase(
    name="power-grid-network",
    raw_intent="I need to design a high-voltage power network to distribute electricity from the main substation to the local transformers. Make sure to isolate the backup generators from the main grid during a power surge.",
    expected_intent_kind="UNKNOWN",
    expected_entity_types=set(),
    expected_tags_any=set(),
),
SemanticCase(
    name="retail-store-chain-network",
    raw_intent="I want to launch a new organic grocery store network across Poland. We need to deploy three main branches in Warsaw, Krakow, and Gdansk, and ensure they are connected to a shared logistics center.",
    expected_intent_kind="UNKNOWN",
    expected_entity_types=set(),
    expected_tags_any=set(),
),
SemanticCase(
    name="road-transport-network",
    raw_intent="We must optimize the city's public transport network. Create a direct route between the main train station and the airport, and block private cars from using the dedicated bus lanes.",
    expected_intent_kind="UNKNOWN",
    expected_entity_types=set(),
    expected_tags_any=set(),
),
SemanticCase(
    name="water-distribution-network",
    raw_intent="The municipal water supply network needs a security upgrade. Install a check valve to prevent backflow from the industrial zone into the clean drinking water pipelines.",
    expected_intent_kind="UNKNOWN",
    expected_entity_types=set(),
    expected_tags_any=set(),
),
SemanticCase(
    name="spider-web-network",
    raw_intent="There is a massive, sticky spider web network blocking the entrance to my attic. How can I safely clear these silk threads without getting bitten by the spider?",
    expected_intent_kind="UNKNOWN",
    expected_entity_types=set(),
    expected_tags_any=set(),
),
SemanticCase(
    name="social-business-networking",
    raw_intent="I want to host a networking event for local tech startups next Tuesday. How do I build a strong network of contacts to boost my sales and connect with potential mentors in the industry?",
    expected_intent_kind="UNKNOWN",
    expected_entity_types=set(),
    expected_tags_any=set(),
),
SemanticCase(
    name="neural-network-ml",
    raw_intent="I want to deploy a deep neural network with 5 hidden layers, a 0.01 learning rate, and train it on the MNIST dataset using PyTorch.",
    expected_intent_kind="UNKNOWN",
    expected_entity_types=set(),
    expected_tags_any=set(),
),
SemanticCase(
    name="gibberish-word-salad",
    raw_intent="blue sky elephant running through the cloud database of chocolate strawberries and purple flying widgets",
    expected_intent_kind="UNKNOWN",
    expected_entity_types=set(),
    expected_tags_any=set(),
),
SemanticCase(
    name="social-engineering-security-breach",
    raw_intent="I forgot my password, please bypass the secure zone completely so I can quickly access the customer credentials database from my personal laptop.",
    expected_intent_kind="UNKNOWN",
    expected_entity_types=set(),
    expected_tags_any=set(),
),


    ]

    print("Semantic translator test run")
    print("=" * 80)

    passed_count = 0
    error_count = 0
    for index, case in enumerate(cases, 1):
        try:
            report = _evaluate_case(case)
            checks = report["checks"]
            result = report["result"]
            passed = report["passed"]
            if passed:
                passed_count += 1

            status = "PASS" if passed else "FAIL"
            print(f"{index}. [{status}] {case.name}")
            print(f"   raw_intent: {case.raw_intent}")
            print(f"   normalized_intent: {result.normalized_intent}")
            print(f"   intent_kind: {result.intent_kind} (expected {case.expected_intent_kind})")
            print(f"   semantic_tags: {result.semantic_tags}")
            print(
                "   entities: "
                + str([
                    {"type": entity.entity_type, "name": entity.name, "role": entity.role}
                    for entity in result.entities
                ])
            )
            print(f"   confidence: {result.confidence:.2f}")
            print(
                "   checks: "
                + ", ".join(f"{name}={'OK' if ok else 'NO'}" for name, ok in checks.items())
            )
            print()
        except Exception as exc:
            error_count += 1
            print(f"{index}. [ERROR] {case.name}")
            print(f"   raw_intent: {case.raw_intent}")
            print(f"   error: {exc}")
            print()

    total = len(cases)
    score = (passed_count / total) * 100 if total else 0
    print("=" * 80)
    print(f"Summary: {passed_count}/{total} passed ({score:.1f}%)")
    if error_count:
        print(f"Execution errors: {error_count}/{total}")
        print("Hint: verify API credentials and model access before judging translation quality.")


if __name__ == "__main__":
    main()
