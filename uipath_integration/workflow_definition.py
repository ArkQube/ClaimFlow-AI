"""
ClaimFlow AI — UiPath Maestro Case Workflow
=============================================
Studio Web workflow definition for connecting the Python
coded agents to UiPath Maestro Case stages.

This file provides the workflow XAML logic as documentation.
Import this into Studio Web to create the orchestration workflow.
"""

# =================================================================
# WORKFLOW DEFINITION (for Studio Web import)
# =================================================================
#
# Workflow Name: ClaimFlow_MaestroCaseOrchestration
# Type: Orchestration Process (supports persistence/long-running)
#
# This workflow drives the Insurance Claim case through all stages:
#
# ┌─────────────────────────────────────────────────────────────┐
# │                    MAIN SEQUENCE                            │
# │                                                             │
# │  1. [Trigger] Case Created Event                            │
# │     └─ Read case data: ClaimId, ClaimantName, Amount, etc.  │
# │                                                             │
# │  2. [Stage: Intake]                                         │
# │     └─ Invoke Python Agent: Document Processing             │
# │     └─ Update case fields with extracted data               │
# │     └─ Transition → Triage                                  │
# │                                                             │
# │  3. [Stage: Triage]                                         │
# │     └─ Invoke Python Agent: Triage Classification           │
# │     └─ Update: ClaimType, Priority                          │
# │     └─ Transition → Investigation                           │
# │                                                             │
# │  4. [Stage: Investigation] (Parallel)                       │
# │     ├─ Invoke Python Agent: Fraud Detection                 │
# │     │  └─ Update: FraudRiskScore, FraudRiskLevel            │
# │     └─ Invoke Python Agent: Compliance Check                │
# │        └─ Update: IsCompliant                               │
# │     └─ Decision Gate:                                       │
# │        ├─ FraudRiskScore > 70 → Transition → FraudReview    │
# │        ├─ FraudRiskScore > 30 → Transition → AdjusterReview │
# │        └─ FraudRiskScore ≤ 30 → Transition → Assessment     │
# │                                                             │
# │  5. [Stage: FraudReview] (Human Task)                       │
# │     └─ Create Form Task → Action Center                     │
# │     └─ Wait for Form Task and Resume                        │
# │     └─ Decision:                                            │
# │        ├─ Approved → Transition → Assessment                │
# │        └─ Denied → Transition → Denied                      │
# │                                                             │
# │  6. [Stage: Assessment]                                     │
# │     └─ Calculate settlement amount                          │
# │     └─ Update: SettlementAmount                             │
# │     └─ Decision:                                            │
# │        ├─ Amount ≤ $5,000 → Transition → Settlement         │
# │        └─ Amount > $5,000 → Transition → AdjusterReview     │
# │                                                             │
# │  7. [Stage: AdjusterReview] (Human Task)                    │
# │     └─ Create Form Task → Action Center                     │
# │     └─ Wait for Form Task and Resume                        │
# │     └─ Decision:                                            │
# │        ├─ Approved → Transition → Settlement                │
# │        └─ Denied → Transition → Denied                      │
# │                                                             │
# │  8. [Stage: Settlement]                                     │
# │     └─ Invoke Python Agent: Generate Settlement Offer       │
# │     └─ Send communication to claimant                       │
# │     └─ Transition → Payment                                 │
# │                                                             │
# │  9. [Stage: Payment]                                        │
# │     └─ Invoke API Workflow: Process Payment                 │
# │     └─ Update: PaymentStatus                                │
# │     └─ Transition → Closed                                  │
# │                                                             │
# │  10. [Stage: Closed]                                        │
# │      └─ Send final status communication                     │
# │      └─ Archive case data                                   │
# │      └─ End                                                 │
# │                                                             │
# │  [Exception: Denied]                                        │
# │     └─ Invoke Python Agent: Generate Denial Notice          │
# │     └─ Wait for potential Appeal (with timeout)             │
# │                                                             │
# │  [Exception: Appeal]                                        │
# │     └─ Create Form Task → Independent Reviewer              │
# │     └─ Wait for Form Task and Resume                        │
# │     └─ If accepted → Transition → Investigation (re-open)   │
# │                                                             │
# └─────────────────────────────────────────────────────────────┘
#
# =================================================================
# STUDIO WEB CONFIGURATION STEPS
# =================================================================
#
# 1. In Studio Web, create a new "Case" project
# 2. Name it "InsuranceClaimCase"
# 3. In the Case Plan Designer, add all stages above
# 4. For each automated stage, add an "Invoke Code" activity
#    that calls the Python agent via HTTP:
#
#    HTTP Request Activity:
#      Method: POST
#      URL: http://localhost:8000/api/claims/{ClaimId}/process
#      (or deploy main.py as a service endpoint)
#
# 5. For human stages, add "Create Form Task" + "Wait for Form Task"
# 6. Connect transitions using the decision gates shown above
# 7. Publish to Orchestrator
#
# =================================================================
# ALTERNATIVE: Direct Python SDK Integration
# =================================================================
#
# If using UiPath Python SDK (uipath package):
#
# from uipath.platform import UiPath
#
# sdk = UiPath()
#
# # Invoke the coded agent as a process
# job = sdk.processes.invoke(
#     name="ClaimFlow-FraudDetection",
#     input_arguments={
#         "claim_id": case.fields["ClaimId"],
#         "amount": case.fields["Amount"],
#         "description": case.fields["Description"],
#     }
# )
#
# # Get results
# fraud_score = job.output_arguments["risk_score"]
# risk_level = job.output_arguments["risk_level"]
#
# # Update case fields
# case.update_fields({
#     "FraudRiskScore": fraud_score,
#     "FraudRiskLevel": risk_level,
# })
#
# =================================================================


WORKFLOW_CONFIG = {
    "name": "ClaimFlow_MaestroCaseOrchestration",
    "type": "OrchestrationProcess",
    "case_type": "InsuranceClaimCase",
    "version": "1.0.0",

    "stages": {
        "Intake": {
            "type": "automated",
            "agent": "ClaimFlow-DocumentIntake",
            "actions": ["extract_data", "validate_fields", "enrich_claim"],
            "next": "Triage",
        },
        "Triage": {
            "type": "automated",
            "agent": "ClaimFlow-TriageClassification",
            "actions": ["classify_type", "assess_severity", "calculate_priority"],
            "next": "Investigation",
        },
        "Investigation": {
            "type": "automated_parallel",
            "agents": ["ClaimFlow-FraudDetection", "ClaimFlow-ComplianceCheck"],
            "decision": {
                "FraudRiskScore > 70": "FraudReview",
                "FraudRiskScore > 30": "AdjusterReview",
                "default": "Assessment",
            },
        },
        "FraudReview": {
            "type": "human_task",
            "task_name": "Fraud Investigation Review",
            "assignee_role": "SpecialInvestigator",
            "form_fields": ["ClaimId", "FraudRiskScore", "FraudRiskLevel", "Decision", "Notes"],
            "decision": {
                "Approved": "Assessment",
                "Denied": "Denied",
            },
        },
        "Assessment": {
            "type": "automated",
            "agent": "ClaimFlow-SettlementCalculator",
            "decision": {
                "SettlementAmount <= 5000": "Settlement",
                "SettlementAmount > 5000": "AdjusterReview",
            },
        },
        "AdjusterReview": {
            "type": "human_task",
            "task_name": "Claims Adjuster Review",
            "assignee_role": "SeniorAdjuster",
            "form_fields": ["ClaimId", "SettlementAmount", "IsCompliant", "Decision", "Notes"],
            "decision": {
                "Approved": "Settlement",
                "Denied": "Denied",
            },
        },
        "Settlement": {
            "type": "automated",
            "agent": "ClaimFlow-Communication",
            "actions": ["generate_offer", "send_to_claimant"],
            "next": "Payment",
        },
        "Payment": {
            "type": "automated",
            "workflow": "ClaimFlow-PaymentProcess",
            "actions": ["validate_amount", "process_payment", "confirm"],
            "next": "Closed",
        },
        "Closed": {
            "type": "terminal",
            "actions": ["send_confirmation", "archive"],
        },
        "Denied": {
            "type": "terminal",
            "agent": "ClaimFlow-Communication",
            "actions": ["generate_denial", "send_notice"],
        },
        "Appeal": {
            "type": "human_task",
            "task_name": "Appeal Review",
            "assignee_role": "IndependentReviewer",
            "decision": {
                "Accepted": "Investigation",
                "Rejected": "Denied",
            },
        },
    },

    "api_endpoints": {
        "submit_claim": "POST /api/claims",
        "process_claim": "POST /api/claims/{id}/process",
        "fraud_check": "POST /api/claims/{id}/fraud",
        "compliance_check": "POST /api/claims/{id}/comply",
        "human_review": "POST /api/claims/{id}/review",
        "generate_comm": "POST /api/claims/{id}/comm",
        "demo_run": "POST /api/demo/run",
    },
}


def get_workflow_config() -> dict:
    """Return the workflow configuration for Studio Web import."""
    return WORKFLOW_CONFIG


if __name__ == "__main__":
    import json
    print(json.dumps(WORKFLOW_CONFIG, indent=2))
