import { useEffect, useState, useRef, useCallback } from 'react';
import { useNavigate } from 'react-router-dom';
import { signOut, getCurrentUser } from 'aws-amplify/auth';
import Markdown from 'react-markdown';
import remarkGfm from 'remark-gfm';
import {
  sendQueryStream,
  Source,
  PatientSearchResult,
  ConversationSummary,
  fetchConversations,
  loadConversationHistory,
  deleteConversation,
  searchPatients,
} from '../services/orchestrator';

import logoDark from '../assets/medai-dark-logo.svg';
import logoLight from '../assets/medai-light-logo.svg';
import {
  Plus, LogOut, Copy,
  Send, Moon, Sun, Database, FileText, X,
  Square, Trash2, CheckCircle2, ChevronDown, RotateCcw
} from 'lucide-react';

interface Message {
  text: string;
  sender: 'user' | 'ai';
  sources?: Source[];
  timestamp?: string;
}

interface ChatProps {
  theme: string;
  toggleTheme: () => void;
}

function Chat({ theme, toggleTheme }: ChatProps) {
  const [message, setMessage] = useState('');
  const [messages, setMessages] = useState<Message[]>([]);
  const [conversationId, setConversationId] = useState<string | undefined>(undefined);
  const [isLoading, setIsLoading] = useState(false);
  const [isStreaming, setIsStreaming] = useState(false);
  const [displayName, setDisplayName] = useState('User');
  const [conversations, setConversations] = useState<ConversationSummary[]>([]);
  const [isLoadingConversations, setIsLoadingConversations] = useState(false);
  const [selectedConversationId, setSelectedConversationId] = useState<string | undefined>();
  const [showTemplates, setShowTemplates] = useState(false);
  const [showPatients, setShowPatients] = useState(false);
  const [patientSearchResults, setPatientSearchResults] = useState<PatientSearchResult[]>([]);
  const [isSearchingPatients, setIsSearchingPatients] = useState(false);
  const [selectedPatientName, setSelectedPatientName] = useState<string | null>(null);
  const [selectedPatientMrn, setSelectedPatientMrn] = useState<string | null>(null);
  const [copyToast, setCopyToast] = useState(false);
  const [selectedSource, setSelectedSource] = useState<Source | null>(null);
  const [statusMessage, setStatusMessage] = useState<string | null>(null);
  const [expandedSources, setExpandedSources] = useState<Set<number>>(new Set());
  const chatContainerRef = useRef<HTMLDivElement>(null);
  const abortRef = useRef<AbortController | null>(null);
  const navigate = useNavigate();

  const templates = [
    { id: 'vitals', label: 'Check patient vitals', prompt: 'Show me the latest vitals for' },
    { id: 'medications', label: 'Review medications', prompt: 'What medications is patient taking' },
    { id: 'labs', label: 'Lab results summary', prompt: 'Summarize recent lab results for' },
    { id: 'history', label: 'Medical history', prompt: 'What is the medical history of' },
    { id: 'sc_disabilities', label: 'Service-connected disabilities', prompt: 'What are the service-connected disabilities for' },
    { id: 'military_service', label: 'Military service history', prompt: 'Show the military service history for' },
    { id: 'exposure_check', label: 'Toxic exposure check', prompt: 'Does have any toxic exposure records like Agent Orange or burn pits' },
    { id: 'presumptive_eligibility', label: 'Presumptive eligibility', prompt: 'Check presumptive service-connection eligibility for' },
    { id: 'clinical_reminders', label: 'Overdue clinical reminders', prompt: 'What clinical reminders are overdue for' },
    { id: 'sc_queue', label: 'SC determination queue', prompt: 'Show the pending service-connection determination queue' },
    { id: 'overdue_veterans', label: 'High-priority overdue veterans', prompt: 'Find high-priority veterans who are overdue for visits' },
    { id: 'full_patient_info', label: 'Full patient overview', prompt: 'Give me a full overview of patient' },
  ];

  const generateConversationTitle = useCallback((conversation: ConversationSummary): string => {
    if (conversation.title) return conversation.title;
    if (conversation.first_user_message) {
      return conversation.first_user_message.length > 40
        ? conversation.first_user_message.substring(0, 40) + '...'
        : conversation.first_user_message;
    }
    return `Chat from ${new Date(conversation.created_at).toLocaleDateString()}`;
  }, []);

  const fetchConversationsHandler = useCallback(async () => {
    setIsLoadingConversations(true);
    try {
      const response = await fetchConversations();
      setConversations(response.conversations);
    } catch (error) {
      console.error('Failed to fetch conversations:', error);
    } finally {
      setIsLoadingConversations(false);
    }
  }, []);

  useEffect(() => {
    const loadUser = async () => {
      try {
        const user = await getCurrentUser();
        const username = user.username || localStorage.getItem('username') || 'User';
        setDisplayName(username);
        localStorage.setItem('username', username);
      } catch (error) {
        console.error('Error loading user:', error);
        setDisplayName(localStorage.getItem('username') || 'User');
      }
    };
    loadUser();
    fetchConversationsHandler();
  }, [fetchConversationsHandler]);

  useEffect(() => {
    const savedConvId = localStorage.getItem('currentConversationId');
    if (savedConvId) {
      loadConversation(savedConvId);
    }
  }, []);

  useEffect(() => {
    if (chatContainerRef.current) {
      chatContainerRef.current.scrollTop = chatContainerRef.current.scrollHeight;
    }
  }, [messages, isStreaming]);

  useEffect(() => {
    if (copyToast) {
      const timer = setTimeout(() => setCopyToast(false), 2000);
      return () => clearTimeout(timer);
    }
  }, [copyToast]);

  useEffect(() => {
    if (!selectedSource) return;
    const handleEscape = (event: KeyboardEvent) => {
      if (event.key === 'Escape') setSelectedSource(null);
    };
    window.addEventListener('keydown', handleEscape);
    return () => window.removeEventListener('keydown', handleEscape);
  }, [selectedSource]);

  const handleLogout = async () => {
    localStorage.removeItem('demo_auth');
    localStorage.removeItem('username');
    localStorage.removeItem('currentConversationId');
    try {
      await signOut();
    } catch (error) {
      console.error('Error signing out:', error);
    }
    setMessages([]);
    setConversationId(undefined);
    setConversations([]);
    setSelectedConversationId(undefined);
    navigate('/');
  };

  const handleNewChat = () => {
    setMessages([]);
    setConversationId(undefined);
    setSelectedConversationId(undefined);
    setMessage('');
    setSelectedPatientName(null);
    setSelectedPatientMrn(null);
    setSelectedSource(null);
    localStorage.removeItem('currentConversationId');
    fetchConversationsHandler();
  };

  const insertTemplate = (prompt: string) => {
    setMessage(prompt + ' ');
    setShowTemplates(false);
  };

  const insertPatient = (patient: PatientSearchResult) => {
    setSelectedPatientName(`${patient.first_name} ${patient.last_name}`);
    setSelectedPatientMrn(patient.mrn);
    setMessage(prev => prev.replace(/@\S*$/, `${patient.first_name} ${patient.last_name} `));
    setShowPatients(false);
    setPatientSearchResults([]);
  };

  const handlePatientSearch = async (query: string) => {
    if (query.length < 1) {
      setPatientSearchResults([]);
      return;
    }
    setIsSearchingPatients(true);
    try {
      const results = await searchPatients(query);
      setPatientSearchResults(results);
    } catch (error) {
      console.error('Patient search failed:', error);
    } finally {
      setIsSearchingPatients(false);
    }
  };

  const loadConversation = async (convId: string) => {
    if (convId === selectedConversationId || isLoading || isStreaming) return;

    try {
      const response = await loadConversationHistory(convId);
      setConversationId(response.conversation_id);
      setSelectedConversationId(response.conversation_id);
      setMessages(response.messages.map(msg => ({
        text: msg.content,
        sender: msg.role === 'user' ? 'user' : 'ai',
        sources: msg.sources,
        timestamp: new Date().toISOString(),
      })));
      setMessage('');
      setSelectedPatientName(null);
      setSelectedPatientMrn(null);
      setSelectedSource(null);
    } catch (error) {
      console.error('Failed to load conversation:', error);
      if (error instanceof Error && error.message.includes('not found')) {
        localStorage.removeItem('currentConversationId');
        setConversationId(undefined);
        setSelectedConversationId(undefined);
      }
    }
  };

  const handleDeleteConversation = async (convId: string, event: React.MouseEvent) => {
    event.stopPropagation();
    try {
      await deleteConversation(convId);
      setConversations(prev => prev.filter(conv => conv.conversation_id !== convId));
      if (convId === selectedConversationId) {
        handleNewChat();
      }
    } catch (error) {
      console.error('Failed to delete conversation:', error);
    }
  };

  const toolToStatus = (tool: string): string => {
    if (tool === 'search_clinical_documents') return 'Searching clinical documents...';
    if (tool.startsWith('get_patient_')) return 'Retrieving patient data...';
    if (tool === 'search_patients') return 'Searching patient records...';
    if (tool === 'search_veterans_by_exposure') return 'Searching exposure records...';
    return `Using ${tool.replace(/_/g, ' ')}...`;
  };

  const handleSend = async () => {
    if (message.trim() && !isLoading && !isStreaming) {
      let userMessage = message;
      if (selectedPatientMrn && selectedPatientName) {
        userMessage = userMessage.replace(
          selectedPatientName,
          `${selectedPatientName} [${selectedPatientMrn}]`
        );
      }
      const now = new Date().toISOString();
      setMessages(prev => [...prev, { text: message, sender: 'user', timestamp: now }]);
      setMessage('');
      setSelectedPatientName(null);
      setSelectedPatientMrn(null);
      setIsLoading(true);
      setIsStreaming(true);
      setStatusMessage('Planning...');

      const abortController = new AbortController();
      abortRef.current = abortController;

      let currentConvId = conversationId;
      let fullText = '';
      let finalSources: Source[] = [];
      let toolCallCount = 0;
      let toolDoneCount = 0;

      try {
        const stream = sendQueryStream(userMessage, currentConvId, 120000, abortController.signal);
        for await (const event of stream) {
          switch (event.type) {
            case 'tool_start':
              toolCallCount++;
              setStatusMessage(toolToStatus(event.tool));
              break;
            case 'tool_done':
              toolDoneCount++;
              break;
            case 'text_delta':
              if (toolCallCount > 0 && toolDoneCount === toolCallCount) {
                setStatusMessage(null);
              }
              fullText += event.text;
              setMessages(prev => {
                const next = [...prev];
                const lastIdx = next.length - 1;
                if (lastIdx >= 0 && next[lastIdx].sender === 'ai') {
                  next[lastIdx] = { ...next[lastIdx], text: next[lastIdx].text + event.text };
                } else {
                  next.push({ text: event.text, sender: 'ai', timestamp: new Date().toISOString() });
                }
                return next;
              });
              break;
            case 'sources':
              finalSources = event.sources;
              break;
            case 'title':
              // Title is already persisted on the server; fetch mid-stream so the
              // sidebar shows the new conversation + LLM title without waiting for done.
              fetchConversations()
                .then(resp => setConversations(resp.conversations))
                .catch(() => {});
              break;
            case 'done':
              setStatusMessage(null);
              if (!currentConvId) {
                currentConvId = event.conversation_id;
                setConversationId(event.conversation_id);
                setSelectedConversationId(event.conversation_id);
                localStorage.setItem('currentConversationId', event.conversation_id);
              }
              setMessages(prev => {
                const next = [...prev];
                const lastIdx = next.length - 1;
                if (lastIdx >= 0 && next[lastIdx].sender === 'ai') {
                  next[lastIdx] = { ...next[lastIdx], sources: finalSources };
                }
                return next;
              });
              break;
            case 'error':
              setStatusMessage(null);
              setMessages(prev => [...prev, {
                text: `Error: ${event.error}`,
                sender: 'ai',
              }]);
              break;
          }
        }
        await fetchConversationsHandler();
      } catch (err) {
        setStatusMessage(null);
        if (err instanceof DOMException && err.name === 'AbortError') {
          // User cancelled the stream — do nothing
        } else {
          const errorMessage = err instanceof Error ? err.message : 'Failed to get response';
          setMessages(prev => [...prev, {
            text: `Error: ${errorMessage}`,
            sender: 'ai',
          }]);
          console.error(err);
        }
      } finally {
        setIsLoading(false);
        setIsStreaming(false);
        abortRef.current = null;
        setStatusMessage(null);
      }
    }
  };

  const handleRegenerate = async (messageIndex: number) => {
    if (isLoading || isStreaming) return;

    // Finds most recent user message
    let userMessageText = '';
    for (let i = messageIndex - 1; i >= 0; i--) {
      if (messages[i].sender === 'user') {
        userMessageText = messages[i].text;
        break;
      }
    }

    if (!userMessageText) return;

    // Remove all messages after the user message we're re-thinking from
    setMessages(prev => prev.slice(0, messageIndex));

    // Resends query
    setIsLoading(true);
    setIsStreaming(true);
    setStatusMessage('Re-thinking...');

    const abortController = new AbortController();
    abortRef.current = abortController;

    let fullText = '';
    let finalSources: Source[] = [];
    let toolCallCount = 0;
    let toolDoneCount = 0;

    try {
      const stream = sendQueryStream(userMessageText, conversationId, 120000, abortController.signal);
      for await (const event of stream) {
        switch (event.type) {
          case 'tool_start':
            toolCallCount++;
            setStatusMessage(toolToStatus(event.tool));
            break;
          case 'tool_done':
            toolDoneCount++;
            break;
          case 'text_delta':
            if (toolCallCount > 0 && toolDoneCount === toolCallCount) {
              setStatusMessage(null);
            }
            fullText += event.text;
            setMessages(prev => {
              const next = [...prev];
              const lastIdx = next.length - 1;
              if (lastIdx >= 0 && next[lastIdx].sender === 'ai') {
                next[lastIdx] = { ...next[lastIdx], text: next[lastIdx].text + event.text };
              } else {
                next.push({ text: event.text, sender: 'ai', timestamp: new Date().toISOString() });
              }
              return next;
            });
            break;
          case 'sources':
            finalSources = event.sources;
            break;
          case 'title':
            fetchConversations()
              .then(resp => setConversations(resp.conversations))
              .catch(() => {});
            break;
          case 'done':
            setStatusMessage(null);
            setMessages(prev => {
              const next = [...prev];
              const lastIdx = next.length - 1;
              if (lastIdx >= 0 && next[lastIdx].sender === 'ai') {
                next[lastIdx] = { ...next[lastIdx], sources: finalSources };
              }
              return next;
            });
            break;
          case 'error':
            setStatusMessage(null);
            setMessages(prev => [...prev, {
              text: `Error: ${event.error}`,
              sender: 'ai',
            }]);
            break;
        }
      }
      await fetchConversationsHandler();
    } catch (err) {
      setStatusMessage(null);
      if (err instanceof DOMException && err.name === 'AbortError') {
        // User cancelled
      } else {
        const errorMessage = err instanceof Error ? err.message : 'Failed to get response';
        setMessages(prev => [...prev, {
          text: `Error: ${errorMessage}`,
          sender: 'ai',
        }]);
        console.error(err);
      }
    } finally {
      setIsLoading(false);
      setIsStreaming(false);
      abortRef.current = null;
      setStatusMessage(null);
    }
  };

  const handleStop = () => {
    abortRef.current?.abort();
    abortRef.current = null;
    setIsLoading(false);
    setIsStreaming(false);
  };

  const activeConversation = conversations.find(c => c.conversation_id === conversationId);
  const activeConversationLabel = activeConversation
    ? generateConversationTitle(activeConversation)
    : undefined;

  const toggleSources = (messageIndex: number) => {
    setExpandedSources(prev => {
      const next = new Set(prev);
      if (next.has(messageIndex)) {
        next.delete(messageIndex);
      } else {
        next.add(messageIndex);
      }
      return next;
    });
  };

  return (
    <div className="bg-white text-slate-900 dark:bg-navy-950 dark:text-slate-50 h-screen flex overflow-hidden transition-colors duration-200">
      {/* Left Sidebar */}
      <aside className="w-64 flex-shrink-0 bg-slate-50 dark:bg-navy-900 border-r border-slate-200 dark:border-navy-800 flex flex-col h-full z-10">
        <div className="p-4 border-b border-slate-200 dark:border-navy-800 flex items-center justify-between">
          <button onClick={() => navigate('/')} className="cursor-pointer">
            <img src={theme === 'dark' ? logoDark : logoLight} alt="MedAI" className="h-8" />
          </button>
          <button onClick={toggleTheme} className="text-slate-500 hover:text-slate-900 dark:text-slate-400 dark:hover:text-white transition-colors">
            {theme === 'dark' ? <Sun className="w-4 h-4" /> : <Moon className="w-4 h-4" />}
          </button>
        </div>

        <div className="p-4 flex-grow overflow-y-auto">
          <button
            onClick={handleNewChat}
            className="w-full flex items-center gap-2 px-3 py-2 text-sm font-medium bg-white dark:bg-navy-950 border border-slate-200 dark:border-navy-800 rounded-sm hover:border-slate-300 dark:hover:border-navy-700 shadow-sm transition-colors mb-6"
          >
            <Plus className="w-4 h-4" />
            New query
          </button>

          <div>
            <div className="text-xs font-semibold tracking-wide text-slate-500 dark:text-slate-400 uppercase mb-2">Recent Queries</div>
            {isLoadingConversations ? (
              <div className="px-3 py-2 text-sm text-slate-400 dark:text-slate-500">Loading recent chats...</div>
            ) : conversations.length > 0 ? (
              <ul className="space-y-1">
                {conversations.map((conversation) => {
                  const isActive = conversation.conversation_id === conversationId;
                  return (
                    <li key={conversation.conversation_id} className="group relative">
                      <button
                        onClick={() => loadConversation(conversation.conversation_id)}
                        className={`block w-full rounded-sm px-3 py-2 text-left transition-colors ${
                          isActive
                            ? 'bg-slate-200/50 font-medium text-slate-900 dark:bg-navy-800/50 dark:text-white'
                            : 'text-slate-600 hover:bg-slate-100 dark:text-slate-300 dark:hover:bg-navy-800'
                        }`}
                      >
                        <div className="truncate text-sm">{generateConversationTitle(conversation)}</div>
                        <div className="mt-1 text-[11px] text-slate-400 dark:text-slate-500">
                          {new Date(conversation.updated_at).toLocaleDateString(undefined, { month: 'short', day: 'numeric' })} · {conversation.message_count} messages
                        </div>
                      </button>
                      <button
                        onClick={(e) => handleDeleteConversation(conversation.conversation_id, e)}
                        className="absolute right-1 top-1/2 -translate-y-1/2 p-1 text-slate-400 hover:text-red-500 dark:hover:text-red-400 opacity-0 group-hover:opacity-100 transition-opacity"
                        aria-label="Delete conversation"
                      >
                        <Trash2 className="w-3.5 h-3.5" />
                      </button>
                    </li>
                  );
                })}
              </ul>
            ) : (
              <div className="px-3 py-2 text-sm text-slate-400 dark:text-slate-500">No recent chats yet.</div>
            )}
          </div>
        </div>

        <div className="p-4 border-t border-slate-200 dark:border-navy-800">
          <div className="flex items-center justify-between">
            <div className="flex flex-col">
              <span className="text-xs text-slate-500 dark:text-slate-400">Logged in as</span>
              <span className="text-sm font-medium truncate">{displayName}</span>
            </div>
            <button onClick={handleLogout} className="text-slate-500 hover:text-slate-900 dark:text-slate-400 dark:hover:text-white">
              <LogOut className="w-4 h-4" />
            </button>
          </div>
        </div>
      </aside>

      {/* Main Chat Area */}
      <main className="flex-1 flex flex-col min-w-0 bg-slate-50/50 dark:bg-navy-950/50">

        {/* Header */}
        <header className="h-14 bg-white dark:bg-navy-900 border-b border-slate-200 dark:border-navy-800 flex items-center justify-between px-6 flex-shrink-0 shadow-sm z-10">
          <div className="flex items-center gap-3 min-w-0">
            <h2 className="text-sm font-medium text-slate-800 dark:text-slate-200 truncate">
              {activeConversationLabel ?? (messages.length > 0 ? 'Active Query' : 'New Query')}
            </h2>
          </div>
        </header>

        {/* Messages Area */}
        <div className="flex-1 overflow-y-auto p-6 md:p-8 space-y-8" ref={chatContainerRef}>
          {messages.length === 0 ? (
            <div className="max-w-4xl mx-auto w-full text-center py-12">
              <p className="text-lg font-medium text-slate-700 dark:text-slate-300 mb-2">Welcome to MedAI</p>
              <p className="text-sm text-slate-500 dark:text-slate-400">Ask questions about healthcare documents or patient data</p>
              <p className="text-xs text-slate-400 dark:text-slate-500 mt-1">Connected to LLM Orchestrator (RAG + MCP)</p>
            </div>
          ) : (
            messages.map((msg, idx) => (
              <div key={idx} className={`flex flex-col ${msg.sender === 'user' ? 'items-end' : 'items-start'} max-w-4xl mx-auto w-full`}>
                {/* Message header */}
                <div className={`flex items-center gap-2 mb-1.5 ${msg.sender === 'user' ? 'flex-row-reverse' : ''}`}>
                  <span className="text-xs font-medium text-slate-700 dark:text-slate-300">
                    {msg.sender === 'user' ? displayName : 'MedAI Engine'}
                  </span>
                  <span className="text-xs text-slate-400 dark:text-slate-500">{msg.timestamp ? new Date(msg.timestamp).toLocaleTimeString(undefined, { hour: '2-digit', minute: '2-digit' }) : ''}</span>
                </div>

                {/* Message body */}
                <div className={`${
                  msg.sender === 'user'
                    ? 'bg-white dark:bg-navy-900 border border-slate-200 dark:border-navy-800 shadow-sm px-4 py-3 text-sm text-slate-900 dark:text-slate-100 rounded-sm max-w-[85%] leading-relaxed'
                    : 'w-full bg-white dark:bg-navy-900 border border-slate-200 dark:border-navy-800 shadow-sm rounded-sm p-5'
                }`}>
                  {msg.sender === 'ai' ? (
                    <>
                      {/* AI Content */}
                      <div className="border-l-2 border-teal-600 pl-4 py-1 text-sm text-slate-800 dark:text-slate-200 leading-relaxed space-y-4 markdown-content">
                        <Markdown remarkPlugins={[remarkGfm]}>{msg.text}</Markdown>

                        {/* Sources/Citations */}
                        {msg.sources && msg.sources.length > 0 && (
                          <div className="mt-5 pt-4 border-t border-slate-100 dark:border-navy-800">
                            {/* Header with toggle button */}
                            <button
                              onClick={() => toggleSources(idx)}
                              className="flex items-center gap-2 w-full text-left text-xs font-medium text-slate-600 dark:text-slate-400 hover:text-slate-900 dark:hover:text-slate-200 transition-colors mb-2"
                            >
                              <ChevronDown
                                className={`w-3.5 h-3.5 transition-transform ${
                                  expandedSources.has(idx) ? 'rotate-0' : '-rotate-90'
                                }`}
                              />
                              <span>
                                {msg.sources.length} {msg.sources.length > 1 ? 'Source' : 'Sources'}
                              </span>
                            </button>

                            {expandedSources.has(idx) && (
                              <div className="mt-2 text-xs text-slate-500 dark:text-slate-400 space-y-1.5">
                                {msg.sources.map((source, sourceIdx) => (
                                  <button
                                    key={sourceIdx}
                                    onClick={() => setSelectedSource(source)}
                                    className="flex w-full items-start gap-2 rounded-sm px-2 py-1.5 text-left hover:bg-slate-50 hover:text-slate-700 dark:hover:bg-navy-950 dark:hover:text-slate-300 transition-colors"
                                  >
                                    <span className="mt-0.5 flex-shrink-0">
                                      {source.type === 'mcp' ? <Database className="w-3 h-3" /> : <FileText className="w-3 h-3" />}
                                    </span>
                                    <span className="space-y-0.5 min-w-0">
                                      <span className="block">
                                        {source.citation}
                                        {source.title && ` - ${source.title}`}
                                      </span>
                                      <span className="block text-[11px] text-slate-400 dark:text-slate-500">
                                        {source.type === 'rag' ? 'View source excerpt' : 'View tool output'}
                                      </span>
                                    </span>
                                  </button>
                                ))}
                              </div>
                            )}
                          </div>  
                        )}

                        {/* Action bar */}
                        <div className="mt-4 pt-3 flex items-center gap-3 border-t border-slate-100 dark:border-navy-800">
                          <button
                            onClick={() => {
                              navigator.clipboard.writeText(msg.text);
                              setCopyToast(true);
                            }}
                            className="flex items-center gap-1.5 text-xs font-medium text-slate-600 dark:text-slate-300 hover:text-teal-600 dark:hover:text-teal-400 transition-colors bg-slate-50 dark:bg-navy-950 px-2.5 py-1.5 rounded-sm border border-slate-200 dark:border-navy-700 shadow-sm"
                          >
                            <Copy className="w-3.5 h-3.5" /> Copy Note
                          </button>

                          {/* Regenerate button */}
                          <button
                            onClick={() => handleRegenerate(idx)}
                            disabled={isLoading || isStreaming}
                            className="flex items-center gap-1.5 text-xs font-medium text-slate-600 dark:text-slate-300 hover:text-blue-600 dark:hover:text-blue-400 transition-colors bg-slate-50 dark:bg-navy-950 px-2.5 py-1.5 rounded-sm border border-slate-200 dark:border-navy-700 shadow-sm disabled:opacity-50 disabled:cursor-not-allowed"
                          >
                            <RotateCcw className="w-3.5 h-3.5" /> Regenerate  
                          </button>
                        </div>
                      </div>
                    </>
                  ) : (
                    <Markdown remarkPlugins={[remarkGfm]}>{msg.text}</Markdown>
                  )}
                </div>
              </div>
            ))
          )}

          {/* Loading indicator */}
          {isLoading && (
            <div className="flex flex-col items-start max-w-4xl mx-auto w-full">
              <div className="flex items-center gap-2 mb-1.5">
                <span className="text-xs font-medium text-slate-700 dark:text-slate-300">MedAI Engine</span>
                <span className="text-xs text-slate-400 dark:text-slate-500">{new Date().toLocaleTimeString(undefined, { hour: '2-digit', minute: '2-digit' })}</span>
              </div>
              <div className="w-full bg-white dark:bg-navy-900 border border-slate-200 dark:border-navy-800 shadow-sm rounded-sm p-5">
                <div className="border-l-2 border-teal-600 pl-4 py-1">
                  <div className="flex items-center gap-2 text-xs text-slate-500 dark:text-slate-400">
                    <div className="flex gap-1">
                      <span className="w-2 h-2 bg-teal-500 rounded-full animate-pulse"></span>
                      <span className="w-2 h-2 bg-teal-500 rounded-full animate-pulse" style={{ animationDelay: '150ms' }}></span>
                      <span className="w-2 h-2 bg-teal-500 rounded-full animate-pulse" style={{ animationDelay: '300ms' }}></span>
                    </div>
                    <span>{statusMessage || 'Thinking...'}</span>
                  </div>
                </div>
              </div>
            </div>
          )}
        </div>

        {/* Input Area */}
        <div className="p-4 md:p-6 bg-white dark:bg-navy-900 border-t border-slate-200 dark:border-navy-800 flex-shrink-0 z-10 shadow-[0_-4px_6px_-1px_rgba(0,0,0,0.02)]">
          <div className="max-w-4xl mx-auto">
            {/* Command hints */}
            <div className="flex items-center gap-4 mb-2 text-xs">
              <div className="flex items-center gap-1.5">
                <kbd className="px-1.5 py-0.5 bg-slate-100 dark:bg-navy-800 border border-slate-200 dark:border-navy-700 rounded-sm font-mono text-slate-600 dark:text-slate-400">/</kbd>
                <span className="text-slate-500 dark:text-slate-400">Prompt templates</span>
              </div>
              <div className="flex items-center gap-1.5">
                <kbd className="px-1.5 py-0.5 bg-slate-100 dark:bg-navy-800 border border-slate-200 dark:border-navy-700 rounded-sm font-mono text-slate-600 dark:text-slate-400">@</kbd>
                <span className="text-slate-500 dark:text-slate-400">Search patients</span>
              </div>
            </div>

            {/* Template/Patient popup */}
            {(showTemplates || showPatients) && (
              <div className="mb-2 bg-white dark:bg-navy-900 border border-slate-200 dark:border-navy-800 rounded-sm shadow-lg overflow-hidden max-h-48 overflow-y-auto">
                {showTemplates && (
                  <div className="p-2">
                    <div className="text-xs font-medium text-teal-600 dark:text-teal-400 px-2 py-1 mb-1">Prompt Templates — click to insert</div>
                    {templates.map(t => (
                      <button
                        key={t.id}
                        onClick={() => insertTemplate(t.prompt)}
                        className="w-full text-left px-3 py-2 text-sm text-slate-700 dark:text-slate-300 hover:bg-slate-100 dark:hover:bg-navy-800 rounded-sm transition-colors flex items-center justify-between"
                      >
                        <span>{t.label}</span>
                        <span className="text-xs text-slate-400 font-mono">{t.prompt.split(' ').slice(0, 3).join(' ')}...</span>
                      </button>
                    ))}
                  </div>
                )}
                {showPatients && (
                  <div className="p-2">
                    <div className="text-xs font-medium text-teal-600 dark:text-teal-400 px-2 py-1 mb-1">Patients — type to search</div>
                    {isSearchingPatients ? (
                      <div className="px-3 py-2 text-sm text-slate-400">Searching patients...</div>
                    ) : patientSearchResults.length > 0 ? (
                      patientSearchResults.map(p => (
                        <button
                          key={p.id}
                          onClick={() => insertPatient(p)}
                          className="w-full text-left px-3 py-2 text-sm text-slate-700 dark:text-slate-300 hover:bg-slate-100 dark:hover:bg-navy-800 rounded-sm transition-colors flex items-center justify-between"
                        >
                          <span>{p.first_name} {p.last_name}</span>
                          <span className="text-xs text-slate-400 font-mono">{p.mrn}</span>
                        </button>
                      ))
                    ) : message.includes('@') ? (
                      <div className="px-3 py-2 text-sm text-slate-400">Keep typing to search...</div>
                    ) : (
                      <div className="px-3 py-2 text-sm text-slate-400">Type after @ to search patients</div>
                    )}
                  </div>
                )}
              </div>
            )}

            {/* Input */}
            <div className="relative flex items-end border border-slate-300 dark:border-navy-700 rounded-sm bg-slate-50 dark:bg-navy-950 shadow-sm focus-within:ring-1 focus-within:ring-teal-600 focus-within:border-teal-600 dark:focus-within:ring-teal-500 transition-all">
              <textarea
                rows={1}
                placeholder="Enter clinical query..."
                className="w-full bg-transparent text-sm py-3 px-4 focus:outline-none placeholder-slate-400 dark:placeholder-slate-500 max-h-32 overflow-y-auto resize-none"
                value={message}
                maxLength={5000}
                onChange={(e) => {
                  const val = e.target.value;
                  setMessage(val);
                  if (val.endsWith('/')) {
                    setShowTemplates(true);
                    setShowPatients(false);
                  } else if (val.endsWith('@')) {
                    setShowPatients(true);
                    setShowTemplates(false);
                    setPatientSearchResults([]);
                  } else if (val.includes('@')) {
                    const atIndex = val.lastIndexOf('@');
                    const searchQuery = val.slice(atIndex + 1);
                    if (searchQuery.length >= 1 && !searchQuery.includes(' ')) {
                      handlePatientSearch(searchQuery);
                    }
                  } else {
                    setShowTemplates(false);
                    setShowPatients(false);
                  }
                  e.target.style.height = 'auto';
                  e.target.style.height = Math.min(e.target.scrollHeight, 100) + 'px';
                }}
                onKeyDown={(e) => {
                  if (e.key === 'Enter' && !e.shiftKey && !isLoading && !isStreaming) {
                    e.preventDefault();
                    setShowTemplates(false);
                    setShowPatients(false);
                    handleSend();
                  }
                }}
                disabled={isLoading || isStreaming}
              />
              <button
                onClick={isLoading || isStreaming ? handleStop : handleSend}
                className={`p-3 text-white bg-teal-600 hover:bg-teal-700 transition-colors flex-shrink-0 m-1 rounded-sm shadow-sm disabled:opacity-50 disabled:cursor-not-allowed ${
                  isLoading || isStreaming
                    ? 'bg-red-600 hover:bg-red-700'
                    : 'bg-teal-600 hover:bg-teal-700'
                }`}
                disabled={!isLoading && !isStreaming && !message.trim()}
              >
                {isLoading || isStreaming ? (
                  <Square className="w-4 h-4 fill-current" />
                ) : (
                  <Send className="w-4 h-4" />
                )}
              </button>
            </div>

            <div className="flex items-center justify-between mt-2">
              <span className="text-[10px] text-slate-400 dark:text-slate-500">
                {message.length > 0 && `${message.length.toLocaleString()} / 5,000`}
              </span>
              <span className="text-[10px] text-slate-400 dark:text-slate-500 flex items-center gap-1.5">
                MedAI is an assistive tool. Verify critical findings against primary EHR systems before clinical decision making.
              </span>
            </div>
          </div>
        </div>
      </main>

      {/* Copy Toast */}
      {copyToast && (
        <div className="fixed bottom-8 left-1/2 -translate-x-1/2 z-50 flex items-center gap-2 px-4 py-2 bg-slate-900 dark:bg-white text-white dark:text-slate-900 text-sm font-medium rounded-sm shadow-lg animate-fade-in-up">
          <CheckCircle2 className="w-4 h-4" />
          Note copied to clipboard
        </div>
      )}

      {/* Source Popup */}
      {selectedSource && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-950/60 p-4 backdrop-blur-sm">
          <button
            aria-label="Close source popup"
            className="absolute inset-0 cursor-default"
            onClick={() => setSelectedSource(null)}
          />
          <div className="relative z-10 flex max-h-[85vh] w-full max-w-4xl flex-col overflow-hidden rounded-md border border-slate-200 bg-white shadow-2xl dark:border-navy-800 dark:bg-navy-900">
            <div className="flex items-start justify-between gap-4 border-b border-slate-200 px-5 py-4 dark:border-navy-800">
              <div className="space-y-1">
                <div className="flex items-center gap-2 text-xs font-semibold uppercase tracking-wide text-teal-700 dark:text-teal-400">
                  {selectedSource.type === 'mcp' ? <Database className="h-3.5 w-3.5" /> : <FileText className="h-3.5 w-3.5" />}
                  <span>{selectedSource.type === 'mcp' ? 'Tool source' : 'Clinical document source'}</span>
                </div>
                <h3 className="text-base font-semibold text-slate-900 dark:text-slate-100">
                  {selectedSource.citation}
                  {selectedSource.title && ` - ${selectedSource.title}`}
                </h3>
              </div>
              <div className="flex items-center gap-2">
                <button
                  onClick={() => setSelectedSource(null)}
                  className="rounded-sm p-2 text-slate-500 transition-colors hover:bg-slate-100 hover:text-slate-900 dark:text-slate-400 dark:hover:bg-navy-950 dark:hover:text-slate-100"
                >
                  <X className="h-4 w-4" />
                </button>
              </div>
            </div>
            <div className="overflow-y-auto px-5 py-4 space-y-4">
              {selectedSource.type === 'rag' && selectedSource.description && (
                <div className="rounded-sm border border-slate-200 bg-slate-50 p-4 dark:border-navy-800 dark:bg-navy-950">
                  <div className="prose prose-sm prose-slate dark:prose-invert max-w-none text-xs text-slate-500 dark:text-slate-400 markdown-content">
                    <Markdown remarkPlugins={[remarkGfm]}>{selectedSource.description}</Markdown>
                  </div>
                  {selectedSource.url && (
                    <a href={selectedSource.url} target="_blank" rel="noreferrer" className="block mt-3 text-xs text-teal-600 dark:text-teal-400 underline">
                      Open source file
                    </a>
                  )}
                </div>
              )}
              {selectedSource.type === 'mcp' && (
                <>
                  {selectedSource.metadata?.input && (
                    <div className="rounded-sm border border-slate-200 bg-slate-50 p-4 dark:border-navy-800 dark:bg-navy-950">
                      <div className="text-[11px] font-semibold uppercase tracking-wide text-slate-500 dark:text-slate-400 mb-2">Tool Input</div>
                      <pre className="text-xs text-slate-700 dark:text-slate-300 whitespace-pre-wrap font-mono">
                        {JSON.stringify(selectedSource.metadata.input, null, 2)}
                      </pre>
                    </div>
                  )}
                  {selectedSource.metadata?.output && (
                    <div className="rounded-sm border border-slate-200 bg-slate-50 p-4 dark:border-navy-800 dark:bg-navy-950">
                      <div className="text-[11px] font-semibold uppercase tracking-wide text-slate-500 dark:text-slate-400 mb-2">Tool Output</div>
                      <pre className="text-xs text-slate-700 dark:text-slate-300 whitespace-pre-wrap font-mono">
                        {JSON.stringify(selectedSource.metadata.output, null, 2)}
                      </pre>
                    </div>
                  )}
                </>
              )}
            </div>
          </div>
        </div>
      )}
    </div>
  );
}

export default Chat;
