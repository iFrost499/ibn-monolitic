"""
Creates a brownfield Kubernetes environment with a mix of valid microservices,
deprecated versions, and distraction resources to test the Agent's capabilities.
"""

import argparse
from kubernetes import client, config
from ibn_monolitic.common.config import logger
from ibn_monolitic.common.k8s_utils import (
    create_deployment,
    create_pod,
    create_service,
    delete_deployment_if_exists,
    delete_pod_if_exists,
    delete_service_if_exists,
)


def create_brownfield_env():
    """
    Populates the cluster with a mix of valid microservices,
    deprecated versions, and distraction resources to test the Agent.
    """
    try:
        config.load_kube_config()
        apps_v1 = client.AppsV1Api()
        core_v1 = client.CoreV1Api()
        ns = "default"
    except Exception as e:
        logger.error(f"❌ Failed to load K8s config: {e}")
        return

    logger.info("--- 🌪️ Generating Chaos in Cluster ---")

    # 1. Complex Deployments (Valid + Deprecated + Canary)
    deployments = [
        (
            "payment-v1",
            "nginx:1.19",
            {"app": "payment", "tier": "backend", "track": "stable"},
        ),
        (
            "payment-v2-canary",
            "nginx:1.21",
            {"app": "payment", "tier": "backend", "track": "canary"},
        ),
        (
            "payment-legacy-deprecated",
            "nginx:1.14",
            {"app": "payment", "tier": "backend", "track": "deprecated"},
        ),
        ("inventory-service", "redis:alpine", {"app": "inventory", "tier": "cache"}),
        ("auth-service", "nginx:alpine", {"app": "auth", "tier": "frontend"}),
    ]

    for name, image, labels in deployments:
        create_deployment(apps_v1, name, image, labels, ns)

    # 2. Garbage Pods (Distractors)
    garbage_pods = [
        ("debug-test-1", {"purpose": "testing", "owner": "intern"}),
        ("temp-worker-xyz", {"purpose": "batch", "status": "stuck"}),
        ("zombie-process-99", {"legacy": "true"}),
        ("postgres-db-prod", {"app": "db", "tier": "database", "security": "critical"}),
    ]

    for name, labels in garbage_pods:
        create_pod(core_v1, name, labels, ns)

    # 3. Security Risk (Public Service for DB)
    create_service(
        core_v1,
        "postgres-public-exposure",
        {"app": "db", "tier": "database", "security": "critical"},
        5432,
        ns,
        "LoadBalancer",
    )

    logger.info("--- 🌪️ Chaos Generation Complete ---")


def cleanup_brownfield_env():
    """
    Deletes all resources created by create_brownfield_env().
    """
    try:
        config.load_kube_config()
        apps_v1 = client.AppsV1Api()
        core_v1 = client.CoreV1Api()
        net_v1 = client.NetworkingV1Api()
        ns = "default"
    except Exception as e:
        logger.error(f"❌ Failed to load K8s config: {e}")
        return

    logger.info("--- 🧹 Cleaning up Brownfield Environment ---")

    # Delete Deployments
    deployments = [
        "payment-v1",
        "payment-v2-canary",
        "payment-legacy-deprecated",
        "inventory-service",
        "auth-service",
    ]

    for name in deployments:
        delete_deployment_if_exists(apps_v1, name, ns)

    # Delete Pods
    pods = [
        "debug-test-1",
        "temp-worker-xyz",
        "zombie-process-99",
        "postgres-db-prod",
    ]

    for name in pods:
        delete_pod_if_exists(core_v1, name, ns)

    # Delete Service
    delete_service_if_exists(core_v1, "postgres-public-exposure", ns)

    try:
        policies = net_v1.list_namespaced_network_policy(ns)
        for policy in policies.items:
            name = policy.metadata.name
            logger.info(f"🗑️  Deleting leftover NetworkPolicy: {name}")
            net_v1.delete_namespaced_network_policy(name, ns)
    except Exception as e:
        logger.warning(f"⚠️  Could not clean up NetworkPolicies: {e}")

    logger.info("--- ✨ Cleanup Complete ---")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description="Setup or cleanup brownfield Kubernetes environment"
    )
    parser.add_argument(
        "--cleanup",
        action="store_true",
        help="Delete all resources created by this script",
    )
    args = parser.parse_args()

    if args.cleanup:
        cleanup_brownfield_env()
    else:
        create_brownfield_env()
