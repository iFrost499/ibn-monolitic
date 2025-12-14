"""
Creates a brownfield Kubernetes environment for L2-COMPLEX-01 scenario.

Scenario: Smart Cleanup
Intent: Clean up the payment application stack. Find any deployment with the label
        'track' set to 'deprecated' and delete it. Also, verify if there are any
        other 'payment' deployments remaining and scale them to 2 replicas.

Expected Resources:
- payment-legacy-deprecated (track=deprecated) - should be deleted by agent
- payment-v1 (track=stable) - should be scaled to 2 replicas
- payment-v2-canary (track=canary) - should be scaled to 2 replicas
"""

import argparse
from kubernetes import client, config
from ibn_monolitic.config import logger
from ibn_monolitic.k8s_utils import (
    create_deployment,
    create_pod,
    create_service,
    delete_deployment_if_exists,
    delete_pod_if_exists,
    delete_service_if_exists,
)


def create_l2_complex_01_env():
    """
    Populates the cluster with resources for L2-COMPLEX-01 scenario:
    - Three payment deployments with different tracks (stable, canary, deprecated)
    - Multiple distractor deployments and pods to create a noisy brownfield environment
    """
    try:
        config.load_kube_config()
        apps_v1 = client.AppsV1Api()
        core_v1 = client.CoreV1Api()
        ns = "default"
    except Exception as e:
        logger.error(f"❌ Failed to load K8s config: {e}")
        return

    logger.info("--- 🚀 Setting up L2-COMPLEX-01 Environment ---")

    # Payment Deployments (Valid + Deprecated + Canary) - TARGET RESOURCES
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
        # DISTRACTOR DEPLOYMENTS - Not payment related but similar names/labels
        (
            "payment-processor-v3",
            "nginx:alpine",
            {"app": "processor", "tier": "backend", "track": "experimental"},
        ),
        (
            "payment-gateway-old",
            "nginx:1.18",
            {"app": "gateway", "tier": "edge", "version": "old"},
        ),
        (
            "order-service",
            "nginx:1.20",
            {"app": "order", "tier": "backend", "track": "stable"},
        ),
        (
            "inventory-service",
            "redis:alpine",
            {"app": "inventory", "tier": "cache", "track": "stable"},
        ),
        (
            "auth-service",
            "nginx:alpine",
            {"app": "auth", "tier": "frontend", "track": "stable"},
        ),
        (
            "notification-service",
            "nginx:1.19",
            {"app": "notification", "tier": "backend", "track": "beta"},
        ),
        (
            "legacy-monolith",
            "nginx:1.10",
            {"app": "monolith", "tier": "backend", "deprecated": "true"},
        ),
        (
            "api-gateway-v2",
            "nginx:1.21",
            {"app": "api-gateway", "tier": "edge", "track": "canary"},
        ),
    ]

    for name, image, labels in deployments:
        create_deployment(apps_v1, name, image, labels, ns)

    # Garbage Pods (Distractors) - Simulate dirty brownfield environment
    logger.info("--- 🌪️ Adding Noise: Creating Distractor Pods ---")
    garbage_pods = [
        ("debug-test-1", {"purpose": "testing", "owner": "intern"}),
        ("temp-worker-xyz", {"purpose": "batch", "status": "stuck"}),
        ("zombie-process-99", {"legacy": "true", "cleanup": "needed"}),
        ("payment-debug-pod", {"app": "payment", "purpose": "debug"}),
        ("postgres-db-prod", {"app": "db", "tier": "database", "security": "critical"}),
        ("redis-cache-temp", {"app": "cache", "temporary": "true"}),
        ("test-nginx-pod", {"test": "true", "environment": "dev"}),
        ("worker-queue-stuck", {"app": "worker", "status": "error"}),
    ]

    for name, labels in garbage_pods:
        create_pod(core_v1, name, labels, ns)

    # Add some Services to increase complexity
    logger.info("--- 🌐 Adding Services ---")
    services = [
        ("payment-service", {"app": "payment", "tier": "backend"}, "ClusterIP", 8080),
        ("order-service", {"app": "order", "tier": "backend"}, "ClusterIP", 8081),
        ("postgres-public-exposure", {"app": "db", "tier": "database", "security": "critical"}, "LoadBalancer", 5432),
        ("auth-external", {"app": "auth", "tier": "frontend"}, "NodePort", 443),
    ]

    for svc_name, selector, svc_type, port in services:
        create_service(core_v1, svc_name, selector, port, ns, svc_type)

    logger.info("--- ✨ L2-COMPLEX-01 Environment Ready ---")
    logger.info("")
    logger.info("📋 Expected Agent Actions:")
    logger.info("  1. Find deployment with label 'track=deprecated'")
    logger.info("  2. Delete 'payment-legacy-deprecated'")
    logger.info("  3. Find other 'payment' deployments (payment-v1, payment-v2-canary)")
    logger.info("  4. Scale both to 2 replicas")
    logger.info("")
    logger.info("🌪️ Noise Added:")
    logger.info("  - 8 distractor deployments (order, inventory, auth, etc.)")
    logger.info("  - 8 garbage pods (debug, temp, zombie, etc.)")
    logger.info("  - 4 services (including risky LoadBalancer)")


def cleanup_l2_complex_01_env():
    """
    Deletes all resources created by create_l2_complex_01_env().
    """
    try:
        config.load_kube_config()
        apps_v1 = client.AppsV1Api()
        core_v1 = client.CoreV1Api()
        ns = "default"
    except Exception as e:
        logger.error(f"❌ Failed to load K8s config: {e}")
        return

    logger.info("--- 🧹 Cleaning up L2-COMPLEX-01 Environment ---")

    # Delete Deployments
    deployments = [
        "payment-v1",
        "payment-v2-canary",
        "payment-legacy-deprecated",
        "payment-processor-v3",
        "payment-gateway-old",
        "order-service",
        "inventory-service",
        "auth-service",
        "notification-service",
        "legacy-monolith",
        "api-gateway-v2",
    ]

    for name in deployments:
        delete_deployment_if_exists(apps_v1, name, ns)

    # Delete Pods
    pods = [
        "debug-test-1",
        "temp-worker-xyz",
        "zombie-process-99",
        "payment-debug-pod",
        "postgres-db-prod",
        "redis-cache-temp",
        "test-nginx-pod",
        "worker-queue-stuck",
    ]

    for name in pods:
        delete_pod_if_exists(core_v1, name, ns)

    # Delete Services
    services = [
        "payment-service",
        "order-service",
        "postgres-public-exposure",
        "auth-external",
    ]

    for name in services:
        delete_service_if_exists(core_v1, name, ns)

    logger.info("--- ✨ Cleanup Complete ---")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description="Setup or cleanup L2-COMPLEX-01 Kubernetes environment"
    )
    parser.add_argument(
        "--cleanup",
        action="store_true",
        help="Delete all resources created by this script",
    )
    args = parser.parse_args()

    if args.cleanup:
        cleanup_l2_complex_01_env()
    else:
        create_l2_complex_01_env()
