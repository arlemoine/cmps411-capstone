/**
 * API service for communicating with the LLM Orchestrator
 */

// ── Types ─────────────────────────────────────────────────────────

export interface Source {
  citation: string;
  type: 'rag' | 'mcp';
  description: string;
  metadata: Record<string, any>;
}

export interface QueryRequest {
  query: string;
  conversation_id?: string;
}

export interface QueryResponse {
  conversation_id: string;
  response: string;
  sources: Source[];
}

export interface ErrorResponse {
  error: string;
  details?: Array<{ field: string; message: string }>;
}

// ── Configuration ─────────────────────────────────────────────────

const BASE_URL = import.meta.env.VITE_API_BASE_URL || 'http://localhost:8080';

// ── API Functions ─────────────────────────────────────────────────

/**
 * Send a query to the orchestrator and get an AI response
 * @param query - The user's question
 * @param conversationId - Optional conversation ID for multi-turn conversations
 * @returns QueryResponse with conversation_id, response, and sources
 * @throws Error with message from ErrorResponse if request fails
 */
export async function sendQuery(
  query: string,
  conversationId?: string
): Promise<QueryResponse> {
  const requestBody: QueryRequest = {
    query,
    ...(conversationId && { conversation_id: conversationId }),
  };

  const response = await fetch(`${BASE_URL}/api/query`, {
    method: 'POST',
    headers: {
      'Content-Type': 'application/json',
    },
    body: JSON.stringify(requestBody),
  });

  if (!response.ok) {
    // Parse error response
    let errorMessage = `Request failed with status ${response.status}`;
    try {
      const errorData: ErrorResponse = await response.json();
      errorMessage = errorData.error || errorMessage;
    } catch {
      // If error response isn't JSON, use status text
      errorMessage = response.statusText || errorMessage;
    }
    throw new Error(errorMessage);
  }

  const data: QueryResponse = await response.json();
  return data;
}
