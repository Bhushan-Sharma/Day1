# Day 2 Assignment: Understanding Layer (Typed, Validated, Traceable JSON)

This folder (`day_2`) implements the **Day 2 AI Training Exercise**: converting unstructured voice transcripts or free-text emails into **typed, schema-validated, traceable JSON** without touching any downstream action/execution layer.

## Core Design Principles
1. **Schema-First Contract**: Strict TypeScript interfaces and runtime validation before any prompt or model output is trusted.
2. **Fail-Closed Rejection**: Malformed JSON, invalid types, missing fields with fabricated values, or mismatched `sourceSpan` offsets are rejected.
3. **Three Field States**:
   - `extracted`: explicitly stated in the input text.
   - `inferred`: logically derived from clues in the input (e.g. `"next week"` -> `YYYY-MM-DD`, `"8 tons"` -> `8000` kg, vehicle type from pallet weight).
   - `missing`: absent from input (`value: null`, `sourceSpan: null`, never invented).
4. **Source Span Traceability**: Every extracted/inferred field includes `{ start, end, text }` verified against `input.slice(start, end) === text`.

## Use Cases Covered
1. **Healthcare — Clinical Consultation Note (`clinical_consultation`)**:
   - `patientName`, `patientId`, `age`, `gender`, `chiefComplaint`, `duration`, `vitals (bpSystolic, bpDiastolic)`, `patientHistory`, `familyHistory`, `medications (name, dosage, frequency)`, `investigations`, `diagnosis`, `followUpDate`.
2. **Enterprise — Logistics Quotation Request (`enterprise_quote`)**:
   - `customerName`, `companyName`, `contactPhone`, `contactEmail`, `originCity`, `originPinCode`, `destinationCity`, `destinationPinCode`, `commodity`, `packageType`, `packageCount`, `weightKg`, `dimensions`, `isHazardous`, `pickupDate`, `vehicleType`, `insuranceRequired`.

## Quick Start

```bash
cd /Users/amitkumar/MD360/day_2

# Run unit tests
npm test

# Launch Web UI (Voice Dictation + Span Highlighting + JSON Validator)
npm run web
# Open http://localhost:3002

# Or run CLI
npm start
```
