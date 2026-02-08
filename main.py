import argparse
import json
from typing import Any
from langchain_core.messages import HumanMessage
from ibn_monolitic.variants.monolith.graph import app
from ibn_monolitic.common.config import logger
import dotenv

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


def run_agent(user_intent: str) -> None:
    """Run the agent with the given user intent."""
    logger.info(f"--- Starting Monolithic Orchestration for Intent: {user_intent} ---")

    # 2. Initial State Construction
    system_prompt = (
        f"Act as a Kubernetes Expert. Your goal is to fulfill this intent: '{user_intent}'.\n"
        "Protocol:\n"
        "1. Check Context: Use 'get_cluster_context' to see what exists.\n"
        "2. Draft & Validate: Create YAML, then IMMEDIATELY run 'deterministic_validation_gate'.\n"
        "3. Self-Heal: If validation fails, read the error and try again.\n"
        "4. Execute: Only apply if validation passes."
    )

    initial_state = {
        "messages": [HumanMessage(content=system_prompt)],
        "intent": user_intent,
        "validation_failures": 0
    }

    # 3. Execution Loop (Stream events)
    try:
        for event in app.stream(initial_state):
            for node_name, value in event.items():
                
                if node_name == "generalist_agent":
                    last_msg = value['messages'][0]
                    print(f"\n🤖 [AGENT]: {last_msg.content}")
                    if last_msg.tool_calls:
                        print(f"   [PLAN]: Calling Tool -> {last_msg.tool_calls[0]['name']}")
                
                elif node_name == "tools":
                    last_msg = value['messages'][0]
                    print(f"🔧 [TOOL RESULT]: {last_msg.content[:200]}...") # Truncate long outputs for display

        print("\n--- Orchestration Complete ---")

    except Exception as e:
        logger.error(f"System Crash: {e}")


def run_system() -> None:
    dotenv.load_dotenv()
    
    parser = argparse.ArgumentParser(description="IBN Monolithic Agent")
    parser.add_argument("--intent", type=str, help="Directly provide the user intent")
    parser.add_argument("--scenario", type=str, help="ID of the scenario to run (from scenarios.json)")
    parser.add_argument("--list", action="store_true", help="List available scenarios")
    
    args = parser.parse_args()
    scenarios = load_scenarios()
    
    user_intent = get_user_intent(args, scenarios)
    if user_intent:
        run_agent(user_intent)


if __name__ == "__main__":
    run_system()