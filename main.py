import argparse
import json
from typing import Any
from langchain_core.messages import HumanMessage
from ibn_monolitic.common.config import logger
import dotenv
import os


def load_scenarios() -> list[dict[str, Any]]:
    try:
        with open('scenarios.json') as f:
            return json.load(f)
    except FileNotFoundError:
        return []

def get_user_intent(args: argparse.Namespace, scenarios: list[dict[str, Any]]) -> str | None:
    """Get user intent from command-line arguments or interactive mode."""
    if args.list:
        logger.info("Available Scenarios:")
        for s in scenarios:
            logger.info(f"  {s['id']}: {s['description']} - {s['intent']}")
        return None

    user_intent = ""
    
    if args.intent:
        user_intent = args.intent
    elif args.scenario:
        found = next((s for s in scenarios if s['id'] == args.scenario), None)
        if found:
            user_intent = found['intent']
            logger.info(f"Loaded scenario {found['id']}: {found['description']}")
        else:
            logger.error(f"Scenario '{args.scenario}' not found.")
            return None
    if not user_intent:
        logger.error("No intent provided. Exiting.")
        return None
    
    return user_intent


def run_agent(user_intent: str, variant: str) -> None:
    """Run the agent with the given user intent."""
    
    # Load the appropriate variant
    if variant == "monolith":
        from ibn_monolitic.variants.monolith.graph import app
        logger.info("🚀 Loaded Variant: MONOLITHIC (Variant A)")
    elif variant == "hierarchical":
        from ibn_monolitic.variants.hierarchical.graph import app
        logger.info("🚀 Loaded Variant: HIERARCHICAL (Variant C)")
    else:
        from ibn_monolitic.variants.decentralized.graph import app
        logger.info("🚀 Loaded Variant: DECENTRALIZED (Variant B)")
    
    logger.info(f"--- Starting {variant.upper()} Orchestration ---")

    initial_state = {
        "messages": [HumanMessage(content=user_intent)],
        "intent": user_intent,
        "validation_failures": 0,
        "current_agent": "supervisor" if variant == "hierarchical" else "analysis"  # Start with analysis agent for decentralized
    }

    # 3. Execution Loop (Stream events)
    try:
        for event in app.stream(initial_state):
            for node_name, value in event.items():
                
                if node_name in ["generalist_agent", "analysis", "manifest", "validation", 
                                "supervisor", "inspector", "operator", "architect", "troubleshooter"]:
                    last_msg = value['messages'][-1] if value.get('messages') else None
                    if last_msg:
                        # Show agent name based on variant
                        agent_label = {
                            "generalist_agent": "AGENT",
                            "analysis": "ANALYSIS AGENT",
                            "manifest": "MANIFEST GENERATOR",
                            "validation": "VALIDATION AGENT",
                            "supervisor": "SUPERVISOR",
                            "inspector": "INSPECTOR",
                            "operator": "OPERATOR",
                            "architect": "ARCHITECT",
                            "troubleshooter": "TROUBLESHOOTER"
                        }.get(node_name, node_name.upper())
                        
                        print(f"\n🤖 [{agent_label}]: {last_msg.content}")
                        if hasattr(last_msg, 'tool_calls') and last_msg.tool_calls:
                            print(f"   [PLAN]: Calling Tool -> {last_msg.tool_calls[0]['name']}")
                
                elif node_name == "tools":
                    last_msg = value['messages'][-1] if value.get('messages') else None
                    if last_msg:
                        print(f"🔧 [TOOL RESULT]: {last_msg.content[:200]}...")

        print(f"\n--- {variant.upper()} Orchestration Complete ---")
    except Exception as e:
        logger.error(f"System Crash: {e}")


def run_system() -> None:
    dotenv.load_dotenv()
    
    # Get default variant from environment or use 'decentralized'
    default_variant = os.getenv("ARCH_VARIANT", "decentralized")
    
    parser = argparse.ArgumentParser(description="IBN Agent - Multi-Architecture System")
    parser.add_argument("--intent", type=str, help="Directly provide the user intent")
    parser.add_argument("--scenario", type=str, help="ID of the scenario to run (from scenarios.json)")
    parser.add_argument("--list", action="store_true", help="List available scenarios")
    parser.add_argument("--variant", type=str, choices=["monolith", "decentralized", "hierarchical"], 
                        default=default_variant, help="Architecture variant to use (default: from ARCH_VARIANT env or 'decentralized')")
    
    args = parser.parse_args()
    scenarios = load_scenarios()
    
    user_intent = get_user_intent(args, scenarios)
    if user_intent:
        run_agent(user_intent, args.variant)


if __name__ == "__main__":
    run_system()