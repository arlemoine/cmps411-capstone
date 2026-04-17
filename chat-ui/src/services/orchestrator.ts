/**
 * API service for communicating with the LLM Orchestrator
 */

// ── Types ─────────────────────────────────────────────────────────

export interface Source {
  citation: string;
  type: 'rag' | 'mcp';
  description?: string;
  title?: string;
  uri?: string;
  url?: string;
  metadata?: Record<string, any>;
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

const BASE_URL =
  import.meta.env.VITE_API_BASE_URL ??
  (() => {
    if (import.meta.env.DEV) {
      console.warn("VITE_API_BASE_URL not set, using http://localhost:8080 for development");
      return "http://localhost:8080";
    }
    throw new Error("VITE_API_BASE_URL is required in production");
  })();

// ── Cognito Authentification ─────────────────────────────────────
import { fetchAuthSession } from 'aws-amplify/auth';

export async function getAccessToken(): Promise<string> {
  const session = await fetchAuthSession();
  const token = session.tokens?.accessToken?.toString();
  if (!token) throw new Error('No access token available');
  return token;
}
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
  conversationId?: string,
  timeoutMs: number = 60000
): Promise<QueryResponse> {

  const trimmedQuery = query.trim();
  
  if (!trimmedQuery) {
    throw new Error('Query cannot be empty');
  }
  
  if (trimmedQuery.length > 5000) {
    throw new Error('Query exceeds maximum length of 5000 characters');
  }

  const requestBody: QueryRequest = {
    query: trimmedQuery,
    ...(conversationId && { conversation_id: conversationId }),
  };

  const controller = new AbortController();
  const timeoutId = setTimeout(() => controller.abort(), timeoutMs);

  const token = await getAccessToken();

  try {
  const response = await fetch(`${BASE_URL}/api/query`, {
    method: 'POST',
    headers: {
      'Content-Type': 'application/json',
      'Authorization': `Bearer ${token}`
    },
    body: JSON.stringify(requestBody),
    mode: 'cors',
    credentials: 'same-origin',
    signal: controller.signal,
  });

  clearTimeout(timeoutId);

  if (!response.ok) {
  let errorMessage = 'An error occurred while processing your request';
  
  try {
    const errorData: ErrorResponse = await response.json();
    
    // Only show user-friendly error messages in production
    if (import.meta.env.DEV) {
      errorMessage = errorData.error || `Request failed with status ${response.status}`;
    } else {
      // In production, map to generic messages or use safe error codes
      if (response.status >= 400 && response.status < 500) {
        errorMessage = 'Invalid request. Please check your input and try again.';
      } else if (response.status >= 500) {
        errorMessage = 'Service temporarily unavailable. Please try again later.';
      }
    }
  } catch {
    // JSON parse failed - use generic message
    if (import.meta.env.DEV) {
      errorMessage = `Request failed with status ${response.status}`;
    }
  }
  
  throw new Error(errorMessage);
}

  const data: QueryResponse = await response.json();
  return data;
} catch (error) {
    clearTimeout(timeoutId);
    
    // Handle timeout specifically
    if (error instanceof Error && error.name === 'AbortError') {
      throw new Error('Request timed out. The AI is taking longer than expected to respond. Please try again.');
    }
    
    throw error;
  }
}
