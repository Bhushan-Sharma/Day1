export type UseCase = 'clinical_consultation' | 'enterprise_quote'

export type FieldState = 'extracted' | 'inferred' | 'missing'

export type ProviderName = 'gemini' | 'openai' | 'ollama' | 'local-extractor'

export interface SourceSpan {
  start: number
  end: number
  text: string
}

export interface TraceableField<T> {
  value: T | null
  state: FieldState
  sourceSpan: SourceSpan | null
}

export interface MedicationItem {
  name: TraceableField<string>
  dosage: TraceableField<string>
  frequency: TraceableField<string>
}

export interface ClinicalVitals {
  bpSystolic: TraceableField<number>
  bpDiastolic: TraceableField<number>
}

export interface ClinicalConsultationNote {
  patientName: TraceableField<string>
  patientId: TraceableField<string>
  age: TraceableField<number>
  gender: TraceableField<string>
  chiefComplaint: TraceableField<string>
  duration: TraceableField<string>
  vitals: ClinicalVitals
  patientHistory: TraceableField<string>
  familyHistory: TraceableField<string>
  medications: MedicationItem[]
  investigations: TraceableField<string[]>
  diagnosis: TraceableField<string>
  followUpDate: TraceableField<string>
}

export interface EnterpriseQuoteRequest {
  customerName: TraceableField<string>
  companyName: TraceableField<string>
  contactPhone: TraceableField<string>
  contactEmail: TraceableField<string>
  originCity: TraceableField<string>
  originPinCode: TraceableField<string>
  destinationCity: TraceableField<string>
  destinationPinCode: TraceableField<string>
  commodity: TraceableField<string>
  packageType: TraceableField<string>
  packageCount: TraceableField<number>
  weightKg: TraceableField<number>
  dimensions: TraceableField<string>
  isHazardous: TraceableField<boolean>
  pickupDate: TraceableField<string>
  vehicleType: TraceableField<string>
  insuranceRequired: TraceableField<boolean>
}

export interface ValidationSummary {
  totalFields: number
  extracted: number
  inferred: number
  missing: number
}

export type ExtractionResult =
  | {
      ok: true
      useCase: UseCase
      provider: ProviderName
      data: ClinicalConsultationNote | EnterpriseQuoteRequest
      validationSummary: ValidationSummary
    }
  | {
      ok: false
      useCase: UseCase
      provider: ProviderName
      errors: string[]
      rawOutput?: string
    }
