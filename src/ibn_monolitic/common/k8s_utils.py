"""
Kubernetes utilities for brownfield environment setup.
Contains common functions for managing K8s resources during testing.
"""

import time
from typing import Callable
from kubernetes import client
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
