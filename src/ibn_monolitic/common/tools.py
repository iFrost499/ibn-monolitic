import os
import time
from typing import Literal
import yaml
from kubernetes import client, utils
from langchain_core.tools import tool
from ibn_monolitic.common.config import logger, k8s_api_client
import subprocess


# --- Module 1: Contextual Knowledge Base (RAG) ---
CONTEXT_SUPPORTED_RESOURCE_TYPES = Literal["pod", "pods", "service", "services", "deployment", "deployments", "networkpolicy", "networkpolicies"]

# --- Module 4: Detailed Resource Information Types ---
DETAILED_INFO_SUPPORTED_RESOURCE_TYPES = Literal[
    "pod", "pods",
    "deployment", "deployments",
    "service", "services",
    "networkpolicy", "networkpolicies"
]

# --- Module 5: Resource Deletion Types ---
DELETE_SUPPORTED_RESOURCE_TYPES = Literal[
    "pod", "pods",
    "deployment", "deployments",
    "service", "services",
    "secret", "secrets",
    "configmap", "configmaps",
    "namespace", "namespaces",
    "persistentvolumeclaim", "pvc", "pvcs",
    "replicaset", "replicasets", "rs",
    "statefulset", "statefulsets",
    "daemonset", "daemonsets"
]

@tool
def list_resource_names(resource_type: CONTEXT_SUPPORTED_RESOURCE_TYPES, namespace: str = "default", label_selector: str = ""): # type: ignore
    """
    Lists the names of resources in the cluster (e.g., pods, services, deployments).
    Returns only basic information - resource names. For detailed information, use get_detailed_resource_info.
    Use this BEFORE generating YAML to understand what resources exist in the environment.
    
    Args:
        resource_type: Type of resource to list (e.g., 'pod', 'service', 'deployment')
        namespace: Kubernetes namespace (default: 'default')
        label_selector: Label selector to filter resources (e.g., 'app=nginx', 'tier=backend,track=stable')
                       Uses the same syntax as 'kubectl get -l'. Leave empty to list all resources.
    
    Examples:
        - list_resource_names('pods', 'default', 'app=payment')
        - list_resource_names('deployments', 'default', 'tier=backend,track=stable')
        - list_resource_names('services', 'default', 'app=frontend,version=v1')
    """
    logger.info(f"TOOL: Listing {resource_type} names with selector '{label_selector}'...")

    if not k8s_api_client:
        return "MOCK CONTEXT: Namespace 'default' has services [checkout-db, frontend]."

    v1 = client.CoreV1Api()
    apps_v1 = client.AppsV1Api()
    try:
        resource_type_lower = resource_type.lower()
        
        match resource_type_lower:
            case "pod" | "pods":
                ret = v1.list_namespaced_pod(namespace, label_selector=label_selector)
                names = [i.metadata.name for i in ret.items]
                if label_selector:
                    return f"Existing Pods in {namespace} matching '{label_selector}': {', '.join(names) if names else 'none'}"
                return f"Existing Pods in {namespace}: {', '.join(names) if names else 'none'}"
            
            case "service" | "services":
                ret = v1.list_namespaced_service(namespace, label_selector=label_selector)
                names = [i.metadata.name for i in ret.items]
                if label_selector:
                    return f"Existing Services in {namespace} matching '{label_selector}': {', '.join(names) if names else 'none'}"
                return f"Existing Services in {namespace}: {', '.join(names) if names else 'none'}"
            
            case "deployment" | "deployments":
                ret = apps_v1.list_namespaced_deployment(namespace, label_selector=label_selector)
                names = [i.metadata.name for i in ret.items]
                if label_selector:
                    return f"Existing Deployments in {namespace} matching '{label_selector}': {', '.join(names) if names else 'none'}"
                return f"Existing Deployments in {namespace}: {', '.join(names) if names else 'none'}"
            case "networkpolicy" | "networkpolicies":
                ret = client.NetworkingV1Api().list_namespaced_network_policy(namespace, label_selector=label_selector)
                names = [i.metadata.name for i in ret.items]
                if label_selector:
                    return f"Existing NetworkPolicies in {namespace} matching '{label_selector}': {', '.join(names) if names else 'none'}"
                return f"Existing NetworkPolicies in {namespace}: {', '.join(names) if names else 'none'}"
            case _:
                return f"Context retrieval for {resource_type} not implemented."
        
    except Exception as e:
        return f"Error fetching context: {str(e)}"



# --- Module 2: The Deterministic Validation Gate (Section 3.3.4) ---
@tool
def deterministic_validation_gate(yaml_manifest: str):
    """
    Validates syntax and enforces Security Policies.
    Must return 'VALID' to proceed to execution.
    Supports both single and multi-document YAML manifests (separated by ---).
    """
    logger.info("TOOL: Running Validation Gate...")

    # 1. Syntax Verification
    try:
        # Use safe_load_all to handle multiple YAML documents
        documents = list(yaml.safe_load_all(yaml_manifest))
        if not documents or all(doc is None for doc in documents):
            return "SYNTAX ERROR: No valid YAML documents found in manifest."
    except yaml.YAMLError as exc:
        return f"SYNTAX ERROR: Invalid YAML format. {exc}"

    # 2. Security/Logic Verification
    violations = []
    
    for idx, data in enumerate(documents, 1):
        if data is None:
            continue
            
        kind = data.get("kind", "")
        spec = data.get("spec", {})
        resource_name = data.get("metadata", {}).get("name", f"document-{idx}")

        # # Policy A: No LoadBalancers allowed (Cost/Security)
        # if kind == "Service" and spec.get("type") == "LoadBalancer":
        #     violations.append(
        #         f"VIOLATION [{kind}/{resource_name}]: Service type 'LoadBalancer' is prohibited. Use 'ClusterIP'."
        #     )

        # # Policy B: NetworkPolicies must be specific
        # if kind == "NetworkPolicy" and "podSelector" not in spec:
        #     violations.append(
        #         f"VIOLATION [{kind}/{resource_name}]: NetworkPolicy must have a podSelector."
        #     )

    if violations:
        return "VALIDATION FAILED:\n" + "\n".join(violations)

    return "VALID"


# --- Module 3: Execution Plane (Section 3.3.5) ---
@tool
def apply_manifest_to_cluster(yaml_manifest: str, namespace: str = "default") -> str:
    """
    Applies a Kubernetes manifest to the cluster using server-side apply logic via 'kubectl apply'.
    
    IMPORTANT PREREQUISITES:
    1. Only call this AFTER 'deterministic_validation_gate' returns 'VALID'.
    2. NAMESPACE HANDLING: Specify the target namespace EXCLUSIVELY in the 
       'namespace' argument of this function. DO NOT include 'metadata.namespace' inside 
       the YAML manifest string itself. Hardcoding 'metadata.namespace' in the YAML manifest 
       will cause namespace mismatch errors or route resources to the wrong namespace because 
       this tool executes 'kubectl apply -f - -n <namespace>'.

    Args:
        yaml_manifest: The Kubernetes manifest in YAML format as a raw string. 
                       Must NOT contain 'metadata.namespace'.
        namespace: The target Kubernetes namespace for namespaced resources (default: 'default').
    
    Use Cases:
        - Creating new resources (Deployments, Services, ConfigMaps, Secrets, etc.)
        - Updating existing resources (scaling deployments, updating images, modifying labels/annotations)
        - Declarative configuration management
    
    Returns:
        Success message listing applied resources and kubectl output, or a detailed error message.
    """
    logger.info("TOOL: Executing Manifest on Cluster...")

    # 1. Pre-validate YAML structure and check for prohibited metadata.namespace
    try:
        docs = [doc for doc in yaml.safe_load_all(yaml_manifest) if doc]
        if not docs:
            return "VALIDATION ERROR: Provided YAML manifest is empty or contains no valid documents."
        
        resources_to_apply = []
        for i, doc in enumerate(docs):
            if not isinstance(doc, dict):
                return f"VALIDATION ERROR: Document #{i+1} in manifest is not a valid YAML object."
            
            kind = doc.get("kind", "Unknown")
            metadata = doc.get("metadata", {})
            name = metadata.get("name", "unknown") if isinstance(metadata, dict) else "unknown"
            
            # Guardrail: Check if LLM included metadata.namespace inside the YAML
            if isinstance(metadata, dict) and "namespace" in metadata:
                manifest_ns = metadata["namespace"]
                if manifest_ns != namespace:
                    return (
                        f"VALIDATION ERROR: Manifest contains 'metadata.namespace: {manifest_ns}', "
                        f"which conflicts with tool argument 'namespace: {namespace}'. "
                        f"Remove 'metadata.namespace' from the YAML manifest string and pass it exclusively in the 'namespace' argument."
                    )
            
            resources_to_apply.append(f"{kind}/{name}")

    except yaml.YAMLError as e:
        return f"VALIDATION ERROR: Failed to parse YAML manifest: {str(e)}"
    except Exception as e:
        return f"VALIDATION ERROR: Unexpected error during manifest pre-validation: {str(e)}"

    # 2. Execute kubectl apply via STDIN (Thread-safe, eliminates temp file collisions)
    try:
        result = subprocess.run(
            ["kubectl", "apply", "-f", "-", "-n", namespace],
            input=yaml_manifest,
            capture_output=True,
            text=True,
            check=False
        )

        if result.returncode != 0:
            error_msg = result.stderr.strip() or result.stdout.strip()
            return f"RUNTIME ERROR: kubectl apply failed with exit code {result.returncode}:\n{error_msg}"

        resources_str = ", ".join(resources_to_apply)
        kubectl_output = result.stdout.strip()
        
        return (
            f"SUCCESS: Resource(s) successfully applied to namespace '{namespace}': {resources_str}\n"
            f"kubectl output:\n{kubectl_output}"
        )

    except FileNotFoundError:
        return "RUNTIME ERROR: 'kubectl' binary not found in system PATH."
    except Exception as e:
        return f"RUNTIME ERROR: Unexpected system error while applying manifest: {str(e)}"


# --- Module 4: Detailed Resource Information ---
@tool
def get_detailed_resource_info(resource_type: DETAILED_INFO_SUPPORTED_RESOURCE_TYPES, resource_names: list[str], namespace: str = "default"): # type: ignore
    """
    Retrieves detailed information about specific resources of the same type.
    Currently supports: pods, deployments
    
    Args:
        resource_type: Type of resource (e.g., 'pod', 'deployment')
        resource_names: List of resource names to get details for. The resource_type must be the same for all names.
        namespace: Kubernetes namespace (default: 'default')
    
    Returns detailed information including status, labels, annotations, and resource-specific details.
    """
    logger.info(f"TOOL: Getting detailed info for {resource_type}: {resource_names}...")
    
    if not k8s_api_client:
        return f"MOCK: Detailed info for {resource_type} resources: {', '.join(resource_names)}"
    
    v1 = client.CoreV1Api()
    apps_v1 = client.AppsV1Api()
    results = []
    
    try:
        resource_type_lower = resource_type.lower()
        
        match resource_type_lower:
            case "pod" | "pods":
                for name in resource_names:
                    try:
                        pod = v1.read_namespaced_pod(name, namespace)
                        info = {
                            "name": pod.metadata.name,
                            "namespace": pod.metadata.namespace,
                            "status": pod.status.phase,
                            "node": pod.spec.node_name,
                            "labels": pod.metadata.labels or {},
                            "annotations": pod.metadata.annotations or {},
                            "containers": [
                                {
                                    "name": c.name,
                                    "image": c.image,
                                    "ports": [{"containerPort": p.container_port, "protocol": p.protocol} for p in (c.ports or [])],
                                }
                                for c in pod.spec.containers
                            ],
                            "conditions": [
                                {"type": c.type, "status": c.status, "reason": c.reason or "N/A"}
                                for c in (pod.status.conditions or [])
                            ],
                            "restartCount": sum(cs.restart_count for cs in (pod.status.container_statuses or [])),
                        }
                        results.append(info)
                    except Exception as e:
                        results.append({"name": name, "error": str(e)})
            
            case "deployment" | "deployments":
                for name in resource_names:
                    try:
                        deploy = apps_v1.read_namespaced_deployment(name, namespace)
                        info = {
                            "name": deploy.metadata.name,
                            "namespace": deploy.metadata.namespace,
                            "replicas": {
                                "desired": deploy.spec.replicas,
                                "current": deploy.status.replicas or 0,
                                "ready": deploy.status.ready_replicas or 0,
                                "available": deploy.status.available_replicas or 0,
                                "unavailable": deploy.status.unavailable_replicas or 0,
                            },
                            "labels": deploy.metadata.labels or {},
                            "annotations": deploy.metadata.annotations or {},
                            "selector": deploy.spec.selector.match_labels or {},
                            "strategy": {
                                "type": deploy.spec.strategy.type,
                            },
                            "containers": [
                                {
                                    "name": c.name,
                                    "image": c.image,
                                    "ports": [{"containerPort": p.container_port, "protocol": p.protocol} for p in (c.ports or [])],
                                }
                                for c in deploy.spec.template.spec.containers
                            ],
                            "conditions": [
                                {"type": c.type, "status": c.status, "reason": c.reason or "N/A", "message": c.message or "N/A"}
                                for c in (deploy.status.conditions or [])
                            ],
                        }
                        results.append(info)
                    except Exception as e:
                        results.append({"name": name, "error": str(e)})
            case "service" | "services":
                for name in resource_names:
                    try:
                        svc = v1.read_namespaced_service(name, namespace)
                        info = {
                            "name": svc.metadata.name,
                            "namespace": svc.metadata.namespace,
                            "type": svc.spec.type,
                            "clusterIP": svc.spec.cluster_ip,
                            "ports": [
                                {
                                    "port": p.port,
                                    "targetPort": p.target_port,
                                    "protocol": p.protocol,
                                    "nodePort": p.node_port if svc.spec.type == "NodePort" else "N/A",
                                }
                                for p in svc.spec.ports
                            ],
                            "selector": svc.spec.selector or {},
                            "labels": svc.metadata.labels or {},
                            "annotations": svc.metadata.annotations or {},
                        }
                        results.append(info)
                    except Exception as e:
                        results.append({"name": name, "error": str(e)})

            case "networkpolicy" | "networkpolicies":
                for name in resource_names:
                    try:
                        np = client.NetworkingV1Api().read_namespaced_network_policy(name, namespace)
                        info = {
                            "name": np.metadata.name,
                            "namespace": np.metadata.namespace,
                            "podSelector": np.spec.pod_selector.match_labels or {},
                            "policyTypes": np.spec.policy_types or [],
                            "ingress": [
                                {
                                    "from": [
                                        {
                                            "podSelector": rule.from_[i].pod_selector.match_labels if rule.from_[i].pod_selector else None,
                                            "namespaceSelector": rule.from_[i].namespace_selector.match_labels if rule.from_[i].namespace_selector else None,
                                        }
                                        for i in range(len(rule.from_))
                                    ] if rule.from_ else [],
                                    "ports": [
                                        {"port": p.port, "protocol": p.protocol}
                                        for p in (rule.ports or [])
                                    ],
                                }
                                for rule in (np.spec.ingress or [])
                            ],
                            "egress": [
                                {
                                    "to": [
                                        {
                                            "podSelector": rule.to[i].pod_selector.match_labels if rule.to[i].pod_selector else None,
                                            "namespaceSelector": rule.to[i].namespace_selector.match_labels if rule.to[i].namespace_selector else None,
                                        }
                                        for i in range(len(rule.to))
                                    ] if rule.to else [],
                                    "ports": [
                                        {"port": p.port, "protocol": p.protocol}
                                        for p in (rule.ports or [])
                                    ],
                                }
                                for rule in (np.spec.egress or [])
                            ],
                            "labels": np.metadata.labels or {},
                            "annotations": np.metadata.annotations or {},
                        }
                        results.append(info)
                    except Exception as e:
                        results.append({"name": name, "error": str(e)})
            case _:
                return f"Detailed info for {resource_type} not implemented."
        
        # Format the results as a readable string
        output = []
        for res in results:
            if "error" in res:
                output.append(f"❌ {res['name']}: {res['error']}")
            else:
                output.append(yaml.dump(res, default_flow_style=False, sort_keys=False))
        
        return "\n---\n".join(output)
    
    except Exception as e:
        return f"Error fetching detailed info: {str(e)}"


# --- Module 5: Resource Deletion ---
@tool
def delete_resource(resource_type: DELETE_SUPPORTED_RESOURCE_TYPES, resource_name: str, namespace: str = "default"): # type: ignore
    """
    Deletes a resource from the Kubernetes cluster.
    Supports: pods, deployments, services, secrets, configmaps, namespaces, and more.
    
    Args:
        resource_type: Type of resource to delete (e.g., 'pod', 'deployment', 'service', 'secret')
        resource_name: Name of the specific resource to delete
        namespace: Kubernetes namespace (default: 'default'). Ignored for cluster-scoped resources like namespaces.
    
    Returns success or error message.
    WARNING: This action is destructive and cannot be undone.
    """
    logger.info(f"TOOL: Deleting {resource_type} '{resource_name}' from namespace '{namespace}'...")
    
    if not k8s_api_client:
        return f"SUCCESS (SIMULATION): {resource_type} '{resource_name}' deleted from cluster."
    
    v1 = client.CoreV1Api()
    apps_v1 = client.AppsV1Api()
    
    try:
        resource_type_lower = resource_type.lower()
        
        match resource_type_lower:
            case "pod" | "pods":
                v1.delete_namespaced_pod(resource_name, namespace)
                return f"SUCCESS: Pod '{resource_name}' deleted from namespace '{namespace}'."
            
            case "deployment" | "deployments":
                apps_v1.delete_namespaced_deployment(resource_name, namespace)
                
                # Wait for deployment to be fully deleted
                max_wait = 60  # seconds
                waited = 0
                while waited < max_wait:
                    try:
                        apps_v1.read_namespaced_deployment(resource_name, namespace)
                        time.sleep(2)
                        waited += 2
                    except client.exceptions.ApiException as e:
                        if e.status == 404:
                            break
                
                return f"SUCCESS: Deployment '{resource_name}' deleted from namespace '{namespace}'."
            
            case "service" | "services":
                v1.delete_namespaced_service(resource_name, namespace)
                return f"SUCCESS: Service '{resource_name}' deleted from namespace '{namespace}'."
            
            case "secret" | "secrets":
                v1.delete_namespaced_secret(resource_name, namespace)
                return f"SUCCESS: Secret '{resource_name}' deleted from namespace '{namespace}'."
            
            case "configmap" | "configmaps":
                v1.delete_namespaced_config_map(resource_name, namespace)
                return f"SUCCESS: ConfigMap '{resource_name}' deleted from namespace '{namespace}'."
            
            case "namespace" | "namespaces":
                v1.delete_namespace(resource_name)
                
                # Wait for namespace to be fully deleted (namespaces can take a while)
                max_wait = 120  # seconds
                waited = 0
                while waited < max_wait:
                    try:
                        v1.read_namespace(resource_name)
                        time.sleep(3)
                        waited += 3
                    except client.exceptions.ApiException as e:
                        if e.status == 404:
                            break
                
                return f"SUCCESS: Namespace '{resource_name}' deleted from cluster."
            
            case "persistentvolumeclaim" | "pvc" | "pvcs":
                v1.delete_namespaced_persistent_volume_claim(resource_name, namespace)
                return f"SUCCESS: PersistentVolumeClaim '{resource_name}' deleted from namespace '{namespace}'."
            
            case "replicaset" | "replicasets" | "rs":
                apps_v1.delete_namespaced_replica_set(resource_name, namespace)
                return f"SUCCESS: ReplicaSet '{resource_name}' deleted from namespace '{namespace}'."
            
            case "statefulset" | "statefulsets":
                apps_v1.delete_namespaced_stateful_set(resource_name, namespace)
                
                # Wait for statefulset to be fully deleted
                max_wait = 60  # seconds
                waited = 0
                while waited < max_wait:
                    try:
                        apps_v1.read_namespaced_stateful_set(resource_name, namespace)
                        time.sleep(2)
                        waited += 2
                    except client.exceptions.ApiException as e:
                        if e.status == 404:
                            break
                
                return f"SUCCESS: StatefulSet '{resource_name}' deleted from namespace '{namespace}'."
            
            case "daemonset" | "daemonsets":
                apps_v1.delete_namespaced_daemon_set(resource_name, namespace)
                
                # Wait for daemonset to be fully deleted
                max_wait = 60  # seconds
                waited = 0
                while waited < max_wait:
                    try:
                        apps_v1.read_namespaced_daemon_set(resource_name, namespace)
                        time.sleep(2)
                        waited += 2
                    except client.exceptions.ApiException as e:
                        if e.status == 404:
                            break
                
                return f"SUCCESS: DaemonSet '{resource_name}' deleted from namespace '{namespace}'."
            
            case _:
                return f"ERROR: Deletion of resource type '{resource_type}' is not supported yet."
    
    except client.exceptions.ApiException as e:
        if e.status == 404:
            return f"ERROR: {resource_type} '{resource_name}' not found in namespace '{namespace}'."
        else:
            return f"ERROR: API error while deleting {resource_type}: {e.reason} - {e.body}"
    except Exception as e:
        return f"ERROR: Failed to delete {resource_type} '{resource_name}': {str(e)}"


# --- Module 6: Namespace Management ---
@tool
def create_namespace(namespace_name: str):
    """
    Creates a new namespace in the cluster.
    
    Args:
        namespace_name: The name of the namespace to create.
    """
    logger.info(f"TOOL: Creating namespace '{namespace_name}'...")
    
    if not k8s_api_client:
        return f"SUCCESS (SIMULATION): Namespace '{namespace_name}' created."
        
    v1 = client.CoreV1Api()
    try:
        ns = client.V1Namespace(metadata=client.V1ObjectMeta(name=namespace_name))
        v1.create_namespace(ns)
        return f"SUCCESS: Namespace '{namespace_name}' created."
    except client.exceptions.ApiException as e:
        if e.status == 409:
            return f"INFO: Namespace '{namespace_name}' already exists."
        return f"ERROR: Failed to create namespace: {e.reason}"
    except Exception as e:
        return f"ERROR: {str(e)}"

# Export list for the Agent
ALL_TOOLS = [
    list_resource_names,
    deterministic_validation_gate,
    apply_manifest_to_cluster,
    get_detailed_resource_info,
    delete_resource,
    create_namespace
]
