import { useEffect, useState } from 'react'
import './App.css'
import { sendQuery, Source } from './services/orchestrator'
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
    } catch {
        // Session expired or not logged in — clean up stale flags
        setMessages([])
        setConversationId(undefined)
        setMessage('')
        setPreview(null)
        setUsername('')
        setPassword('')
        setIsLoggedIn(false)
      }
    };
    checkSession();
  }, [])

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
        }

        // Add AI response with sources
        setMessages(prev => [...prev, {
          text: '',
          sender: 'ai',
          sources: response.sources
        }])

        await streamIntoLastAiMessage(response.response)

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


if (!isLoggedIn) {
  return (
    <div data-theme={isDark ? "dark" : "light"} className="auth-wrapper">
      <div className="auth-page">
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
    </div>
  )
}
  const displayName = localStorage.getItem('username') || 'User'

  return (
    <div data-theme={isDark ? "dark" : "light"} className="app-wrapper">
      <div className="app">
        {/* Left Sidebar */}
        <aside className="sidebar card">
          <div className="sidebar-section">
            <img src={logo} alt="MedAI" className="sidebar-logo" />
            <div className="sidebar-subtitle">Healthcare Chat</div>
          </div>

          <div className="sidebar-section">
            <button className="btn btn-primary btn-new-chat">
              <svg width="16" height="16" viewBox="0 0 16 16" fill="currentColor">
                <path d="M8 2v12M2 8h12" stroke="currentColor" strokeWidth="2" strokeLinecap="round"/>
              </svg>
              New Chat
            </button>
          </div>

          <div className="sidebar-section chat-history">
            <div className="chat-history-title">Recent Chats</div>
            <div className="chat-history-list">
              <div className="chat-history-item">Example conversation</div>
              <div className="chat-history-item">Patient Summary</div>
              <div className="chat-history-item">Clinical Question</div>
            </div>
          </div>

          <div className="sidebar-section sidebar-user card">
            <Toggle isChecked={isDark} handleChange={() => setIsDark(!isDark)} dataYes="⏾" dataNo="☀" dataYesColor='var(--toggle-lightdark)' dataNoColor='var(--toggle-lightdark)' dataNoBg='var(--accent)'/>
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
    </div>
  )
}

export default App
