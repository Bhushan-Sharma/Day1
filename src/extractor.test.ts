import assert from 'node:assert/strict'
import { describe, it } from 'node:test'
import { runUnderstandingLayer } from './extractor.ts'
import { SAMPLE_CLINICAL_NOTE, SAMPLE_ENTERPRISE_QUOTE } from './samples.ts'
import type { ClinicalConsultationNote, EnterpriseQuoteRequest } from './types.ts'
import { validateStructuredOutput } from './validator.ts'

describe('Day 2 Understanding Layer', () => {
  it('extracts typed clinical note with extracted, inferred, missing states and exact spans', async () => {
    const result = await runUnderstandingLayer({
      useCase: 'clinical_consultation',
      inputText: SAMPLE_CLINICAL_NOTE,
      referenceDate: '2026-12-14',
      provider: 'local-extractor'
    })

    assert.equal(result.ok, true)
    if (!result.ok) return

    const note = result.data as ClinicalConsultationNote
    assert.equal(note.patientName.value, 'Rajesh Verma')
    assert.equal(note.patientName.state, 'extracted')
    assert.equal(
      SAMPLE_CLINICAL_NOTE.slice(note.patientName.sourceSpan!.start, note.patientName.sourceSpan!.end),
      note.patientName.sourceSpan!.text
    )

    // patientId is not in the dictation -> must remain missing/null (never fabricated)
    assert.equal(note.patientId.state, 'missing')
    assert.equal(note.patientId.value, null)
    assert.equal(note.patientId.sourceSpan, null)

    assert.equal(note.vitals.bpSystolic.value, 146)
    assert.equal(note.vitals.bpDiastolic.value, 92)
    assert.equal(note.medications.length, 2)
    assert.equal(note.medications[0].name.value, 'Aspirin')
    assert.equal(note.medications[0].dosage.value, '75 mg')
    assert.equal(note.medications[0].frequency.value, 'once daily')

    // "next week" from 2026-12-14 -> inferred 2026-12-21
    assert.equal(note.followUpDate.state, 'inferred')
    assert.equal(note.followUpDate.value, '2026-12-21')
    assert.equal(note.followUpDate.sourceSpan?.text, 'next week')
  })

  it('extracts typed enterprise quote with inferred weight/vehicle/date and exact spans', async () => {
    const result = await runUnderstandingLayer({
      useCase: 'enterprise_quote',
      inputText: SAMPLE_ENTERPRISE_QUOTE,
      referenceDate: '2026-12-14',
      provider: 'local-extractor'
    })

    assert.equal(result.ok, true)
    if (!result.ok) return

    const quote = result.data as EnterpriseQuoteRequest
    assert.equal(quote.customerName.value, 'Vikram Mehta')
    assert.equal(quote.originCity.value, 'Pune')
    assert.equal(quote.originPinCode.value, '411001')
    assert.equal(quote.destinationCity.value, 'Delhi')
    assert.equal(quote.destinationPinCode.value, '110001')
    assert.equal(quote.packageCount.value, 12)
    assert.equal(quote.packageType.value, 'pallets')
    assert.equal(quote.commodity.value, 'auto parts')
    assert.equal(quote.isHazardous.value, false)
    assert.equal(quote.insuranceRequired.value, true)

    // "8 tons" -> inferred 8000 kg and inferred heavy truck
    assert.equal(quote.weightKg.state, 'inferred')
    assert.equal(quote.weightKg.value, 8000)
    assert.equal(quote.vehicleType.state, 'inferred')
    assert.match(quote.vehicleType.value ?? '', /Container Truck/i)
    assert.equal(quote.pickupDate.state, 'inferred')
    assert.equal(quote.pickupDate.value, '2027-01-02')
  })

  it('rejects malformed JSON and fabricated source spans fail-closed', async () => {
    const malformed = await runUnderstandingLayer({
      useCase: 'clinical_consultation',
      inputText: SAMPLE_CLINICAL_NOTE,
      simulateMalformedOutput: true
    })
    assert.equal(malformed.ok, false)
    if (!malformed.ok) {
      assert.match(malformed.errors[0], /Malformed JSON/i)
    }

    const fakeSpanCheck = validateStructuredOutput(
      {
        patientName: {
          value: 'Fake Name',
          state: 'extracted',
          sourceSpan: { start: 0, end: 9, text: 'Fake Name' }
        }
      },
      'clinical_consultation',
      SAMPLE_CLINICAL_NOTE
    )
    assert.equal(fakeSpanCheck.ok, false)
    if (!fakeSpanCheck.ok) {
      assert.ok(fakeSpanCheck.errors.some(err => err.includes('sourceSpan mismatch')))
    }
  })
})
