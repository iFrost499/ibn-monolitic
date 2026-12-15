import argparse
import json
import os
import platform
import subprocess
import time
from datetime import datetime
from typing import Any, TypedDict
from pathlib import Path

import dotenv
import pandas as pd
from langchain_community.callbacks import get_openai_callback
from langchain_core.messages import HumanMessage
import yaml

from ibn_monolitic.main import Scenario, load_scenarios 
from ibn_monolitic.common.classes import SemanticIntent
from ibn_monolitic.common.config import logger
from ibn_monolitic.services.translator import translate_intent_to_ontology

# System namespaces that MUST NOT be deleted on EKS
PROTECTED_NAMESPACES = {
    "default",
    "kube-system",
    "kube-public",
    "kube-node-lease",
    "eks-system",
    "gatekeeper-system",
    "amazon-cloudwatch",
}

# ---------------------------------------------------------------------------
# POMOCNICZE FUNKCJE KUBECTL I KONTROLI ŚRODOWISKA
# ---------------------------------------------------------------------------
def run_kubectl(command: str) -> str:
    """Wykonuje polecenie kubectl w powłoce i zwraca wynik tekstowy."""
    try:
        result = subprocess.run(command, shell=True, check=True, capture_output=True, text=True)
        return result.stdout.strip()
    except subprocess.CalledProcessError as e:
        return f"ERROR: {e.stderr.strip()}"

def cleanup_cluster_environment() -> None:
    """
    Performs a full sweep cleanup of the EKS cluster.
    1. Deletes all user/LLM created namespaces (excluding EKS core system namespaces).
    2. Purges all workloads, policies, services, ingress, and custom objects in the default namespace.
    """



    logger.info("🧹 Performing full EKS cluster sweep and cleanup...")

    # 1. Fetch all active namespaces
    ns_output = run_kubectl("kubectl get namespaces -o jsonpath='{.items[*].metadata.name}'")
    if not ns_output.startswith("ERROR") and ns_output:
        all_namespaces = ns_output.split()
        
        # Identify custom namespaces created by the LLM or previous tests
        custom_namespaces = [ns for ns in all_namespaces if ns not in PROTECTED_NAMESPACES]
        
        if custom_namespaces:
            logger.info("Deleting custom namespaces created by LLM: %s", ", ".join(custom_namespaces))
            ns_list_str = " ".join(custom_namespaces)
            run_kubectl(f"kubectl delete ns {ns_list_str} --ignore-not-found --timeout=60s")

    # 2. Complete purge of all user resources in the 'default' namespace
    logger.info("Purging all resources in 'default' namespace...")
    run_kubectl(
        "kubectl delete deployments,statefulsets,daemonsets,replicasets,pods,services,ingresses,"
        "networkpolicies,configmaps,secrets,persistentvolumeclaims "
        "--all -n default --ignore-not-found --timeout=60s"
    )

    # 3. Wait for pod termination / resource release
    time.sleep(5)

def evaluate_cluster_health() -> dict[str, Any]:
    """Sprawdza stan klastra Kubernetes po zakończeniu orkiestracji agenta."""
    try:
        pods_json = run_kubectl("kubectl get pods -A -o json")
        if not pods_json or pods_json.startswith("ERROR"):
            return {"total_pods": 0, "running_pods": 0, "cluster_healthy": False}

        data = json.loads(pods_json)
        # Filtrujemy tylko podsy aplikacji (pomijając systemowe kube-system)
        app_pods = [
            p for p in data.get("items", [])
            if p["metadata"].get("namespace") not in ["kube-system", "gatekeeper-system"]
        ]

        total_pods = len(app_pods)
        running_pods = sum(1 for p in app_pods if p.get("status", {}).get("phase") == "Running")
        
        return {
            "total_pods": total_pods,
            "running_pods": running_pods,
            "cluster_healthy": (running_pods == total_pods and total_pods > 0)
        }
    except Exception as exc:
        logger.error("Błąd podczas ewaluacji klastra: %s", exc)
        return {"total_pods": 0, "running_pods": 0, "cluster_healthy": False}


# ---------------------------------------------------------------------------
# FUNKCJA WYKONANIA POJEDYNCZEJ PRÓBY BENCHMARKOWEJ
# ---------------------------------------------------------------------------
class Record(TypedDict):
    scenario_id: str
    level: str
    variant: str
    trial: int
    latency_seconds: float
    prompt_tokens: int
    completion_tokens: int
    total_tokens: int
    total_cost_usd: float
    agent_status: str
    total_pods: int
    running_pods: int
    cluster_healthy: bool
    timestamp: str
    exported_yaml_count: int
    state_export_dir: str
Records = list[Record]

def execute_single_trial(
    scenario: Scenario,
    variant: str,
    trial_num: int,
    base_export_dir: Path
) -> Record:
    """Uruchamia wybraną wersję wariantu agenta dla wskazanego scenariusza i zbiera metryki."""
    scenario_id = scenario["id"]
    scenario_level = scenario.get("level", "N/A")
    raw_intent = scenario["intent"]

    # 1. Tłumaczenie intencji na ontologię semantyczną
    semantic_intent: SemanticIntent | None = None
    try:
        semantic_intent = translate_intent_to_ontology(raw_intent)
    except Exception as exc:
        logger.error("Error during semantic translation: %s", exc)

    # 2. Wybór wariantu grafu LangGraph
    if variant == "monolith":
        from ibn_monolitic.variants.monolith.graph import app
    elif variant == "hierarchical":
        from ibn_monolitic.variants.hierarchical.graph import app
    else:
        from ibn_monolitic.variants.decentralized.graph import app

    effective_intent = semantic_intent.normalized_intent if semantic_intent else raw_intent
    initial_state = {
        "messages": [HumanMessage(content=effective_intent)],
        "intent": effective_intent,
        "semantic_intent": semantic_intent.model_dump(mode="python") if semantic_intent else None,
        "validation_failures": 0,
        "current_agent": "supervisor" if variant == "hierarchical" else "analysis",
    }

    start_time = time.time()
    execution_status = "SUCCESS"
    
    # Przechwytywanie tokenów i kosztów z OpenAI za pomocą Callback Handlera LangChain
    with get_openai_callback() as cb:
        try:
            # Uruchomienie pętli orkiestracji
            for event in app.stream(initial_state, config={"recursion_limit": 125}):
                pass  # W trakcie benchmarku pomijamy wypisywanie logów terminala
        except Exception as exc:
            execution_status = f"CRASH: {str(exc)}"
            logger.error("Execution failure on trial %d: %s", trial_num, exc)

    elapsed_time = round(time.time() - start_time, 2)
    
    # 3. Ewaluacja zasobów w klastrze Kubernetes po wykonaniu
    time.sleep(3) # Czas na ustabilizowanie się stanu podów
    cluster_metrics = evaluate_cluster_health()

    trial_export_dir = base_export_dir / f"{scenario_id}" / f"trial_{trial_num}"
    saved_yaml_paths = save_cluster_state_yamls(trial_export_dir)
    return {
        "scenario_id": scenario_id,
        "level": scenario_level,
        "variant": variant,
        "trial": trial_num,
        "latency_seconds": elapsed_time,
        "prompt_tokens": cb.prompt_tokens,
        "completion_tokens": cb.completion_tokens,
        "total_tokens": cb.total_tokens,
        "total_cost_usd": cb.total_cost,
        "agent_status": execution_status,
        "total_pods": cluster_metrics["total_pods"],
        "running_pods": cluster_metrics["running_pods"],
        "cluster_healthy": cluster_metrics["cluster_healthy"],
        "timestamp": datetime.now().isoformat(),
        "exported_yaml_count": len(saved_yaml_paths),
        "state_export_dir": str(trial_export_dir.resolve()),
    }
def save_cluster_state_yamls(run_dir: Path) -> list[str]:
    """
    Retrieves full Kubernetes cluster state and saves resources as YAMLs,
    grouped by namespace under the specified run directory.
    """
    saved_files = []

    # Get all active namespaces
    ns_output = run_kubectl("kubectl get namespaces -o jsonpath='{.items[*].metadata.name}'")
    if ns_output.startswith("ERROR") or not ns_output:
        logger.error("Failed to fetch namespaces for state export.")
        return saved_files

    namespaces = [ns for ns in ns_output.split() if ns not in PROTECTED_NAMESPACES or ns == "default"]

    for ns in namespaces:
        ns_dir = run_dir / ns
        ns_dir.mkdir(parents=True, exist_ok=True)

        # Standard core resource types guaranteed across all K8s versions
        core_resources = "all,networkpolicies,ingresses,configmaps,secrets,persistentvolumeclaims"
        yaml_dump = run_kubectl(f"kubectl get {core_resources} -n {ns} -o yaml")

        # Fallback check: if the output is non-empty and contains valid YAML items
        if yaml_dump and not yaml_dump.startswith("ERROR"):
            file_path = ns_dir / "cluster_state.yaml"
            with open(file_path, "w", encoding="utf-8") as f:
                f.write(yaml_dump)
            saved_files.append(str(file_path))
        else:
            # Secondary fallback: capture pods, services, and deployments directly
            fallback_dump = run_kubectl(f"kubectl get pods,svc,deployments,rs,sts -n {ns} -o yaml")
            if fallback_dump and not fallback_dump.startswith("ERROR"):
                file_path = ns_dir / "cluster_state.yaml"
                with open(file_path, "w", encoding="utf-8") as f:
                    f.write(fallback_dump)
                saved_files.append(str(file_path))

    return saved_files


def create_meta_yaml(
    run_dir: Path,
    variant: str,
    trials: int,
    scenarios: list[dict[str, Any]],
    output_csv: str
) -> Path:
    """
    Creates a meta.yaml file in the root of the run directory with
    all operational and environment metadata.
    """
    meta_data = {
        "benchmark_run": {
            "timestamp": datetime.now().isoformat(),
            "architecture_variant": variant,
            "trials_per_scenario": trials,
            "total_scenarios_evaluated": len(scenarios),
            "output_metrics_csv": output_csv,
            "scenarios_evaluated": [
                {
                    "id": sc["id"],
                    "level": sc.get("level", "N/A"),
                    "description": sc.get("description", "N/A")
                }
                for sc in scenarios
            ]
        },
        "system_environment": {
            "os": platform.system(),
            "os_release": platform.release(),
            "python_version": platform.python_version(),
            "kubernetes_context": run_kubectl("kubectl config current-context"),
            "cluster_nodes": run_kubectl("kubectl get nodes -o jsonpath='{.items[*].metadata.name}'")
        }
    }   

    meta_file_path = run_dir / "meta.yaml"
    with open(meta_file_path, "w", encoding="utf-8") as f:
        yaml.dump(meta_data, f, default_flow_style=False, sort_keys=False)

    return meta_file_path
    
# ---------------------------------------------------------------------------
# GŁÓWNA PĘTLA BENCHMARKU
# ---------------------------------------------------------------------------
def main() -> None:
    dotenv.load_dotenv()
    default_variant = os.getenv("ARCH_VARIANT", "decentralized")

    parser = argparse.ArgumentParser(description="Automated Quantitative Benchmark Runner for IBN Agent")
    parser.add_argument("--trials", type=int, default=10, help="Number of trials per scenario ")
    parser.add_argument("--scenario", type=str, help="Specific scenario ID to run. If omitted, runs ALL scenarios.")
    parser.add_argument(
        "--variant",
        type=str,
        choices=["monolith", "decentralized", "hierarchical"],
        default=default_variant,
        help="Architecture variant to benchmark",
    )
    parser.add_argument("--output", type=str, default=f"benchmark_metrics_{int(time.time())}.csv", help="Metrics CSV filename")
    parser.add_argument("--export-dir", type=str, default="benchmark_runs", help="Base directory to dump K8s state YAMLs")

    args = parser.parse_args()

    # Wczytanie scenariuszy z scenarios.json
    scenarios = load_scenarios()

    # Filtrowanie scenariuszy jeśli podano konkretny --scenario
    if args.scenario:
        scenarios = [s for s in scenarios if s["id"] == args.scenario]
        if not scenarios:
            logger.error("Scenario '%s' not found in scenarios.json.", args.scenario)
            return

    base_export_path = Path(args.export_dir) / f"run_{datetime.now().strftime('%Y%m%d_%H%M%S')}"
    base_export_path.mkdir(parents=True, exist_ok=True)

    # Generate meta.yaml at the root of the run folder
    meta_file = create_meta_yaml(
        run_dir=base_export_path,
        variant=args.variant,
        trials=args.trials,
        scenarios=scenarios,
        output_csv=args.output
    )

    print("=" * 72)
    print(f"🚀 STARTING BENCHMARK EXECUTION & STATE DUMP PIPELINE")
    print(f"• Variant: {args.variant.upper()}")
    print(f"• Trials per Scenario: {args.trials}")
    print(f"• Total Scenarios: {len(scenarios)}")
    print(f"• K8s State Dmp Directory: {base_export_path.resolve()}")
    print(f"• Metadata Config: {meta_file.name}")
    print("=" * 72 + "\n")
    results: Records = []

    for idx, sc in enumerate(scenarios, 1):
        sc_id = sc["id"]
        sc_level = sc.get("level", "N/A")
        print(f"\n[Scenario {idx}/{len(scenarios)}] Running ID: {sc_id} ({sc_level})")

        for trial in range(1, args.trials + 1):
            print(f"  └─ Trial {trial}/{args.trials}...", end="", flush=True)
            
            # Czyszczenie klastra przed każdą próbą
            cleanup_cluster_environment()
            
            # Uruchomienie próby
            record = execute_single_trial(sc, variant=args.variant, trial_num=trial, base_export_dir=base_export_path)
            results.append(record)

            status_symbol = "✅" if record["cluster_healthy"] else "⚠️"
            print(f" {status_symbol} Completed in {record['latency_seconds']}s | Tokens: {record['total_tokens']} | Cost: ${record['total_cost_usd']:.4f} | Pods: {record['running_pods']}/{record['total_pods']}")

    # Zapis wyników do pliku CSV
    df = pd.DataFrame(results)
    output_filename = f"benchmark_results_{args.variant}_{int(time.time())}.csv" or args.output
    df.to_csv(output_filename, index=False)
    
    print("\n" + "=" * 72)
    print(f"✅ BENCHMARK COMPLETE!")
    print(f"📊 Quantitative CSV Metrics: {output_filename}")
    print(f"📄 Run Metadata: {meta_file.resolve()}")
    print(f"📁 Exported Kubernetes YAMLs: {base_export_path.resolve()}")
    print("=" * 72)


if __name__ == "__main__":
    main()