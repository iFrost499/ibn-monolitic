# Agents

## Monolith

```mermaid
graph TD
    START([Start])
    Agent[generalist_agent]
    Cond{should_continue?}
    Tools[tools / ToolNode]
    FINISH([END])

    START --> Agent
    Agent --> Cond
    
    Cond -- tool_calls present --> Tools
    Cond -- no tool_calls --> FINISH
    
    Tools -->|Return Result| Agent

    %% Apply Classes
    class START,FINISH startEnd
    class Agent agent
    class Cond decision
    class Tools tools

    %% Styling Definitions
    classDef startEnd fill:#2d3748,stroke:#cbd5e0,stroke-width:2px,color:#fff,font-weight:bold;
    classDef agent fill:#3182ce,stroke:#63b3ed,stroke-width:2px,color:#fff,font-weight:bold;
    classDef tools fill:#d69e2e,stroke:#f6e05e,stroke-width:2px,color:#fff,font-weight:bold;
    classDef decision fill:#4a5568,stroke:#a0aec0,stroke-width:2px,color:#fff,stroke-dasharray: 5 5;
```

## Hierarchical

```mermaid
graph TD
    START([Start])
    Supervisor[supervisor]
    SupCond{supervisor_router}
    
    Inspector[inspector]
    Operator[operator]
    Architect[architect]
    Troubleshooter[troubleshooter]
    
    InspCond{worker_router}
    OpCond{worker_router}
    
    Tools[tools / ToolNode]
    ToolCond{tools_router}
    
    FINISH([END])

    %% Entry
    START --> Supervisor
    Supervisor --> SupCond

    %% Supervisor Delegation Routes
    SupCond -- DELEGATE_TO: Inspector --> Inspector
    SupCond -- DELEGATE_TO: Operator --> Operator
    SupCond -- DELEGATE_TO: Architect --> Architect
    SupCond -- DELEGATE_TO: Troubleshooter --> Troubleshooter
    SupCond -- TASK COMPLETE / Fallback --> FINISH

    %% Direct Return Workers
    Architect --> Supervisor
    Troubleshooter --> Supervisor

    %% Workers with Tool Logic
    Inspector --> InspCond
    InspCond -- tool_calls present --> Tools
    InspCond -- no tool_calls --> Supervisor

    Operator --> OpCond
    OpCond -- tool_calls present --> Tools
    OpCond -- no tool_calls --> Supervisor

    %% Tool Routing Back to Invoker
    Tools --> ToolCond
    ToolCond -- current_agent: inspector --> Inspector
    ToolCond -- current_agent: operator --> Operator
    ToolCond -- Fallback --> Supervisor

    %% Apply Classes
    class START,FINISH startEnd
    class Supervisor supervisor
    class Inspector,Operator,Architect,Troubleshooter worker
    class SupCond,InspCond,OpCond,ToolCond decision
    class Tools tools

    %% Styling Definitions
    classDef startEnd fill:#2d3748,stroke:#cbd5e0,stroke-width:2px,color:#fff,font-weight:bold;
    classDef supervisor fill:#805ad5,stroke:#b794f4,stroke-width:2px,color:#fff,font-weight:bold;
    classDef worker fill:#3182ce,stroke:#63b3ed,stroke-width:2px,color:#fff,font-weight:bold;
    classDef tools fill:#d69e2e,stroke:#f6e05e,stroke-width:2px,color:#fff,font-weight:bold;
    classDef decision fill:#4a5568,stroke:#a0aec0,stroke-width:2px,color:#fff,stroke-dasharray: 5 5;
```