import type {
  ClinicalConsultationNote,
  EnterpriseQuoteRequest,
  FieldState,
  SourceSpan,
  TraceableField,
  UseCase,
  ValidationSummary
} from './types.ts'

const VALID_STATES = new Set<FieldState>(['extracted', 'inferred', 'missing'])

type ValueType = 'string' | 'number' | 'boolean' | 'stringArray'

interface ValidationContext {
  rawInput: string
  errors: string[]
  summary: ValidationSummary
}

function isPlainObject(value: unknown): value is Record<string, unknown> {
  return Boolean(value) && typeof value === 'object' && !Array.isArray(value)
}

function validateValueType(value: unknown, expectedType: ValueType, pathLabel: string, errors: string[]): void {
  if (value === null) {
    return
  }
  switch (expectedType) {
    case 'string':
      if (typeof value !== 'string' || !value.trim()) {
        errors.push(`${pathLabel}.value must be a non-empty string or null`)
      }
      break
    case 'number':
      if (typeof value !== 'number' || !Number.isFinite(value)) {
        errors.push(`${pathLabel}.value must be a finite number or null`)
      }
      break
    case 'boolean':
      if (typeof value !== 'boolean') {
        errors.push(`${pathLabel}.value must be a boolean or null`)
      }
      break
    case 'stringArray':
      if (!Array.isArray(value) || value.some(item => typeof item !== 'string' || !item.trim())) {
        errors.push(`${pathLabel}.value must be an array of non-empty strings or null`)
      }
      break
  }
}

function validateSourceSpan(span: unknown, pathLabel: string, ctx: ValidationContext): void {
  if (span === null) {
    return
  }
  if (!isPlainObject(span)) {
    ctx.errors.push(`${pathLabel}.sourceSpan must be an object or null`)
    return
  }
  const { start, end, text } = span as Partial<SourceSpan>
  if (typeof start !== 'number' || !Number.isInteger(start) || start < 0) {
    ctx.errors.push(`${pathLabel}.sourceSpan.start must be a non-negative integer`)
    return
  }
  if (typeof end !== 'number' || !Number.isInteger(end) || end <= start || end > ctx.rawInput.length) {
    ctx.errors.push(
      `${pathLabel}.sourceSpan.end (${String(end)}) out of bounds for input length ${ctx.rawInput.length}`
    )
    return
  }
  if (typeof text !== 'string' || !text.length) {
    ctx.errors.push(`${pathLabel}.sourceSpan.text must be a non-empty string`)
    return
  }
  const actualSlice = ctx.rawInput.slice(start, end)
  if (actualSlice !== text) {
    ctx.errors.push(
      `${pathLabel}.sourceSpan mismatch: input[${start}..${end}] is ${JSON.stringify(actualSlice)}, not ${JSON.stringify(text)}`
    )
  }
}

function validateTraceableField(
  field: unknown,
  expectedType: ValueType,
  pathLabel: string,
  ctx: ValidationContext
): void {
  ctx.summary.totalFields += 1
  if (!isPlainObject(field)) {
    ctx.errors.push(`${pathLabel} must be an object with { value, state, sourceSpan }`)
    return
  }

  const record = field as Partial<TraceableField<unknown>>
  if (!('value' in record) || !('state' in record) || !('sourceSpan' in record)) {
    ctx.errors.push(`${pathLabel} is missing required keys (value, state, sourceSpan)`)
    return
  }

  const state = record.state
  if (typeof state !== 'string' || !VALID_STATES.has(state as FieldState)) {
    ctx.errors.push(`${pathLabel}.state must be one of 'extracted', 'inferred', 'missing'`)
    return
  }

  const typedState = state as FieldState
  ctx.summary[typedState] += 1

  if (typedState === 'missing') {
    if (record.value !== null) {
      ctx.errors.push(`${pathLabel}.value must be null when state is 'missing'`)
    }
    if (record.sourceSpan !== null) {
      ctx.errors.push(`${pathLabel}.sourceSpan must be null when state is 'missing'`)
    }
    return
  }

  if (record.value === null || record.value === undefined) {
    ctx.errors.push(`${pathLabel}.value cannot be null when state is '${typedState}'`)
  } else {
    validateValueType(record.value, expectedType, pathLabel, ctx.errors)
  }

  if (typedState === 'extracted' && record.sourceSpan === null) {
    ctx.errors.push(`${pathLabel}.sourceSpan is required when state is 'extracted'`)
  }

  validateSourceSpan(record.sourceSpan, pathLabel, ctx)
}

function validateClinicalNote(parsed: Record<string, unknown>, ctx: ValidationContext): void {
  const topFields: Array<[keyof Omit<ClinicalConsultationNote, 'vitals' | 'medications'>, ValueType]> = [
    ['patientName', 'string'],
    ['patientId', 'string'],
    ['age', 'number'],
    ['gender', 'string'],
    ['chiefComplaint', 'string'],
    ['duration', 'string'],
    ['patientHistory', 'string'],
    ['familyHistory', 'string'],
    ['investigations', 'stringArray'],
    ['diagnosis', 'string'],
    ['followUpDate', 'string']
  ]

  for (const [key, type] of topFields) {
    validateTraceableField(parsed[key], type, String(key), ctx)
  }

  if (!isPlainObject(parsed.vitals)) {
    ctx.errors.push('vitals must be an object with bpSystolic and bpDiastolic')
  } else {
    validateTraceableField(parsed.vitals.bpSystolic, 'number', 'vitals.bpSystolic', ctx)
    validateTraceableField(parsed.vitals.bpDiastolic, 'number', 'vitals.bpDiastolic', ctx)
  }

  if (!Array.isArray(parsed.medications)) {
    ctx.errors.push('medications must be an array')
  } else {
    parsed.medications.forEach((med, idx) => {
      if (!isPlainObject(med)) {
        ctx.errors.push(`medications[${idx}] must be an object`)
        return
      }
      validateTraceableField(med.name, 'string', `medications[${idx}].name`, ctx)
      validateTraceableField(med.dosage, 'string', `medications[${idx}].dosage`, ctx)
      validateTraceableField(med.frequency, 'string', `medications[${idx}].frequency`, ctx)
    })
  }
}

function validateEnterpriseQuote(parsed: Record<string, unknown>, ctx: ValidationContext): void {
  const fields: Array<[keyof EnterpriseQuoteRequest, ValueType]> = [
    ['customerName', 'string'],
    ['companyName', 'string'],
    ['contactPhone', 'string'],
    ['contactEmail', 'string'],
    ['originCity', 'string'],
    ['originPinCode', 'string'],
    ['destinationCity', 'string'],
    ['destinationPinCode', 'string'],
    ['commodity', 'string'],
    ['packageType', 'string'],
    ['packageCount', 'number'],
    ['weightKg', 'number'],
    ['dimensions', 'string'],
    ['isHazardous', 'boolean'],
    ['pickupDate', 'string'],
    ['vehicleType', 'string'],
    ['insuranceRequired', 'boolean']
  ]

  for (const [key, type] of fields) {
    validateTraceableField(parsed[key], type, String(key), ctx)
  }
}

export function validateStructuredOutput(
  rawJsonOrObject: string | unknown,
  useCase: UseCase,
  rawInput: string
):
  | { ok: true; data: ClinicalConsultationNote | EnterpriseQuoteRequest; summary: ValidationSummary }
  | { ok: false; errors: string[] } {
  let parsed: unknown = rawJsonOrObject
  if (typeof rawJsonOrObject === 'string') {
    const cleaned = rawJsonOrObject
      .trim()
      .replace(/^```json\s*/i, '')
      .replace(/^```\s*/i, '')
      .replace(/\s*```$/i, '')
    try {
      parsed = JSON.parse(cleaned) as unknown
    } catch (err) {
      const msg = err instanceof Error ? err.message : 'Invalid JSON'
      return { ok: false, errors: [`Malformed JSON output rejected: ${msg}`] }
    }
  }

  if (!isPlainObject(parsed)) {
    return { ok: false, errors: ['Contract violation: root JSON value must be an object'] }
  }

  const ctx: ValidationContext = {
    rawInput,
    errors: [],
    summary: { totalFields: 0, extracted: 0, inferred: 0, missing: 0 }
  }

  if (useCase === 'clinical_consultation') {
    validateClinicalNote(parsed, ctx)
  } else {
    validateEnterpriseQuote(parsed, ctx)
  }

  if (ctx.errors.length > 0) {
    return { ok: false, errors: ctx.errors }
  }

  return {
    ok: true,
    data: parsed as unknown as ClinicalConsultationNote | EnterpriseQuoteRequest,
    summary: ctx.summary
  }
}
