# 🛠️ ClaimFlow AI — Setup Guide

## Prerequisites

| Tool | Version | Purpose |
|------|---------|---------|
| Python | 3.11+ | Agent runtime |
| Node.js | 18+ | UiPath CLI |
| pip | Latest | Package management |
| Git | Latest | Version control |

## Step 1: Clone & Install

```bash
# Clone the repository
git clone https://github.com/YOUR_USERNAME/claimflow-ai.git
cd claimflow-ai

# Create virtual environment
python -m venv venv

# Activate (Windows)
venv\Scripts\activate

# Activate (Linux/Mac)
source venv/bin/activate

# Install dependencies
pip install -r requirements.txt
```

## Step 2: Environment Configuration

```bash
# Copy the template
cp .env.example .env
```

Edit `.env` with your settings:

```env
# Demo mode (works without any API keys)
DEMO_MODE=true

# OpenAI (needed for live fraud detection)
OPENAI_API_KEY=sk-your-key-here

# UiPath Automation Cloud
UIPATH_URL=https://cloud.uipath.com
UIPATH_ACCESS_TOKEN=your-token
UIPATH_TENANT_ID=your-tenant

# Thresholds
FRAUD_SCORE_THRESHOLD_HIGH=70
FRAUD_SCORE_THRESHOLD_MEDIUM=30
SETTLEMENT_AUTO_APPROVE_LIMIT=5000
```

## Step 3: Run in Demo Mode

```bash
# Start the FastAPI server
python main.py

# Server starts at http://localhost:8000
# API docs at http://localhost:8000/docs
```

### Run the Demo Pipeline

```bash
# Process sample claims through all stages
curl -X POST http://localhost:8000/api/demo/run
```

## Step 4: Run Tests

```bash
# All tests run in demo mode — no API keys needed
pytest tests/ -v

# Run with coverage
pytest tests/ -v --cov=agents --cov-report=term-missing
```

## Step 5: UiPath Setup

```bash
# Install UiPath CLI
npm install -g @uipath/cli

# Login to UiPath Automation Cloud
uip login

# Install coding agent skills
uip skills install --agent claude

# Initialize agent project
uip agent init ClaimFlowAI
```

## Step 6: Maestro Case Configuration

In UiPath Automation Cloud:

1. Navigate to **Maestro** → **Cases**
2. Create a new Case Type: "Insurance Claim"
3. Configure stages:
   - INTAKE → TRIAGE → INVESTIGATION → ASSESSMENT → SETTLEMENT → PAYMENT → CLOSED
   - Add FRAUD_REVIEW and ADJUSTER_REVIEW as conditional stages
   - Add DENIED and APPEAL as exception stages
4. Configure human review tasks in Action Center
5. Set SLA timers for each stage

## Troubleshooting

| Issue | Solution |
|-------|----------|
| `ModuleNotFoundError` | Run `pip install -r requirements.txt` |
| `OPENAI_API_KEY not set` | Set `DEMO_MODE=true` in `.env` or provide API key |
| Port 8000 in use | Change port: `uvicorn main:app --port 8001` |
| Tests failing | Ensure `DEMO_MODE=true` is set |
| UiPath CLI not found | Run `npm install -g @uipath/cli` |
