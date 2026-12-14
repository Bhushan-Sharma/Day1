import readline from 'node:readline/promises'
import { stdin as input, stdout as output } from 'node:process'
import { loadDotEnv } from './env.ts'
import { detectProvider, runUnderstandingLayer } from './extractor.ts'
import { SAMPLE_CLINICAL_NOTE, SAMPLE_ENTERPRISE_QUOTE } from './samples.ts'
import type { UseCase } from './types.ts'

loadDotEnv()

async function main(): Promise<void> {
  const provider = detectProvider()
  console.log('\n==================================================================')
  console.log('  Day 2: Understanding Layer (Typed, Validated, Traceable JSON)')
  console.log(`  Active Provider: ${provider}`)
  console.log('==================================================================\n')

  const rl = readline.createInterface({ input, output })

  try {
    const modeChoice = (await rl.question('Choose Use Case [1 = Clinical Consultation, 2 = Enterprise Quote]: ')).trim()
    const useCase: UseCase = modeChoice === '2' ? 'enterprise_quote' : 'clinical_consultation'
    const sample = useCase === 'clinical_consultation' ? SAMPLE_CLINICAL_NOTE : SAMPLE_ENTERPRISE_QUOTE

    console.log('\nPaste speech transcript / email text (or press ENTER to use built-in sample):')
    const entered = (await rl.question('> ')).trim()
    const text = entered || sample

    const result = await runUnderstandingLayer({ useCase, inputText: text })
    console.log('\n--- Validated Output ---')
    console.log(JSON.stringify(result, null, 2))
  } finally {
    rl.close()
  }
}

main().catch(err => {
  console.error('Fatal error:', err)
  process.exit(1)
})
