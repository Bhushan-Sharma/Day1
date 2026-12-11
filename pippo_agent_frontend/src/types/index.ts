export type ChatMessage = {
  id: string
  role: 'user' | 'assistant'
  content: string
  status?: 'sent' | 'thinking'
}

export type Task = {
  id: string
  intent: string
  status: string
  created_at: string
}
