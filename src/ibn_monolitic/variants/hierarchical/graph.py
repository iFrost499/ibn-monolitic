import re
from typing import Literal
from langgraph.graph import StateGraph, END
from langgraph.prebuilt import ToolNode
from langchain_core.messages import HumanMessage, SystemMessage, AIMessage

from ibn_monolitic.common.state import AgentState
from ibn_monolitic.common.tools import ALL_TOOLS
from ibn_monolitic.variants.hierarchical.agent import (
    supervisor_llm, 
    inspector_llm, 
    operator_llm, 
    architect_llm, 
    troubleshooter_llm,
    SUPERVISOR_PROMPT,
    INSPECTOR_PROMPT,
    OPERATOR_PROMPT,
    ARCHITECT_PROMPT,
    TROUBLESHOOTER_PROMPT
)

# --- Node Functions ---

def supervisor_node(state: AgentState):
    """The Brain - Decides what to do next."""
    messages = [SystemMessage(content=SUPERVISOR_PROMPT)] + state["messages"]
    response = supervisor_llm.invoke(messages)
    return {"messages": [response], "current_agent": "supervisor"}

def supervisor_node(state: AgentState):
    """The Supervisor - Plan, Delegate, and Clarify via CLI input."""
    # Track local message state for the interaction loop
    current_messages = list(state["messages"])

    while True:
        # Prompt Supervisor with system context and full current history
        prompt_messages = [SystemMessage(content=SUPERVISOR_PROMPT)] + current_messages
        response = supervisor_llm.invoke(prompt_messages)
        
        # Check if Supervisor is requesting human input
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

    # Return updated message state back to LangGraph
    return {"messages": current_messages, "current_agent": "supervisor"}

def inspector_node(state: AgentState):
    """The Inspector - Read Only."""
    messages = [SystemMessage(content=INSPECTOR_PROMPT)] + state["messages"]
    response = inspector_llm.invoke(messages)
    return {"messages": [response], "current_agent": "inspector"}

def operator_node(state: AgentState):
    """The Operator - Write Access."""
    messages = [SystemMessage(content=OPERATOR_PROMPT)] + state["messages"]
    response = operator_llm.invoke(messages)
    return {"messages": [response], "current_agent": "operator"}

def architect_node(state: AgentState):
    """The Architect - Manifest Generation."""
    messages = [SystemMessage(content=ARCHITECT_PROMPT)] + state["messages"]
    response = architect_llm.invoke(messages)
    return {"messages": [response], "current_agent": "architect"}

def troubleshooter_node(state: AgentState):
    """The Troubleshooter - Recovery Loop."""
    messages = [SystemMessage(content=TROUBLESHOOTER_PROMPT)] + state["messages"]
    response = troubleshooter_llm.invoke(messages)
    return {"messages": [response], "current_agent": "troubleshooter"}

# --- Routing Logic ---

def supervisor_router(state: AgentState) -> Literal["inspector", "operator", "architect", "troubleshooter", "__end__"]:
    last_message = state["messages"][-1]
    content = last_message.content
    
    if "TASK COMPLETE" in content:
        return END
    
    if "DELEGATE_TO: Inspector" in content:
        return "inspector"
    if "DELEGATE_TO: Operator" in content:
        return "operator"
    if "DELEGATE_TO: Architect" in content:
        return "architect"
    if "DELEGATE_TO: Troubleshooter" in content:
        return "troubleshooter"
    
    # Fallback or default behavior (maybe loop back if unclear, but for now END to avoid infinite loop of confusion)
    # Ideally should prompt Supervisor again, but we assume it follows protocol.
    return END

def worker_router(state: AgentState) -> Literal["tools", "supervisor"]:
    last_message = state["messages"][-1]
    
    if last_message.tool_calls:
        return "tools"
    
    return "supervisor"

def tools_router(state: AgentState) -> Literal["inspector", "operator"]:
    """Routes back to the agent that called the tool."""
    current_agent = state.get("current_agent")
    if current_agent == "inspector":
        return "inspector"
    elif current_agent == "operator":
        return "operator"
    # Default fallback
    return "supervisor"

# --- Graph Construction ---

workflow = StateGraph(AgentState)

workflow.add_node("supervisor", supervisor_node)
workflow.add_node("inspector", inspector_node)
workflow.add_node("operator", operator_node)
workflow.add_node("architect", architect_node)
workflow.add_node("troubleshooter", troubleshooter_node)
workflow.add_node("tools", ToolNode(ALL_TOOLS))

# Edges for Supervisor
workflow.set_entry_point("supervisor")
workflow.add_conditional_edges("supervisor", supervisor_router)

# Edges for Workers (Architect & Troubleshooter -> Supervisor)
workflow.add_edge("architect", "supervisor")
workflow.add_edge("troubleshooter", "supervisor")

# Edges for Tool-Using Workers (Inspector & Operator)
workflow.add_conditional_edges("inspector", worker_router)
workflow.add_conditional_edges("operator", worker_router)

# Edges for Tools
workflow.add_conditional_edges("tools", tools_router)

app = workflow.compile()
