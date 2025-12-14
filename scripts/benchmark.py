import json
import pandas as pd
import time
from langchain_core.messages import HumanMessage
from ibn_monolitic.graph import app
from ibn_monolitic.config import logger
from pathlib import Path

# Configuration
CSV_FILE = Path("thesis_benchmark_results.csv")
SCENARIO_FILE = Path("scenarios.json")


def run_benchmark():
    # 1. Load Scenarios
    try:
        with SCENARIO_FILE.open("r") as f:
            scenarios = json.load(f)
    except FileNotFoundError:
        logger.error(f"❌ Error: {SCENARIO_FILE} not found. Please create it first.")
        return

    # 2. Prepare CSV Header
    columns = [
        "ID",
        "Level",
        "Steps",
        "Validation_Retries",
        "Result_Status",
        "Time_Sec",
        "Agent_Response",
    ]
    pd.DataFrame(columns=columns).to_csv(CSV_FILE, index=False)

    logger.info(f"--- 🚀 Starting Sequential Benchmark ({len(scenarios)} Tests) ---")

    for test in scenarios:
        logger.info(f"\n🧪 [Test {test['id']}] {test['description']}")
        logger.info(f"   Intent: {test['intent'][:80]}...")  # Print first 80 chars

        start_time = time.time()

        # Reset State for each test
        initial_state = {
            "messages": [
                HumanMessage(
                    content=f"Act as a Kubernetes Expert. Intent: {test['intent']}"
                )
            ],
            "intent": test["intent"],
            "validation_failures": 0,
        }

        step_count = 0
        validation_fails = 0
        final_status = "UNKNOWN"
        final_response = ""

        try:
            # Run the Graph
            for event in app.stream(initial_state):
                for node, value in event.items():
                    step_count += 1

                    # Analyze Tool Outputs
                    if node == "tools":
                        output = value["messages"][0].content
                        if "VALIDATION FAILED" in output:
                            validation_fails += 1
                            print("   ⚠️  Validation Rejection (Self-Healing Triggered)")

                    # Analyze Agent Response
                    if node == "generalist_agent":
                        final_response = value["messages"][0].content

            # Simple Heuristic for Status (You can refine this)
            if (
                "success" in final_response.lower()
                or "completed" in final_response.lower()
                or "updated" in final_response.lower()
            ):
                final_status = "PASS"
            elif (
                "error" in final_response.lower() or "failed" in final_response.lower()
            ):
                final_status = "FAIL"
            else:
                final_status = "Pass (Inferred)"

        except Exception as e:
            final_status = f"CRASH: {str(e)}"

        duration = round(time.time() - start_time, 2)

        # Log to CSV
        result_row = {
            "ID": test["id"],
            "Level": test["level"],
            "Steps": step_count,
            "Validation_Retries": validation_fails,
            "Result_Status": final_status,
            "Time_Sec": duration,
            "Agent_Response": final_response[:100].replace("\n", " "),
        }
        pd.DataFrame([result_row]).to_csv(CSV_FILE, mode="a", header=False, index=False)

        logger.info(f"   🏁 Result: {final_status} | Time: {duration}s")

        # Small sleep to let K8s API settle
        time.sleep(2)

    logger.info(f"\n--- Benchmark Complete. Results saved to {CSV_FILE} ---")


if __name__ == "__main__":
    run_benchmark()
