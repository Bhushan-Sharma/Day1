import type { UseCase } from './types.ts'

export function buildExtractionPrompt(useCase: UseCase, referenceDate: string): string {
  const sharedRules = `You are a strict Understanding Layer that converts unstructured voice transcripts or free text into a typed, validated, traceable JSON contract.
Do NOT perform any action or invent any missing information.

CRITICAL RULES:
1. Return ONLY a valid JSON object matching the exact schema below.
2. Every field MUST have: { "value": <typed_value_or_null>, "state": "extracted" | "inferred" | "missing", "sourceSpan": { "start": <0-based_char_index>, "end": <exclusive_end_char_index>, "text": "<exact_substring_from_input>" } | null }.
3. Use "extracted" when explicitly stated in the input. "sourceSpan" MUST match input.slice(start, end) === text.
4. Use "inferred" when logically derived from clues in the input (for example, converting "next week" to YYYY-MM-DD using reference date ${referenceDate}, converting "8 tons" to 8000 kg, or deriving vehicleType from pallet count and weight). Include the clue's "sourceSpan".
5. Use "missing" when not present in the input: set "value": null and "sourceSpan": null. NEVER guess or fabricate missing IDs, contacts, or medical facts.`

  if (useCase === 'clinical_consultation') {
    return `${sharedRules}

TARGET SCHEMA (clinical_consultation):
{
  "patientName": TraceableField<string>,
  "patientId": TraceableField<string>,
  "age": TraceableField<number>,
  "gender": TraceableField<string>,
  "chiefComplaint": TraceableField<string>,
  "duration": TraceableField<string>,
  "vitals": {
    "bpSystolic": TraceableField<number>,
    "bpDiastolic": TraceableField<number>
  },
  "patientHistory": TraceableField<string>,
  "familyHistory": TraceableField<string>,
  "medications": [
    {
      "name": TraceableField<string>,
      "dosage": TraceableField<string>,
      "frequency": TraceableField<string>
    }
  ],
  "investigations": TraceableField<string[]>,
  "diagnosis": TraceableField<string>,
  "followUpDate": TraceableField<string>
}`
  }

  return `${sharedRules}

TARGET SCHEMA (enterprise_quote):
{
  "customerName": TraceableField<string>,
  "companyName": TraceableField<string>,
  "contactPhone": TraceableField<string>,
  "contactEmail": TraceableField<string>,
  "originCity": TraceableField<string>,
  "originPinCode": TraceableField<string>,
  "destinationCity": TraceableField<string>,
  "destinationPinCode": TraceableField<string>,
  "commodity": TraceableField<string>,
  "packageType": TraceableField<string>,
  "packageCount": TraceableField<number>,
  "weightKg": TraceableField<number>,
  "dimensions": TraceableField<string>,
  "isHazardous": TraceableField<boolean>,
  "pickupDate": TraceableField<string>,
  "vehicleType": TraceableField<string>,
  "insuranceRequired": TraceableField<boolean>
}`
}
