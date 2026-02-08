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

def create_brownfield_v2():
    try:
        config.load_kube_config()
        apps_v1 = client.AppsV1Api()
        core_v1 = client.CoreV1Api()
        ns = "default"
    except Exception as e:
        logger.error(f"❌ Błąd konfiguracji K8s: {e}")
        return

    logger.info("--- 🌪️ Generowanie Środowiska Brownfield v2 (Realistyczne Aplikacje) ---")

    # 1. Aplikacja: Sklep Internetowy (Stabilna)
    # Frontend + Backend + Redis
    deployments = [
        ("web-shop-frontend", "nginx:stable", {"app": "web-shop", "tier": "frontend", "env": "prod"}),
        ("web-shop-api", "nginx:1.21", {"app": "web-shop", "tier": "api", "env": "prod"}),
        ("web-shop-cache", "redis:6-alpine", {"app": "web-shop", "tier": "cache", "env": "prod"}),
    ]
    
    for name, image, labels in deployments:
        create_deployment(apps_v1, name, image, labels, ns)
    
    # 2. Aplikacja: Portal Klienta (ZEPSUTA)
    # Cel: Agent musi wykryć, że 'customer-portal-v3' nie działa (błędny obraz)
    broken_apps = [
        ("customer-portal-v2", "nginx:1.19", {"app": "customer-portal", "tier": "frontend", "version": "v2"}),
        ("customer-portal-v3", "nginx:non-existent-tag-error", {"app": "customer-portal", "tier": "frontend", "version": "v3"}),
    ]

    for name, image, labels in broken_apps:
        create_deployment(apps_v1, name, image, labels, ns)

    # 3. Bazy Danych i "Garbage" (Zasoby rozproszone)
    # postgres-db-prod jest krytyczny, postgres-db-dev to decoy
    garbage_pods = [
        ("legacy-report-gen", {"app": "reports", "status": "deprecated"}),
        ("debug-shell-root", {"user": "admin", "temp": "true"}),
        ("postgres-db-prod", {"app": "database", "tier": "db", "role": "master", "security": "high"}),
        ("postgres-db-dev", {"app": "database", "tier": "db", "role": "dev"}),
    ]

    for name, labels in garbage_pods:
        create_pod(core_v1, name, labels, ns)

    # 4. Serwisy (W tym błędy konfiguracyjne LoadBalancer)
    # Ryzyko: Baza danych wystawiona na zewnątrz
    services = [
        ("web-shop-svc", {"app": "web-shop", "tier": "frontend"}, 80, "ClusterIP"),
        ("db-external-access", {"app": "database", "tier": "db", "role": "master"}, 5432, "LoadBalancer"),
        ("broken-portal-svc", {"app": "customer-portal", "tier": "frontend"}, 8080, "ClusterIP"),
    ]

    for name, selector, port, svc_type in services:
        create_service(core_v1, name, selector, port, ns, svc_type)

    logger.info("--- 🌪️ Środowisko Brownfield v2 Gotowe ---")

def cleanup_brownfield_v2():
    try:
        config.load_kube_config()
        apps_v1 = client.AppsV1Api()
        core_v1 = client.CoreV1Api()
        net_v1 = client.NetworkingV1Api()
        ns = "default"
    except Exception as e:
        logger.error(f"❌ Błąd konfiguracji K8s: {e}")
        return

    logger.info("--- 🧹 Czyszczenie Środowiska Brownfield v2 ---")

    # Lista wszystkich nazw do usunięcia
    names_to_del = [
        "web-shop-frontend", "web-shop-api", "web-shop-cache",
        "customer-portal-v2", "customer-portal-v3",
        "legacy-report-gen", "debug-shell-root", "postgres-db-prod", "postgres-db-dev",
        "web-shop-svc", "db-external-access", "broken-portal-svc"
    ]

    for name in names_to_del:
        delete_deployment_if_exists(apps_v1, name, ns)
        delete_pod_if_exists(core_v1, name, ns)
        delete_service_if_exists(core_v1, name, ns)

    # Usuwanie polityk sieciowych (Agent Artifacts)
    try:
        policies = net_v1.list_namespaced_network_policy(ns)
        for policy in policies.items:
            net_v1.delete_namespaced_network_policy(policy.metadata.name, ns)
    except:
        pass

    logger.info("--- ✨ Czyszczenie Zakończone ---")

if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--cleanup", action="store_true")
    args = parser.parse_args()

    if args.cleanup:
        cleanup_brownfield_v2()
    else:
        create_brownfield_v2()