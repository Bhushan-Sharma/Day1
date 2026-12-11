import { describe, expect, it } from 'vitest'
import { render, screen } from '@testing-library/react'
import App from './App'

describe('Pippo application', () => {
  it('renders navigation and Pippo identity', () => {
    render(<App />)
    expect(screen.getByLabelText('Pippo dashboard')).toBeTruthy()
    expect(screen.getByText('Chat')).toBeTruthy()
  })
})
