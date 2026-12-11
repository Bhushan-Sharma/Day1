import { useState } from 'react'
import { api } from '../services/api'

export function SettingsPage() {
  const [foodPreference, setFoodPreference] = useState('')
  const [saved, setSaved] = useState(false)
  async function save() {
    await api.put('/api/users/preferences', { preferences: { food_preference: foodPreference } })
    setSaved(true)
  }
  return (
    <main className="page">
      <header className="page-header"><div><p className="eyebrow">Profile</p><h1>Settings</h1></div></header>
      <section className="settings-card">
        <label>Food preference<textarea value={foodPreference} onChange={(event) => setFoodPreference(event.target.value)} placeholder="Vegetarian, budget under ₹500…" /></label>
        <button className="primary-button" onClick={save}>Save preferences</button>
        {saved && <p className="success">Preferences saved.</p>}
      </section>
    </main>
  )
}
