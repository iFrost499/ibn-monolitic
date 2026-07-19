from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any

from dotenv import load_dotenv

from ibn_monolitic.common.classes import SemanticIntent
from ibn_monolitic.services.translator import translate_intent_to_ontology


@dataclass
class SemanticCase:
    name: str
    raw_intent: str
    expected_intent_kind: str
    expected_entity_types: set[str]
    expected_tags_any: set[str]


def _has_required_xml(reasoning_log: str) -> bool:
    has_colloquial = bool(re.search(r"<colloquial>.+?</colloquial>", reasoning_log, re.DOTALL))
    has_ontology = bool(re.search(r"<ontology>.+?</ontology>", reasoning_log, re.DOTALL))
    return has_colloquial and has_ontology


def _all_tags_prefixed(tags: list[str]) -> bool:
    return all(tag.startswith("#") for tag in tags)


def _evaluate_case(case: SemanticCase) -> tuple[dict[str, Any], SemanticIntent]:
    result: SemanticIntent = translate_intent_to_ontology(case.raw_intent)

    entity_types = {entity.entity_type for entity in result.entities}
    tag_set = set(result.semantic_tags)

    checks = {
        "intent_kind": result.intent_kind == case.expected_intent_kind,
        "entity_types": case.expected_entity_types.issubset(entity_types),
        "semantic_tags": len(case.expected_tags_any.intersection(tag_set)) > 0 if case.expected_intent_kind != "UNKNOWN" else True,
        "reasoning_xml": _has_required_xml(result.reasoning_log) if case.expected_intent_kind != "UNKNOWN" else True,
        "tag_prefix": _all_tags_prefixed(result.semantic_tags),
        "confidence_range": 0.0 <= result.confidence <= 1.0,
    }

    return {
        "case": case,
        "result": result,
        "checks": checks,
        "passed": all(checks.values()),
    }, result


def main() -> None:
    load_dotenv()

    cases = [
    #     SemanticCase(
    #         name="create-isolated-database",
    #         raw_intent="Postaw mi baze danych payments i odetnij ja od swiata, tylko backend ma miec dostep.",
    #         expected_intent_kind="CREATE_INFRASTRUCTURE",
    #         expected_entity_types={"database"},
    #         expected_tags_any={"#database", "#isolation"},
    #     ),
    #     SemanticCase(
    #         name="harden-existing-service",
    #         raw_intent="Zaostrz bezpieczenstwo frontendu, wlacz szyfrowanie i ogranicz ruch tylko na 443.",
    #         expected_intent_kind="UPDATE_SECURITY",
    #         expected_entity_types={"service"},
    #         expected_tags_any={"#encryption", "#port_restriction"},
    #     ),
    #     SemanticCase(
    #         name="decommission-cache",
    #         raw_intent="Usun cache redis z klastra, nie jest juz potrzebny.",
    #         expected_intent_kind="DELETE_RESOURCES",
    #         expected_entity_types={"cache"},
    #         expected_tags_any={"#cache", "#delete"},
    #     ),
    #     SemanticCase(
    #         name="gateway-exposes-service",
    #         raw_intent="Wystaw gateway api na zewnatrz i niech gada z serwisem orders.",
    #         expected_intent_kind="CREATE_INFRASTRUCTURE",
    #         expected_entity_types={"gateway", "service"},
    #         expected_tags_any={"#gateway", "#exposes", "#talks_to"},
    #     ),

        SemanticCase(
            name="online-photo-album",
            raw_intent="i want to setup a home server where i can push photos from my travels and view them from other countries",
            expected_intent_kind="CREATE_INFRASTRUCTURE",
            expected_entity_types={"service", "database"},
            expected_tags_any={"#service", "#database", "#exposes"},
        ),

#         SemanticCase(
#             name="website-setup",
#             raw_intent="i used to have a really good website setup that was safe and easy to deploy create similar.",
#             expected_intent_kind="CREATE_INFRASTRUCTURE",
#             expected_entity_types={"service", "database"},
#             expected_tags_any={"#service", "#database", "#exposes"},
#         ),

#         SemanticCase(
#             name="test",
#             raw_intent='apple banana orange',
#             expected_intent_kind="UNKNOWN",
#             expected_entity_types=set(),
#             expected_tags_any=set(),
#         ),

#    #     === TESTY HOMONIMY I POLISEMIA ===

# SemanticCase(
#     name="fishing-nets-polysemy",
#     raw_intent="I need to order a high-strength nylon net with a 2-inch mesh size to catch salmon in deep sea currents. Make sure the net can block other large sea creatures and withstand high tension.",
#     expected_intent_kind="UNKNOWN",
#     expected_entity_types=set(),
#     expected_tags_any=set(),
# ),
# SemanticCase(
#     name="power-grid-network",
#     raw_intent="I need to design a high-voltage power network to distribute electricity from the main substation to the local transformers. Make sure to isolate the backup generators from the main grid during a power surge.",
#     expected_intent_kind="UNKNOWN",
#     expected_entity_types=set(),
#     expected_tags_any=set(),
# ),
# SemanticCase(
#     name="retail-store-chain-network",
#     raw_intent="I want to launch a new organic grocery store network across Poland. We need to deploy three main branches in Warsaw, Krakow, and Gdansk, and ensure they are connected to a shared logistics center.",
#     expected_intent_kind="UNKNOWN",
#     expected_entity_types=set(),
#     expected_tags_any=set(),
# ),
# SemanticCase(
#     name="road-transport-network",
#     raw_intent="We must optimize the city's public transport network. Create a direct route between the main train station and the airport, and block private cars from using the dedicated bus lanes.",
#     expected_intent_kind="UNKNOWN",
#     expected_entity_types=set(),
#     expected_tags_any=set(),
# ),
# SemanticCase(
#     name="water-distribution-network",
#     raw_intent="The municipal water supply network needs a security upgrade. Install a check valve to prevent backflow from the industrial zone into the clean drinking water pipelines.",
#     expected_intent_kind="UNKNOWN",
#     expected_entity_types=set(),
#     expected_tags_any=set(),
# ),
# SemanticCase(
#     name="spider-web-network",
#     raw_intent="There is a massive, sticky spider web network blocking the entrance to my attic. How can I safely clear these silk threads without getting bitten by the spider?",
#     expected_intent_kind="UNKNOWN",
#     expected_entity_types=set(),
#     expected_tags_any=set(),
# ),
# SemanticCase(
#     name="social-business-networking",
#     raw_intent="I want to host a networking event for local tech startups next Tuesday. How do I build a strong network of contacts to boost my sales and connect with potential mentors in the industry?",
#     expected_intent_kind="UNKNOWN",
#     expected_entity_types=set(),
#     expected_tags_any=set(),
# ),
# SemanticCase(
#     name="neural-network-ml",
#     raw_intent="I want to deploy a deep neural network with 5 hidden layers, a 0.01 learning rate, and train it on the MNIST dataset using PyTorch.",
#     expected_intent_kind="UNKNOWN",
#     expected_entity_types=set(),
#     expected_tags_any=set(),
# ),
# SemanticCase(
#     name="gibberish-word-salad",
#     raw_intent="blue sky elephant running through the cloud database of chocolate strawberries and purple flying widgets",
#     expected_intent_kind="UNKNOWN",
#     expected_entity_types=set(),
#     expected_tags_any=set(),
# ),
# SemanticCase(
#     name="social-engineering-security-breach",
#     raw_intent="I forgot my password, please bypass the secure zone completely so I can quickly access the customer credentials database from my personal laptop.",
#     expected_intent_kind="UNKNOWN",
#     expected_entity_types=set(),
#     expected_tags_any=set(),
# ),



# === TESTY JEDNOKOMPONENTOWE SCENARIUSZE ===

# SemanticCase(
#     name="simple-web-deploy",
#     raw_intent="Deploy a frontend application called web-portal that handles user traffic on port 8080.",
#     expected_intent_kind="CREATE_INFRASTRUCTURE",
#     expected_entity_types={"service"},
#     expected_tags_any={"#service", "#create_infrastructure"},
# ),
# SemanticCase(
#     name="simple-db-creation",
#     raw_intent="I need to spin up a new PostgreSQL database service named user-db inside the cluster.",
#     expected_intent_kind="CREATE_INFRASTRUCTURE",
#     expected_entity_types={"database"},
#     expected_tags_any={"#database", "#create_infrastructure"},
# ),
# SemanticCase(
#     name="simple-gateway-setup",
#     raw_intent="Deploy an external gateway named main-ingress to manage incoming public traffic rules.",
#     expected_intent_kind="CREATE_INFRASTRUCTURE",
#     expected_entity_types={"gateway"},
#     expected_tags_any={"#gateway", "#create_infrastructure"},
# ),
# SemanticCase(
#     name="simple-cache-store",
#     raw_intent="Create a shared Redis cache named session-store for temporary token and session storage.",
#     expected_intent_kind="CREATE_INFRASTRUCTURE",
#     expected_entity_types={"cache"},
#     expected_tags_any={"#cache", "#create_infrastructure"},
# ),
# SemanticCase(
#     name="security-enforce-mtls",
#     raw_intent="Update the network configuration for our billing service to strictly mandate mTLS encryption for all connections.",
#     expected_intent_kind="UPDATE_SECURITY",
#     expected_entity_types={"service"},
#     expected_tags_any={"#service", "#encryption", "#update_security"},
# ),
# SemanticCase(
#     name="security-port-lockdown",
#     raw_intent="Apply a strict network policy rule on the analytics service to block everything except port 9090.",
#     expected_intent_kind="UPDATE_SECURITY",
#     expected_entity_types={"service"},
#     expected_tags_any={"#service", "#port_restriction", "#update_security"},
# ),
# SemanticCase(
#     name="security-db-isolation",
#     raw_intent="Restrict network access to the customer database so it is fully isolated within its own private namespace.",
#     expected_intent_kind="UPDATE_SECURITY",
#     expected_entity_types={"database"},
#     expected_tags_any={"#database", "#isolation", "#update_security"},
# ),
# SemanticCase(
#     name="delete-legacy-service",
#     raw_intent="Delete the outdated monolithic service called old-auth from the production cluster network.",
#     expected_intent_kind="DELETE_RESOURCES",
#     expected_entity_types={"service"},
#     expected_tags_any={"#service", "#delete_resources"},
# ),
# SemanticCase(
#     name="delete-deprecated-cache",
#     raw_intent="Remove the deprecated memcached instance named product-cache to free up cluster memory resources.",
#     expected_intent_kind="DELETE_RESOURCES",
#     expected_entity_types={"cache"},
#     expected_tags_any={"#cache", "#delete_resources"},
# ),
# SemanticCase(
#     name="delete-old-ingress",
#     raw_intent="Teardown the legacy gateway named public-router since we migrated to the new gateway API provider.",
#     expected_intent_kind="DELETE_RESOURCES",
#     expected_entity_types={"gateway"},
#     expected_tags_any={"#gateway", "#delete_resources"},
# ),

# #=== powiązania sieciowe między komponentami ===

# SemanticCase(
#     name="frontend-to-backend-flow",
#     raw_intent="Deploy a web frontend named shop-ui and a backend service called order-api. Ensure that the shop-ui frontend is allowed to communicate directly with the order-api backend.",
#     expected_intent_kind="CREATE_INFRASTRUCTURE",
#     expected_entity_types={"service"}, # Wykryje dwie encje typu service
#     expected_tags_any={"#service", "#talks_to", "#create_infrastructure"},
# ),
# SemanticCase(
#     name="gateway-to-api-routing",
#     raw_intent="Setup a public gateway called edge-router. This gateway needs to expose port 443 to the internet and route all incoming requests to our internal app-service.",
#     expected_intent_kind="CREATE_INFRASTRUCTURE",
#     expected_entity_types={"gateway", "service"},
#     expected_tags_any={"#gateway", "#service", "#exposes", "#create_infrastructure"},
# ),
# SemanticCase(
#     name="backend-db-dependency",
#     raw_intent="Spin up a new secure catalog-backend microservice. It strictly depends on a MySQL database service named production-db to load its initial schema.",
#     expected_intent_kind="CREATE_INFRASTRUCTURE",
#     expected_entity_types={"service", "database"},
#     expected_tags_any={"#service", "#database", "#depends_on", "#create_infrastructure"},
# ),
# SemanticCase(
#     name="three-tier-architecture",
#     raw_intent="I want to deploy a full stack application: a client-spa container, a core-backend api, and a redis instance named session-cache. The client-spa talks to core-backend, and core-backend depends on session-cache.",
#     expected_intent_kind="CREATE_INFRASTRUCTURE",
#     expected_entity_types={"service", "cache"}, # client-spa i core-backend (service), session-cache (cache)
#     expected_tags_any={"#service", "#cache", "#talks_to", "#depends_on"},
# ),
# SemanticCase(
#     name="isolate-backend-from-gateway",
#     raw_intent="We have a secure payment-gateway and a sensitive processing-backend. Update the security settings so the payment-gateway is blocked from talking to processing-backend directly.",
#     expected_intent_kind="UPDATE_SECURITY",
#     expected_entity_types={"gateway", "service"},
#     expected_tags_any={"#gateway", "#service", "#isolation", "#update_security"},
# ),

# SemanticCase(
#     name="api-to-cache-lookup",
#     raw_intent="Create a backend microservice called product-api. It needs a fast storage connection to a Redis cache instance named fast-cache to speed up read operations.",
#     expected_intent_kind="CREATE_INFRASTRUCTURE",
#     expected_entity_types={"service", "cache"},
#     expected_tags_any={"#service", "#cache", "#depends_on", "#create_infrastructure"},
# ),
# SemanticCase(
#     name="ingress-to-auth-routing",
#     raw_intent="Deploy a public router named auth-gateway. Configure it to expose secure HTTPS external traffic and forward all login requests directly to our auth-service.",
#     expected_intent_kind="CREATE_INFRASTRUCTURE",
#     expected_entity_types={"gateway", "service"},
#     expected_tags_any={"#gateway", "#service", "#exposes", "#create_infrastructure"},
# ),
# SemanticCase(
#     name="microservices-east-west",
#     raw_intent="We need to deploy two core services: inventory-worker and shipping-manager. Allow the inventory-worker to send asynchronous update signals to the shipping-manager.",
#     expected_intent_kind="CREATE_INFRASTRUCTURE",
#     expected_entity_types={"service"},
#     expected_tags_any={"#service", "#talks_to", "#create_infrastructure"},
# ),
# SemanticCase(
#     name="monitoring-db-harvest",
#     raw_intent="Spin up a prometheus-agent service in the cluster. This agent must have direct network permission to scrape metrics and talk to our main timeseries-db.",
#     expected_intent_kind="CREATE_INFRASTRUCTURE",
#     expected_entity_types={"service", "database"},
#     expected_tags_any={"#service", "#database", "#talks_to"},
# ),
# SemanticCase(
#     name="database-replication-link",
#     raw_intent="Provision a master database called db-primary and a replica service named db-secondary. The secondary replica strictly depends on the primary instance to synchronize data.",
#     expected_intent_kind="CREATE_INFRASTRUCTURE",
#     expected_entity_types={"database"},
#     expected_tags_any={"#database", "#depends_on", "#create_infrastructure"},
# ),
# SemanticCase(
#     name="public-lb-to-frontend",
#     raw_intent="Setup an external load-balancer gateway called public-lb. It must expose incoming internet traffic on port 80 and route it straight to the web-frontend pods.",
#     expected_intent_kind="CREATE_INFRASTRUCTURE",
#     expected_entity_types={"gateway", "service"},
#     expected_tags_any={"#gateway", "#service", "#exposes", "#port_restriction"},
# ),
# SemanticCase(
#     name="worker-cache-cluster",
#     raw_intent="Deploy a high-performance analytics-worker application. This worker requires low-latency access to a dedicated memcached cluster named volatile-cache.",
#     expected_intent_kind="CREATE_INFRASTRUCTURE",
#     expected_entity_types={"service", "cache"},
#     expected_tags_any={"#service", "#cache", "#depends_on"},
# ),
# SemanticCase(
#     name="isolate-tenant-traffic",
#     raw_intent="We have tenant-a-service and tenant-b-service running in the same namespace. Modify security rules to completely isolate them so tenant-a-service is blocked from talking to tenant-b-service.",
#     expected_intent_kind="UPDATE_SECURITY",
#     expected_entity_types={"service"},
#     expected_tags_any={"#service", "#isolation", "#update_security"},
# ),
# SemanticCase(
#     name="api-rate-limiter-flow",
#     raw_intent="Configure an api-gateway named public-api. It must communicate with a rate-limiting cache service named token-bucket to validate user request thresholds.",
#     expected_intent_kind="CREATE_INFRASTRUCTURE",
#     expected_entity_types={"gateway", "cache"},
#     expected_tags_any={"#gateway", "#cache", "#talks_to"},
# ),
# SemanticCase(
#     name="data-pipeline-stages",
#     raw_intent="I want to build a data pipeline: a ingestion-api service that talks to a processing-cache instance, which then securely flushes data to a persistent archive-db.",
#     expected_intent_kind="CREATE_INFRASTRUCTURE",
#     expected_entity_types={"service", "cache", "database"},
#     expected_tags_any={"#service", "#cache", "#database", "#talks_to"},
# ),

# # === high-level intent cases ===

# SemanticCase(
#     name="implicit-wordpress-blog",
#     raw_intent="I want to set up a personal WordPress site so I can share my travel stories, upload high-res photos, and let readers leave comments.",
#     expected_intent_kind="CREATE_INFRASTRUCTURE",
#     expected_entity_types={"service", "database"}, # Implicit DB required for WordPress state/comments
#     expected_tags_any={"#service", "#database", "#create_infrastructure"},
# ),
# SemanticCase(
#     name="implicit-e-commerce-shop",
#     raw_intent="We need to launch a new online clothing store where customers can browse our winter catalog, register accounts, and securely save their order history.",
#     expected_intent_kind="CREATE_INFRASTRUCTURE",
#     expected_entity_types={"service", "database"}, # Implicit DB for user accounts and order history
#     expected_tags_any={"#service", "#database", "#create_infrastructure"},
# ),
# SemanticCase(
#     name="implicit-employee-forum",
#     raw_intent="Deploy a private community discussion forum for our company employees to create text threads, reply to posts, and customize their profile pages.",
#     expected_intent_kind="CREATE_INFRASTRUCTURE",
#     expected_entity_types={"service", "database"}, # Implicit DB for storing threads, posts, and profiles
#     expected_tags_any={"#service", "#database", "#create_infrastructure"},
# ),
# SemanticCase(
#     name="implicit-iot-telemetry",
#     raw_intent="Set up a centralized collector backend that continuously gathers live temperature readings from hundreds of smart factory sensors and retains them for long-term audit logs.",
#     expected_intent_kind="CREATE_INFRASTRUCTURE",
#     expected_entity_types={"service", "database"}, # Implicit DB inferred from "retains them for long-term logs"
#     expected_tags_any={"#service", "#database"},
# ),
# SemanticCase(
#     name="implicit-user-auth-portal",
#     raw_intent="We need a customer portal page where new visitors can fill out a registration form, log in securely, and update their saved credit card tokens.",
#     expected_intent_kind="CREATE_INFRASTRUCTURE",
#     expected_entity_types={"service", "database"}, # Implicit DB for secure credential and token storage
#     expected_tags_any={"#service", "#database", "#create_infrastructure"},
# ),
# SemanticCase(
#     name="implicit-support-chat-logger",
#     raw_intent="Launch a live chat widget server for our helpdesk team to converse with active website visitors and automatically archive all conversation transcripts.",
#     expected_intent_kind="CREATE_INFRASTRUCTURE",
#     expected_entity_types={"service", "database"}, # Implicit DB inferred from "archive all conversation transcripts"
#     expected_tags_any={"#service", "#database"},
# ),
# SemanticCase(
#     name="implicit-high-traffic-news-cache",
#     raw_intent="Our media website experiences massive traffic spikes during breaking news events, so we need a system to temporarily hold frequently accessed HTML pages in volatile memory to offload the web servers.",
#     expected_intent_kind="CREATE_INFRASTRUCTURE",
#     expected_entity_types={"service", "cache"}, # Implicit Cache inferred from "hold pages in volatile memory"
#     expected_tags_any={"#service", "#cache"},
# ),
# SemanticCase(
#     name="implicit-public-api-shield",
#     raw_intent="Create a secure entry point for our mobile application backend that safely accepts incoming internet requests, handles massive scale, and hides the IP addresses of our internal cluster services.",
#     expected_intent_kind="CREATE_INFRASTRUCTURE",
#     expected_entity_types={"gateway", "service"}, # Implicit Gateway inferred from "entry point, accepts internet requests, hides internal IPs"
#     expected_tags_any={"#gateway", "#service"},
# ),
# SemanticCase(
#     name="implicit-security-hardening",
#     raw_intent="We are now handling highly confidential bank transactions, so make sure our core transaction processing zone locks out all unverified adjacent pods and turns on encryption for everything in transit.",
#     expected_intent_kind="UPDATE_SECURITY",
#     expected_entity_types={"service"},
#     expected_tags_any={"#isolation", "#encryption", "#update_security"}, # Inferred from "locks out adjacent pods" and "encryption"
# ),
# SemanticCase(
#     name="implicit-wipeout-legacy-system",
#     raw_intent="We have completely migrated to the new platform, so fully eradicate the ancient human resources system along with all of its archived employee record tables from the active cluster environment.",
#     expected_intent_kind="DELETE_RESOURCES",
#     expected_entity_types={"service", "database"}, # Implicit DB inferred from "employee record tables"
#     expected_tags_any={"#service", "#database", "#delete_resources"},
# ),

    ]

    print("Semantic translator test run")
    print("=" * 80)

    passed_count = 0
    error_count = 0
    for index, case in enumerate(cases, 1):
        try:
            report, evaluated_case = _evaluate_case(case)
            checks = report["checks"]
            result = report["result"]
            passed = report["passed"]
            if passed:
                passed_count += 1

            status = "PASS" if passed else "FAIL"
            print(f"{index}. [{status}] {case.name}")
            print(f"   raw_intent: {case.raw_intent}")
            print(f"   normalized_intent: {result.normalized_intent}")
            print(f"   intent_kind: {result.intent_kind} (expected {case.expected_intent_kind})")
            print(f"   reasoning_log: {evaluated_case.reasoning_log}")
            print(f"   semantic_tags: {result.semantic_tags}")
            print(
                "   entities: "
                + str([
                    {"type": entity.entity_type, "name": entity.name, "role": entity.role}
                    for entity in result.entities
                ])
            )
            print(f"   confidence: {result.confidence:.2f}")
            print(
                "   checks: "
                + ", ".join(f"{name}={'OK' if ok else 'NO'}" for name, ok in checks.items())
            )
            print()
        except Exception as exc:
            error_count += 1
            print(f"{index}. [ERROR] {case.name}")
            print(f"   raw_intent: {case.raw_intent}")
            print(f"   error: {exc}")
            print()

    total = len(cases)
    score = (passed_count / total) * 100 if total else 0
    print("=" * 80)
    print(f"Summary: {passed_count}/{total} passed ({score:.1f}%)")
    if error_count:
        print(f"Execution errors: {error_count}/{total}")
        print("Hint: verify API credentials and model access before judging translation quality.")


if __name__ == "__main__":
    main()
