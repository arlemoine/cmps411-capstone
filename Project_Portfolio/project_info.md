# MedAI Project Information

**Course:** CMPS 4110 - Capstone I  
**Semester:** Spring 2026  
**Team:** Adriean Lemoine, Adam Rodi, Hunter Fernandez, Olisemeka Nmarkwe, Paul Stumpf 
---

## Introduction

### Purpose

This project demonstrates how AI services can bridge unstructured clinical documents and structured patient databases through a natural language interface. MedAI serves as a proof-of-concept for DSS Inc. to evaluate AI integration with federal healthcare systems, specifically exploring how AWS Bedrock can make legacy healthcare data more accessible.

### Overview

MedAI combines RAG (Retrieval-Augmented Generation) for document search and MCP (Model Context Protocol) for database queries into a single chat interface. Healthcare professionals ask questions in natural language, and the system automatically determines which data sources to query, retrieves the information, and synthesizes a complete response. The Python-based backend orchestrates queries between AWS Bedrock Knowledge Base and a PostgreSQL database, while the React frontend provides an accessible, WCAG 2.1 Level AA compliant interface.

---

## Requirements

### Development Environment

**Git**  
Version control for all source code, infrastructure definitions, and documentation.

**Docker and Docker Compose**  
All services run in containers. Docker Compose orchestrates the local stack: chat UI (port 3000), orchestrator (port 8080), MCP server (port 8000), and PostgreSQL database (port 5432).

**Python 3.11+**  
Backend services use Python with FastAPI for HTTP endpoints.

**Node.js 18+ and npm**  
Frontend built with React, TypeScript, and Vite.

**AWS Account Access**  
Required for production deployment. Infrastructure lead provides credentials for Bedrock, ECS, RDS, S3, and CloudWatch access.

### System Requirements

**Local Development:**
- PostgreSQL database (Docker container with 999 sample patient records)
- Chat UI: React + TypeScript on port 3000
- LLM Orchestrator: Python FastAPI on port 8080
- MCP Server: Python on port 8000

**AWS Production:**
- ECS (Fargate) for serverless container orchestration
- RDS PostgreSQL in private subnet
- AWS Bedrock (Claude model, Titan Embeddings, Knowledge Base)
- S3 for clinical document storage
- Application Load Balancer for HTTPS access
- CloudWatch for logging and monitoring
- Terraform for infrastructure-as-code

---

## Team Members

**Adriean Lemoine** - Team Leader, Infrastructure Lead  
Senior, Computer Science  
Skills: AWS, Terraform, Docker, ECS/Fargate, Python, system integration

**Paul Stumpf** - Frontend Lead  
Senior, Computer Science  
Skills: React, TypeScript, HTML/CSS, WCAG accessibility, UI/UX design

**Adam Rodi** - Orchestrator Lead  
Senior, Computer Science  
Skills: Python, FastAPI, AI/ML integration, AWS Bedrock API, prompt engineering

**Olisemeka Nmarkwe** - MCP Lead  
Senior, Information Technology  
Skills: Python, PostgreSQL, database design, MCP protocol implementation

**Hunter Fernandez** - Support  
Senior, Information Technology  
Skills: Documentation, testing, RAG pipeline, AWS services

---

## Client Information

**Organization:** Document Storage Systems, Inc. (DSS Inc.)  
**Location:** North Palm Beach, Florida  
**Industry:** Health Information Technology (HIT)

DSS Inc. specializes in digital transformation for federal and public health organizations, with primary focus on Department of Veterans Affairs VistA electronic health record modernization. The company employs 500-1,000 people and provides products including DocManager, Rx-Framework, and TheraDoc.

---

## Getting Started

### First-Time Setup

Clone the repository:
```bash
git clone <repository-url>
cd CMPS411
```

Navigate to Docker directory and copy environment template:
```bash
cd infra/docker
cp .env.example .env
```

Edit `.env` with AWS credentials provided by infrastructure lead.

Start all services:
```bash
docker compose up -d
```

Verify containers are running:
```bash
docker compose ps
```

### Accessing Services

- **Chat UI:** http://localhost:3000
- **MCP Server:** http://localhost:8000
- **LLM Orchestrator:** http://localhost:8080

### Verifying Setup

Check service health:
```bash
curl http://localhost:8000/health
curl http://localhost:8080/health
```

Confirm database seeded correctly:
```bash
docker exec capstone-database psql -U dev -d healthcare -c "SELECT COUNT(*) FROM patients;"
```

Should return 999.

### Making Changes

Local code is mounted into containers - most changes appear immediately. For configuration changes, restart the service:
```bash
docker compose restart llm-orchestrator
```

To stop everything:
```bash
docker compose down
```

To reset database (removes all data and reinitializes):
```bash
docker compose down -v
docker compose up -d
```

---

## Technologies Used

**Frontend:** React, TypeScript, Vite

**Backend:** Python 3.11+, FastAPI, boto3 (AWS SDK)

**Database:** PostgreSQL with parameterized queries (SQL injection prevention)

**AI/ML:** AWS Bedrock (Claude foundation model, Titan Embeddings), Bedrock Knowledge Base

**Infrastructure:** Docker, Docker Compose, Terraform, ECS/Fargate

**Observability:** CloudWatch (logs, metrics, dashboards, alarms)

**Development Tools:** Git, Jira, Discord

---

## Repository Structure

```
.
├── chat-ui/              # React + TypeScript frontend
├── llm-orchestrator/     # Query routing and Bedrock API integration
├── mcp-server/           # Database query tools (MCP protocol)
├── infra/                # Terraform, Docker Compose, CI/CD
├── docs/                 # Architecture, setup, component docs
├── CLAUDE.md             # AI assistant project context
└── README.md             # Project overview
```

Each component directory contains its own README with detailed setup instructions and API documentation.

---

## Project Timeline

| Date | Milestone |
|------|-----------|
| January 29, 2026 | Project kickoff |
| February 5, 2026 | SRS signed by client |
| February 12, 2026 | Design completed |
| February 19 - March 26, 2026 | Sprints 1-6 (local development) |
| March 12, 2026 | Midterm prototype presentation |
| April 2 - May 7, 2026 | Sprints 7-12 (AWS deployment) |
| May 7, 2026 | Final presentation |
| May 8, 2026 | Portfolio submission |
