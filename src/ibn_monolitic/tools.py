import os
import yaml
from kubernetes import client, utils
from langchain_core.tools import tool
from ibn_monolitic.config import logger, k8s_api_client


# --- Module 1: Contextual Knowledge Base (RAG) ---
@tool
def get_cluster_context(resource_type: str, namespace: str = "default"):
    """
    Fetches the Dynamic Context of the cluster (e.g., existing pods, services).
    Use this BEFORE generating YAML to understand the environment.
    """
    logger.info(f"TOOL: Retrieving Context for {resource_type}...")

    if not k8s_api_client:
        return "MOCK CONTEXT: Namespace 'default' has services [checkout-db, frontend]."

    v1 = client.CoreV1Api()
    try:
        if resource_type.lower() in ["pod", "pods"]:
            ret = v1.list_namespaced_pod(namespace)
            names = [i.metadata.name for i in ret.items]
            return f"Existing Pods in {namespace}: {', '.join(names)}"
        elif resource_type.lower() in ["service", "services"]:
            ret = v1.list_namespaced_service(namespace)
            names = [i.metadata.name for i in ret.items]
            return f"Existing Services in {namespace}: {', '.join(names)}"
        else:
            return f"Context retrieval for {resource_type} not implemented."
    except Exception as e:
        return f"Error fetching context: {str(e)}"


# --- Module 2: The Deterministic Validation Gate (Section 3.3.4) ---
@tool
def deterministic_validation_gate(yaml_manifest: str):
    """
    Validates syntax and enforces Security Policies.
    Must return 'VALID' to proceed to execution.
    """
    logger.info("TOOL: Running Validation Gate...")

    # 1. Syntax Verification
    try:
        data = yaml.safe_load(yaml_manifest)
    except yaml.YAMLError as exc:
        return f"SYNTAX ERROR: Invalid YAML format. {exc}"

    # 2. Security/Logic Verification
    violations = []
    kind = data.get("kind", "")
    spec = data.get("spec", {})

    # Policy A: No LoadBalancers allowed (Cost/Security)
    if kind == "Service" and spec.get("type") == "LoadBalancer":
        violations.append(
            "VIOLATION: Service type 'LoadBalancer' is prohibited. Use 'ClusterIP'."
        )

    # Policy B: NetworkPolicies must be specific
    if kind == "NetworkPolicy" and "podSelector" not in spec:
        violations.append("VIOLATION: NetworkPolicy must have a podSelector.")

    if violations:
        return "VALIDATION FAILED:\n" + "\n".join(violations)

    return "VALID"


# --- Module 3: Execution Plane (Section 3.3.5) ---
@tool
def apply_manifest_to_cluster(yaml_manifest: str, namespace: str = "default"):
    """
    Applies the VALIDATED manifest to the cluster.
    Only call this AFTER 'deterministic_validation_gate' returns 'VALID'.
    """
    logger.info("TOOL: Executing Manifest on Cluster...")

    if not k8s_api_client:
        return "SUCCESS (SIMULATION): Resource applied to cluster."

    try:
        # Using a temp file is often more reliable for the python-kubernetes utils
        filename = "temp_manifest.yaml"
        with open(filename, "w") as f:
            f.write(yaml_manifest)

        utils.create_from_yaml(k8s_api_client, filename, namespace=namespace)
        os.remove(filename)
        return "SUCCESS: Resource successfully applied to Kubernetes API."
    except Exception as e:
        return f"RUNTIME ERROR: API Server rejected request. {str(e)}"


# Export list for the Agent
ALL_TOOLS = [
    get_cluster_context,
    deterministic_validation_gate,
    apply_manifest_to_cluster,
]
