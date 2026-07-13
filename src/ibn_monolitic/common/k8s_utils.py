"""
Kubernetes utilities for brownfield environment setup.
Contains common functions for managing K8s resources during testing.
"""

from __future__ import annotations

import time
import re
from typing import Callable

import yaml
from kubernetes import client

from ibn_monolitic.common.classes import OntologyConstraint, OntologyEntity, SemanticIntent
from ibn_monolitic.common.config import logger


def wait_for_deletion(
    api_func: Callable, name: str, ns: str, timeout: int = 30
) -> bool:
    """
    Wait for a Kubernetes resource to be fully deleted.
    
    Args:
        api_func: K8s API function to read the resource (e.g., read_namespaced_deployment)
        name: Name of the resource
        ns: Namespace of the resource
        timeout: Maximum time to wait in seconds
        
    Returns:
        bool: True if resource was deleted, False if timeout reached
    """
    start_time = time.time()
    while time.time() - start_time < timeout:
        try:
            api_func(name, ns)
            time.sleep(0.5)
        except client.exceptions.ApiException as e:
            if e.status == 404:
                return True
            raise
    return False


def delete_deployment_if_exists(apps_v1: client.AppsV1Api, name: str, ns: str) -> None:
    """Delete a deployment if it exists, wait for completion."""
    try:
        apps_v1.delete_namespaced_deployment(name, ns)
        logger.info(f"🗑️  Deleted existing Deployment: {name}")
        wait_for_deletion(apps_v1.read_namespaced_deployment, name, ns)
    except client.exceptions.ApiException as e:
        if e.status != 404:
            raise


def delete_pod_if_exists(core_v1: client.CoreV1Api, name: str, ns: str) -> None:
    """Delete a pod if it exists, wait for completion."""
    try:
        core_v1.delete_namespaced_pod(name, ns, grace_period_seconds=0)
        logger.info(f"🗑️  Deleted existing Pod: {name}")
        wait_for_deletion(core_v1.read_namespaced_pod, name, ns)
    except client.exceptions.ApiException as e:
        if e.status != 404:
            raise


def delete_service_if_exists(core_v1: client.CoreV1Api, name: str, ns: str) -> None:
    """Delete a service if it exists, wait for completion."""
    try:
        core_v1.delete_namespaced_service(name, ns)
        logger.info(f"🗑️  Deleted existing Service: {name}")
        wait_for_deletion(core_v1.read_namespaced_service, name, ns)
    except client.exceptions.ApiException as e:
        if e.status != 404:
            raise


def create_deployment(
    apps_v1: client.AppsV1Api,
    name: str,
    image: str,
    labels: dict,
    ns: str = "default",
    replicas: int = 1,
) -> bool:
    """
    Create a Kubernetes deployment with the given specifications.
    
    Args:
        apps_v1: K8s Apps V1 API client
        name: Deployment name
        image: Container image
        labels: Labels to apply to deployment and pods
        ns: Namespace
        replicas: Number of replicas
        
    Returns:
        bool: True if successful, False otherwise
    """
    manifest = {
        "apiVersion": "apps/v1",
        "kind": "Deployment",
        "metadata": {"name": name, "labels": labels},
        "spec": {
            "replicas": replicas,
            "selector": {"matchLabels": labels},
            "template": {
                "metadata": {"labels": labels},
                "spec": {"containers": [{"name": "main", "image": image}]},
            },
        },
    }
    
    try:
        delete_deployment_if_exists(apps_v1, name, ns)
        apps_v1.create_namespaced_deployment(ns, manifest)
        track_info = f" (track={labels['track']})" if 'track' in labels else ""
        logger.info(f"✅ Created Deployment: {name}{track_info}")
        return True
    except client.exceptions.ApiException as e:
        logger.error(f"❌ Failed to create Deployment {name}: {e}")
        return False


def create_pod(
    core_v1: client.CoreV1Api,
    name: str,
    labels: dict,
    ns: str = "default",
    image: str = "busybox",
    command: list = None,
) -> bool:
    """
    Create a Kubernetes pod with the given specifications.
    
    Args:
        core_v1: K8s Core V1 API client
        name: Pod name
        labels: Labels to apply to pod
        ns: Namespace
        image: Container image
        command: Container command
        
    Returns:
        bool: True if successful, False otherwise
    """
    if command is None:
        command = ["sleep", "3600"]
    
    pod = {
        "apiVersion": "v1",
        "kind": "Pod",
        "metadata": {"name": name, "labels": labels},
        "spec": {
            "containers": [
                {"name": "c", "image": image, "command": command}
            ]
        },
    }
    
    try:
        delete_pod_if_exists(core_v1, name, ns)
        core_v1.create_namespaced_pod(ns, pod)
        logger.info(f"✅ Created Distractor Pod: {name}")
        return True
    except client.exceptions.ApiException as e:
        logger.error(f"❌ Failed to create Pod {name}: {e}")
        return False


def create_service(
    core_v1: client.CoreV1Api,
    name: str,
    selector: dict,
    port: int,
    ns: str = "default",
    svc_type: str = "ClusterIP",
) -> bool:
    """
    Create a Kubernetes service with the given specifications.
    
    Args:
        core_v1: K8s Core V1 API client
        name: Service name
        selector: Pod selector labels
        port: Service port
        ns: Namespace
        svc_type: Service type (ClusterIP, NodePort, LoadBalancer)
        
    Returns:
        bool: True if successful, False otherwise
    """
    svc = {
        "apiVersion": "v1",
        "kind": "Service",
        "metadata": {"name": name, "labels": selector},
        "spec": {
            "selector": selector,
            "ports": [{"port": port, "targetPort": port}],
            "type": svc_type,
        },
    }
    
    try:
        delete_service_if_exists(core_v1, name, ns)
        core_v1.create_namespaced_service(ns, svc)
        logger.info(f"✅ Created Service: {name} (type={svc_type})")
        return True
    except client.exceptions.ApiException as e:
        logger.error(f"❌ Failed to create Service {name}: {e}")
        return False


def _to_k8s_name(name: str) -> str:
    """Convert arbitrary name to DNS-1123 compatible Kubernetes resource name."""

    normalized = re.sub(r"[^a-z0-9-]", "-", name.lower())
    normalized = re.sub(r"-+", "-", normalized).strip("-")
    return normalized[:63] or "unnamed"


def _entity_base_name(entity: OntologyEntity, index: int) -> str:
    """Resolve stable base name for an ontology entity."""

    if entity.name:
        return _to_k8s_name(entity.name)
    return f"{entity.entity_type}-{index}"


def _entity_image(entity: OntologyEntity) -> str:
    """Pick a sensible default image per ontology entity type."""

    match entity.entity_type:
        case "database":
            return "postgres:16"
        case "cache":
            return "redis:7"
        case "gateway":
            return "nginx:1.27"
        case "service":
            return "nginx:1.27"
        case _:
            return "busybox:1.36"


def _entity_port(entity: OntologyEntity) -> int:
    """Resolve default container/service port for an entity type."""

    if entity.entity_type == "database":
        return 5432
    if entity.entity_type == "cache":
        return 6379
    return 80


def _build_deployment_manifest(entity: OntologyEntity, index: int, namespace: str) -> dict:
    """Create a Deployment manifest for an ontology entity."""

    base_name = _entity_base_name(entity, index)
    app_label = base_name
    role_label = _to_k8s_name(entity.role) if entity.role else entity.entity_type
    replicas = 1
    if isinstance(entity.attributes.get("replicas"), int):
        replicas = max(1, entity.attributes["replicas"])

    deployment_name = f"{base_name}-dep"
    container_port = _entity_port(entity)

    return {
        "apiVersion": "apps/v1",
        "kind": "Deployment",
        "metadata": {
            "name": deployment_name,
            "namespace": namespace,
            "labels": {
                "app": app_label,
                "entity-type": entity.entity_type,
                "entity-role": role_label,
            },
        },
        "spec": {
            "replicas": replicas,
            "selector": {"matchLabels": {"app": app_label}},
            "template": {
                "metadata": {
                    "labels": {
                        "app": app_label,
                        "entity-type": entity.entity_type,
                        "entity-role": role_label,
                    }
                },
                "spec": {
                    "containers": [
                        {
                            "name": base_name,
                            "image": _entity_image(entity),
                            "ports": [{"containerPort": container_port}],
                        }
                    ]
                },
            },
        },
    }


def _build_service_manifest(entity: OntologyEntity, index: int, namespace: str) -> dict:
    """Create a ClusterIP Service manifest for an ontology entity."""

    base_name = _entity_base_name(entity, index)
    app_label = base_name
    port = _entity_port(entity)
    service_name = f"{base_name}-svc"

    return {
        "apiVersion": "v1",
        "kind": "Service",
        "metadata": {
            "name": service_name,
            "namespace": namespace,
            "labels": {"app": app_label, "entity-type": entity.entity_type},
        },
        "spec": {
            "type": "ClusterIP",
            "selector": {"app": app_label},
            "ports": [{"port": port, "targetPort": port, "protocol": "TCP"}],
        },
    }


def _resolve_constraint_subject_selector(
    constraint: OntologyConstraint,
    entity_index: dict[str, str],
) -> dict:
    """Resolve pod selector for constraint subject with safe fallback."""

    if constraint.subject:
        subject_key = _to_k8s_name(constraint.subject)
        app_name = entity_index.get(subject_key, subject_key)
        return {"matchLabels": {"app": app_name}}
    return {}


def _build_network_policy_from_constraint(
    constraint: OntologyConstraint,
    policy_name: str,
    namespace: str,
    entity_index: dict[str, str],
) -> dict | None:
    """Convert ontology constraints to Kubernetes NetworkPolicy when possible."""

    if constraint.constraint_type not in {"isolation", "port_restriction"}:
        return None

    pod_selector = _resolve_constraint_subject_selector(constraint, entity_index)
    policy: dict = {
        "apiVersion": "networking.k8s.io/v1",
        "kind": "NetworkPolicy",
        "metadata": {"name": policy_name, "namespace": namespace},
        "spec": {
            "podSelector": pod_selector,
            "policyTypes": ["Ingress", "Egress"],
        },
    }

    if constraint.constraint_type == "isolation" and constraint.operator == "DENY_ALL":
        policy["spec"]["ingress"] = []
        policy["spec"]["egress"] = []
        return policy

    if constraint.constraint_type == "port_restriction" and constraint.operator == "ALLOW_ONLY":
        ports: list[int] = []
        if isinstance(constraint.value, int):
            ports = [constraint.value]
        elif isinstance(constraint.value, list):
            ports = [port for port in constraint.value if isinstance(port, int)]

        if ports:
            policy["spec"]["ingress"] = [
                {
                    "ports": [{"protocol": "TCP", "port": port} for port in ports],
                }
            ]
            return policy

    return None


def generate_k8s_yaml(semantic_intent: SemanticIntent, namespace: str = "default") -> str:
    """
    Generate deterministic Kubernetes YAML manifests from SemanticIntent.

    This adapter is intended as a single entry point for the manifest layer.
    It converts ontology entities and selected constraints into multi-document YAML.
    """

    manifests: list[dict] = []
    entity_index: dict[str, str] = {}

    for idx, entity in enumerate(semantic_intent.entities, 1):
        if entity.entity_type == "unknown":
            continue

        base_name = _entity_base_name(entity, idx)
        entity_index[base_name] = base_name
        if entity.name:
            entity_index[_to_k8s_name(entity.name)] = base_name
        for alias in entity.aliases:
            entity_index[_to_k8s_name(alias)] = base_name

        manifests.append(_build_deployment_manifest(entity, idx, namespace))
        manifests.append(_build_service_manifest(entity, idx, namespace))

    for idx, constraint in enumerate(semantic_intent.constraints, 1):
        policy = _build_network_policy_from_constraint(
            constraint=constraint,
            policy_name=f"intent-policy-{idx}",
            namespace=namespace,
            entity_index=entity_index,
        )
        if policy:
            manifests.append(policy)

    if not manifests:
        logger.warning("generate_k8s_yaml produced no manifests for provided semantic intent")
        return ""

    yaml_output = "---\n".join(
        yaml.safe_dump(doc, sort_keys=False, default_flow_style=False) for doc in manifests
    )
    logger.info("Generated %d Kubernetes manifest document(s) from SemanticIntent", len(manifests))
    return yaml_output
