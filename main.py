from langchain_core.messages import HumanMessage
from ibn_monolitic.graph import app
from ibn_monolitic.config import logger
import dotenv
def run_system():
    dotenv.load_dotenv()
    # 1. Ingestion Interface (Section 3.1.1)
    user_intent = input("Enter your Intent (e.g., 'Expose checkout-db on port 5432'): ")
    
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

if __name__ == "__main__":
    run_system()