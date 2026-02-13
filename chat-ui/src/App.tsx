import { useState } from 'react'
import './App.css'

function App() {
  const [message, setMessage] = useState('')
  const [messages, setMessages] = useState<Array<{ text: string; sender: 'user' | 'ai' }>>([])
  const [file, setFile] = useState<File | undefined>();
  const [preview, setPreview] = useState<string | ArrayBuffer | null>(null);

  const handleSend = () => {
    if (message.trim()) {
      setMessages([...messages, { text: message, sender: 'user' }])
      setMessage('')

      // Placeholder AI response
      setTimeout(() => {
        setMessages(prev => [...prev, {
          text: 'This is a placeholder response. The orchestrator will be connected later.',
          sender: 'ai'
        }])
      }, 500)
    }
  }

  const handleOnChange = (e: React.FormEvent<HTMLInputElement>) => {
    const target = e.target as HTMLInputElement & {
      files: FileList;
    }

    setFile(target.files[0]);
    const file = new FileReader;

    file.onload = function() {
      setPreview(file.result);
    }
    file.readAsDataURL(target.files[0])
}

  return (
    <div className="app">
      <header className="header">
        <h1>Healthcare AI Chat</h1>
        <p>CMPS 411 Capstone Project - Template v0.1</p>
      </header>

      <div className="chat-container">
        <div className="messages">
          {messages.length === 0 ? (
            <div className="empty-state">
              <p>Welcome! This is a basic template.</p>
              <p>Try editing <code>src/App.tsx</code> and see changes instantly.</p>
            </div>
          ) : (
            messages.map((msg, idx) => (
              <div key={idx} className={`message ${msg.sender}`}>
                <strong>{msg.sender === 'user' ? 'You' : 'AI'}:</strong> {msg.text}
              </div>
            ))
          )}
        </div>
        <div className="preview">
          {preview && (<p><img src={preview as string} alt="Upload preview" /></p>)}
        </div>
        <div className="input-area">
          <input
            type="text"
            value={message}
            onChange={(e) => setMessage(e.target.value)}
            onKeyPress={(e) => e.key === 'Enter' && handleSend()}
            placeholder="Type a message..."
          />
          <label id="upload" for="file">
            <upload>
              <svg
              xmlns="./send.svg"
                width="16"
                height="16"
              >
                <path d="M 0.18515966,0.15559092C 0.03723124,1.6238396 0.03194876,3.0991765 0,4.5719481 2.1177093,5.7387237 4.2256956,6.9248006 6.2283481,8.241469 4.2364609,9.4126034 2.1340547,10.414277 0.03032391,11.419161 0.07871121,12.947212 0.08793541,14.479196 0.28164484,16 1.9032331,15.336026 3.4569744,14.554017 5.0211827,13.793124 7.8194091,12.404756 10.589892,10.973639 13.324078,9.4896245 14.229095,8.9910691 15.123852,8.4777611 16,7.9407946 14.441233,6.9888325 12.798799,6.1501681 11.17278,5.2917481 8.1909344,3.7406241 5.170877,2.2442273 2.1094917,0.818093 1.4818176,0.53030664 0.84453016,0.25899074 0.20078107,0 0.19557407,0.0518636 0.19036677,0.10372728 0.18515966,0.15559092Z"/>
              </svg>
            <input
              id="file"
              type="file"
              name="image"
              onChange={handleOnChange}
            />
            </upload>
          </label>
          <send onClick={handleSend}>
            <svg
            xmlns="./send.svg"
              width="16"
              height="16"
            >
              <path d="M 0.18515966,0.15559092C 0.03723124,1.6238396 0.03194876,3.0991765 0,4.5719481 2.1177093,5.7387237 4.2256956,6.9248006 6.2283481,8.241469 4.2364609,9.4126034 2.1340547,10.414277 0.03032391,11.419161 0.07871121,12.947212 0.08793541,14.479196 0.28164484,16 1.9032331,15.336026 3.4569744,14.554017 5.0211827,13.793124 7.8194091,12.404756 10.589892,10.973639 13.324078,9.4896245 14.229095,8.9910691 15.123852,8.4777611 16,7.9407946 14.441233,6.9888325 12.798799,6.1501681 11.17278,5.2917481 8.1909344,3.7406241 5.170877,2.2442273 2.1094917,0.818093 1.4818176,0.53030664 0.84453016,0.25899074 0.20078107,0 0.19557407,0.0518636 0.19036677,0.10372728 0.18515966,0.15559092Z"/>
            </svg>
          </send>
        </div>
      </div>
    </div>
  )
}

export default App
