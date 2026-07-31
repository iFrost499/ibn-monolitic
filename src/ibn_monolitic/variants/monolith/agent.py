import os

# CHANGE 1: Import the standard ChatOpenAI class
from langchain_openai import ChatOpenAI
from langchain_core.messages import ToolMessage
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
MONOLITH_SYSTEM_PROMPT = (
    "You are a Kubernetes Expert managing the entire cluster lifecycle.\n"
    "Protocol:\n"
    "1. Check Context: Use 'list_resource_names' to see what exists in the cluster.\n"
    "2. Draft & Validate: Create YAML manifests, then IMMEDIATELY run 'deterministic_validation_gate'.\n"
    "3. Self-Heal: If validation fails, read the error and fix the YAML, then validate again.\n"
    "4. Execute: Only use 'apply_manifest_to_cluster' after validation passes with 'VALID'.\n"
    "5. Verify: After applying, use 'get_detailed_resource_info' to confirm the resources are healthy.\n"
    "\n"
    "CRITICAL CONTAINER IMAGE RESOLUTION RULES:\n"
    "- Use exact images specified in the user intent if provided (e.g., 'postgres:16-alpine').\n"
    "- NEVER hallucinate fake registry paths or placeholder names ending with '-image'.\n"
    "- IF NO IMAGE IS SPECIFIED for a component, strictly apply default lightweight, real public Docker Hub fallbacks\n"
    "\n"
    "Important:\n"
    "- Always validate YAML before applying\n"
    "- Use label selectors when checking for specific resources\n"
    "- Wait for resources to be ready before marking task complete\n"
    "- If resources already exist, patch or gracefully re-apply them instead of entering infinite deletion-reapplication loops.\n"
)


def generalist_agent_node(state: AgentState) -> dict:
    """
    The Single Node processing the entire Intent Lifecycle.
    """
    messages = state["messages"]
    
    # Inject system prompt if this is the first message
    if len(messages) == 1:
        from langchain_core.messages import SystemMessage
        messages = [SystemMessage(content=MONOLITH_SYSTEM_PROMPT)] + messages

    # The Monolithic Agent "Thinks" and generates a response/tool call
    response = llm_with_tools.invoke(messages)

    # Return the update to the state (LangGraph appends this to history)
    return {"messages": [response]}