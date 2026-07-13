import argparse
import json
import os
from typing import Any

import dotenv
from langchain_core.messages import HumanMessage

from ibn_monolitic.common.classes import SemanticIntent
from ibn_monolitic.common.config import logger
from ibn_monolitic.common.k8s_utils import generate_k8s_yaml
from ibn_monolitic.services.translator import translate_intent_to_ontology


def load_scenarios() -> list[dict[str, Any]]:
    try:
        with open("scenarios.json") as f:
            return json.load(f)
    except FileNotFoundError:
        return []


def get_user_intent(args: argparse.Namespace, scenarios: list[dict[str, Any]]) -> str | None:
    """Get user intent from command-line arguments or scenario input."""
    if args.list:
        logger.info("Available Scenarios:")
        for scenario in scenarios:
            logger.info(
                "  %s: %s - %s",
                scenario["id"],
                scenario["description"],
                scenario["intent"],
            )
        return None

    user_intent = ""
    if args.intent:
        user_intent = args.intent
    elif args.scenario:
        found = next((scenario for scenario in scenarios if scenario["id"] == args.scenario), None)
        if found:
            user_intent = found["intent"]
            logger.info("Loaded scenario %s: %s", found["id"], found["description"])
        else:
            logger.error("Scenario '%s' not found.", args.scenario)
            return None

    if not user_intent:
        logger.error("No intent provided. Exiting.")
        return None
    return user_intent


def _clear_console() -> None:
    """Clear terminal screen for a clean HITL dashboard view."""
    os.system("cls" if os.name == "nt" else "clear")


def _display_semantic_dashboard(semantic_intent: SemanticIntent) -> None:
    """Render semantic translation summary before execution."""
    _clear_console()
    confidence_pct = semantic_intent.confidence * 100
    print("\n" + "=" * 72)
    print("  SEMANTIC INTENT DASHBOARD")
    print("=" * 72)
    print(f"Znormalizowana intencja: {semantic_intent.normalized_intent}")

    tags = ", ".join(semantic_intent.semantic_tags) if semantic_intent.semantic_tags else "brak"
    print(f"Wykryte tagi sieciowe: {tags}")

    print("Wykryte encje:")
    if semantic_intent.entities:
        for idx, entity in enumerate(semantic_intent.entities, 1):
            entity_name = entity.name or "(bez nazwy)"
            entity_role = entity.role or "(brak roli)"
            print(f"  {idx}. {entity_name} [{entity.entity_type}] rola={entity_role}")
    else:
        print("  - brak wykrytych encji")

    print(f"Confidence: {confidence_pct:.1f}%")
    print("=" * 72 + "\n")


def _confirm_semantic_interpretation() -> bool:
    """Ask user confirmation before deterministic execution."""
    answer = input("Czy system poprawnie zinterpretowal Twoj zamiar sieciowy? (t/n): ")
    normalized = answer.strip().lower()
    return normalized in {"t", "tak"}


def run_agent(
    user_intent: str,
    variant: str,
    semantic_intent: SemanticIntent | None = None,
    precomputed_yaml: str | None = None,
) -> None:
    """Run selected architecture variant with optional semantic interpretation."""
    if variant == "monolith":
        from ibn_monolitic.variants.monolith.graph import app

        logger.info("🚀 Loaded Variant: MONOLITHIC (Variant A)")
    elif variant == "hierarchical":
        from ibn_monolitic.variants.hierarchical.graph import app

        logger.info("🚀 Loaded Variant: HIERARCHICAL (Variant C)")
    else:
        from ibn_monolitic.variants.decentralized.graph import app

        logger.info("🚀 Loaded Variant: DECENTRALIZED (Variant B)")

    logger.info("--- Starting %s Orchestration ---", variant.upper())

    effective_intent = semantic_intent.normalized_intent if semantic_intent else user_intent
    initial_state = {
        "messages": [HumanMessage(content=effective_intent)],
        "intent": effective_intent,
        "semantic_intent": semantic_intent.model_dump(mode="python") if semantic_intent else None,
        "precomputed_yaml": precomputed_yaml,
        "validation_failures": 0,
        "current_agent": "supervisor" if variant == "hierarchical" else "analysis",
    }

    try:
        for event in app.stream(initial_state):
            for node_name, value in event.items():
                if node_name in [
                    "generalist_agent",
                    "analysis",
                    "manifest",
                    "validation",
                    "supervisor",
                    "inspector",
                    "operator",
                    "architect",
                    "troubleshooter",
                ]:
                    last_msg = value["messages"][-1] if value.get("messages") else None
                    if last_msg:
                        agent_label = {
                            "generalist_agent": "AGENT",
                            "analysis": "ANALYSIS AGENT",
                            "manifest": "MANIFEST GENERATOR",
                            "validation": "VALIDATION AGENT",
                            "supervisor": "SUPERVISOR",
                            "inspector": "INSPECTOR",
                            "operator": "OPERATOR",
                            "architect": "ARCHITECT",
                            "troubleshooter": "TROUBLESHOOTER",
                        }.get(node_name, node_name.upper())

                        print(f"\n🤖 [{agent_label}]: {last_msg.content}")
                        if hasattr(last_msg, "tool_calls") and last_msg.tool_calls:
                            print(f"   [PLAN]: Calling Tool -> {last_msg.tool_calls[0]['name']}")
                elif node_name == "tools":
                    last_msg = value["messages"][-1] if value.get("messages") else None
                    if last_msg:
                        print(f"🔧 [TOOL RESULT]: {last_msg.content[:200]}...")

        print(f"\n--- {variant.upper()} Orchestration Complete ---")
    except Exception as exc:
        logger.error("System Crash: %s", exc)


def run_system() -> None:
    """Run two-phase pipeline: semantic interpretation, then deterministic execution."""
    dotenv.load_dotenv()
    default_variant = os.getenv("ARCH_VARIANT", "decentralized")

    parser = argparse.ArgumentParser(description="IBN Agent - Multi-Architecture System")
    parser.add_argument("--intent", type=str, help="Directly provide the user intent")
    parser.add_argument("--scenario", type=str, help="ID of the scenario to run (from scenarios.json)")
    parser.add_argument("--list", action="store_true", help="List available scenarios")
    parser.add_argument(
        "--variant",
        type=str,
        choices=["monolith", "decentralized", "hierarchical"],
        default=default_variant,
        help="Architecture variant to use (default: from ARCH_VARIANT env or 'decentralized')",
    )

    args = parser.parse_args()
    scenarios = load_scenarios()

    raw_intent = get_user_intent(args, scenarios)
    if not raw_intent:
        return

    if args.variant == "monolith":
        semantic_intent = translate_intent_to_ontology(raw_intent)
        _display_semantic_dashboard(semantic_intent)

        if not _confirm_semantic_interpretation():
            print("Operacja przerwana przez uzytkownika. Nie wygenerowano zadnych plikow YAML.")
            return

        generated_yaml = generate_k8s_yaml(semantic_intent)
        if generated_yaml:
            print("Wstepny manifest YAML wygenerowany z ontologii semantycznej.\n")
            print(generated_yaml[:1200])
            if len(generated_yaml) > 1200:
                print("\n... (podglad obciety)")
        else:
            logger.warning("Nie udalo sie wygenerowac YAML z semantycznej ontologii.")

        run_agent(
            raw_intent,
            args.variant,
            semantic_intent=semantic_intent,
            precomputed_yaml=generated_yaml,
        )
        return

    run_agent(raw_intent, args.variant)


if __name__ == "__main__":
    run_system()
