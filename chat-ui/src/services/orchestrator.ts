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

export interface ConversationSummary {
  conversation_id: string;
  title: string | null;
  created_at: string;  // ISO 8601 timestamp
  updated_at: string;
  message_count: number;
  first_user_message: string | null;
}

export interface ConversationListResponse {
  conversations: ConversationSummary[];
  count: number;
}

export interface ConversationMessage {
  role: 'user' | 'assistant';
  content: string;
  sources?: Source[];
}

export interface ConversationHistoryResponse {
  conversation_id: string;
  messages: ConversationMessage[];
  message_count: number;
}

export interface PatientSearchResult {
  id: string;
  mrn: string;
  first_name: string;
  last_name: string;
  date_of_birth: string;
  age: number;
  gender: string | null;
  phone: string | null;
  address_city: string | null;
  address_state: string | null;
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

/**
 * Fetch all conversations for the authenticated user
 * @returns ConversationListResponse with list of conversations sorted newest first
 * @throws Error if request fails
 */
export async function fetchConversations(): Promise<ConversationListResponse> {
  const token = await getAccessToken();

  try {
    const response = await fetch(`${BASE_URL}/api/conversations`, {
      method: 'GET',
      headers: {
        'Authorization': `Bearer ${token}`
      },
      mode: 'cors',
      credentials: 'same-origin',
    });

    if (!response.ok) {
      let errorMessage = 'Failed to fetch conversations';

      try {
        const errorData: ErrorResponse = await response.json();
        if (import.meta.env.DEV) {
          errorMessage = errorData.error || `Request failed with status ${response.status}`;
        }
      } catch {
        if (import.meta.env.DEV) {
          errorMessage = `Request failed with status ${response.status}`;
        }
      }

      throw new Error(errorMessage);
    }

    const data: ConversationListResponse = await response.json();
    return data;
  } catch (error) {
    throw error;
  }
}

/**
 * Load conversation history by ID
 * @param conversationId - The UUID of the conversation to load
 * @returns ConversationHistoryResponse with messages
 * @throws Error if conversation not found or request fails
 */
export async function loadConversationHistory(conversationId: string): Promise<ConversationHistoryResponse> {
  if (!conversationId || conversationId === 'undefined') {
    throw new Error('Invalid conversation ID');
  }

  const token = await getAccessToken();

  const url = `${BASE_URL}/api/conversation/${conversationId}`;

  try {
    const response = await fetch(url, {
      method: 'GET',
      headers: {
        'Authorization': `Bearer ${token}`
      },
      mode: 'cors',
      credentials: 'same-origin',
    });

    if (!response.ok) {
      let errorMessage = 'Failed to load conversation';

      if (response.status === 404) {
        errorMessage = 'Conversation not found';
      } else {
        try {
          const errorData: ErrorResponse = await response.json();
          if (import.meta.env.DEV) {
            errorMessage = errorData.error || `Request failed with status ${response.status}`;
          }
        } catch {
          if (import.meta.env.DEV) {
            errorMessage = `Request failed with status ${response.status}`;
          }
        }
      }

      throw new Error(errorMessage);
    }

    const data: ConversationHistoryResponse = await response.json();
    return data;
  } catch (error) {
    throw error;
  }
}

/**
 * Delete a conversation by ID
 * @param conversationId - The UUID of the conversation to delete
 * @throws Error if conversation not found or request fails
 */
export async function deleteConversation(conversationId: string): Promise<void> {
  const token = await getAccessToken();

  try {
    const response = await fetch(`${BASE_URL}/api/conversation/${conversationId}`, {
      method: 'DELETE',
      headers: {
        'Authorization': `Bearer ${token}`
      },
      mode: 'cors',
      credentials: 'same-origin',
    });

    if (!response.ok) {
      let errorMessage = 'Failed to delete conversation';

      if (response.status === 404) {
        errorMessage = 'Conversation not found';
      } else {
        try {
          const errorData: ErrorResponse = await response.json();
          if (import.meta.env.DEV) {
            errorMessage = errorData.error || `Request failed with status ${response.status}`;
          }
        } catch {
          if (import.meta.env.DEV) {
            errorMessage = `Request failed with status ${response.status}`;
          }
        }
      }

      throw new Error(errorMessage);
    }

    // 204 No Content response - successful deletion
    return;
  } catch (error) {
    throw error;
  }
}

/**
 * Update a conversation title
 * @param conversationId - The UUID of the conversation to update
 * @param title - The new title for the conversation
 * @throws Error if conversation not found or request fails
 */
export async function updateConversationTitle(conversationId: string, title: string): Promise<void> {
  if (!conversationId || conversationId === 'undefined') {
    throw new Error('Invalid conversation ID');
  }

  if (!title.trim()) {
    throw new Error('Title cannot be empty');
  }

  const token = await getAccessToken();

  try {
    const response = await fetch(`${BASE_URL}/api/conversation/${conversationId}`, {
      method: 'PATCH',
      headers: {
        'Content-Type': 'application/json',
        'Authorization': `Bearer ${token}`
      },
      body: JSON.stringify({ title: title.trim() }),
      mode: 'cors',
      credentials: 'same-origin',
    });

    if (!response.ok) {
      let errorMessage = 'Failed to update conversation title';

      if (response.status === 404) {
        errorMessage = 'Conversation not found';
      } else {
        try {
          const errorData: ErrorResponse = await response.json();
          if (import.meta.env.DEV) {
            errorMessage = errorData.error || `Request failed with status ${response.status}`;
          }
        } catch {
          if (import.meta.env.DEV) {
            errorMessage = `Request failed with status ${response.status}`;
          }
        }
      }

      throw new Error(errorMessage);
    }

    // 204 No Content response - successful update
    return;
  } catch (error) {
    throw error;
  }
}

/**
 * Search patients by name or MRN
 * @param query - The search query (name or MRN)
 * @returns Array of matching patients
 * @throws Error if request fails
 */
export async function searchPatients(query: string): Promise<PatientSearchResult[]> {
  const token = await getAccessToken();

  const response = await fetch(`${BASE_URL}/api/patients/search?q=${encodeURIComponent(query)}&limit=20`, {
    method: 'GET',
    headers: {
      'Authorization': `Bearer ${token}`
    },
    mode: 'cors',
    credentials: 'same-origin',
  });

  if (!response.ok) {
    throw new Error('Failed to search patients');
  }

  return response.json();
}

// ── SSE Stream Events ─────────────────────────────────────────────

export interface StreamEventToolStart {
  type: 'tool_start';
  tool: string;
  tool_use_id: string;
  iteration: number;
}

export interface StreamEventToolDone {
  type: 'tool_done';
  tool: string;
  tool_use_id: string;
  elapsed_ms: number;
  iteration: number;
}

export interface StreamEventTextDelta {
  type: 'text_delta';
  text: string;
}

export interface StreamEventSources {
  type: 'sources';
  sources: Source[];
}

export interface StreamEventDone {
  type: 'done';
  conversation_id: string;
  message_saved: boolean;
}

export interface StreamEventError {
  type: 'error';
  error: string;
  error_class?: string;
  conversation_id?: string;
}

export interface StreamEventTitle {
  type: 'title';
  conversation_id: string;
  title: string;
}

export type StreamEvent =
  | StreamEventToolStart
  | StreamEventToolDone
  | StreamEventTextDelta
  | StreamEventSources
  | StreamEventDone
  | StreamEventError
  | StreamEventTitle;

/**
 * Send a query via SSE stream and yield typed events.
 *
 * Uses fetch + ReadableStream to parse SSE manually (EventSource only supports GET).
 */
export async function* sendQueryStream(
  query: string,
  conversationId?: string,
  timeoutMs: number = 120000,
  externalSignal?: AbortSignal,
): AsyncGenerator<StreamEvent> {
  const trimmedQuery = query.trim();
  if (!trimmedQuery) throw new Error('Query cannot be empty');
  if (trimmedQuery.length > 5000) throw new Error('Query exceeds maximum length of 5000 characters');

  const requestBody: QueryRequest = {
    query: trimmedQuery,
    ...(conversationId && { conversation_id: conversationId }),
  };

  const controller = new AbortController();
  const timeoutId = setTimeout(() => controller.abort(), timeoutMs);

  if (externalSignal) {
    externalSignal.addEventListener('abort', () => controller.abort(), { once: true });
  }

  const token = await getAccessToken();

  let response: Response;
  try {
    response = await fetch(`${BASE_URL}/api/query/stream`, {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
        'Authorization': `Bearer ${token}`,
      },
      body: JSON.stringify(requestBody),
      mode: 'cors',
      credentials: 'same-origin',
      signal: controller.signal,
    });
  } catch (err) {
    clearTimeout(timeoutId);
    if (err instanceof Error && err.name === 'AbortError') {
      if (externalSignal?.aborted) {
        throw new DOMException('Aborted', 'AbortError');
      }
      throw new Error('Request timed out. The AI is taking longer than expected to respond. Please try again.');
    }
    throw err;
  }

  clearTimeout(timeoutId);

  if (!response.ok) {
    let errorMessage = 'An error occurred while processing your request';
    try {
      const errorData: ErrorResponse = await response.json();
      errorMessage = errorData.error || `Request failed with status ${response.status}`;
    } catch {
      errorMessage = `Request failed with status ${response.status}`;
    }
    throw new Error(errorMessage);
  }

  const reader = response.body?.getReader();
  if (!reader) throw new Error('Response body is not readable');

  const decoder = new TextDecoder();
  let buffer = '';

  try {
    while (true) {
      const { done, value } = await reader.read();
      if (done) break;

      buffer += decoder.decode(value, { stream: true });
      const lines = buffer.split('\n');
      buffer = lines.pop() || '';

      let currentEvent = '';
      for (const line of lines) {
        if (line.startsWith('event: ')) {
          currentEvent = line.slice(7).trim();
        } else if (line.startsWith('data: ')) {
          const dataStr = line.slice(6);
          try {
            const data = JSON.parse(dataStr);
            switch (currentEvent) {
              case 'tool_start':
                yield { type: 'tool_start', tool: data.tool, tool_use_id: data.tool_use_id, iteration: data.iteration };
                break;
              case 'tool_done':
                yield { type: 'tool_done', tool: data.tool, tool_use_id: data.tool_use_id, elapsed_ms: data.elapsed_ms, iteration: data.iteration };
                break;
              case 'text_delta':
                yield { type: 'text_delta', text: data.text };
                break;
              case 'sources':
                yield { type: 'sources', sources: data.sources };
                break;
              case 'title':
                yield { type: 'title', conversation_id: data.conversation_id, title: data.title };
                break;
              case 'done':
                yield { type: 'done', conversation_id: data.conversation_id, message_saved: data.message_saved };
                break;
              case 'error':
                yield { type: 'error', error: data.error, error_class: data.error_class, conversation_id: data.conversation_id };
                break;
            }
          } catch {
            // skip malformed JSON
          }
          currentEvent = '';
        }
      }
    }
  } finally {
    reader.releaseLock();
  }
}
