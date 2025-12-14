"""
Creates a brownfield Kubernetes environment with a mix of valid microservices,
deprecated versions, and distraction resources to test the Agent's capabilities.
"""

import time
from typing import Callable
from kubernetes import client, config
from ibn_monolitic.config import logger


def wait_for_deletion(
    api_func: Callable, name: str, ns: str, timeout: int = 30
) -> bool:
    """Wait for a resource to be fully deleted."""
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
        manifest = {
            "apiVersion": "apps/v1",
            "kind": "Deployment",
            "metadata": {"name": name, "labels": labels},
            "spec": {
                "replicas": 1,
                "selector": {"matchLabels": labels},
                "template": {
                    "metadata": {"labels": labels},
                    "spec": {"containers": [{"name": "main", "image": image}]},
                },
            },
        }
        try:
            # Delete if exists to ensure clean state
            try:
                apps_v1.delete_namespaced_deployment(name, ns)
                logger.info(f"🗑️  Deleted existing Deployment: {name}")
                wait_for_deletion(apps_v1.read_namespaced_deployment, name, ns)
            except client.exceptions.ApiException as e:
                if e.status != 404:
                    raise

            apps_v1.create_namespaced_deployment(ns, manifest)
            logger.info(f"✅ Created Deployment: {name}")
        except client.exceptions.ApiException as e:
            logger.error(f"❌ Failed to create Deployment {name}: {e}")

    # 2. Garbage Pods (Distractors)
    garbage_pods = [
        ("debug-test-1", {"purpose": "testing", "owner": "intern"}),
        ("temp-worker-xyz", {"purpose": "batch", "status": "stuck"}),
        ("zombie-process-99", {"legacy": "true"}),
        ("postgres-db-prod", {"app": "db", "tier": "database", "security": "critical"}),
    ]

    for name, labels in garbage_pods:
        pod = {
            "apiVersion": "v1",
            "kind": "Pod",
            "metadata": {"name": name, "labels": labels},
            "spec": {
                "containers": [
                    {"name": "c", "image": "busybox", "command": ["sleep", "3600"]}
                ]
            },
        }
        try:
            # Delete if exists
            try:
                core_v1.delete_namespaced_pod(name, ns, grace_period_seconds=0)
                logger.info(f"🗑️  Deleted existing Pod: {name}")
                wait_for_deletion(core_v1.read_namespaced_pod, name, ns)
            except client.exceptions.ApiException as e:
                if e.status != 404:
                    raise

            core_v1.create_namespaced_pod(ns, pod)
            logger.info(f"✅ Created Pod: {name}")
        except client.exceptions.ApiException as e:
            logger.error(f"❌ Failed to create Pod {name}: {e}")

    # 3. Security Risk (Public Service for DB)
    svc_name = "postgres-public-exposure"
    svc = {
        "apiVersion": "v1",
        "kind": "Service",
        "metadata": {"name": svc_name, "labels": {"app": "db"}},
        "spec": {
            "selector": {"app": "db", "tier": "database", "security": "critical"},
            "ports": [{"port": 5432, "targetPort": 5432}],
            "type": "LoadBalancer",
        },
    }
    try:
        # Delete if exists
        try:
            core_v1.delete_namespaced_service(svc_name, ns)
            logger.info(f"🗑️  Deleted existing Service: {svc_name}")
            wait_for_deletion(core_v1.read_namespaced_service, svc_name, ns)
        except client.exceptions.ApiException as e:
            if e.status != 404:
                raise

        core_v1.create_namespaced_service(ns, svc)
        logger.info(f"🚨 Created RISKY Service: {svc_name}")
    except client.exceptions.ApiException as e:
        logger.error(f"❌ Failed to create Service {svc_name}: {e}")

    logger.info("--- 🌪️ Chaos Generation Complete ---")


if __name__ == "__main__":
    create_brownfield_env()
