# 🏗️ ClaimFlow AI — System Architecture

## Overview

ClaimFlow AI is a multi-agent insurance claims processing system that uses **UiPath Maestro Case** as the orchestration and governance layer. It coordinates 6 specialized AI agents built across 3 frameworks (UiPath, LangChain, CrewAI) to process insurance claims from intake to settlement.

## Design Principles

1. **Agent Specialization** — Each agent has a single, well-defined responsibility
2. **Human-in-the-Loop** — Critical decisions always involve human oversight
3. **Fail-Safe Design** — Graceful degradation when external services are unavailable
4. **Audit Everything** — Complete audit trail for regulatory compliance
5. **Platform Orchestration** — UiPath Maestro Case coordinates all agents

## Component Architecture

```mermaid
graph TB
    subgraph "API Layer"
        API["FastAPI Application<br/>main.py"]
    end

    subgraph "Orchestration Layer"
        ORC["Claims Orchestrator<br/>orchestrator.py"]
    end

    subgraph "Agent Layer"
        TRI["Triage Agent<br/>Rule-based + Keywords"]
        FRD["Fraud Detection Agent<br/>LangChain + GPT-4o"]
        CMP["Compliance Agent<br/>Python SDK"]
        COM["Communication Agent<br/>CrewAI"]
    end

    subgraph "UiPath Platform"
        MAC["Maestro Case<br/>Stage Management"]
        AB["Agent Builder<br/>Intake + Triage"]
        IDP["Document Understanding<br/>Data Extraction"]
        AC["Action Center<br/>Human Review"]
        RPA["RPA Bots<br/>Payment Processing"]
        APIw["API Workflows<br/>CRM Integration"]
    end

    API --> ORC
    ORC --> TRI
    ORC --> FRD
    ORC --> CMP
    ORC --> COM
    ORC --> MAC
    MAC --> AB
    MAC --> IDP
    MAC --> AC
    MAC --> RPA
    MAC --> APIw
```

## Maestro Case Configuration

### Stage Definitions

| Stage | Type | Actor | SLA |
|-------|------|-------|-----|
| INTAKE | Automated | Document Intake Agent | 1 hour |
| TRIAGE | Automated | Triage Agent | 30 min |
| INVESTIGATION | Automated | Fraud + Compliance Agents | 2 hours |
| FRAUD_REVIEW | Human | Special Investigator | 24 hours |
| ASSESSMENT | Automated | Settlement Agent | 1 hour |
| ADJUSTER_REVIEW | Human | Claims Adjuster | 8 hours |
| SETTLEMENT | Automated | Communication Agent | 30 min |
| PAYMENT | Automated | Payment Bot | 1 hour |
| CLOSED | Terminal | System | — |
| DENIED | Terminal | System | — |
| APPEAL | Human | Independent Reviewer | 48 hours |

### Transition Rules

```mermaid
stateDiagram-v2
    [*] --> INTAKE
    INTAKE --> TRIAGE: Documents processed
    TRIAGE --> INVESTIGATION: Classified
    INVESTIGATION --> FRAUD_REVIEW: Risk > 70%
    INVESTIGATION --> ADJUSTER_REVIEW: 30% < Risk ≤ 70%
    INVESTIGATION --> ASSESSMENT: Risk ≤ 30%
    FRAUD_REVIEW --> ASSESSMENT: Cleared by investigator
    FRAUD_REVIEW --> DENIED: Fraud confirmed
    ADJUSTER_REVIEW --> SETTLEMENT: Approved
    ASSESSMENT --> SETTLEMENT: Amount ≤ auto-approve limit
    ASSESSMENT --> ADJUSTER_REVIEW: Amount > auto-approve limit
    SETTLEMENT --> PAYMENT: Offer generated
    PAYMENT --> CLOSED: Payment processed
    DENIED --> APPEAL: Customer appeals
    APPEAL --> INVESTIGATION: Re-opened
```

## Error Handling Strategy

| Scenario | Strategy |
|----------|----------|
| LLM API unavailable | Fall back to mock/demo mode |
| Document extraction fails | Flag for manual review |
| Payment gateway timeout | Retry with exponential backoff (3 attempts) |
| Agent throws exception | Default to ADJUSTER_REVIEW |
| SLA breach | Auto-escalate to supervisor |

## Data Flow

```
Claim Submission
    → Document Understanding (IDP) extracts structured data
    → Triage Agent classifies type, severity, priority
    → Fraud Agent + Compliance Agent run in parallel
    → Risk-based routing (auto/adjuster/investigator)
    → Settlement calculation
    → Customer communication
    → Payment processing
    → Case closed with full audit trail
```

## Security Considerations

- All API keys stored in environment variables (never committed)
- UiPath Automation Cloud handles authentication and authorization
- Audit trail provides complete decision lineage
- HITL gates prevent unauthorized automated decisions on high-value claims
- Data encryption in transit (HTTPS) and at rest (UiPath platform)
