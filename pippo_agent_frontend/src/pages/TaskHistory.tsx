import { useEffect, useState } from 'react'
import { api } from '../services/api'
import type { Task } from '../types'

export function TaskHistoryPage() {
  const [tasks, setTasks] = useState<Task[]>([])
  const [loading, setLoading] = useState(true)
  useEffect(() => {
    api.get<Task[]>('/api/tasks').then(({ data }) => setTasks(data)).finally(() => setLoading(false))
  }, [])
  return (
    <main className="page">
      <header className="page-header"><div><p className="eyebrow">Activity</p><h1>Task history</h1></div></header>
      {loading ? <p className="muted">Loading tasks…</p> : (
        <div className="task-list">
          {tasks.length ? tasks.map((task) => (
            <article className="task-row" key={task.id}><span className="task-status">{task.status}</span><div><strong>{task.intent}</strong><small>{task.id}</small></div></article>
          )) : <p className="empty-state">No tasks yet. Start a chat with Pippo.</p>}
        </div>
      )}
    </main>
  )
}
