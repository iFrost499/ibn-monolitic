from langgraph.graph import StateGraph, END
from langgraph.prebuilt import ToolNode
from ibn_monolitic.common.state import AgentState
from ibn_monolitic.variants.monolith.agent import generalist_agent_node
from ibn_monolitic.common.tools import ALL_TOOLS


def should_continue(state: AgentState):
    """
    Conditional Branching Logic:
    - If the Agent wants to call a tool -> Route to 'tools'
    - If the Agent is done -> Route to END
    """
    last_message = state["messages"][-1]

    # If the LLM output contains tool_calls
    if last_message.tool_calls:
        return "tools"
    return END


# Initialize Graph
workflow = StateGraph(AgentState)

# 1. Add Nodes
workflow.add_node("generalist_agent", generalist_agent_node)
workflow.add_node("tools", ToolNode(ALL_TOOLS))

# 2. Define Entry Point
workflow.set_entry_point("generalist_agent")

# 3. Define Edges
# From Agent, we either go to Tools or End
workflow.add_conditional_edges(
    "generalist_agent", should_continue, {"tools": "tools", END: END}
)

# 4. Define the Cycle (The "Self-Healing" Loop)
# After a tool runs (context, validation, or execution), return to Agent
workflow.add_edge("tools", "generalist_agent")

# Compile the graph
app = workflow.compile()
