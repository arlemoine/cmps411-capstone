# Chat UI

## General

The Chat UI is the user-facing React interface where healthcare professionals query the system. It sends queries to the LLM Orchestrator and displays responses from both RAG (clinical documents) and MCP (patient data) sources.

**Key responsibilities:**
- Provide chat interface for user queries
- Display AI responses with citations
- Handle loading states and errors
- Responsive design for desktop/tablet

**Tech stack:** React, TypeScript, Vite, Nginx (for production serving)

**Status:** 🚧 Not yet implemented - coming in Phase 2

## Setup & Development

For general project setup, including Docker and running services, refer to the [main setup guide](../../docs/setup.md).

### Environment Variables

The Chat UI requires the following environment variables, typically set in a `.env` file in this directory:

```
VITE_API_URL=http://localhost:8080
VITE_ENABLE_AUTH=false
```

### LLM Orchestrator API

The Chat UI communicates with the LLM Orchestrator. Its API contract is detailed in the [LLM Orchestrator API Specification](../../docs/api_specification.md).

### Project Structure

For a high-level overview of the entire project structure, see the [main `README.md`](../../README.md).

## Q&A (Common)

**Q: Code changes aren't reflecting in browser?**
A: Check that Vite dev server is running with hot reload. Restart container if needed:
```bash
docker compose restart chat-ui
```