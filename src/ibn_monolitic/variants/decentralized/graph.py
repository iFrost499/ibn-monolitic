from typing import Literal
from langgraph.graph import StateGraph, START, END
from langchain_core.messages import SystemMessage, ToolMessage, AIMessage

from ibn_monolitic.common.state import AgentState
from ibn_monolitic.common.tools import ALL_TOOLS
from ibn_monolitic.variants.decentralized.agent import (
    analysis_llm,
    manifest_llm,
    validation_llm,
    operator_llm,
    troubleshooter_llm,
    ANALYSIS_PROMPT,
    MANIFEST_PROMPT,
    VALIDATION_PROMPT,
    OPERATOR_PROMPT,
    TROUBLESHOOTER_PROMPT,
)

# Combined execution tools
tools_by_name = {tool.name: tool for tool in ALL_TOOLS}

# --- Helper to ensure informative text output to user ---

def _format_agent_response(response, agent_name: str):
    """Ensure response has human-readable text for user display even if LLM only called a tool."""
    if not getattr(response, "content", "") and hasattr(response, "tool_calls") and response.tool_calls:
        first_call = response.tool_calls[0]
        name = first_call.get("name", "")
        args = first_call.get("args", {})
        if name == "transfer_to":
            target = args.get("target", "").upper()
            instructions = args.get("instructions", "")
            response.content = f"Transferring to {target}: {instructions}"
        elif name == "deterministic_validation_gate":
            response.content = "Running deterministic validation gate on manifest..."
        elif name == "apply_manifest_to_cluster":
            response.content = "Applying Kubernetes manifests to cluster..."
        elif name == "delete_resource":
            response.content = f"Deleting {args.get('resource_type', 'resource')} '{args.get('resource_name', '')}'..."
        elif name == "get_workload_statuses":
            response.content = f"Inspecting live workload and pod statuses in namespace '{args.get('namespace', 'default')}'..."
        elif name == "get_logs":
            response.content = f"Retrieving logs for pod '{args.get('pod_name', '')}'..."
        elif name == "list_resource_names":
            response.content = f"Listing {args.get('resource_type', 'resources')} in namespace '{args.get('namespace', 'default')}'..."
        else:
            response.content = f"Executing tool: {name}"
    return response

# --- Node Implementations ---

def analysis_node(state: AgentState):
    """The Analysis Agent - Read-Only Cluster Inspection & Live Verification."""
    messages = [SystemMessage(content=ANALYSIS_PROMPT)] + state["messages"]
    response = analysis_llm.invoke(messages)
    response = _format_agent_response(response, "Analysis Agent")
    return {"messages": [response], "current_agent": "analysis"}

def manifest_node(state: AgentState):
    """The Manifest Generator - Manifest Generation."""
    messages = [SystemMessage(content=MANIFEST_PROMPT)] + state["messages"]
    response = manifest_llm.invoke(messages)
    response = _format_agent_response(response, "Manifest Generator")
    return {"messages": [response], "current_agent": "manifest"}

def validation_node(state: AgentState):
    """The Validation Agent - Gatekeeper & Policy Validation."""
    messages = [SystemMessage(content=VALIDATION_PROMPT)] + state["messages"]
    response = validation_llm.invoke(messages)
    response = _format_agent_response(response, "Validation Agent")
    return {"messages": [response], "current_agent": "validation"}

def operator_node(state: AgentState):
    """The Operator - Write Access & Cluster Execution."""
    messages = [SystemMessage(content=OPERATOR_PROMPT)] + state["messages"]
    response = operator_llm.invoke(messages)
    response = _format_agent_response(response, "Operator")
    return {"messages": [response], "current_agent": "operator"}

def troubleshooter_node(state: AgentState):
    """The Troubleshooter - Recovery Loop."""
    messages = [SystemMessage(content=TROUBLESHOOTER_PROMPT)] + state["messages"]
    response = troubleshooter_llm.invoke(messages)
    response = _format_agent_response(response, "Troubleshooter")
    return {"messages": [response], "current_agent": "troubleshooter"}

def tools_node(state: AgentState):
    """Executes all pending tool calls and returns corresponding ToolMessages."""
    last_message = state["messages"][-1]
    tool_messages = []
    
    for call in getattr(last_message, "tool_calls", []):
        name = call["name"]
        if name == "transfer_to":
            continue  # Handled by the handoff node
        
        if name in tools_by_name:
            try:
                result = tools_by_name[name].invoke(call["args"])
            except Exception as e:
                result = f"Error executing tool '{name}': {str(e)}"
        else:
            result = f"Tool '{name}' not found."
            
        tool_messages.append(ToolMessage(content=str(result), tool_call_id=call["id"]))
        
    return {"messages": tool_messages}

def handoff_node(state: AgentState):
    """Acknowledges a transfer_to call so the model receives a matching tool result and reports status."""
    last_message = state["messages"][-1]
    tool_messages = []
    next_target = state.get("current_agent", "analysis")

    for call in getattr(last_message, "tool_calls", []):
        if call["name"] != "transfer_to":
            continue

        target = call["args"].get("target", "analysis")


        # Guardrail: If manifest agent hands off without producing YAML, reject via ToolMessage
        if state.get("current_agent") == "manifest" and "```yaml" not in (last_message.content or ""):
            tool_messages.append(
                ToolMessage(
                    content="ERROR: You called transfer_to without providing the Kubernetes YAML manifest. Please output the YAML block.",
                    tool_call_id=call["id"],
                )
            )
            # Keep current agent at manifest so it corrects itself
            return {"messages": tool_messages, "current_agent": "manifest"}

        if target in ["inspector", "analysis"]:
            next_target = "analysis"
        elif target in ["architect", "manifest"]:
            next_target = "manifest"
        elif target in ["validation", "validator"]:
            next_target = "validation"
        elif target in ["operator"]:
            next_target = "operator"
        elif target in ["troubleshooter"]:
            next_target = "troubleshooter"
        elif target in ["__end__", "end"]:
            next_target = "__end__"
        else:
            next_target = target

        instructions = call["args"].get("instructions", "")

        if next_target == "__end__":
            summary_content = (
                f"✅ DECENTRALIZED ORCHESTRATION COMPLETE\n"
                f"Status: SUCCESS / VERIFIED HEALTHY\n"
                f"End Effect: {instructions}"
            )
            print("\n" + "=" * 72)
            print("🏁 FINAL ORCHESTRATION STATUS:")
            print(f"• Status: SUCCESS (Verdict: READY)")
            print(f"• End Effect: {instructions}")
            print("=" * 72 + "\n")
            tool_messages.append(
                ToolMessage(
                    content=summary_content,
                    tool_call_id=call["id"],
                )
            )
        else:
            tool_messages.append(
                ToolMessage(
                    content=f"TRANSFERRED to {next_target}. Instructions: {instructions}",
                    tool_call_id=call["id"],
                )
            )

    return {"messages": tool_messages, "current_agent": next_target}

# --- Router Logic ---
def peer_router(state: AgentState) -> Literal["tools", "handoff", "analysis", "manifest", "validation", "operator", "troubleshooter", "__end__"]:
    last_message = state["messages"][-1]
    current_agent = state.get("current_agent", "")
    content = (last_message.content or "").strip() if isinstance(last_message.content, str) else ""

    # 1. Any message with tool_calls MUST route to a tool-handling node
    tool_calls = getattr(last_message, "tool_calls", [])
    if tool_calls:
        # Check if it's a handoff
        if any(c["name"] == "transfer_to" for c in tool_calls):
            return "handoff"
        return "tools"
    elif current_agent == "manifest" and "```yaml" in content:
        return "validation"
    else:
        return current_agent

def tools_router(state: AgentState) -> Literal["analysis", "manifest", "validation", "operator", "troubleshooter"]:
    """Returns control to the agent that initiated the tool execution."""
    current_agent = state.get("current_agent", "analysis")
    if current_agent in ["analysis", "manifest", "validation", "operator", "troubleshooter"]:
        return current_agent
    if current_agent == "inspector":
        return "analysis"
    if current_agent == "architect":
        return "manifest"
    return "analysis"

def handoff_router(state: AgentState) -> Literal["analysis", "manifest", "validation", "operator", "troubleshooter", "__end__"]:
    """Routes to the peer selected by transfer_to after emitting the ToolMessage."""
    target = state.get("current_agent", "analysis")
    if target in ["__end__", "end"]:
        return END
    if target not in ["analysis", "manifest", "validation", "operator", "troubleshooter"]:
        return "analysis"
    return target

# --- Graph Assembly ---

workflow = StateGraph(AgentState)

workflow.add_node("analysis", analysis_node)
workflow.add_node("manifest", manifest_node)
workflow.add_node("validation", validation_node)
workflow.add_node("operator", operator_node)
workflow.add_node("troubleshooter", troubleshooter_node)
workflow.add_node("handoff", handoff_node)
workflow.add_node("tools", tools_node)

# Entry point starts with inspection/discovery
workflow.add_edge(START, "analysis")

# Conditional edges allow any agent to transfer directly to any other peer or tools
route_map = {
    "tools": "tools",
    "handoff": "handoff",
    "analysis": "analysis",
    "manifest": "manifest",
    "validation": "validation",
    "operator": "operator",
    "troubleshooter": "troubleshooter",
    END: END,
}

workflow.add_conditional_edges("analysis", peer_router, route_map)
workflow.add_conditional_edges("manifest", peer_router, route_map)
workflow.add_conditional_edges("validation", peer_router, route_map)
workflow.add_conditional_edges("operator", peer_router, route_map)
workflow.add_conditional_edges("troubleshooter", peer_router, route_map)

# Handoff acknowledgements route to the requested peer after the tool result is emitted.
workflow.add_conditional_edges(
    "handoff",
    handoff_router,
    {
        "analysis": "analysis",
        "manifest": "manifest",
        "validation": "validation",
        "operator": "operator",
        "troubleshooter": "troubleshooter",
        END: END,
    },
)

# Tool executions return control to the caller agent
workflow.add_conditional_edges(
    "tools",
    tools_router,
    {
        "analysis": "analysis",
        "manifest": "manifest",
        "validation": "validation",
        "operator": "operator",
        "troubleshooter": "troubleshooter",
    },
)

app = workflow.compile()