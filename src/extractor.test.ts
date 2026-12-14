import assert from 'node:assert/strict'
import { describe, it } from 'node:test'
import { runUnderstandingLayer } from './extractor.ts'
import {
  SAMPLE_CLINICAL_DICTATION,
  SAMPLE_CLINICAL_INTERVIEW,
  SAMPLE_CLINICAL_SPARSE,
  SAMPLE_ENTERPRISE_QUOTE
} from './samples.ts'
import type { ClinicalConsultationNote, EnterpriseQuoteRequest } from './types.ts'
import { validateStructuredOutput } from './validator.ts'

describe('Day 2 Understanding Layer', () => {
  it('extracts typed clinical note from clinician dictation with exact spans and inferred follow-up', async () => {
    const result = await runUnderstandingLayer({
      useCase: 'clinical_consultation',
      inputText: SAMPLE_CLINICAL_DICTATION,
      referenceDate: '2026-12-14',
      provider: 'local-extractor'
    })

    assert.equal(result.ok, true)
    if (!result.ok) return

    const note = result.data as ClinicalConsultationNote
    assert.equal(note.patientName.value, 'Priya Sharma')
    assert.equal(note.patientName.state, 'extracted')
    assert.equal(note.patientId.value, 'PT-1042')
    assert.equal(note.age.value, 45)
    assert.equal(note.gender.value, 'Female')
    assert.equal(note.chiefComplaint.value, 'Fever and cough')
    assert.equal(note.duration.value, '3 days')
    assert.equal(note.vitals.bpSystolic.value, 130)
    assert.equal(note.vitals.bpDiastolic.value, 85)
    assert.equal(note.medications.length, 2)
    assert.equal(note.medications[0].name.value, 'Azithromycin')
    assert.equal(note.followUpDate.state, 'inferred')
    assert.equal(note.followUpDate.value, '2026-12-21')
  })

  it('marks missing clinical fields null and infers gender from pronoun in sparse notes', async () => {
    const sparse = await runUnderstandingLayer({
      useCase: 'clinical_consultation',
      inputText: SAMPLE_CLINICAL_SPARSE,
      referenceDate: '2026-12-14',
      provider: 'local-extractor'
    })

    assert.equal(sparse.ok, true)
    if (!sparse.ok) return
    const note = sparse.data as ClinicalConsultationNote
    assert.equal(note.patientName.value, 'Rahul Verma')
    assert.equal(note.patientId.state, 'missing')
    assert.equal(note.patientId.value, null)
    assert.equal(note.gender.state, 'inferred')
    assert.equal(note.gender.value, 'Male')
    assert.equal(note.gender.sourceSpan?.text, 'He')
    assert.equal(note.chiefComplaint.value, 'headache')
    assert.equal(note.duration.value, 'two days')

    const interview = await runUnderstandingLayer({
      useCase: 'clinical_consultation',
      inputText: SAMPLE_CLINICAL_INTERVIEW,
      referenceDate: '2026-12-14',
      provider: 'local-extractor'
    })
    assert.equal(interview.ok, true)
    if (!interview.ok) return
    const interviewNote = interview.data as ClinicalConsultationNote
    assert.equal(interviewNote.patientName.value, 'Asha Rao')
    assert.equal(interviewNote.chiefComplaint.value, 'sore throat and mild fever')
    assert.equal(interviewNote.duration.value, 'yesterday')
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
      inputText: SAMPLE_CLINICAL_DICTATION,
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
      SAMPLE_CLINICAL_DICTATION
    )
    assert.equal(fakeSpanCheck.ok, false)
    if (!fakeSpanCheck.ok) {
      assert.ok(fakeSpanCheck.errors.some(err => err.includes('sourceSpan mismatch')))
    }
  })
})
