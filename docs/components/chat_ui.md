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

## Setup

1. **Navigate to component**
   ```bash
   cd chat-ui
   ```

2. **Create .env file**
   ```bash
   VITE_API_URL=http://localhost:8080
   VITE_ENABLE_AUTH=false
   ```

3. **Start via Docker** (from infra/docker/)
   ```bash
   docker compose up chat-ui
   ```

4. **Access UI**
   Open http://localhost:3000 in browser

## Development

### Project Structure
```
chat-ui/
├── Dockerfile              # Managed by Infra lead
├── package.json            # Dependencies
├── src/
│   ├── components/         # React components
│   ├── api/                # API client for LLM Orchestrator
│   └── utils/              # Helper functions
└── public/                 # Static assets
```

### Key Files to Create

**src/api/client.ts** - API client for LLM Orchestrator
```typescript
const API_URL = import.meta.env.VITE_API_URL;

export async function sendQuery(query: string) {
  const response = await fetch(`${API_URL}/api/query`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ query })
  });
  return response.json();
}
```

**src/components/ChatInterface.tsx** - Main chat component
- Message history display
- Input box with submit button
- Loading indicators
- Error handling

### Coordinate with LLM Orchestrator Team

You need to define the API contract:
- **Request format:** `POST /api/query` with `{"query": "..."}"`
- **Response format:** `{"response": "...", "sources": [...]}`
- **Error format:** `{"error": "..."}`
- **Streaming support:** Will responses stream or return all at once?

### Environment Variables

Never hardcode URLs or config. Always use environment variables:
```typescript
const apiUrl = import.meta.env.VITE_API_URL;
```

For production, Infra lead configures these in ECS task definition.

## Q&A

**Q: How do I add a new npm package?**
A: Add to package.json and notify Infra lead. They will rebuild container for the team.

**Q: Should I use React or Vue?**
A: Coordinate with team. React + TypeScript is recommended for type safety.

**Q: Code changes aren't reflecting in browser?**
A: Check that Vite dev server is running with hot reload. Restart container if needed:
```bash
docker compose restart chat-ui
```

**Q: How do I test without LLM Orchestrator ready?**
A: Use mock API responses:
```typescript
// src/api/client.ts
if (import.meta.env.DEV) {
  return mockResponse(); // Return fake data for testing
}
```

**Q: What about authentication?**
A: Stretch goal for later phases. Start without auth, add JWT tokens later if needed.

**Q: Should I handle citations from RAG responses?**
A: Yes. The LLM Orchestrator should return sources with each response. Display them as clickable links or references.
