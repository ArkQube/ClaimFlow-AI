# 🤖 ClaimFlow AI — Agent Specifications

## Agent 1: Document Intake Agent

| Property | Value |
|----------|-------|
| **Framework** | UiPath Agent Builder + IDP |
| **Purpose** | Extract structured data from claim documents |
| **Input** | Raw documents (PDF, images, forms) |
| **Output** | Enriched ClaimData with extracted fields |

### Processing Logic
1. Receive uploaded documents (claim forms, photos, reports)
2. Run Document Understanding models for data extraction
3. Validate extracted fields against expected schema
4. Enrich the ClaimData object with extracted information
5. Flag documents with low extraction confidence for review

---

## Agent 2: Triage & Classification Agent

| Property | Value |
|----------|-------|
| **Framework** | Python (rule-based + keyword analysis) |
| **Purpose** | Classify claims by type, severity, priority |
| **Input** | ClaimData |
| **Output** | TriageResult (type, severity, priority, routing) |

### Processing Logic
1. **Type Classification**: Keyword matching against claim description
2. **Severity Assessment**: Amount vs. type-specific thresholds
3. **Priority Scoring**: 1-10 based on severity + history + type
4. **Routing**: auto_process / standard_review / priority_review / immediate_attention

---

## Agent 3: Fraud Detection Agent

| Property | Value |
|----------|-------|
| **Framework** | LangChain + GPT-4o |
| **Purpose** | Analyze fraud patterns and assign risk scores |
| **Input** | ClaimData (including claim history) |
| **Output** | FraudAssessment (risk_score, risk_level, reasoning) |

### Fraud Indicators Analyzed
1. **Duplicate Patterns** — Similar claims from same claimant
2. **Amount Anomalies** — Unusual amounts vs. policy limits
3. **Frequency Analysis** — Too many claims in short period
4. **Description Red Flags** — Suspicious keywords (stolen, total loss, no witnesses)
5. **Filing Delays** — Unusually long time between incident and filing
6. **Geographic Anomalies** — Location-based patterns

### Risk Routing
| Risk Score | Level | Action |
|-----------|-------|--------|
| 0-30 | LOW | Auto-process |
| 31-70 | MEDIUM | Adjuster review |
| 71-100 | HIGH | Special investigation |

---

## Agent 4: Compliance Check Agent

| Property | Value |
|----------|-------|
| **Framework** | UiPath Coded Agent (Python SDK) |
| **Purpose** | Validate regulatory compliance |
| **Input** | ClaimData |
| **Output** | ComplianceResult (compliant, violations, warnings) |

### Rules Checked
1. **Policy Validity** — Was the policy active at incident time?
2. **Coverage Limits** — Is the claim within coverage?
3. **Documentation** — Are all required documents present?
4. **Jurisdictional Rules** — State-specific requirements (filing deadlines, police reports)
5. **Waiting Period** — Has the policy waiting period been met?
6. **Duplicate Claims** — Check for same-incident submissions

---

## Agent 5: Customer Communication Agent

| Property | Value |
|----------|-------|
| **Framework** | CrewAI (Writer + Reviewer) |
| **Purpose** | Draft professional claim correspondence |
| **Input** | ClaimData + CommunicationType + context |
| **Output** | CommunicationResult (subject, body, quality checks) |

### Communication Types
| Type | Trigger |
|------|---------|
| Acknowledgment | Claim submitted |
| Status Update | Stage transition |
| Document Request | Missing documents detected |
| Settlement Offer | Assessment complete |
| Denial Notice | Claim denied |
| Appeal Confirmation | Appeal received |

---

## Agent 6: Settlement & Payment Bot

| Property | Value |
|----------|-------|
| **Framework** | UiPath RPA + API Workflows |
| **Purpose** | Calculate settlements and process payments |
| **Input** | ClaimData + assessment results |
| **Output** | PaymentResult |

### Processing Logic
1. Calculate settlement based on policy, assessment, deductibles
2. Apply compliance adjustments if violations exist
3. Check against auto-approve threshold
4. If approved: trigger payment via API Workflow
5. Update CRM and close case
