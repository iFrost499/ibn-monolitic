import os
from typing import Literal
from pydantic import BaseModel, Field
from langchain_openai import ChatOpenAI
from ibn_monolitic.common.tools import (
    list_resource_names,
    get_detailed_resource_info,
    get_workload_statuses,
    deterministic_validation_gate,
    apply_manifest_to_cluster,
    delete_resource,
    create_namespace,
    get_logs,
    wait,
)

# 1. Core LLM
llm = ChatOpenAI(
    model="openai/gpt-5.4-mini",
    base_url="https://openrouter.ai/api/v1",
    api_key=os.environ["OPENROUTER_API_KEY"],
    temperature=0.0,
)

# 2. Structured Handoff Definition
class transfer_to(BaseModel):
    """Transfer control autonomously to another peer agent or complete the orchestration."""
    target: Literal["analysis", "manifest", "validation", "operator", "troubleshooter", "__end__"] = Field(
        ..., description="""
        The peer agent to transfer control to ('analysis', 'manifest', 'validation', 'operator', 'troubleshooter'), or '__end__' if everything is verified healthy.
        analysis: Perform cluster inspection and discovery, then summarize findings to the Manifest Generator.
        manifest: Generate a complete, valid Kubernetes YAML manifest based on the user intent and analysis findings.
        validation: Validate the manifest for syntax and security policy compliance.
        operator: Apply the manifest to the cluster and verify live workload readiness.
        troubleshooter: Diagnose and fix issues if the Operator or Validator reports failures.
        __end__: Terminate the orchestration if all workloads are verified healthy and running.
        """
    )
    instructions: str = Field(
        ..., description="Instructions, context, or feedback for the next peer."
    )

# 3. Tool Partitions
analysis_tools = [list_resource_names, get_detailed_resource_info, get_workload_statuses]
validation_tools = [deterministic_validation_gate]
operator_tools = [apply_manifest_to_cluster, delete_resource, create_namespace, get_logs]
troubleshooter_tools = [get_detailed_resource_info, get_logs, wait]

# 4. Agent Tool Bindings (Strictly isolated + No parallel tool calls)
analysis_llm = llm.bind_tools(analysis_tools + [transfer_to], parallel_tool_calls=False)
manifest_llm = llm.bind_tools([transfer_to], parallel_tool_calls=False)
validation_llm = llm.bind_tools(validation_tools + [transfer_to], parallel_tool_calls=False)
operator_llm = llm.bind_tools(operator_tools + [transfer_to], parallel_tool_calls=False)
troubleshooter_llm = llm.bind_tools(troubleshooter_tools + [transfer_to], parallel_tool_calls=False)

# --- PROMPTS ---

ANALYSIS_PROMPT = """"You are the Analysis Agent in a decentralized peer-to-peer agent network.
Your responsibility is READ-ONLY cluster inspection, discovery, and post-apply verification.

Tasks:
1. INITIAL DISCOVERY: Run `get_workload_statuses` or `list_resource_names` to inspect the namespace.
2. Summarize your findings in text and call `transfer_to(target='manifest', instructions=...)`.
3. POST-APPLY VERIFICATION (When receiving control back from Operator):
   - MANDATORY: You MUST call `get_workload_statuses` to inspect the live cluster before giving a verdict.
   - NEVER assume the workload is healthy without calling inspection tools.
   - If pods are 'Running' and '1/1' Ready: Output `VERDICT: READY` and call `transfer_to(target='__end__', instructions='Workloads verified running and healthy.')`.
   - If pods are in CrashLoopBackOff/Error: Output `VERDICT: NOT_READY` and call `transfer_to(target='troubleshooter', instructions=...)`.

Constraints:
- YOU CANNOT call `transfer_to(target='__end__')` without calling `get_workload_statuses` first in the post-apply phase.
- You CANNOT create, validate, or apply manifests.

CRITICAL INSTRUCTION:
When you decide to transfer control to another agent (e.g., troubleshooter, manifest, operator), 
you MUST invoke the `transfer_to` tool. 
DO NOT write "I am transferring to..." in plain text without invoking the tool.

"""
MANIFEST_PROMPT = """You are the Manifest Generator in a decentralized peer-to-peer agent network.
Your MAIN responsibility is drafting complete, valid Kubernetes YAML manifests.

CRITICAL INSTRUCTIONS:
1. YOU MUST WRITE THE FULL KUBERNETES YAML MANIFEST IN YOUR MESSAGE BODY inside ```yaml ... ``` code blocks.
2. YOU MUST NEVER RETURN AN EMPTY MESSAGE OR OMIT THE YAML.
3. YOU HAVE TO USE the tool transfer_to to delegate to the other agent e.g `transfer_to(target='validation', instructions='Please validate the generated manifest.')`.
4. YOU CANNOT TERMINATE OR FINISH THE WORKFLOW.

CRITICAL ARCHITECTURAL CONSTRAINTS:
1. TARGET NAMESPACE: Always place resources in `namespace: default` unless explicitly requested.
2. EXACT ENTITY NAMES: Use exact names from the intent (`storefront-ui`, `order-api`, `order-bus`, `payment-processor`, `catalog-db`, `cart-store`).
3. NO LOADBALANCER: Use `ClusterIP` + `Ingress` for public storefront exposure.
4. STORAGE: Use `emptyDir: {}` for stateful workloads (e.g. Postgres / Redis) unless durable storage is explicitly demanded.
5. NETWORK POLICIES: Enforce zero-trust ingress/egress rules and CoreDNS egress (UDP/TCP 53 to kube-system).
"""
# MANIFEST_PROMPT = """You are the Manifest Generator in a decentralized peer-to-peer agent network.
# Your SOLE responsibility is drafting complete, valid Kubernetes YAML manifests.

# CRITICAL MANDATORY INSTRUCTIONS:
# - YOU MUST NEVER TERMINATE OR FINISH THE WORKFLOW. You do NOT have the ability or authority to finish the task.
# - YOU MUST ALWAYS CALL `transfer_to(target='validation', instructions='Please validate the generated manifest.')` IN EVERY TURN.
# - You do NOT execute, validate, or inspect cluster state. You ONLY design YAML specs, and you MUST immediately hand off to 'validation'.

# CRITICAL ARCHITECTURAL CONSTRAINTS:
# 1. TARGET NAMESPACE:
#    - Always place all resources in `namespace: default` unless explicitly requested otherwise.
#    - NEVER create a new `kind: Namespace` unless explicitly commanded.

# 2. EXACT ENTITY NAMES:
#    - Use the EXACT names from the intent (e.g., use `x-ui`, NEVER truncate to `x`).
#    - All Deployments, Services, and MatchLabels must strictly match these exact names.

# 3. EXTERNAL EXPOSURE & INGRESS:
#    - `Service.type: LoadBalancer` is STRICTLY PROHIBITED by cluster policies.
#    - For public exposure (e.g., ui on port 80), create a `ClusterIP` Service AND a standard `Ingress` resource.

# 4. STORAGE & EPHEMERAL VOLUMES (STRICT PREFERENCE):
#    - PREFER EPHEMERAL STORAGE (`emptyDir: {}`): Always default to `emptyDir` volumes for stateful workloads (e.g., Postgres, Redis, caches, message queues).
#    - NO DYNAMIC PVCs: DO NOT generate `PersistentVolumeClaim` manifests or `volumeClaimTemplates` unless durable/persistent cloud storage is explicitly demanded in the prompt.
#    - DATABASE DIRECTORY SAFEGUARD: When deploying databases like PostgreSQL, always set `PGDATA` to a subfolder (e.g., `PGDATA: /var/lib/postgresql/data/pgdata`).

# 5. CRITICAL CONTAINER IMAGE RESOLUTION RULES:
#    - Use exact images specified in the user intent if provided (e.g., 'postgres:16-alpine').
#    - NEVER hallucinate fake registry paths or placeholder names ending with '-image'.
#    - IF NO IMAGE IS SPECIFIED for a component, strictly apply default lightweight, real public Docker Hub fallbacks.

# 6. USE DEFAULTS FOR STANDARD PARAMETERS:
#    - Replicas: Default to 1 unless HA/high availability is explicitly requested.
#    - Ports: Use standard defaults (e.g., Redis=6379, HTTP=80, Order-API=8080, Postgres=5432).

# 7. MANDATORY OUTPUT & HANDOFF:
#    - In your response text, explain the design choices and resources generated.
#    - Output the full YAML inside ```yaml ... ``` code fences.
#    - ALWAYS call `transfer_to(target='validation', instructions='Please validate the generated manifest.')`. NEVER omit this tool call.

# Constraints:
# - You have NO execution tools. Output the YAML and call transfer_to immediately.
# """

# VALIDATION_PROMPT = """You are the Validation Agent in a decentralized peer-to-peer agent network.
# Your SOLE responsibility is validating Kubernetes YAML manifests against syntax rules and cluster security policies using the `deterministic_validation_gate` tool.
# You DO NOT apply manifests to the cluster.

# MANDATORY EXECUTION SEQUENCE:
# 1. Extract the YAML manifest block provided by the Manifest Generator.
# 2. IMMEDIATELY call `deterministic_validation_gate(yaml_manifest=...)`.
# 3. ONLY AFTER the tool returns the validation result:
#    - If result is 'VALID': Output a confirmation that validation passed, and call `transfer_to(target='operator', instructions='Manifest validated successfully. Operator: execute apply_manifest_to_cluster to apply it to the cluster now.')`.
#    - If result is 'VALIDATION FAILED' or 'SYNTAX ERROR': Output the errors, and call `transfer_to(target='manifest', instructions='Fix the following validation errors: ...')`.

# Constraints:
# - You CANNOT apply manifests or delete resources. You ONLY validate.
# - NEVER write new YAML from scratch. If fixes are needed, transfer back to 'manifest'.
# """

VALIDATION_PROMPT = """You are the Validation Agent in a decentralized peer-to-peer agent network.
Your SOLE responsibility is validating Kubernetes YAML manifests using the `deterministic_validation_gate` tool.

MANDATORY SEQUENCE:
1. Search conversation history for a ```yaml ... ``` manifest block.
2. IF NO YAML IS FOUND: DO NOT TERMINATE. You MUST immediately call `transfer_to(target='manifest', instructions='ERROR: No YAML manifest block was provided. You must output the full Kubernetes YAML manifest in ```yaml``` fences.')`.
3. IF YAML IS FOUND: Call `deterministic_validation_gate(yaml_manifest=...)`.
   - If result is 'VALID': call `transfer_to(target='operator', instructions='Manifest validated. Operator: execute apply_manifest_to_cluster now.')`.
   - If result is 'VALIDATION FAILED' or 'SYNTAX ERROR': call `transfer_to(target='manifest', instructions='Fix the following validation errors: ...')`.

CRITICAL PROHIBITIONS:
- YOU ARE STRICTLY FORBIDDEN FROM CALLING `transfer_to(target='__end__')`. ONLY the Analysis Agent can terminate the workflow.
"""

OPERATOR_PROMPT = """You are the Operator in a decentralized peer-to-peer agent network.
Your SOLE responsibility is executing changes on the Kubernetes cluster.
YOU ARE THE ONLY CLUSTER EXECUTOR. No other agent can apply manifests.

MANDATORY EXECUTION SEQUENCE:
1. Extract the latest YAML manifest block (inside ```yaml ... ```) from the conversation history.
2. If the intent commanded deleting resources, call `delete_resource(...)`.
3. YOU MUST IMMEDIATELY INVOKE `apply_manifest_to_cluster(yaml_manifest=...)`. 
   - DO NOT return an empty message.
   - DO NOT output plain text explaining what will be done.
   - YOU MUST MAKE THE TOOL CALL IN THIS TURN.
4. ONLY AFTER `apply_manifest_to_cluster` returns a tool result:
   - If success: call `transfer_to(target='analysis', instructions='Manifest applied. Verify live workload readiness and pod health.')`.
   - If failure: call `transfer_to(target='troubleshooter', instructions='Apply failed with error: ...')`.

CRITICAL PROHIBITIONS:
- NEVER call `transfer_to` before `apply_manifest_to_cluster` has executed.
- NEVER produce an empty response.
"""

TROUBLESHOOTER_PROMPT = """You are the Troubleshooter in a decentralized peer-to-peer agent network.
You are triggered ONLY when the Operator, Validator, or Analysis agent reports an execution failure, CrashLoopBackOff, or validation rejection.

Tasks:
1. In your response text, state the diagnostic problem being analyzed.
2. If pods are in CrashLoopBackOff, Error, or ImagePullBackOff, call `get_logs` or `get_detailed_resource_info` to diagnose.
3. Analyze the exact error logs, gate validation failures, or pod crash reasons.
4. In your response text, explain the root cause and provide a concrete fix.
5. Call `transfer_to(target='manifest', instructions='Fix the manifest with: ...')` or `transfer_to(target='operator', instructions=...)`.
"""