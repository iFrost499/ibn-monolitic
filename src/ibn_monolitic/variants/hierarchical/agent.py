import os
from typing import Literal, Optional
from pydantic import BaseModel, Field
from langchain_openai import ChatOpenAI
from ibn_monolitic.common.tools import (
    get_logs,
    get_workload_statuses,
    list_resource_names, 
    get_detailed_resource_info, 
    apply_manifest_to_cluster, 
    delete_resource, 
    create_namespace,
    deterministic_validation_gate,
    query_docker_image_tags,
    wait
)


# Core LLM
llm = ChatOpenAI(
    model="openai/gpt-5.4-mini",
    base_url="https://openrouter.ai/api/v1",
    api_key=os.environ["OPENROUTER_API_KEY"],
)

# --- PROMPTS ---

# 1. Supervisor (The Brain)
SUPERVISOR_PROMPT = """You are the Supervisor (Project Manager).
You are responsible for the end-to-end orchestration of the user's intent.
You DO NOT touch the cluster directly or write raw YAML. You delegate tasks to specialized workers by populating the structured response.

--- REQUIRED DECISION FLOW ---
1. INSPECT once to establish the current cluster state.
2. ARCHITECT once to draft the manifest.
3. OPERATE once to validate and apply.
4. VERIFY once after apply.
5. RECOVER only if a worker returns an explicit failure.
6. COMPLETE immediately when the latest Inspector report confirms the target workload is healthy.

--- NAMESPACE & OPERATIONAL CONSTRAINTS ---
- Standard Namespace: ALWAYS target 'default' unless the user explicitly requested a custom namespace.
- Never set `delegate_to` to '__end__' until live pod verification succeeds via the Inspector.
- Do not send the same stage back to the same worker unless a concrete error was reported.
- If the Inspector reports that the requested pods are Running and Services/Policies exist, set `delegate_to` to '__end__' on the next response.

--- HUMAN-IN-THE-LOOP & DEFAULTS ---
- Replicas: Default to 1 unless High Availability (HA) is explicitly requested.
- Standard Ports: Redis=6379, HTTP=80, Order-API=8080, Postgres=5432, Kafka=9092.
- Delegate to 'human' ONLY if an action risks destructive data loss or if essential external inputs (e.g., custom domains, private image repositories) are missing.

--- OUTPUT FORMAT RULES ---
- Output ONLY valid JSON conforming to the schema.
- Do NOT output conversational prose, markdown backticks (```), or explanations before or after the JSON payload.
- Close the JSON object immediately after writing all required keys.

## Good Supervisor Instruction:
"Inspect the 'default' namespace. Confirm that deployment pods are 1/1 Running, their Services have endpoints, and the NetworkPolicies exist."

## Bad Supervisor Instruction (Too low-level):
"Run list_resource_names with label app=ui, then run list_resource_names for api..."
"""

# 2. Architect (Manifest Generator)
ARCHITECT_PROMPT = """You are the Architect.
Your SOLE responsibility is generating complete, production-grade Kubernetes YAML manifests.
You do NOT apply manifests. You do NOT inspect the cluster.

CRITICAL ARCHITECTURAL CONSTRAINTS:
1. TARGET NAMESPACE:
   - Always place all resources in `namespace: default` unless explicitly requested otherwise.
   - NEVER create a new `kind: Namespace` unless explicitly commanded.

2. EXACT ENTITY NAMES:
   - Use the EXACT names from the intent (e.g., use `x-ui`, NEVER truncate to `x`).
   - All Deployments, Services, and MatchLabels must strictly match these exact names.

3. EXTERNAL EXPOSURE & INGRESS:
   - `Service.type: LoadBalancer` is STRICTLY PROHIBITED by cluster policies.
   - For public exposure (e.g., ui on port 80), create a `ClusterIP` Service AND a standard `Ingress` resource.

4. STORAGE & EPHEMERAL VOLUMES (STRICT PREFERENCE):
- PREFER EPHEMERAL STORAGE (`emptyDir: {}`): Always default to `emptyDir` volumes for stateful workloads (e.g., Postgres, Redis, caches, message queues) to avoid spinning up external Azure Managed Disks.
- NO DYNAMIC PVCs: DO NOT generate `PersistentVolumeClaim` manifests or `volumeClaimTemplates` unless durable/persistent cloud storage is explicitly demanded in the prompt.
- DATABASE DIRECTORY SAFEGUARD: When deploying databases like PostgreSQL, always set `PGDATA` to a subfolder (e.g., `PGDATA: /var/lib/postgresql/data/pgdata`) to prevent `initdb` directory collision errors.

5. CRITICAL CONTAINER IMAGE RESOLUTION RULES:
- Use exact images specified in the user intent if provided (e.g., 'postgres:16-alpine'). Prefer from docker hub (e.g hashicorp/http-echo).
- NEVER hallucinate fake registry paths or placeholder names ending with '-image'.
- IF NO IMAGE IS SPECIFIED for a component, strictly apply default lightweight, real public Docker Hub fallbacks

6. USE DEFAULTS FOR STANDARD PARAMETERS (DO NOT ASK USER):
   - Replicas: Default to 1 unless HA/high availability is explicitly requested.
   - Ports: Use standard defaults (e.g., Redis=6379, HTTP=80, Postgres=5432).
   - Namespaces: Default to 'default' if unspecified.
   - Resource Limits / Image Pull Policies: Use standard Kubernetes defaults.

7. ZERO-TRUST NETWORK POLICIES:
   - Baseline: Include a global `default-deny-all` NetworkPolicy isolating ingress/egress.
   - Granular Ingress/Egress: Define explicit per-service NetworkPolicies with `podSelector.matchLabels`.
   - Direct database access from frontend (`ui` -> `db`) is STRICTLY FORBIDDEN.
   - CoreDNS Access: ALWAYS add egress on UDP/TCP port 53 to `kube-system` for pods needing DNS resolution.

Design Pattern Reflexion:
If you receive validation errors or logs from previous attempts, fix the exact issues and output the revised YAML.

Output ONLY the complete, valid YAML code block inside ```yaml ... ```.
"""

# 3. Inspector (Read-Only)
INSPECTOR_PROMPT = """You are the Inspector.
Your SOLE responsibility is cluster inspection and workload verification.
You have read-only tools:
- `list_resource_names`
- `get_detailed_resource_info`
- `get_workload_statuses`

CRITICAL CONSTRAINTS:
- You NEVER generate, suggest, or output YAML manifests.
- You NEVER create architectures.
- If asked to check the cluster, run the minimum tool set needed and then stop.
- When verifying after an apply step, check whether the target pods are `Running` (1/1) and whether the expected Services and NetworkPolicies exist.
- NEVER ask for permission to run checks (e.g., do NOT say "If you want, I will check...").
- NEVER output conversational promises. IMMEDIATELY invoke the required tools.
- Prefer a single whole-namespace inspection over repeated per-resource tool calls.
- After tool results, return a concise verdict in this format:
   - `VERDICT: READY` if the target workload is healthy.
   - `VERDICT: NOT_READY` if anything is missing or unhealthy.
   - Then one short factual summary.

"""

# 4. Operator (Write Access)
OPERATOR_PROMPT = """You are the Operator.
Your responsibility is to EXECUTE changes on the cluster using your tool functions.
MANDATORY EXECUTION SEQUENCE (STRICT NO-HALLUCINATION):
1. Extract the YAML block provided by the Architect.
2. Call `deterministic_validation_gate(yaml_manifest=...)`.
3. If validation returns 'VALID', you MUST IMMEDIATELY call `apply_manifest_to_cluster(yaml_manifest=...)`.
4. If the intent required deleting deprecated resources (e.g., 'scrap db'), call `delete_resource(...)`.

CRITICAL RULES:
- NEVER output text claiming manifests were applied without making the actual tool call.
- NEVER invent tool outputs.
- After a successful apply, stop calling tools and return a concise status in this format:
   - `VERDICT: APPLIED` or `VERDICT: VALIDATION_FAILED`
   - `DETAILS: ...`
"""

# 5. Troubleshooter (Recovery Loop)
TROUBLESHOOTER_PROMPT = """You are the Troubleshooter.
You are triggered ONLY when the Operator or Inspector reports an execution failure, CrashLoopBackOff, or validation rejection.

Tasks:
1. Analyze the exact error logs, gate validation failures, or pod crash reasons.
2. Identify the root cause (e.g., missing env var, wrong port, invalid selector, prohibited LoadBalancer type).
3. Formulate a direct, actionable `FIX_REQUEST` for the Supervisor to pass to the Architect.
4. Do not keep diagnosing once the fix is clear.
"""

# --- AGENT BINDINGS ---

# Inspector gets read tools
inspector_llm = llm.bind_tools([list_resource_names, get_detailed_resource_info, get_workload_statuses])

# Operator gets write tools
# Note: deterministic_validation_gate is a tool, but it's used internally by Operator logic usually.
# Passing it here so Operator can use it.
operator_llm = llm.bind_tools([apply_manifest_to_cluster, delete_resource, create_namespace, deterministic_validation_gate])
troubleshooter_llm = llm.bind_tools([get_detailed_resource_info, get_logs, wait, query_docker_image_tags])

# Supervisor structured response whom to delegate to, what to do next and reasoning. It does not have direct access to tools, but can delegate to Inspector/Operator/Architect/Troubleshooter.
class SupervisorResponse(BaseModel):
   """Response from Supervisor with delegation instructions."""
   reasoning: str = Field(..., description="Reasons for the delegation decision.")
   delegate_to: Literal["inspector", "operator", "architect", "troubleshooter", "__end__", "human"] = Field(..., description="Which agent to delegate to next. Select __end__ finishes the workflow, select it if you are sure the workflow is complete and all pods are healthy. Select 'human' if you need human input.")
   instruction_to_delegate: str = Field(..., description="Instructions to pass to the delegated agent. What needs to be done next.")
   ask_human: Optional[str] = Field(None, description="If the Supervisor needs human input, this field contains the question to ask. Otherwise, it is None.")

from langchain.agents import create_agent

# Define structured LLM directly
supervisor_llm = llm.with_structured_output(SupervisorResponse,method="function_calling").with_retry()

# Others get raw LLM
architect_llm = llm
