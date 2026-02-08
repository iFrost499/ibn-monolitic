import os

# CHANGE 1: Import the standard ChatOpenAI class
from langchain_openai import ChatOpenAI
from langchain_core.messages import ToolMessage
from ibn_monolitic.common.state import AgentState
from ibn_monolitic.common.tools import ALL_TOOLS

# CHANGE 2: Initialize standard OpenAI
# We remove 'azure_deployment' and 'api_version'
llm = ChatOpenAI(
    model="openai/gpt-4o-mini",
    base_url="https://openrouter.ai/api/v1",
    api_key=os.environ["OPENROUTER_API_KEY"],
)

# Bind tools to the LLM (Capability Augmentation)
llm_with_tools = llm.bind_tools(ALL_TOOLS)


def generalist_agent_node(state: AgentState) -> dict:
    """
    The Single Node processing the entire Intent Lifecycle.
    """
    messages = state["messages"]

    # The Monolithic Agent "Thinks" and generates a response/tool call
    response = llm_with_tools.invoke(messages)

    # Return the update to the state (LangGraph appends this to history)
    return {"messages": [response]}
