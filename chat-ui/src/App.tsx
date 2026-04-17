import { useEffect, useState } from 'react'
import './App.css'
import { sendQuery, Source, fetchConversations, loadConversationHistory, deleteConversation, updateConversationTitle, ConversationSummary } from './services/orchestrator'
import Markdown from 'react-markdown'
import logoDark from "./assets/medai-dark-logo.svg"
import logoLight from "./assets/medai-light-logo.svg"
import remarkGfm from 'remark-gfm'
import './services/amplify'
import { signUp, signIn, signOut, getCurrentUser } from 'aws-amplify/auth'
import { Toggle } from "./components/Toggle"

interface Message {
  text: string;
  sender: 'user' | 'ai';
  sources?: Source[];
}

function App() {
  const [message, setMessage] = useState('')
  const [messages, setMessages] = useState<Message[]>([])
  const [conversationId, setConversationId] = useState<string | undefined>(undefined)
  const [isLoading, setIsLoading] = useState(false)
  const [preview, setPreview] = useState<string | ArrayBuffer | null>(null);
  const [isLoggedIn, setIsLoggedIn] = useState(false)
  const [username, setUsername] = useState('')
  const [password, setPassword] = useState('')
  const [loginError, setLoginError] = useState<string | null>(null)
  const [isStreaming, setIsStreaming] = useState(false)
  const [isDark, setIsDark] = useState(window.matchMedia("(prefers-color-scheme: dark)").matches); //If the user has dark mode as their preferred color mode, default to that on launch.
  const logo = isDark ? logoDark : logoLight; //Have the logo follow the same style rules as above

  // Chat history state
  const [conversations, setConversations] = useState<ConversationSummary[]>([])
  const [isLoadingConversations, setIsLoadingConversations] = useState(false)
  const [selectedConversationId, setSelectedConversationId] = useState<string | undefined>()
  const [editingConversationId, setEditingConversationId] = useState<string | undefined>()
  const [editingTitle, setEditingTitle] = useState('')

  const sleep = (ms: number) => new Promise(res => setTimeout(res, ms))

  const streamIntoLastAiMessage = async (fullText: string) => {
    setIsStreaming(true)
    try {
      const delay = 12

      for (let i = 0; i < fullText.length; i++) {
        const ch = fullText[i]

        setMessages(prev => {
          const next = [...prev]
          const lastIdx = next.length - 1
          if (lastIdx >= 0 && next[lastIdx].sender === 'ai') {
            next[lastIdx] = {
              ...next[lastIdx],
              text: next[lastIdx].text + ch
            }
          }
          return next
        })

        if (ch !== ' ') await sleep(delay)
      }
    } finally {
      setIsStreaming(false)
    }
  }

  useEffect(() => {
    //If the
    const checkSession = async () => {
    try {
      await getCurrentUser(); // Throws if no valid session
      setIsLoggedIn(true);

      // Fetch conversations after confirming session
      await fetchConversationsHandler()

      // Try to restore conversation from localStorage
      const savedConvId = localStorage.getItem('currentConversationId')
      if (savedConvId) {
        try {
          await loadConversation(savedConvId)
        } catch (error) {
          // 404 or other error - clear invalid ID
          localStorage.removeItem('currentConversationId')
        }
      }
    } catch {
        // Session expired or not logged in — clean up stale flags
        setMessages([])
        setConversationId(undefined)
        setMessage('')
        setPreview(null)
        setUsername('')
        setPassword('')
        setIsLoggedIn(false)
        setConversations([])
        setSelectedConversationId(undefined)
      }
    };
    checkSession();
  }, [])

  // Persist current conversation ID to localStorage
  useEffect(() => {
    if (conversationId) {
      localStorage.setItem('currentConversationId', conversationId)
    }
  }, [conversationId])

  const handleLogin = async (e: React.FormEvent) => {
    e.preventDefault()
    setLoginError(null)

    //prevent empty logins
    if (!username.trim() || !password.trim()) {
      setLoginError('Please enter both username and password.')
      console.error('Both a username and password are needed to log in.')
      return
    }
    /* Sign Up
    try {
      const { isSignUpComplete, userId, nextStep } = await signUp({
          username,
          password,
          options: {
            userAttributes: {
              // Add any attributes you need here, e.g., email: username
            },
            autoSignIn: false //Set currently for testing, we can set this back later
          }
      })
      console.log('Sign up result:', { isSignUpComplete, userId, nextStep })

      // Only set logged in if sign-up succeeded
      localStorage.setItem('demo_auth', '1')
      localStorage.setItem('demo_username', username.trim())
      setIsLoggedIn(true)
    }
    catch(error) {
      const message = error instanceof Error ? error.message : String(error);
      setLoginError('' + error)
      return // Stop execution on error
    }
    */
    try {
      const { nextStep } = await signIn({
          username,
          password,
          }
      )
      console.log('Log in success')

      // Only set logged in if sign-up succeeded
      localStorage.setItem('demo_auth', '1')
      localStorage.setItem('username', username.trim())
      setIsLoggedIn(true)

      // Fetch conversations after login
      await fetchConversationsHandler()
    }
    catch(error) {
      setLoginError('' + error.message)
      console.error(error);
      return // Stop execution on error
    }
  }

  const handleLogout = async () => {
    localStorage.removeItem('demo_auth')
    localStorage.removeItem('username')
    localStorage.removeItem('currentConversationId')
    // Log out the user on Cognito's side
    try {
      await signOut()
    } catch (error) {
      console.error('Error signing out:', error)
    }

    // Clear chat state, then boot the user to the sign in page
    setMessages([])
    setConversationId(undefined)
    setMessage('')
    setPreview(null)
    setUsername('')
    setPassword('')
    setIsLoggedIn(false)
    setConversations([])
    setSelectedConversationId(undefined)
  }

  const handleSend = async () => {
    if (message.trim() && !isLoading) {
      const userMessage = message
      setMessages([...messages, { text: userMessage, sender: 'user' }])
      setMessage('')
      setIsLoading(true)

      try {
        const response = await sendQuery(userMessage, conversationId)

        // Update conversation ID if this is the first message
        if (!conversationId) {
          setConversationId(response.conversation_id)
          setSelectedConversationId(response.conversation_id)
        }

        // Add AI response with sources
        setMessages(prev => [...prev, {
          text: '',
          sender: 'ai',
          sources: response.sources
        }])

        await streamIntoLastAiMessage(response.response)

        // Refresh conversations list to update ordering by last message
        await fetchConversationsHandler()

      } catch (err) {
        const errorMessage = err instanceof Error ? err.message : 'Failed to get response'

        setMessages(prev => [...prev, {
          text: `Error: ${errorMessage}`,
          sender: 'ai'
        }])
        console.error(err)
      }
      finally {
        setIsLoading(false)
      }
    }
  }

  const handleOnChange = (e: React.FormEvent<HTMLInputElement>) => {
    const target = e.target as HTMLInputElement & {
      files: FileList;
    }


    const file = new FileReader;

    file.onload = function() {
      setPreview(file.result);
    }
    file.readAsDataURL(target.files[0])
}

  // Chat history handlers
  const fetchConversationsHandler = async () => {
    setIsLoadingConversations(true)
    try {
      const response = await fetchConversations()
      console.log('Fetched conversations:', response.conversations)
      setConversations(response.conversations)
    } catch (error) {
      console.error('Failed to fetch conversations:', error)
    } finally {
      setIsLoadingConversations(false)
    }
  }

  const generateConversationTitle = (conversation: ConversationSummary): string => {
    // Priority 1: Backend title (if populated)
    if (conversation.title) return conversation.title

    // Priority 2: First user message from backend (truncated at 40 chars)
    if (conversation.first_user_message) {
      return conversation.first_user_message.length > 40
        ? conversation.first_user_message.substring(0, 40) + '...'
        : conversation.first_user_message
    }

    // Priority 3: Date-based fallback
    return `Chat from ${new Date(conversation.created_at).toLocaleDateString()}`
  }

  const loadConversation = async (conversationId: string) => {
    console.log('Loading conversation:', conversationId)

    // Don't reload if already viewing this conversation
    if (conversationId === selectedConversationId) {
      console.log('Already viewing this conversation')
      return
    }

    try {
      const response = await loadConversationHistory(conversationId)
      console.log('Loaded conversation successfully:', response)

      // Transform backend messages to frontend Message format
      const transformedMessages: Message[] = response.messages.map(msg => ({
        text: msg.content,
        sender: msg.role === 'user' ? 'user' : 'ai',
        sources: msg.sources
      }))

      setMessages(transformedMessages)
      setConversationId(conversationId)
      setSelectedConversationId(conversationId)
      setMessage('')
      setPreview(null)
    } catch (error) {
      console.error('Failed to load conversation:', conversationId, error)
      // If 404 or other error, clear invalid state
      if (error instanceof Error && error.message.includes('not found')) {
        localStorage.removeItem('currentConversationId')
        setConversationId(undefined)
        setSelectedConversationId(undefined)
      }
    }
  }

  const handleNewChat = () => {
    setMessages([])
    setConversationId(undefined)
    setSelectedConversationId(undefined)
    setMessage('')
    setPreview(null)
    localStorage.removeItem('currentConversationId')
    fetchConversationsHandler()
  }

  const handleDeleteConversation = async (conversationId: string, event: React.MouseEvent) => {
    event.stopPropagation()

    try {
      await deleteConversation(conversationId)

      // Remove from local state
      setConversations(prev => prev.filter(conv => conv.conversation_id !== conversationId))

      // If deleting current conversation, trigger new chat
      if (conversationId === selectedConversationId) {
        handleNewChat()
      }
    } catch (error) {
      console.error('Failed to delete conversation:', error)
    }
  }

  const handleStartEditTitle = (conversationId: string, currentTitle: string, event: React.MouseEvent) => {
    event.stopPropagation()
    setEditingConversationId(conversationId)
    setEditingTitle(currentTitle)
  }

  const handleSaveTitle = async (conversationId: string, event?: React.MouseEvent) => {
    if (event) event.stopPropagation()

    if (!editingTitle.trim()) {
      setEditingConversationId(undefined)
      return
    }

    try {
      await updateConversationTitle(conversationId, editingTitle)

      // Update local state
      setConversations(prev => prev.map(conv =>
        conv.conversation_id === conversationId
          ? { ...conv, title: editingTitle }
          : conv
      ))

      setEditingConversationId(undefined)
      setEditingTitle('')
    } catch (error) {
      console.error('Failed to update conversation title:', error)
    }
  }

  const handleCancelEdit = (event: React.MouseEvent) => {
    event.stopPropagation()
    setEditingConversationId(undefined)
    setEditingTitle('')
  }


if (!isLoggedIn) {
  return (
    <div data-theme={isDark ? "dark" : "light"} className="auth-page">
      <div className="auth-card card">
        <img src={logo} alt="MedAI" style={{ maxWidth: 200, margin: '0 auto 32px', display: 'block' }} />
        <h2 className="auth-title">Healthcare Chat</h2>
        <p className="auth-subtitle">Please enter your credentials to continue</p>

        <form onSubmit={handleLogin} className="auth-form">
          <div className="field">
            <span>Username</span>
            <input
              type="text"
              value={username}
              onChange={(e) => setUsername(e.target.value)}
              placeholder="Enter username"
              autoComplete='username'
            />
          </div>
          <div className="field">
            <span>Password</span>
            <input
              type="password"
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              placeholder="Enter password"
              autoComplete='current-password'
            />
          </div>
          {loginError && (
            <div className="error">
              <strong>Error:</strong> {loginError}
            </div>
          )}

          <button type="submit" className="btn btn-primary">Sign In</button>
        </form>
      </div>
    </div>
  )
}
  const displayName = localStorage.getItem('username') || 'User'

  return (
    <div data-theme={isDark ? "dark" : "light"} className="app">
      {/* Left Sidebar */}
      <aside className="sidebar card">
        <div className="sidebar-section">
          <img src={logo} alt="MedAI" className="sidebar-logo" />
          <div className="sidebar-subtitle">Healthcare Chat</div>
        </div>

        <div className="sidebar-section">
          <button
            className="btn btn-primary btn-new-chat"
            onClick={handleNewChat}
            disabled={isLoading || isStreaming}
          >
            <svg width="16" height="16" viewBox="0 0 16 16" fill="currentColor">
              <path d="M8 2v12M2 8h12" stroke="currentColor" strokeWidth="2" strokeLinecap="round"/>
            </svg>
            New Chat
          </button>
        </div>

        <div className="sidebar-section chat-history">
          <div className="chat-history-title">Recent Chats</div>
          <div className="chat-history-list">
            {isLoadingConversations ? (
              <div className="chat-history-loading">Loading...</div>
            ) : conversations.length === 0 ? (
              <div className="chat-history-empty">No conversations yet</div>
            ) : (
              conversations.map(conv => {
                const isSelected = conv.conversation_id === selectedConversationId
                const title = generateConversationTitle(conv)
                const isEditing = editingConversationId === conv.conversation_id

                return (
                  <div
                    key={conv.conversation_id}
                    className={`chat-history-item ${isSelected ? 'selected' : ''}`}
                    onClick={() => !isEditing && loadConversation(conv.conversation_id)}
                  >
                    {isEditing ? (
                      <div className="chat-history-item-editing" onClick={(e) => e.stopPropagation()}>
                        <input
                          type="text"
                          className="chat-history-item-input"
                          value={editingTitle}
                          onChange={(e) => setEditingTitle(e.target.value)}
                          onKeyDown={(e) => {
                            if (e.key === 'Enter') {
                              handleSaveTitle(conv.conversation_id)
                            } else if (e.key === 'Escape') {
                              handleCancelEdit(e as any)
                            }
                          }}
                          autoFocus
                        />
                        <div className="chat-history-item-actions">
                          <button
                            className="btn-save-title"
                            onClick={() => handleSaveTitle(conv.conversation_id)}
                            aria-label="Save title"
                          >
                            ✓
                          </button>
                          <button
                            className="btn-cancel-edit"
                            onClick={handleCancelEdit}
                            aria-label="Cancel edit"
                          >
                            ✕
                          </button>
                        </div>
                      </div>
                    ) : (
                      <>
                        <div className="chat-history-item-content">
                          <div className="chat-history-item-title">{title}</div>
                          <button
                            className="btn-edit-conversation"
                            onClick={(e) => handleStartEditTitle(conv.conversation_id, title, e)}
                            aria-label="Edit title"
                          >
                            ✎
                          </button>
                        </div>
                        <div className="chat-history-item-meta">
                          {conv.message_count} messages
                        </div>
                        <button
                          className="btn-delete-conversation"
                          onClick={(e) => handleDeleteConversation(conv.conversation_id, e)}
                          aria-label="Delete conversation"
                        >
                          ×
                        </button>
                      </>
                    )}
                  </div>
                )
              })
            )}
          </div>
        </div>

        <div className="sidebar-section sidebar-user card">
          <Toggle isChecked={isDark} handleChange={() => setIsDark(!isDark)} id="check" dataYes="⏾" dataNo="☀" dataYesColor='var(--toggle-lightdark)' dataNoColor='var(--toggle-lightdark)' dataNoBg='var(--accent)'/>
          <div className="user-info">
            <span className="muted">Logged in as</span>
            <span className="pill">{displayName}</span>
          </div>
          <button onClick={handleLogout} className="btn btn-ghost btn-logout">Logout</button>
        </div>
      </aside>

      {/* Right Main Content */}
      <main className="main">
        <div className="chat-wrapper">
          <div className="messages-container card">
            {messages.length === 0 ? (
              <div className="empty-state">
                <p><strong>Welcome to Healthcare AI Chat</strong></p>
                <p>Ask questions about healthcare documents or patient data</p>
                <p className="muted">Connected to LLM Orchestrator (RAG + MCP)</p>
              </div>
            ) : (
              messages.map((msg, idx) => (
                <div key={idx} className={`message ${msg.sender}`}>
                  <div className="message-content">
                    <strong>{msg.sender === 'user' ? 'You' : 'AI'}:</strong> <Markdown remarkPlugins={[remarkGfm]}>{msg.text}</Markdown>
                  </div>
                  {msg.sources && msg.sources.length > 0 && (
                    <div className="sources">
                      <strong>Sources:</strong>
                      <ul>
                        {msg.sources.map((source, sourceIdx) => (
                          <li key={sourceIdx}>
                            {source.url ? (
                              <a href={source.url} target="_blank" rel="noopener noreferrer">
                                {source.citation}
                              </a>
                            ) : (
                              source.citation
                            )}
                            {' '}[{source.type.toUpperCase()}]
                            {source.title && ` - ${source.title}`}
                          </li>
                        ))}
                      </ul>
                    </div>
                  )}
                </div>
              ))
            )}
            {isLoading && !isStreaming && (
              <div className="message ai">
                <div className="message-content">
                  <strong>AI:</strong> <em>Thinking...</em>
                </div>
              </div>
            )}
          </div>

          {preview && (
            <div className="preview">
              <img src={preview as string} alt="Upload preview" />
            </div>
          )}

          <div className="input-container card">
            <div className="input-row">
              <input
                type="text"
                value={message}
                onChange={(e) => setMessage(e.target.value)}
                onKeyDown={(e) => e.key === 'Enter' && !isLoading && !isStreaming && handleSend()}
                placeholder="Type a message..."
                disabled={isLoading || isStreaming}
                className="message-input"
              />
              <label htmlFor="file" className="icon-btn">
                <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
                  <path d="M21.44 11.05l-9.19 9.19a6 6 0 01-8.49-8.49l9.19-9.19a4 4 0 015.66 5.66l-9.2 9.19a2 2 0 01-2.83-2.83l8.49-8.48"/>
                </svg>
                <input
                  id="file"
                  type="file"
                  name="image"
                  onChange={handleOnChange}
                />
              </label>
              <button onClick={handleSend} className="btn btn-send" disabled={isLoading || isStreaming}>
                <svg width="18" height="18" viewBox="0 0 24 24" fill="currentColor">
                  <path d="M2.01 21L23 12 2.01 3 2 10l15 2-15 2z"/>
                </svg>
              </button>
            </div>
          </div>
        </div>
      </main>
    </div>
  )
}

export default App
