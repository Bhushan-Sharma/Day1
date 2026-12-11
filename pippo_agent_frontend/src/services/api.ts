import axios from 'axios'

export const api = axios.create({
  baseURL: import.meta.env.VITE_API_URL ?? 'http://localhost:8000',
  timeout: 30_000,
})

api.interceptors.request.use((config) => {
  config.headers['X-User-ID'] = 'demo-user'
  return config
})
