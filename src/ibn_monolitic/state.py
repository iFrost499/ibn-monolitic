from typing import Annotated, List, TypedDict
from langchain_core.messages import BaseMessage
import operator


class AgentState(TypedDict):
    """
    Shared State Object (Section 3.2.2).
    - messages: The Conversation History (accumulates context).
    - intent: The immutable Intent Ledger.
    - validation_failures: Circuit breaker counter.
    """

    # 'operator.add' ensures new messages are appended, not overwritten
    messages: Annotated[List[BaseMessage], operator.add]
    intent: str
    validation_failures: int
