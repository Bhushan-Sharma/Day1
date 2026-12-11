import { useState } from 'react'
import type { FormEvent } from 'react'
import { Send, Sparkles } from 'lucide-react'
import { api } from '../services/api'
import type { ChatMessage } from '../types'

export function ChatPage() {
  const [messages, setMessages] = useState<ChatMessage[]>([
    { id: 'welcome', role: 'assistant', content: 'Hi, I’m Pippo. Try "Calculate 250 multiplied by 40" or ask about the current UTC time.' },
  ])
  const [input, setInput] = useState('')
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState('')

  async function submit(event: FormEvent) {
    event.preventDefault()
    const text = input.trim()
    if (!text || loading) return
    setError('')
    setMessages((current) => [...current, { id: crypto.randomUUID(), role: 'user', content: text }, { id: 'thinking', role: 'assistant', content: 'Working on it…', status: 'thinking' }])
    setInput('')
    setLoading(true)
    try {
      const { data } = await api.post('/api/chat', { message: text })
      setMessages((current) => [
        ...current.filter((message) => message.id !== 'thinking'),
        { id: data.task_id, role: 'assistant', content: data.response },
      ])
    } catch (requestError) {
      setError(requestError instanceof Error ? requestError.message : 'Pippo could not reach the backend.')
      setMessages((current) => current.filter((message) => message.id !== 'thinking'))
    } finally {
      setLoading(false)
    }
  }

  return (
    <main className="chat-page">
      <header className="page-header">
        <div>
          <p className="eyebrow">Personal assistant</p>
          <h1>Chat with Pippo</h1>
        </div>
        <span className="status-pill"><i /> System ready</span>
      </header>

      <section className="chat-shell" aria-label="Chat messages">
        <div className="messages">
          {messages.map((message) => (
            <article key={message.id} className={`message ${message.role}`}>
              {message.role === 'assistant' && <div className="avatar"><Sparkles size={16} /></div>}
              <div className="bubble">{message.content}</div>
            </article>
          ))}
        </div>
        {error && <div className="error-banner" role="alert">{error}</div>}
        <form className="composer" onSubmit={submit}>
          <input
            value={input}
            onChange={(event) => setInput(event.target.value)}
            placeholder="Ask Pippo to do something…"
            aria-label="Message Pippo"
          />
          <button type="submit" disabled={loading || !input.trim()} aria-label="Send message">
            <Send size={18} />
          </button>
        </form>
      </section>
    </main>
  )
}
