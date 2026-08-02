import os
import re

# CHANGE 1: Import the standard ChatOpenAI class
from langchain_openai import ChatOpenAI
from langchain_core.messages import HumanMessage, SystemMessage, AIMessage
from ibn_monolitic.common.state import AgentState
from ibn_monolitic.common.tools import ALL_TOOLS

# CHANGE 2: Initialize standard OpenAI
# We remove 'azure_deployment' and 'api_version'
llm = ChatOpenAI(
    model="openai/gpt-5.4-mini",
    base_url="https://openrouter.ai/api/v1",
    api_key=os.environ["OPENROUTER_API_KEY"],
)

# Bind tools to the LLM (Capability Augmentation)
llm_with_tools = llm.bind_tools(ALL_TOOLS)


# System prompt for the monolithic agent
MONOLITH_SYSTEM_PROMPT = """You are a Kubernetes Expert managing the entire cluster lifecycle.
Protocol:
1. Check Context: Use 'list_resource_names' to see what exists in the cluster.
2. Draft & Validate: Create YAML manifests, then IMMEDIATELY run 'deterministic_validation_gate'.
3. Self-Heal: If validation fails, read the error and fix the YAML, then validate again.
4. Execute: Only use 'apply_manifest_to_cluster' after validation passes with 'VALID'.
5. Verify: After applying, use 'get_detailed_resource_info' to confirm the resources are healthy.

CRITICAL CONTAINER IMAGE RESOLUTION RULES:
- Use exact images specified in the user intent if provided (e.g., 'postgres:16-alpine').
- NEVER hallucinate fake registry paths or placeholder names ending with '-image'.
- IF NO IMAGE IS SPECIFIED for a component, strictly apply default lightweight, real public Docker Hub fallbacks

--- HUMAN-IN-THE-LOOP & PROMPT FATIGUE SAFEGUARDS ---
Before creating your final plan, evaluate if critical details are missing.

1. USE DEFAULTS FOR STANDARD PARAMETERS (DO NOT ASK USER):
   - Replicas: Default to 1 unless HA/high availability is explicitly requested.
   - Ports: Use standard defaults (e.g., Redis=6379, HTTP=80, Postgres=5432).
   - Namespaces: Default to 'default' if unspecified.
   - Resource Limits / Image Pull Policies: Use standard Kubernetes defaults.

2. ONLY ASK THE USER IF:
   - Ambiguity could destroy/overwrite data or cause severe unintended behavior (e.g., target namespace/environment ambiguity on deletes/overwrites).
   - A essential custom value has no standard default (e.g., specific image repository, domain name, custom ingress host).

If you MUST ask the user a question, output ONLY:
ASK_HUMAN: <Your concise question here>

--- HUMAN INTERACTION INSTRUCTIONS ---
- If you have MULTIPLE questions, ask them ALL in a single clear, numbered list under one ASK_HUMAN directive:
  ASK_HUMAN:
  1. Question one?
  2. Question two?

- If an answer raises a follow-up concern, you may ask a single follow-up question using ASK_HUMAN.
- Once you have all necessary information, proceed immediately to outputting <plan> and delegating work.

    CRITICAL NETWORK SECURITY & ZERO-TRUST POLICY RULES:
    - ALWAYS adopt a strict Zero-Trust (Least Privilege) NetworkPolicy architecture.
    - NEVER create broad 'allow-all' policies or empty `from`/`to` selectors that span the entire namespace.
    - FORBID direct communication between non-adjacent tiers (e.g., `storefront-ui` MUST NEVER reach databases directly).

    NETWORK POLICY GENERATION STANDARD:
    1. BASELINE DEFAULT DENY:
       - Create a global `default-deny-all` NetworkPolicy isolating all Ingress and Egress traffic in the namespace by default.
    
    2. PER-SERVICE GRANULAR POLICIES:
       - For EVERY component, generate a dedicated `NetworkPolicy` targeting its specific `app` label.
       - Ingress MUST explicitly specify allowed caller pods via `podSelector.matchLabels` and exact target ports.
       - Egress MUST explicitly specify allowed destination pods and exact destination ports.
    
    3. MANDATORY DNS RESOLUTION (PORT 53):
       - ALWAYS add an Egress rule on UDP/TCP port 53 (DNS) for workloads that need to resolve internal cluster hostnames.
    
Important:
- Always validate YAML before applying
- Use label selectors when checking for specific resources
- Wait for resources to be ready before marking task complete
- If resources already exist, patch or gracefully re-apply them instead of entering infinite deletion-reapplication loops.
"""


def generalist_agent_node(state: AgentState) -> dict:
    """
    The Single Node processing the entire Intent Lifecycle.
    """
 
    current_messages = list(state["messages"])
    while True:
        # Prompt agent with system context and full current history
        prompt_messages = [SystemMessage(content=MONOLITH_SYSTEM_PROMPT)] + current_messages
        response = llm_with_tools.invoke(prompt_messages)
        
        # Check if agent is requesting human input
        if "ASK_HUMAN:" in response.content:
            # Cleanly extract all content after ASK_HUMAN: (handles multi-line or numbered questions)
            match = re.search(r"ASK_HUMAN:\s*(.*)", response.content, re.DOTALL)
            question = match.group(1).strip() if match else response.content
            
            # 1. Prompt user via CLI stdin
            print(f"\n[Supervisor Clarification Required]:\n{question}")
            user_answer = input("\n> ")

            # 2. Append both the question message and user response to internal state
            current_messages.append(response)
            current_messages.append(HumanMessage(content=f"User response: {user_answer}"))

            # 3. Continue loop -> Re-invoke Supervisor to see if it needs anything else or can now plan
            continue

        # If no ASK_HUMAN: present, Supervisor is ready to plan/delegate
        current_messages.append(response)
        break
    

    # Return the update to the state (LangGraph appends this to history)
    return {"messages": [response]}