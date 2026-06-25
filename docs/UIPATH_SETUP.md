# 🛡️ ClaimFlow AI — UiPath Labs Setup Guide

> **Your Portal**: https://staging.uipath.com/hackathon26_964/portal_/home

## Overview of What You Need to Do

There are **6 things** to set up in UiPath Labs. Here's the priority order:

| # | Task | Where | Time | Priority |
|---|------|-------|------|----------|
| 1 | **Create Maestro Case** | Maestro → Cases | 15 min | 🔴 DO FIRST |
| 2 | **Build Agents in Agent Builder** | Agent Builder | 20 min | 🔴 CRITICAL |
| 3 | **Deploy Python Coded Agents** | Studio Web | 15 min | 🟡 IMPORTANT |
| 4 | **Configure Action Center** | Action Center | 10 min | 🟡 IMPORTANT |
| 5 | **Create API Workflows** | Studio Web | 10 min | 🟢 NICE TO HAVE |
| 6 | **Record Demo Video** | Screen Recorder | 30 min | 🔴 FOR SUBMISSION |

---

## Task 1: Create Maestro Case Definition (15 min)

### Step 1.1: Navigate to Maestro
1. Go to your portal: https://staging.uipath.com/hackathon26_964/portal_/home
2. In the left sidebar, click **Maestro** (or **AI Trust Layer**)
3. Click **Cases** tab

### Step 1.2: Create New Case Type
1. Click **+ New Case Type** (or **Create Case Type**)
2. Fill in:
   - **Name**: `Insurance Claim`
   - **Description**: `ClaimFlow AI — Multi-agent insurance claims processing`
3. Click **Create**

### Step 1.3: Add Custom Fields
Add these fields to the case (click **+ Add Field** for each):

| Field Name | Type | Required | Notes |
|-----------|------|----------|-------|
| `ClaimId` | Text | ✅ Yes | Unique claim identifier |
| `ClaimantName` | Text | ✅ Yes | Policyholder name |
| `ClaimType` | Dropdown | ✅ Yes | Options: AUTO, HOME, HEALTH, LIFE, TRAVEL |
| `Amount` | Number | ✅ Yes | Claimed amount in USD |
| `Description` | Long Text | ✅ Yes | Incident description |
| `IncidentDate` | Date | ✅ Yes | Date of incident |
| `FraudRiskScore` | Number | No | 0-100 from fraud agent |
| `FraudRiskLevel` | Dropdown | No | Options: LOW, MEDIUM, HIGH |
| `IsCompliant` | Yes/No | No | Compliance check result |
| `SettlementAmount` | Number | No | Calculated payout |
| `Priority` | Number | No | 1-10 priority score |

### Step 1.4: Configure Stages
Add these stages in order (click **+ Add Stage** for each):

| # | Stage Name | Type | SLA |
|---|-----------|------|-----|
| 1 | `Intake` | Automated | 1 hour |
| 2 | `Triage` | Automated | 30 min |
| 3 | `Investigation` | Automated | 2 hours |
| 4 | `FraudReview` | Human Task | 24 hours |
| 5 | `Assessment` | Automated | 1 hour |
| 6 | `AdjusterReview` | Human Task | 8 hours |
| 7 | `Settlement` | Automated | 30 min |
| 8 | `Payment` | Automated | 1 hour |
| 9 | `Closed` | Terminal/End | — |
| 10 | `Denied` | Terminal/End | — |
| 11 | `Appeal` | Human Task | 48 hours |

### Step 1.5: Configure Stage Transitions
Set up these transition rules:

```
Intake → Triage (automatic, after document processing)
Triage → Investigation (automatic, after classification)
Investigation → FraudReview (if FraudRiskScore > 70)
Investigation → AdjusterReview (if FraudRiskScore 31-70)  
Investigation → Assessment (if FraudRiskScore ≤ 30)
FraudReview → Assessment (if approved by investigator)
FraudReview → Denied (if fraud confirmed)
AdjusterReview → Settlement (if approved)
AdjusterReview → Denied (if denied)
Assessment → Settlement (if amount ≤ $5,000)
Assessment → AdjusterReview (if amount > $5,000)
Settlement → Payment (after offer generated)
Payment → Closed (after payment processed)
Denied → Appeal (if customer appeals)
Appeal → Investigation (re-open case)
```

> [!TIP]
> The complete schema is in your project at `data/maestro_case_schema.json` — use it as a reference while configuring.

### Step 1.6: Save and Publish
1. Click **Save** 
2. Click **Publish** to make the case type active

---

## Task 2: Build Agents in Agent Builder (20 min)

### Step 2.1: Navigate to Agent Builder
1. In the left sidebar, click **Agent Builder** (or find it under Agentic Automation)
2. Click **+ Create Agent**

### Step 2.2: Create the Document Intake Agent
1. **Name**: `ClaimFlow - Document Intake`
2. **Description**: `Extracts structured data from insurance claim documents using Document Understanding`
3. **Instructions** (paste this):
```
You are a Document Intake Agent for insurance claims processing.

Your role:
1. Receive uploaded claim documents (PDFs, photos, forms)
2. Extract key data fields: claimant name, claim type, amount, incident date, description
3. Validate the extracted data against expected schema
4. Create a structured claim record
5. Route the claim to the Triage stage

When processing a document:
- Extract all text and data fields
- Identify the claim type (AUTO, HOME, HEALTH, LIFE, TRAVEL)
- Extract monetary amounts
- Note any missing required fields
- Flag documents with low confidence for manual review

Output a JSON object with all extracted fields matching the Insurance Claim case schema.
```
4. Click **Create**

### Step 2.3: Create the Triage Agent
1. Click **+ Create Agent** again
2. **Name**: `ClaimFlow - Triage & Classification`
3. **Description**: `Classifies claims by type, severity, and priority. Determines routing.`
4. **Instructions** (paste this):
```
You are a Triage & Classification Agent for insurance claims.

Your role:
1. Classify the claim type (AUTO, HOME, HEALTH, LIFE, TRAVEL)
2. Assess severity (LOW, MEDIUM, HIGH, CRITICAL) based on amount thresholds:
   - AUTO: LOW < $2K, MEDIUM < $10K, HIGH < $50K, CRITICAL ≥ $50K
   - HOME: LOW < $5K, MEDIUM < $25K, HIGH < $100K, CRITICAL ≥ $100K
   - HEALTH: LOW < $1K, MEDIUM < $10K, HIGH < $50K, CRITICAL ≥ $50K
3. Calculate priority score (1-10) based on severity + claim history
4. Determine routing: auto_process, standard_review, priority_review, or immediate_attention

Always provide reasoning for your classification.
Output: claim_type, severity, priority (1-10), routing, reasoning[]
```
4. Click **Create**

### Step 2.4: Create the Communication Agent  
1. Click **+ Create Agent**
2. **Name**: `ClaimFlow - Customer Communication`
3. **Description**: `Drafts professional insurance claim correspondence`
4. **Instructions** (paste this):
```
You are a Customer Communication Agent for insurance claims.

You draft professional, empathetic communications for policyholders:
- Acknowledgment emails (claim received)
- Status updates (progress notifications)  
- Document requests (missing documents needed)
- Settlement offers (payout proposals)
- Denial notices (with appeal rights)
- Appeal confirmations

Rules:
- Always be professional and empathetic
- Never make unauthorized promises
- Always include the claim reference number
- Always explain next steps clearly
- Include appeal rights in denial notices
- Use the claimant's name
```
4. Click **Create**

---

## Task 3: Deploy Python Coded Agents (15 min)

### Step 3.1: Open Studio Web
1. In the left sidebar, click **Studio Web** (or **Automations**)
2. Click **+ New Project** → **Python Project**

### Step 3.2: Create Fraud Detection Coded Agent
1. **Name**: `ClaimFlow-FraudDetection`
2. **Type**: Coded Agent / Python
3. Upload or paste the code from `agents/fraud_detection/agent.py`
4. Set environment variable: `GROQ_API_KEY` = your Groq key
5. Click **Save** and **Publish**

### Step 3.3: Create Compliance Coded Agent
1. **Name**: `ClaimFlow-ComplianceCheck`
2. **Type**: Coded Agent / Python
3. Upload or paste the code from `agents/compliance/agent.py`
4. Click **Save** and **Publish**

> [!IMPORTANT]
> If Studio Web doesn't support direct Python file upload, you can:
> 1. Use **UiPath CLI**: `uip project publish --project-path .`
> 2. Or create a **Wrapper Workflow** in Studio Web that calls your Python API (main.py running on localhost or a cloud server)

---

## Task 4: Configure Action Center for Human Reviews (10 min)

### Step 4.1: Navigate to Action Center
1. In the left sidebar, click **Action Center**
2. You'll see pending tasks here when claims reach human review stages

### Step 4.2: Create Task Catalogs
Create these task types in Action Center:

**Task 1: Fraud Investigation Review**
- **Name**: `Fraud Investigation`
- **Description**: `Review high-risk claim flagged by AI fraud detection`
- **Form Fields**:
  - Claim ID (read-only)
  - Risk Score (read-only)
  - Risk Level (read-only)
  - Fraud Indicators (read-only, list)
  - Decision: Dropdown [APPROVE, DENY]
  - Investigator Notes: Text area

**Task 2: Adjuster Review**
- **Name**: `Claims Adjuster Review`  
- **Description**: `Review medium-risk claim or high-value settlement`
- **Form Fields**:
  - Claim ID (read-only)
  - Settlement Amount (read-only)
  - Compliance Status (read-only)
  - Decision: Dropdown [APPROVE, DENY]
  - Adjuster Notes: Text area
  - Adjusted Amount: Number (optional)

**Task 3: Appeal Review**
- **Name**: `Appeal Review`
- **Description**: `Independent review of denied claim appeal`
- **Form Fields**:
  - Claim ID (read-only)
  - Original Denial Reason (read-only)
  - Appeal Documentation (file upload)
  - Decision: Dropdown [APPROVE, DENY]
  - Reviewer Notes: Text area

---

## Task 5: Create API Workflows (10 min)

### Step 5.1: CRM Update Workflow
1. In Studio Web, create new **API Workflow**
2. **Name**: `ClaimFlow-CRMUpdate`
3. **Input**: ClaimId, Stage, Timestamp, Details
4. **Logic**: Log the update (in demo, just log to console/queue)
5. **Output**: Success/Failure status

### Step 5.2: Payment Processing Workflow
1. Create new **API Workflow**
2. **Name**: `ClaimFlow-PaymentProcess`
3. **Input**: ClaimId, Amount, PayeeName, PaymentMethod
4. **Logic**: Simulate payment processing (log + return confirmation)
5. **Output**: PaymentId, Status, TransactionRef

> [!TIP]
> For the hackathon demo, these workflows can simply log the input and return a success response. The important thing is showing the integration pattern with Maestro Case.

---

## Task 6: Prepare for Demo & Submission

### What Judges Look For (from scoring rubric):
| Criteria | Weight | What to Show |
|----------|--------|--------------|
| **Innovation & Creativity** | 25% | Multi-agent orchestration with 3 frameworks |
| **Technical Implementation** | 25% | Working code, all agents running, API tests passing |
| **Use of UiPath Platform** | 25% | Maestro Case stages, Agent Builder, Action Center |
| **Impact & Practicality** | 15% | Business metrics (80% faster, 40% better fraud detection) |
| **Presentation Quality** | 10% | Clean demo video, clear explanation |

### Demo Video Script (5 minutes max)
```
0:00 - 0:30  Introduction
  "Hi, I'm Alok Singh. This is ClaimFlow AI — an intelligent
  insurance claims orchestration system built on UiPath Maestro Case."

0:30 - 1:30  Problem & Solution
  Show the dashboard (dashboard/index.html)
  Explain the 6 agents and how they work together

1:30 - 3:00  Live Demo
  1. Submit a claim via the dashboard or API
  2. Show it flowing through Maestro Case stages
  3. Show fraud detection flagging a suspicious claim
  4. Show the human review task in Action Center
  5. Show the settlement offer being generated
  
3:00 - 4:00  Architecture & Tech Stack
  Show the architecture diagram from README
  Highlight: UiPath Maestro Case + LangChain + CrewAI
  Show the Python coded agents
  Show the passing tests (27/27)

4:00 - 4:30  Coding Agents Bonus
  Show how this project was built using coding agents
  (Claude Code / Gemini CLI)

4:30 - 5:00  Impact & Conclusion
  Show business metrics
  "ClaimFlow AI reduces processing time by 80% while
  keeping humans in control of every critical decision."
```

### Submission Checklist (Devpost)
- [ ] Demo video (5 min max, uploaded to YouTube)
- [ ] GitHub repo link (https://github.com/ArkQube/ClaimFlow-AI)
- [ ] Presentation deck (use UiPath official template)
- [ ] Written description of the solution
- [ ] Screenshots of solution running on UiPath platform
- [ ] Product Feedback Survey (for additional $1,500 prize!)

---

## Quick Commands Reference

```bash
# Run the project locally
cd "d:\\ArkQube Projects\\UIPath Hackathon"
.\\venv\\Scripts\\activate
python main.py
# → http://localhost:8000/docs

# Run the demo pipeline
curl -X POST http://localhost:8000/api/demo/run

# Open the dashboard
start dashboard\\index.html

# Run tests (27 passing)
pytest tests/ -v

# Run the rich demo runner
python scripts/demo_runner.py
```
