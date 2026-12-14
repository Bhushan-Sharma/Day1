import http from 'node:http'
import { loadDotEnv } from './env.ts'
import { detectProvider, runUnderstandingLayer } from './extractor.ts'
import { SAMPLE_CLINICAL_NOTE, SAMPLE_ENTERPRISE_QUOTE } from './samples.ts'
import type { UseCase } from './types.ts'
import { renderWebUi } from './ui.ts'

loadDotEnv()

const PORT = Number(process.env.PORT ?? 3002)

function readBody(req: http.IncomingMessage): Promise<string> {
  return new Promise((resolve, reject) => {
    const chunks: Buffer[] = []
    req.on('data', chunk => chunks.push(Buffer.from(chunk)))
    req.on('end', () => resolve(Buffer.concat(chunks).toString('utf8')))
    req.on('error', reject)
  })
}

function sendJson(res: http.ServerResponse, status: number, payload: unknown): void {
  res.writeHead(status, { 'Content-Type': 'application/json; charset=utf-8' })
  res.end(JSON.stringify(payload))
}

const server = http.createServer(async (req, res) => {
  try {
    const url = req.url ?? '/'

    if (req.method === 'GET' && url === '/') {
      res.writeHead(200, { 'Content-Type': 'text/html; charset=utf-8' })
      res.end(
        renderWebUi({
          provider: detectProvider(),
          clinicalSample: SAMPLE_CLINICAL_NOTE,
          enterpriseSample: SAMPLE_ENTERPRISE_QUOTE
        })
      )
      return
    }

    if (req.method === 'POST' && url === '/api/extract') {
      const raw = await readBody(req)
      const body = JSON.parse(raw || '{}') as {
        useCase?: unknown
        inputText?: unknown
        simulateMalformedOutput?: unknown
      }

      if (body.useCase !== 'clinical_consultation' && body.useCase !== 'enterprise_quote') {
        sendJson(res, 400, { error: 'useCase must be clinical_consultation or enterprise_quote' })
        return
      }
      if (typeof body.inputText !== 'string' || !body.inputText.trim()) {
        sendJson(res, 400, { error: 'inputText is required' })
        return
      }

      const result = await runUnderstandingLayer({
        useCase: body.useCase as UseCase,
        inputText: body.inputText,
        simulateMalformedOutput: body.simulateMalformedOutput === true
      })
      sendJson(res, result.ok ? 200 : 422, result)
      return
    }

    sendJson(res, 404, { error: 'Not found' })
  } catch (err) {
    const message = err instanceof Error ? err.message : 'Internal server error'
    sendJson(res, 500, { error: message })
  }
})

server.listen(PORT, () => {
  console.log(`\nDay 2 Understanding Layer UI running at http://localhost:${PORT}`)
  console.log(`Active Provider: ${detectProvider()}`)
  console.log('Press Ctrl+C to stop.\n')
})
