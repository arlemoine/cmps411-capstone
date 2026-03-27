# MedAI - AI Chat-based Medical Query System

AI-powered healthcare information system combining document retrieval (RAG) and structured data queries (MCP).

## What This System Does

- **RAG (Retrieval-Augmented Generation)**: Query clinical documents via AWS Bedrock Knowledge Base
- **MCP (Model Context Protocol)**: Query patient data via safe, scoped database tools
- **Chat Interface**: User-facing UI for healthcare professionals

**Tech Stack:** React + TypeScript (UI), Python (backend), AWS Bedrock (AI), PostgreSQL (RDS), Docker, ECS/Fargate

## Getting Started

**First time setup:**
1. Read [setup.md](docs/setup.md) to get the project running locally
2. Check [Claude Code guide](docs/tools/claude_code.md) for efficient AI assistance

**Quick links:**
- [Setup Guide](docs/setup.md) - Clone, install, and run
- [Chat UI README](chat-ui/README.md) - Frontend documentation
- [LLM Orchestrator README](llm-orchestrator/README.md) - Orchestrator documentation
- [MCP Server README](mcp-server/README.md) - MCP documentation
- [Docker Reference](docs/tools/docker.md) - Docker commands and workflow
- [Architecture Concepts](docs/extra/tech_stack_concepts.md) - RAG, MCP, embeddings, etc.

## Repository Structure

```
.
├── chat-ui/              # React + TypeScript frontend
│   └── README.md
├── llm-orchestrator/     # Query routing and Bedrock API integration
│   └── README.md
├── mcp-server/           # Database query tools (MCP protocol)
│   └── README.md
├── infra/                # Docker, Terraform, CI/CD
├── docs/
│   ├── setup.md                # Getting started guide
│   ├── components/             # Per-component documentation (now only infra and observability runbook)
│   │   ├── infra.md
│   │   └── orchestrator_observability_runbook.md
│   ├── tools/                  # Tool references
│   │   ├── docker.md
│   │   └── claude_code.md
│   └── extra/                  # Supplemental docs
│       └── tech_stack_concepts.md
├── CLAUDE.md             # AI assistant context
└── README.md             # This file
```

## Questions?

- **Setup issues**: See [setup.md](docs/setup.md)
- **Chat UI questions**: See [Chat UI README](chat-ui/README.md)
- **LLM Orchestrator questions**: See [LLM Orchestrator README](llm-orchestrator/README.md)
- **MCP Server questions**: See [MCP Server README](mcp-server/README.md)
- **Docker help**: See [Docker Reference](docs/tools/docker.md)
- **Architecture concepts**: See [Tech Stack Guide](docs/extra/tech_stack_concepts.md)
- **Infrastructure/AWS**: Contact Infra lead

