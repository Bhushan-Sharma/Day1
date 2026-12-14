import { buildExtractionPrompt } from './prompts.ts'
import type {
  ClinicalConsultationNote,
  EnterpriseQuoteRequest,
  ExtractionResult,
  MedicationItem,
  ProviderName,
  SourceSpan,
  TraceableField,
  UseCase
} from './types.ts'
import { validateStructuredOutput } from './validator.ts'

export function detectProvider(): ProviderName {
  if (process.env.GEMINI_API_KEY?.trim()) {
    return 'gemini'
  }
  if (process.env.OPENAI_API_KEY?.trim()) {
    return 'openai'
  }
  if (process.env.OLLAMA_MODEL?.trim()) {
    return 'ollama'
  }
  return 'local-extractor'
}

export async function runUnderstandingLayer(options: {
  useCase: UseCase
  inputText: string
  referenceDate?: string
  provider?: ProviderName
  simulateMalformedOutput?: boolean
}): Promise<ExtractionResult> {
  const { useCase, inputText, simulateMalformedOutput } = options
  const referenceDate = options.referenceDate ?? new Date().toISOString().slice(0, 10)
  const provider = options.provider ?? detectProvider()

  let rawOutput: string
  if (simulateMalformedOutput) {
    rawOutput = '{ "patientName": { "value": "Broken", "state": "missing" } // malformed unclosed JSON'
  } else if (provider === 'gemini') {
    rawOutput = await callGeminiJson(useCase, inputText, referenceDate)
  } else if (provider === 'openai') {
    rawOutput = await callOpenAiJson(useCase, inputText, referenceDate)
  } else if (provider === 'ollama') {
    rawOutput = await callOllamaJson(useCase, inputText, referenceDate)
  } else {
    const structured =
      useCase === 'clinical_consultation'
        ? extractClinicalLocally(inputText, referenceDate)
        : extractEnterpriseLocally(inputText, referenceDate)
    rawOutput = JSON.stringify(structured)
  }

  const validation = validateStructuredOutput(rawOutput, useCase, inputText)
  if (!validation.ok) {
    return {
      ok: false,
      useCase,
      provider,
      errors: validation.errors,
      rawOutput
    }
  }

  return {
    ok: true,
    useCase,
    provider,
    data: validation.data,
    validationSummary: validation.summary
  }
}

async function callOpenAiJson(useCase: UseCase, inputText: string, referenceDate: string): Promise<string> {
  const apiKey = process.env.OPENAI_API_KEY?.trim()
  if (!apiKey) throw new Error('OPENAI_API_KEY is not set')
  const model = process.env.OPENAI_MODEL?.trim() || 'gpt-4o-mini'

  const response = await fetch('https://api.openai.com/v1/chat/completions', {
    method: 'POST',
    headers: {
      Authorization: `Bearer ${apiKey}`,
      'Content-Type': 'application/json'
    },
    body: JSON.stringify({
      model,
      response_format: { type: 'json_object' },
      temperature: 0,
      messages: [
        { role: 'system', content: buildExtractionPrompt(useCase, referenceDate) },
        { role: 'user', content: inputText }
      ]
    })
  })

  if (!response.ok) {
    throw new Error(`OpenAI API error (${response.status}): ${await response.text()}`)
  }

  const data = (await response.json()) as {
    choices?: Array<{ message?: { content?: string | null } }>
  }
  return data.choices?.[0]?.message?.content ?? '{}'
}

async function callGeminiJson(useCase: UseCase, inputText: string, referenceDate: string): Promise<string> {
  const apiKey = process.env.GEMINI_API_KEY?.trim()
  if (!apiKey) throw new Error('GEMINI_API_KEY is not set')
  const model = process.env.GEMINI_MODEL?.trim() || 'gemini-2.5-flash'
  const url = `https://generativelanguage.googleapis.com/v1beta/models/${encodeURIComponent(model)}:generateContent?key=${encodeURIComponent(apiKey)}`

  const response = await fetch(url, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({
      systemInstruction: { parts: [{ text: buildExtractionPrompt(useCase, referenceDate) }] },
      contents: [{ role: 'user', parts: [{ text: inputText }] }],
      generationConfig: {
        temperature: 0,
        responseMimeType: 'application/json'
      }
    })
  })

  if (!response.ok) {
    throw new Error(`Gemini API error (${response.status}): ${await response.text()}`)
  }

  const data = (await response.json()) as {
    candidates?: Array<{ content?: { parts?: Array<{ text?: string }> } }>
  }
  return data.candidates?.[0]?.content?.parts?.[0]?.text ?? '{}'
}

async function callOllamaJson(useCase: UseCase, inputText: string, referenceDate: string): Promise<string> {
  const model = process.env.OLLAMA_MODEL?.trim()
  if (!model) throw new Error('OLLAMA_MODEL is not set')
  const baseUrl = (process.env.OLLAMA_BASE_URL?.trim() || 'http://127.0.0.1:11434').replace(/\/$/, '')

  const response = await fetch(`${baseUrl}/api/chat`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({
      model,
      stream: false,
      format: 'json',
      messages: [
        { role: 'system', content: buildExtractionPrompt(useCase, referenceDate) },
        { role: 'user', content: inputText }
      ]
    })
  })

  if (!response.ok) {
    throw new Error(`Ollama API error (${response.status}): ${await response.text()}`)
  }

  const data = (await response.json()) as { message?: { content?: string } }
  return data.message?.content ?? '{}'
}

// ---------- Deterministic Local Extractor Helpers (Zero Fabrication, Exact Spans) ----------

function missingField<T>(): TraceableField<T> {
  return { value: null, state: 'missing', sourceSpan: null }
}

function makeSpan(rawInput: string, start: number, text: string): SourceSpan {
  const end = start + text.length
  if (rawInput.slice(start, end) !== text) {
    throw new Error(`Internal span error for "${text}"`)
  }
  return { start, end, text }
}

function extractedField<T>(rawInput: string, value: T, start: number, spanText: string): TraceableField<T> {
  return {
    value,
    state: 'extracted',
    sourceSpan: makeSpan(rawInput, start, spanText)
  }
}

function inferredField<T>(
  rawInput: string,
  value: T,
  clueStart: number | null,
  clueText: string | null
): TraceableField<T> {
  return {
    value,
    state: 'inferred',
    sourceSpan: clueStart !== null && clueText ? makeSpan(rawInput, clueStart, clueText) : null
  }
}

function findRegexSpan(
  rawInput: string,
  regex: RegExp,
  groupIndex = 1
): { value: string; start: number; text: string } | null {
  const match = regex.exec(rawInput)
  if (!match) return null
  const captured = match[groupIndex]
  if (!captured) return null
  const fullIndex = match.index
  const offsetInMatch = groupIndex === 0 ? 0 : match[0].indexOf(captured)
  const start = fullIndex + (offsetInMatch >= 0 ? offsetInMatch : 0)
  return { value: captured.trim(), start, text: captured }
}

function addDays(isoDate: string, days: number): string {
  const d = new Date(`${isoDate}T00:00:00Z`)
  d.setUTCDate(d.getUTCDate() + days)
  return d.toISOString().slice(0, 10)
}

function startOfNextMonth(isoDate: string): string {
  const d = new Date(`${isoDate}T00:00:00Z`)
  d.setUTCMonth(d.getUTCMonth() + 1, 2)
  return d.toISOString().slice(0, 10)
}

function extractClinicalLocally(rawInput: string, referenceDate: string): ClinicalConsultationNote {
  const nameMatch =
    findRegexSpan(rawInput, /\b(?:Patient(?:\s+Name)?|Name)\s*:\s*([A-Z][a-zA-Z]+(?:\s+[A-Z][a-zA-Z]+)?)/) ??
    findRegexSpan(rawInput, /\b(?:I'm|I am|my name is)\s+([A-Z][a-zA-Z]+(?:\s+[A-Z][a-zA-Z]+)?)/i) ??
    findRegexSpan(
      rawInput,
      /^([A-Z][a-zA-Z]+(?:\s+[A-Z][a-zA-Z]+)?)\s*,\s*(?:ID\b|\d{1,3}\s*(?:year|yr|years|yrs|yo)\b)/
    )

  const idMatch =
    findRegexSpan(rawInput, /\b(?:Patient\s*ID|MRN|UHID)\s*:?\s*([A-Za-z0-9-]+)/i) ??
    findRegexSpan(rawInput, /\bID\s+([A-Za-z0-9-]+)/i)

  const ageMatch = findRegexSpan(rawInput, /\b(?:Age\s*:\s*)?(\d{1,3})\s*(?:year|yr|years|yrs|yo)\b/i)
  const genderMatch = findRegexSpan(rawInput, /\b(Male|Female|Other)\b/i)
  const pronounMatch = !genderMatch ? findRegexSpan(rawInput, /\b(He|She)\b/) : null

  const complaintMatch =
    findRegexSpan(
      rawInput,
      /\b(?:Chief\s+Complaint|presents?\s+with|complaining\s+of|c\/o|has\s+had|have\s+had|I've\s+had)\s*:?\s*(?:a\s+|an\s+)?([^.\n;]+?)(?=\s+(?:for\s+(?:the\s+)?(?:past|last)\s+\d+|for\s+(?:one|two|three|four|five|\d+)|since\s+\S+)|[.\n;]|$)/i
    ) ??
    findRegexSpan(
      rawInput,
      /(?:male|female|years?|yo)\.\s+([A-Z][^.\n;]+?)(?=\s+(?:for\s+(?:the\s+)?(?:past|last)\s+|for\s+\w+\s+days?|since\s+)|[.\n;]|$)/i
    )

  const durationMatch =
    findRegexSpan(
      rawInput,
      /\b(?:for\s+(?:the\s+)?(?:past|last)\s+|duration\s*:\s*|since\s+|for\s+)(\d+\s+(?:days|day|weeks|week|months|month|years|year)|(?:one|two|three|four|five|six|seven)\s+(?:days|day|weeks|week)|yesterday)/i
    ) ?? null

  const bpMatch = /\bBP\s*(?:is|:)?\s*(\d{2,3})\s*\/\s*(\d{2,3})\b/i.exec(rawInput)
  let bpSystolic: TraceableField<number> = missingField()
  let bpDiastolic: TraceableField<number> = missingField()
  if (bpMatch) {
    const sysText = bpMatch[1]
    const diaText = bpMatch[2]
    const sysStart = bpMatch.index + bpMatch[0].indexOf(sysText)
    const diaStart = bpMatch.index + bpMatch[0].indexOf(diaText, sysText.length)
    bpSystolic = extractedField(rawInput, Number(sysText), sysStart, sysText)
    bpDiastolic = extractedField(rawInput, Number(diaText), diaStart, diaText)
  }

  const patientHistoryMatch =
    findRegexSpan(rawInput, /\b(?:Past\s+Medical\s+History|Patient\s+History|History\s+of)\s*:\s*([^.\n]+)/i) ??
    findRegexSpan(rawInput, /\bKnown\s+(?:case\s+of\s+)?([^.\n]+)/i)
  const familyHistoryMatch = findRegexSpan(rawInput, /\bFamily\s+History\s*:\s*([^.\n]+)/i)

  const medications: MedicationItem[] = []
  const medRegex =
    /\b(?:take|prescribe|rx|medication[s]?\s*:)?\s*([A-Z][a-zA-Z]{2,}(?:\s+[A-Z][a-zA-Z]+)?)\s+(\d+(?:\.\d+)?\s*(?:mg|milligram|milligrams|mcg|g|ml))\s+(once daily|twice daily|thrice daily|at bedtime|OD|BD|TDS|daily)/gi
  let medMatch: RegExpExecArray | null
  while ((medMatch = medRegex.exec(rawInput)) !== null) {
    const full = medMatch[0]
    const name = medMatch[1]
    const dosage = medMatch[2]
    const frequency = medMatch[3]
    const nameStart = medMatch.index + full.indexOf(name)
    const dosageStart = medMatch.index + full.indexOf(dosage)
    const freqStart = medMatch.index + full.indexOf(frequency)
    medications.push({
      name: extractedField(rawInput, name.trim(), nameStart, name),
      dosage: extractedField(rawInput, dosage.trim(), dosageStart, dosage),
      frequency: extractedField(rawInput, frequency.trim(), freqStart, frequency)
    })
  }

  const invMatch = findRegexSpan(rawInput, /\b(?:Investigations?|Tests?\s+advised|Advised)\s*:\s*([^.\n]+)/i)
  let investigations: TraceableField<string[]> = missingField()
  if (invMatch) {
    const list = invMatch.value
      .split(/,|and/i)
      .map(s => s.trim())
      .filter(Boolean)
    if (list.length > 0) {
      investigations = extractedField(rawInput, list, invMatch.start, invMatch.text)
    }
  }

  const diagMatch = findRegexSpan(rawInput, /\b(?:Diagnosis|Assessment|Impression)\s*:\s*([^.\n]+)/i)

  let followUpDate: TraceableField<string> = missingField()
  const explicitFollowUp = findRegexSpan(rawInput, /\b(?:Follow[-\s]?up(?:\s+on)?)\s*:?\s*(\d{4}-\d{2}-\d{2})/i)
  const relativeFollowUp =
    /\b(?:visit\s+(?:me\s+)?|follow[-\s]?up\s+(?:in\s+)?|review\s+(?:after\s+)?)(next week|in\s+(\d+)\s+(day|days|week|weeks))/i.exec(
      rawInput
    )
  if (explicitFollowUp) {
    followUpDate = extractedField(rawInput, explicitFollowUp.value, explicitFollowUp.start, explicitFollowUp.text)
  } else if (relativeFollowUp) {
    const phrase = relativeFollowUp[1]
    const phraseStart = relativeFollowUp.index + relativeFollowUp[0].indexOf(phrase)
    let days = 7
    if (relativeFollowUp[2]) {
      const count = Number(relativeFollowUp[2])
      days = relativeFollowUp[3].startsWith('week') ? count * 7 : count
    }
    followUpDate = inferredField(rawInput, addDays(referenceDate, days), phraseStart, phrase)
  }

  let genderField: TraceableField<string> = missingField()
  if (genderMatch) {
    genderField = extractedField(
      rawInput,
      genderMatch.value[0].toUpperCase() + genderMatch.value.slice(1).toLowerCase(),
      genderMatch.start,
      genderMatch.text
    )
  } else if (pronounMatch) {
    const inferredGender = pronounMatch.value === 'He' ? 'Male' : 'Female'
    genderField = inferredField(rawInput, inferredGender, pronounMatch.start, pronounMatch.text)
  }

  return {
    patientName: nameMatch
      ? extractedField(rawInput, nameMatch.value, nameMatch.start, nameMatch.text)
      : missingField(),
    patientId: idMatch ? extractedField(rawInput, idMatch.value, idMatch.start, idMatch.text) : missingField(),
    age: ageMatch ? extractedField(rawInput, Number(ageMatch.value), ageMatch.start, ageMatch.text) : missingField(),
    gender: genderField,
    chiefComplaint: complaintMatch
      ? extractedField(rawInput, complaintMatch.value, complaintMatch.start, complaintMatch.text)
      : missingField(),
    duration: durationMatch
      ? extractedField(rawInput, durationMatch.value, durationMatch.start, durationMatch.text)
      : missingField(),
    vitals: {
      bpSystolic,
      bpDiastolic
    },
    patientHistory: patientHistoryMatch
      ? extractedField(rawInput, patientHistoryMatch.value, patientHistoryMatch.start, patientHistoryMatch.text)
      : missingField(),
    familyHistory: familyHistoryMatch
      ? extractedField(rawInput, familyHistoryMatch.value, familyHistoryMatch.start, familyHistoryMatch.text)
      : missingField(),
    medications,
    investigations,
    diagnosis: diagMatch ? extractedField(rawInput, diagMatch.value, diagMatch.start, diagMatch.text) : missingField(),
    followUpDate
  }
}

function extractEnterpriseLocally(rawInput: string, referenceDate: string): EnterpriseQuoteRequest {
  const customerMatch = findRegexSpan(
    rawInput,
    /\b(?:Customer(?:\s+Name)?|Contact\s+Name|Regards,|From:)\s*:?\s*([A-Z][a-zA-Z]+(?:\s+[A-Z][a-zA-Z]+)?)/
  )
  const companyMatch = findRegexSpan(rawInput, /\b(?:Company(?:\s+Name)?|Organization)\s*:\s*([^\n,;]+)/i)
  const phoneMatch = findRegexSpan(rawInput, /(\+?\d[\d\s-]{8,14}\d)/)
  const emailMatch = findRegexSpan(rawInput, /([a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,})/)

  const routeMatch = /\bfrom\s+([A-Za-z\s]+?)(?:\s+(\d{6}))?\s+to\s+([A-Za-z\s]+?)(?:\s+(\d{6}))?(?=[,.\n]|$)/i.exec(
    rawInput
  )
  let originCity: TraceableField<string> = missingField()
  let originPinCode: TraceableField<string> = missingField()
  let destinationCity: TraceableField<string> = missingField()
  let destinationPinCode: TraceableField<string> = missingField()

  if (routeMatch) {
    const oCity = routeMatch[1].trim()
    const oStart = routeMatch.index + routeMatch[0].indexOf(oCity)
    originCity = extractedField(rawInput, oCity, oStart, oCity)

    if (routeMatch[2]) {
      const oPin = routeMatch[2]
      const oPinStart = routeMatch.index + routeMatch[0].indexOf(oPin)
      originPinCode = extractedField(rawInput, oPin, oPinStart, oPin)
    }

    const dCity = routeMatch[3].trim()
    const dStart = routeMatch.index + routeMatch[0].indexOf(dCity, routeMatch[0].indexOf('to '))
    destinationCity = extractedField(rawInput, dCity, dStart, dCity)

    if (routeMatch[4]) {
      const dPin = routeMatch[4]
      const dPinStart = routeMatch.index + routeMatch[0].lastIndexOf(dPin)
      destinationPinCode = extractedField(rawInput, dPin, dPinStart, dPin)
    }
  }

  const pkgMatch =
    /\b(\d+)\s+(pallets?|boxes?|cartons?|crates?|drums?)\s+(?:of\s+)?([a-zA-Z0-9\s-]+?)(?=\s+from\b|[,.\n]|$)/i.exec(
      rawInput
    )
  let packageCount: TraceableField<number> = missingField()
  let packageType: TraceableField<string> = missingField()
  let commodity: TraceableField<string> = missingField()

  if (pkgMatch) {
    const countText = pkgMatch[1]
    const typeText = pkgMatch[2]
    const commText = pkgMatch[3].trim()
    packageCount = extractedField(
      rawInput,
      Number(countText),
      pkgMatch.index + pkgMatch[0].indexOf(countText),
      countText
    )
    packageType = extractedField(
      rawInput,
      typeText.toLowerCase(),
      pkgMatch.index + pkgMatch[0].indexOf(typeText),
      typeText
    )
    commodity = extractedField(rawInput, commText, pkgMatch.index + pkgMatch[0].indexOf(commText), commText)
  }

  let weightKg: TraceableField<number> = missingField()
  const kgMatch = findRegexSpan(rawInput, /\b(\d+(?:\.\d+)?)\s*(?:kg|kgs|kilograms?)\b/i)
  const tonMatch = /\b(\d+(?:\.\d+)?)\s*(?:ton|tons|tonne|tonnes|mt)\b/i.exec(rawInput)
  if (kgMatch) {
    weightKg = extractedField(rawInput, Number(kgMatch.value), kgMatch.start, kgMatch.text)
  } else if (tonMatch) {
    const kg = Math.round(Number(tonMatch[1]) * 1000)
    weightKg = inferredField(rawInput, kg, tonMatch.index, tonMatch[0])
  }

  const dimMatch = findRegexSpan(rawInput, /\b(?:dimensions?\s*:?\s*)(\d+\s*x\s*\d+\s*x\s*\d+\s*(?:cm|mm|in|ft|m)?)/i)

  let isHazardous: TraceableField<boolean> = missingField()
  const nonHazMatch = /\b(non[-\s]?hazardous|not\s+hazardous)\b/i.exec(rawInput)
  const hazMatch = /\b(hazardous|flammable|dg\s+cargo)\b/i.exec(rawInput)
  if (nonHazMatch) {
    isHazardous = extractedField(rawInput, false, nonHazMatch.index, nonHazMatch[0])
  } else if (hazMatch) {
    isHazardous = extractedField(rawInput, true, hazMatch.index, hazMatch[0])
  }

  let pickupDate: TraceableField<string> = missingField()
  const isoPickup = findRegexSpan(rawInput, /\b(?:pickup(?:\s+date)?\s*(?:on|:)?\s*)(\d{4}-\d{2}-\d{2})/i)
  const relPickup = /\b(early\s+next\s+month|next\s+week|tomorrow)\b/i.exec(rawInput)
  if (isoPickup) {
    pickupDate = extractedField(rawInput, isoPickup.value, isoPickup.start, isoPickup.text)
  } else if (relPickup) {
    const phrase = relPickup[0]
    const inferredDate = /next month/i.test(phrase)
      ? startOfNextMonth(referenceDate)
      : /next week/i.test(phrase)
        ? addDays(referenceDate, 7)
        : addDays(referenceDate, 1)
    pickupDate = inferredField(rawInput, inferredDate, relPickup.index, phrase)
  }

  let vehicleType: TraceableField<string> = missingField()
  const explicitVehicle = findRegexSpan(
    rawInput,
    /\b(?:vehicle(?:\s+type)?\s*:\s*|need\s+(?:a|an)\s+)((?:20ft|32ft|14ft)?\s*(?:closed\s+container|open\s+truck|flatbed|reefer|trailer|tempo|truck))/i
  )
  if (explicitVehicle) {
    vehicleType = extractedField(rawInput, explicitVehicle.value, explicitVehicle.start, explicitVehicle.text)
  } else if (weightKg.value !== null) {
    const kg = weightKg.value
    const clue = tonMatch
      ? { start: tonMatch.index, text: tonMatch[0] }
      : kgMatch
        ? { start: kgMatch.start, text: kgMatch.text }
        : null
    const derived =
      kg >= 7000
        ? '20ft/32ft Heavy Closed Container Truck'
        : kg >= 2500
          ? '14ft/17ft Medium Commercial Truck'
          : 'Light Commercial Pickup / Tempo'
    vehicleType = inferredField(rawInput, derived, clue?.start ?? null, clue?.text ?? null)
  }

  let insuranceRequired: TraceableField<boolean> = missingField()
  const insYes = /\b(insurance\s+(?:is\s+)?required|need\s+transit\s+insurance|with\s+insurance)\b/i.exec(rawInput)
  const insNo = /\b(no\s+insurance|insurance\s+not\s+required)\b/i.exec(rawInput)
  if (insYes) {
    insuranceRequired = extractedField(rawInput, true, insYes.index, insYes[0])
  } else if (insNo) {
    insuranceRequired = extractedField(rawInput, false, insNo.index, insNo[0])
  }

  return {
    customerName: customerMatch
      ? extractedField(rawInput, customerMatch.value, customerMatch.start, customerMatch.text)
      : missingField(),
    companyName: companyMatch
      ? extractedField(rawInput, companyMatch.value, companyMatch.start, companyMatch.text)
      : missingField(),
    contactPhone: phoneMatch
      ? extractedField(rawInput, phoneMatch.value, phoneMatch.start, phoneMatch.text)
      : missingField(),
    contactEmail: emailMatch
      ? extractedField(rawInput, emailMatch.value, emailMatch.start, emailMatch.text)
      : missingField(),
    originCity,
    originPinCode,
    destinationCity,
    destinationPinCode,
    commodity,
    packageType,
    packageCount,
    weightKg,
    dimensions: dimMatch ? extractedField(rawInput, dimMatch.value, dimMatch.start, dimMatch.text) : missingField(),
    isHazardous,
    pickupDate,
    vehicleType,
    insuranceRequired
  }
}
