import { useState } from 'react'
import './App.css'
import { sendQuery, Source } from './services/orchestrator'
import InputArea from './components/input_area'
import Markdown from 'react-markdown'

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
          text: response.response,
          sender: 'ai',
          sources: response.sources
        }])
      } catch (err) {
        const errorMessage = err instanceof Error ? err.message : 'Failed to get response'
    
        setMessages(prev => [...prev, {
          text: `Error: ${errorMessage}`,
          sender: 'ai'
        }])
      } finally {
        setIsLoading(false)
      }
    }
  }

  return (
    <div className="app">
      <header className="header">
        <h1>MedAI</h1>
        <p>CMPS 411 Capstone Project - v0.1</p>
      </header>

      <div className="chat-container">
        <div className="messages">
          {messages.length === 0 ? (
            <div className="empty-state">
              <p>Welcome! Ask a question about healthcare documents or patient data.</p>
              <p>Connected to LLM Orchestrator (RAG + MCP)</p>
            </div>
          ) : (
            messages.map((msg, idx) => (
              <div key={idx} className={`message ${msg.sender}`}>
                <strong>{msg.sender === 'user' ? 'You' : 'AI'}:</strong><Markdown>{msg.text}</Markdown>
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
          {isLoading && (
            <div className="message ai loading">
              <strong>MedAI:</strong> <em>Thinking...</em>
            </div>
          )}
        </div>
        <InputArea
          message={message}
          onMessageChange={setMessage}
          onSend={handleSend}
          isLoading={isLoading}
        />
      </div>
    </div>
  )
}

export default App
