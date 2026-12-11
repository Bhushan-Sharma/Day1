import { useEffect, useState } from 'react'
import { api } from '../services/api'

export function IntegrationsPage() {
  const [items, setItems] = useState<Array<{ provider: string; connected: boolean; mock?: boolean }>>([])
  useEffect(() => { api.get('/api/integrations').then(({ data }) => setItems(data)) }, [])
  return (
    <main className="page">
      <header className="page-header"><div><p className="eyebrow">Connections</p><h1>Integrations</h1></div></header>
      <section className="integration-grid">
        {items.map((item) => (
          <article className="integration-card" key={item.provider}>
            <div><h2>{item.provider === 'gmail' ? 'Gmail' : item.provider === 'food' ? 'Food provider' : 'Hotel provider'}</h2>{item.mock && <small>Mock adapter</small>}</div>
            <span className={item.connected ? 'connected' : 'disconnected'}>{item.connected ? 'Connected' : 'Not connected'}</span>
          </article>
        ))}
      </section>
    </main>
  )
}
