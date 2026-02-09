# CMPS411 - Healthcare AI System

AI-powered healthcare information system combining document retrieval (RAG) and structured data queries (MCP).

## What This System Does

- **RAG (Retrieval-Augmented Generation)**: Query clinical documents via AWS Bedrock Knowledge Base
- **MCP (Model Context Protocol)**: Query patient data via safe, scoped database tools
- **Chat Interface**: User-facing UI for healthcare professionals

**Tech Stack:** React + TypeScript (UI), Python (backend), AWS Bedrock (AI), PostgreSQL (RDS), Docker, ECS/Fargate

## Getting Started

**First time setup:**
1. Read [SETUP.md](docs/SETUP.md) to get the project running locally
2. Review your component's documentation in [docs/components/](docs/components/)
3. Check [Claude Code guide](docs/tools/claude_code.md) for efficient AI assistance

**Quick links:**
- [Setup Guide](docs/SETUP.md) - Clone, install, and run
- [Component Docs](docs/components/) - Detailed docs per component
- [Docker Reference](docs/tools/docker.md) - Docker commands and workflow
- [Architecture Concepts](docs/extra/tech_stack_concepts.md) - RAG, MCP, embeddings, etc.

## Repository Structure

```
.
├── chat-ui/              # React + TypeScript frontend
├── llm-orchestrator/     # Query routing and Bedrock API integration
├── mcp-server/           # Database query tools (MCP protocol)
├── rag-pipeline/         # Document ingestion to Bedrock KB
├── infra/                # Docker, Terraform, CI/CD
├── docs/
│   ├── SETUP.md                # Getting started guide
│   ├── components/             # Per-component documentation
│   │   ├── chat_ui.md
│   │   ├── llm_orchestrator.md
│   │   ├── mcp_server.md
│   │   ├── rag_pipeline.md
│   │   └── infra.md
│   ├── tools/                  # Tool references
│   │   ├── docker.md
│   │   └── claude_code.md
│   └── extra/                  # Supplemental docs
│       └── tech_stack_concepts.md
├── CLAUDE.md             # AI assistant context
└── README.md             # This file
```

## Team Roles

| Role | Responsibilities | Lead |
|------|------------------|------|
| Infra | Docker, AWS, CI/CD, environment setup | Adriean |
| Frontend | React chat UI | Paul |
| Orchestrator | LLM routing and Bedrock integration | Adam |
| MCP | Database tools and MCP server | Sebastian |
| RAG | Document ingestion and retrieval tuning | Hunter |

## Development Workflow

1. **Local Development**: Docker-based, code hot-reloads automatically
2. **Commit**: Push to `main` branch
3. **Deployment**: CI/CD automatically deploys to AWS ECS

See [SETUP.md](docs/SETUP.md) for details.

## Key Principles

- **Component isolation**: Each component can be developed independently
- **Environment-driven config**: Never hardcode URLs, credentials, or connection strings
- **Infra-managed deployment**: Focus on code, not infrastructure
- **Documentation-first**: Update docs as patterns emerge

## Jira Epics

1. Frontend Chat Interface
2. AWS Infrastructure and Deployment
3. LLM Orchestrator
4. MCP Server and Database Setup
5. DSS Team / External Dependencies
6. RAG / Knowledge Base Setup

## Questions?

- **Setup issues**: See [SETUP.md](docs/SETUP.md)
- **Component questions**: Check [docs/components/](docs/components/)
- **Docker help**: See [Docker Reference](docs/tools/docker.md)
- **Architecture concepts**: See [Tech Stack Guide](docs/extra/tech_stack_concepts.md)
- **Infrastructure/AWS**: Contact Infra lead

## Using Claude Code

This project is optimized for use with Claude Code. See [docs/tools/claude_code.md](docs/tools/claude_code.md) for efficient interaction tips.

**Special commands:**
- `Add context: <info>` - Updates CLAUDE.md for future sessions
- `reobtain context` - Refreshes Claude's understanding of the project
