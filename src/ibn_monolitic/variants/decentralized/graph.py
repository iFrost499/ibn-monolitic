from typing import Literal
from langgraph.graph import StateGraph, END
from langgraph.prebuilt import ToolNode
from langchain_core.messages import HumanMessage

from ibn_monolitic.common.state import AgentState
from ibn_monolitic.common.tools import ALL_TOOLS
from ibn_monolitic.variants.decentralized.agent import llm_with_tools, ANALYSIS_PROMPT, MANIFEST_PROMPT, VALIDATION_PROMPT

# --- Node Functions ---

def analysis_node(state: AgentState):
    """Handles cluster analysis (read-only)."""
    messages = [HumanMessage(content=ANALYSIS_PROMPT)] + state["messages"]
    response = llm_with_tools.invoke(messages)
    return {"messages": [response], "current_agent": "analysis"}

def manifest_node(state: AgentState):
    """Handles manifest generation."""
    messages = [HumanMessage(content=MANIFEST_PROMPT)] + state["messages"]
    response = llm_with_tools.invoke(messages)
    return {"messages": [response], "current_agent": "manifest"}

def validation_node(state: AgentState):
    """Handles validation and execution."""
    messages = [HumanMessage(content=VALIDATION_PROMPT)] + state["messages"]
    response = llm_with_tools.invoke(messages)
    return {"messages": [response], "current_agent": "validation"}

# --- Routing Logic (Decentralized Decision Making) ---

def router(state: AgentState) -> Literal["tools", "analysis", "manifest", "validation", "__end__"]:
    last_message = state["messages"][-1]
    
    # 1. If LLM wants to use a tool, go to tools node
    if last_message.tool_calls:
        return "tools"
    
    # 2. Peer-to-Peer handoff logic based on content keywords
    content = last_message.content.lower()
    
    # Check for explicit handoff signals
    if "handoff to manifest generator" in content or "manifest generator" in content:
        return "manifest"
    if "handoff to validation agent" in content or "validation agent" in content:
        return "validation"
    if "handoff to analysis agent" in content or "analysis agent" in content:
        return "analysis"
    
    # Check for task completion
    if "task complete" in content or "orchestration complete" in content:
        return END
    
    return END

def tools_router(state: AgentState) -> Literal["analysis", "manifest", "validation"]:
    """Routes back to the agent that called the tool."""
    current_agent = state.get("current_agent", "analysis")
    return current_agent

# --- Graph Construction (Section 3.2.1) ---

workflow = StateGraph(AgentState)

workflow.add_node("analysis", analysis_node)
workflow.add_node("manifest", manifest_node)
workflow.add_node("validation", validation_node)
workflow.add_node("tools", ToolNode(ALL_TOOLS))

# Peer-to-Peer Transitions
workflow.set_entry_point("analysis") # Start with analysis

workflow.add_conditional_edges("analysis", router)
workflow.add_conditional_edges("manifest", router)
workflow.add_conditional_edges("validation", router)

# Tool loop returns to the agent that called it
workflow.add_conditional_edges("tools", tools_router)

app = workflow.compile()