interface SampleCard {
  title: string
  preview: string
}

export function renderWebUi(options: {
  provider: string
  samples: {
    clinical_consultation: SampleCard[]
    enterprise_quote: SampleCard[]
  }
}): string {
  const safeSamples = JSON.stringify(options.samples)
  const safeProvider = JSON.stringify(options.provider)

  return `<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>Consult Scribe — Understanding Layer (Day 2)</title>
  <style>
    :root {
      --bg: #f4f6fb;
      --surface: #ffffff;
      --border: #e2e8f0;
      --text: #0f172a;
      --muted: #64748b;
      --blue: #2563eb;
      --blue-soft: #eff6ff;
      --green: #047857;
      --green-bg: #d1fae5;
      --amber: #b45309;
      --amber-bg: #fef3c7;
      --amber-border: #fcd34d;
      --red: #b91c1c;
      --red-bg: #fee2e2;
      --purple: #6d28d9;
      --purple-bg: #ede9fe;
    }
    * { box-sizing: border-box; }
    body {
      margin: 0;
      font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
      background: var(--bg);
      color: var(--text);
      height: 100vh;
      display: flex;
      flex-direction: column;
    }
    /* Top Navbar */
    .topbar {
      background: var(--surface);
      border-bottom: 1px solid var(--border);
      padding: 10px 20px;
      display: flex;
      align-items: center;
      justify-content: space-between;
      gap: 12px;
      flex-wrap: wrap;
    }
    .brand {
      display: flex;
      align-items: center;
      gap: 10px;
    }
    .brand-icon {
      width: 34px;
      height: 34px;
      border-radius: 8px;
      background: var(--blue);
      color: #fff;
      font-weight: 700;
      font-size: 13px;
      display: flex;
      align-items: center;
      justify-content: center;
    }
    .brand-title { font-size: 15px; font-weight: 700; line-height: 1.2; }
    .brand-sub { font-size: 12px; color: var(--muted); }
    .segmented {
      display: inline-flex;
      background: #f1f5f9;
      padding: 3px;
      border-radius: 10px;
      border: 1px solid var(--border);
      gap: 4px;
    }
    .seg-btn {
      border: none;
      background: transparent;
      color: var(--muted);
      padding: 6px 12px;
      border-radius: 7px;
      font-size: 12px;
      font-weight: 600;
      cursor: pointer;
    }
    .seg-btn.active {
      background: var(--blue);
      color: #fff;
      box-shadow: 0 1px 2px rgba(15, 23, 42, 0.08);
    }
    .step-pills {
      display: flex;
      gap: 6px;
      align-items: center;
    }
    .step-pill {
      font-size: 12px;
      font-weight: 600;
      padding: 5px 11px;
      border-radius: 999px;
      border: 1px solid var(--border);
      background: var(--surface);
      color: var(--muted);
    }
    .step-pill.active {
      background: var(--blue);
      color: #fff;
      border-color: var(--blue);
    }
    /* Subheader */
    .subbar {
      background: var(--surface);
      border-bottom: 1px solid var(--border);
      padding: 8px 20px;
      display: flex;
      align-items: center;
      gap: 10px;
      flex-wrap: wrap;
    }
    .subbar select, .btn-outline {
      background: var(--surface);
      border: 1px solid var(--border);
      border-radius: 8px;
      padding: 6px 11px;
      font-size: 12px;
      font-weight: 600;
      color: var(--text);
      cursor: pointer;
    }
    .btn-outline:hover { border-color: var(--blue); color: var(--blue); }
    .provider-tag {
      margin-left: auto;
      font-size: 11px;
      color: var(--muted);
      background: #f1f5f9;
      padding: 4px 10px;
      border-radius: 999px;
    }
    /* Split Layout */
    .workspace {
      flex: 1;
      display: grid;
      grid-template-columns: 0.92fr 1.28fr;
      min-height: 0;
    }
    .left-pane {
      background: var(--surface);
      border-right: 1px solid var(--border);
      display: flex;
      flex-direction: column;
      min-height: 0;
    }
    .chat-scroll {
      flex: 1;
      overflow-y: auto;
      padding: 20px;
      display: flex;
      flex-direction: column;
      gap: 14px;
    }
    .hero {
      text-align: center;
      padding: 12px 10px 6px;
    }
    .hero h2 { margin: 0 0 6px; font-size: 19px; font-weight: 700; }
    .hero p {
      margin: 0 auto;
      max-width: 420px;
      font-size: 12.5px;
      color: var(--muted);
      line-height: 1.5;
    }
    .sample-card {
      background: #f8fafc;
      border: 1px solid var(--border);
      border-radius: 10px;
      padding: 11px 14px;
      cursor: pointer;
      transition: border-color 0.15s, background 0.15s;
    }
    .sample-card:hover {
      border-color: var(--blue);
      background: var(--blue-soft);
    }
    .sample-title { font-size: 13px; font-weight: 700; margin-bottom: 3px; }
    .sample-preview {
      font-size: 12px;
      color: var(--muted);
      display: -webkit-box;
      -webkit-line-clamp: 2;
      -webkit-box-orient: vertical;
      overflow: hidden;
    }
    .bubble {
      padding: 10px 13px;
      border-radius: 10px;
      font-size: 13px;
      line-height: 1.45;
      white-space: pre-wrap;
      max-width: 92%;
    }
    .bubble.user {
      align-self: flex-end;
      background: var(--blue);
      color: #fff;
    }
    .bubble.assistant {
      align-self: flex-start;
      background: #f1f5f9;
      border: 1px solid var(--border);
      color: var(--text);
    }
    .bubble-meta {
      font-size: 10px;
      font-weight: 700;
      text-transform: uppercase;
      opacity: 0.75;
      margin-bottom: 3px;
    }
    /* Composer */
    .composer {
      border-top: 1px solid var(--border);
      padding: 12px 16px;
      display: flex;
      gap: 8px;
      align-items: flex-end;
      background: var(--surface);
    }
    .role-toggle {
      display: inline-flex;
      background: #f1f5f9;
      border: 1px solid var(--border);
      border-radius: 8px;
      padding: 2px;
    }
    .role-btn {
      border: none;
      background: transparent;
      padding: 6px 9px;
      border-radius: 6px;
      font-size: 11px;
      font-weight: 600;
      color: var(--muted);
      cursor: pointer;
    }
    .role-btn.active { background: var(--blue); color: #fff; }
    .composer textarea {
      flex: 1;
      resize: none;
      border: 1px solid var(--border);
      border-radius: 8px;
      padding: 9px 11px;
      font-family: inherit;
      font-size: 13px;
      min-height: 40px;
      max-height: 110px;
      outline: none;
    }
    .composer textarea:focus { border-color: var(--blue); }
    .btn-primary {
      background: var(--blue);
      color: #fff;
      border: none;
      border-radius: 8px;
      padding: 9px 15px;
      font-size: 13px;
      font-weight: 600;
      cursor: pointer;
    }
    .btn-primary:hover { background: #1d4ed8; }
    .btn-mic {
      background: #f1f5f9;
      border: 1px solid var(--border);
      border-radius: 8px;
      padding: 8px 10px;
      font-size: 12px;
      font-weight: 600;
      cursor: pointer;
      color: var(--text);
    }
    .btn-mic.recording { background: var(--red-bg); color: var(--red); border-color: #fca5a5; }
    /* Right Pane */
    .right-pane {
      display: flex;
      flex-direction: column;
      min-height: 0;
      background: var(--bg);
    }
    .tabs {
      background: var(--surface);
      border-bottom: 1px solid var(--border);
      display: grid;
      grid-template-columns: 1fr 1fr;
    }
    .tab-btn {
      border: none;
      background: transparent;
      padding: 12px 16px;
      font-size: 13px;
      font-weight: 600;
      color: var(--muted);
      cursor: pointer;
      border-bottom: 2px solid transparent;
    }
    .tab-btn.active {
      color: var(--blue);
      border-bottom-color: var(--blue);
    }
    .right-scroll {
      flex: 1;
      overflow-y: auto;
      padding: 16px 20px;
      display: flex;
      flex-direction: column;
      gap: 14px;
    }
    .progress-row {
      display: flex;
      align-items: center;
      gap: 10px;
      font-size: 12px;
      color: var(--muted);
      font-weight: 600;
    }
    .progress-track {
      flex: 1;
      height: 6px;
      background: #e2e8f0;
      border-radius: 999px;
      overflow: hidden;
    }
    .progress-fill {
      height: 100%;
      background: var(--blue);
      transition: width 0.25s ease;
    }
    .attention-box {
      background: #fffbeb;
      border: 1px solid var(--amber-border);
      border-radius: 10px;
      padding: 11px 14px;
    }
    .attention-box.all-good {
      background: #ecfdf5;
      border-color: #6ee7b7;
    }
    .attention-title {
      font-size: 11px;
      font-weight: 800;
      letter-spacing: 0.04em;
      color: var(--amber);
      margin-bottom: 3px;
    }
    .attention-box.all-good .attention-title { color: var(--green); }
    .attention-text { font-size: 12.5px; color: var(--text); }
    .section-title {
      font-size: 11px;
      font-weight: 700;
      letter-spacing: 0.06em;
      color: var(--muted);
      text-transform: uppercase;
      margin: 4px 0 6px;
    }
    .field-grid {
      display: grid;
      grid-template-columns: repeat(3, minmax(0, 1fr));
      gap: 10px;
    }
    .field-grid.two-col { grid-template-columns: repeat(2, minmax(0, 1fr)); }
    .field-card {
      background: var(--surface);
      border: 1px solid var(--border);
      border-radius: 10px;
      padding: 10px 11px;
      display: flex;
      flex-direction: column;
      gap: 7px;
    }
    .field-card.selected {
      border-color: var(--blue);
      box-shadow: 0 0 0 2px rgba(37, 99, 235, 0.12);
    }
    .field-head {
      display: flex;
      align-items: center;
      justify-content: space-between;
      gap: 6px;
    }
    .field-label {
      font-size: 12px;
      font-weight: 600;
      color: var(--text);
    }
    .req-star { color: var(--red); }
    .state-badge {
      font-size: 10px;
      font-weight: 800;
      padding: 2px 7px;
      border-radius: 999px;
      text-transform: uppercase;
      cursor: pointer;
    }
    .state-missing { background: var(--red-bg); color: var(--red); }
    .state-inferred { background: var(--amber-bg); color: var(--amber); }
    .state-extracted { background: var(--green-bg); color: var(--green); }
    .state-manual { background: var(--purple-bg); color: var(--purple); }
    .field-input-row {
      display: flex;
      gap: 6px;
      align-items: center;
    }
    .field-input-row input {
      flex: 1;
      min-width: 0;
      border: 1px solid var(--border);
      border-radius: 7px;
      padding: 6px 8px;
      font-size: 12.5px;
      color: var(--text);
      background: #f8fafc;
    }
    .field-input-row input:focus { outline: none; border-color: var(--blue); background: #fff; }
    .save-btn {
      border: 1px solid var(--border);
      background: #eff6ff;
      color: var(--blue);
      border-radius: 7px;
      padding: 6px 10px;
      font-size: 11.5px;
      font-weight: 700;
      cursor: pointer;
    }
    .save-btn:hover { background: var(--blue); color: #fff; }
    .span-link {
      font-size: 11px;
      color: var(--muted);
      white-space: nowrap;
      overflow: hidden;
      text-overflow: ellipsis;
    }
    /* Understood Tab */
    .summary-pills { display: flex; gap: 8px; flex-wrap: wrap; align-items: center; }
    .panel-box {
      background: var(--surface);
      border: 1px solid var(--border);
      border-radius: 10px;
      padding: 14px;
    }
    .panel-box h4 {
      margin: 0 0 8px;
      font-size: 12px;
      text-transform: uppercase;
      letter-spacing: 0.05em;
      color: var(--muted);
    }
    .span-preview {
      font-size: 13px;
      line-height: 1.65;
      white-space: pre-wrap;
      color: var(--text);
    }
    mark {
      background: #fef08a;
      color: #854d0e;
      padding: 1px 4px;
      border-radius: 4px;
      font-weight: 600;
    }
    .json-pre {
      margin: 0;
      background: #0f172a;
      color: #34d399;
      padding: 12px;
      border-radius: 8px;
      font-size: 12px;
      max-height: 280px;
      overflow: auto;
      white-space: pre-wrap;
      word-break: break-word;
    }
    .btn-danger {
      background: var(--red-bg);
      color: var(--red);
      border: 1px solid #fca5a5;
      border-radius: 8px;
      padding: 7px 12px;
      font-size: 12px;
      font-weight: 700;
      cursor: pointer;
    }
    .error-banner {
      background: var(--red-bg);
      border: 1px solid #fca5a5;
      color: var(--red);
      padding: 11px 14px;
      border-radius: 10px;
      font-size: 12.5px;
    }
    @media (max-width: 1100px) {
      .workspace { grid-template-columns: 1fr; height: auto; }
      .field-grid { grid-template-columns: repeat(2, minmax(0, 1fr)); }
    }
    @media (max-width: 640px) {
      .field-grid, .field-grid.two-col { grid-template-columns: 1fr; }
    }
  </style>
</head>
<body>
  <header class="topbar">
    <div class="brand">
      <div class="brand-icon" id="brandIcon">Rx</div>
      <div>
        <div class="brand-title" id="brandTitle">Consult Scribe</div>
        <div class="brand-sub">Understanding layer · extracted / inferred / missing</div>
      </div>
    </div>

    <div class="segmented" role="group" aria-label="Use case selector">
      <button class="seg-btn active" data-usecase="clinical_consultation" type="button">Clinical Consultation</button>
      <button class="seg-btn" data-usecase="enterprise_quote" type="button">Enterprise Quote</button>
    </div>

    <div class="step-pills">
      <span class="step-pill active" id="stepCollect">Collect</span>
      <span class="step-pill" id="stepReview">Review</span>
      <span class="step-pill" id="stepApprove">Approve</span>
      <span class="step-pill" id="stepSaved">Saved</span>
    </div>
  </header>

  <div class="subbar">
    <select id="presetSelect" aria-label="Select preset">
      <option value="new">New consultation</option>
    </select>
    <button class="btn-outline" id="resetBtn" type="button">+ New consultation</button>
    <span class="provider-tag" id="providerTag"></span>
  </div>

  <main class="workspace">
    <!-- Left Scribe / Chat Pane -->
    <section class="left-pane">
      <div class="chat-scroll" id="chatScroll">
        <div class="hero">
          <h2 id="heroTitle">Consult Scribe</h2>
          <p id="heroDesc">
            Dictate or paste the consultation, or interview the patient here. Every field is marked
            <strong>Extracted</strong>, <strong>Inferred</strong> or <strong>Missing</strong>, and I ask for the
            mandatory <span class="req-star">*</span> items before anything else.
          </p>
        </div>
        <div id="sampleCards"></div>
        <div id="chatMessages" style="display:flex;flex-direction:column;gap:10px;"></div>
      </div>

      <div class="composer">
        <div class="role-toggle">
          <button class="role-btn active" id="roleLeftBtn" type="button">Clinician</button>
          <button class="role-btn" id="roleRightBtn" type="button">Patient</button>
        </div>
        <button class="btn-mic" id="micBtn" type="button">Mic</button>
        <textarea id="composerInput" rows="1" placeholder="Type as clinician... (Enter to send, Shift+Enter for a new line)"></textarea>
        <button class="btn-primary" id="sendBtn" type="button">Send</button>
      </div>
    </section>

    <!-- Right Structured Note + Traceability Pane -->
    <section class="right-pane">
      <div class="tabs">
        <button class="tab-btn active" id="tabFormBtn" type="button">Consultation note</button>
        <button class="tab-btn" id="tabTraceBtn" type="button">How it was understood</button>
      </div>

      <div class="right-scroll" id="formTabBody"></div>
      <div class="right-scroll" id="traceTabBody" style="display:none;"></div>
    </section>
  </main>

  <script>
    const SAMPLES = ${safeSamples};
    const PROVIDER = ${safeProvider};

    const CLINICAL_SECTIONS = [
      {
        title: 'PATIENT',
        cols: 3,
        fields: [
          { path: 'patientName', label: 'Patient name', mandatory: true, placeholder: 'Enter patient name' },
          { path: 'patientId', label: 'Patient ID', mandatory: true, placeholder: 'Enter patient id' },
          { path: 'age', label: 'Age (years)', mandatory: true, placeholder: 'Enter age (years)' },
          { path: 'gender', label: 'Sex', mandatory: true, placeholder: 'male / female / other' }
        ]
      },
      {
        title: 'COMPLAINT',
        cols: 2,
        fields: [
          { path: 'chiefComplaint', label: 'Chief complaint', mandatory: true, placeholder: 'Enter chief complaint' },
          { path: 'duration', label: 'Duration', mandatory: true, placeholder: 'e.g. 3 days' }
        ]
      },
      {
        title: 'VITALS',
        cols: 2,
        fields: [
          { path: 'vitals.bpSystolic', label: 'BP systolic', mandatory: false, placeholder: 'e.g. 130' },
          { path: 'vitals.bpDiastolic', label: 'BP diastolic', mandatory: false, placeholder: 'e.g. 85' }
        ]
      },
      {
        title: 'HISTORY & ASSESSMENT',
        cols: 2,
        fields: [
          { path: 'patientHistory', label: 'Patient history', mandatory: false, placeholder: 'Enter medical history' },
          { path: 'familyHistory', label: 'Family history', mandatory: false, placeholder: 'Enter family history' },
          { path: 'diagnosis', label: 'Diagnosis', mandatory: false, placeholder: 'Enter diagnosis' },
          { path: 'investigations', label: 'Investigations', mandatory: false, placeholder: 'e.g. ECG, CBC' },
          { path: 'followUpDate', label: 'Follow-up date', mandatory: false, placeholder: 'YYYY-MM-DD' }
        ]
      }
    ];

    const ENTERPRISE_SECTIONS = [
      {
        title: 'CUSTOMER & CONTACT',
        cols: 2,
        fields: [
          { path: 'customerName', label: 'Customer name', mandatory: true, placeholder: 'Enter contact name' },
          { path: 'companyName', label: 'Company name', mandatory: false, placeholder: 'Enter company name' },
          { path: 'contactPhone', label: 'Contact phone', mandatory: false, placeholder: 'e.g. +91 9820112233' },
          { path: 'contactEmail', label: 'Contact email', mandatory: true, placeholder: 'name@company.com' }
        ]
      },
      {
        title: 'ROUTE',
        cols: 2,
        fields: [
          { path: 'originCity', label: 'Origin city', mandatory: true, placeholder: 'e.g. Pune' },
          { path: 'originPinCode', label: 'Origin PIN code', mandatory: false, placeholder: 'e.g. 411001' },
          { path: 'destinationCity', label: 'Destination city', mandatory: true, placeholder: 'e.g. Delhi' },
          { path: 'destinationPinCode', label: 'Destination PIN code', mandatory: false, placeholder: 'e.g. 110001' }
        ]
      },
      {
        title: 'CARGO & DIMENSIONS',
        cols: 3,
        fields: [
          { path: 'commodity', label: 'Commodity', mandatory: true, placeholder: 'e.g. auto parts' },
          { path: 'packageType', label: 'Package type', mandatory: true, placeholder: 'e.g. pallets' },
          { path: 'packageCount', label: 'Package count', mandatory: true, placeholder: 'e.g. 12' },
          { path: 'weightKg', label: 'Weight (kg)', mandatory: true, placeholder: 'e.g. 8000' },
          { path: 'dimensions', label: 'Dimensions', mandatory: false, placeholder: 'e.g. 120x100x110 cm' },
          { path: 'isHazardous', label: 'Hazardous', mandatory: false, placeholder: 'true / false' }
        ]
      },
      {
        title: 'LOGISTICS & PICKUP',
        cols: 3,
        fields: [
          { path: 'pickupDate', label: 'Pickup date', mandatory: true, placeholder: 'YYYY-MM-DD' },
          { path: 'vehicleType', label: 'Vehicle type', mandatory: false, placeholder: 'e.g. 20ft Container' },
          { path: 'insuranceRequired', label: 'Insurance required', mandatory: false, placeholder: 'true / false' }
        ]
      }
    ];

    const state = {
      useCase: 'clinical_consultation',
      role: 'Clinician',
      activeTab: 'form',
      transcriptParts: [],
      chatHistory: [],
      extractedData: null,
      validationSummary: null,
      validationErrors: null,
      selectedSpan: null,
      selectedPath: null
    };

    const providerTagEl = document.getElementById('providerTag');
    const brandIconEl = document.getElementById('brandIcon');
    const brandTitleEl = document.getElementById('brandTitle');
    const heroTitleEl = document.getElementById('heroTitle');
    const resetBtnEl = document.getElementById('resetBtn');
    const sampleCardsEl = document.getElementById('sampleCards');
    const chatMessagesEl = document.getElementById('chatMessages');
    const composerInputEl = document.getElementById('composerInput');
    const roleLeftBtn = document.getElementById('roleLeftBtn');
    const roleRightBtn = document.getElementById('roleRightBtn');
    const tabFormBtn = document.getElementById('tabFormBtn');
    const tabTraceBtn = document.getElementById('tabTraceBtn');
    const formTabBodyEl = document.getElementById('formTabBody');
    const traceTabBodyEl = document.getElementById('traceTabBody');
    const micBtn = document.getElementById('micBtn');

    providerTagEl.textContent = 'Provider: ' + PROVIDER;

    function escapeHtml(str) {
      return String(str).replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;');
    }

    function getFieldByPath(obj, path) {
      if (!obj) return { value: null, state: 'missing', sourceSpan: null };
      const parts = path.split('.');
      let cur = obj;
      for (const p of parts) {
        if (!cur || typeof cur !== 'object') return { value: null, state: 'missing', sourceSpan: null };
        cur = cur[p];
      }
      return cur || { value: null, state: 'missing', sourceSpan: null };
    }

    function setManualFieldByPath(obj, path, rawVal) {
      const parts = path.split('.');
      let cur = obj;
      for (let i = 0; i < parts.length - 1; i++) {
        if (!cur[parts[i]]) cur[parts[i]] = {};
        cur = cur[parts[i]];
      }
      const key = parts[parts.length - 1];
      const trimmed = rawVal.trim();
      if (!trimmed) {
        cur[key] = { value: null, state: 'missing', sourceSpan: null };
        return;
      }
      let parsedVal = trimmed;
      if (['age', 'bpSystolic', 'bpDiastolic', 'packageCount', 'weightKg'].includes(key) && !Number.isNaN(Number(trimmed))) {
        parsedVal = Number(trimmed);
      } else if (['isHazardous', 'insuranceRequired'].includes(key)) {
        parsedVal = trimmed.toLowerCase() === 'true' || trimmed.toLowerCase() === 'yes';
      } else if (key === 'investigations') {
        parsedVal = trimmed.split(',').map(s => s.trim()).filter(Boolean);
      }
      cur[key] = { value: parsedVal, state: 'manual', sourceSpan: null };
    }

    function createEmptyData() {
      const sections = state.useCase === 'clinical_consultation' ? CLINICAL_SECTIONS : ENTERPRISE_SECTIONS;
      const base = state.useCase === 'clinical_consultation' ? { vitals: {}, medications: [] } : {};
      for (const sec of sections) {
        for (const f of sec.fields) {
          setManualFieldByPath(base, f.path, '');
        }
      }
      return base;
    }

    function getSections() {
      return state.useCase === 'clinical_consultation' ? CLINICAL_SECTIONS : ENTERPRISE_SECTIONS;
    }

    function computeMandatoryStats(data) {
      const sections = getSections();
      let total = 0;
      let filled = 0;
      const missingLabels = [];
      for (const sec of sections) {
        for (const f of sec.fields) {
          if (!f.mandatory) continue;
          total += 1;
          const field = getFieldByPath(data, f.path);
          if (field.value !== null && field.state !== 'missing') {
            filled += 1;
          } else {
            missingLabels.push(f.label);
          }
        }
      }
      return { total, filled, missingLabels };
    }

    function renderHeaderLabels() {
      const isClinical = state.useCase === 'clinical_consultation';
      brandIconEl.textContent = isClinical ? 'Rx' : 'EQ';
      brandTitleEl.textContent = isClinical ? 'Consult Scribe' : 'Quote Scribe';
      heroTitleEl.textContent = isClinical ? 'Consult Scribe' : 'Enterprise Quote Scribe';
      tabFormBtn.textContent = isClinical ? 'Consultation note' : 'Quotation sheet';
      resetBtnEl.textContent = isClinical ? '+ New consultation' : '+ New quote';
      roleLeftBtn.textContent = isClinical ? 'Clinician' : 'Customer';
      roleRightBtn.textContent = isClinical ? 'Patient' : 'Ops';
      state.role = roleLeftBtn.classList.contains('active') ? roleLeftBtn.textContent : roleRightBtn.textContent;
      composerInputEl.placeholder = 'Type as ' + state.role.toLowerCase() + '... (Enter to send, Shift+Enter for a new line)';

      const presetSelect = document.getElementById('presetSelect');
      presetSelect.innerHTML = '<option value="new">' + (isClinical ? 'New consultation' : 'New quote') + '</option>';
    }

    function renderSamples() {
      const list = SAMPLES[state.useCase];
      sampleCardsEl.innerHTML = '';
      list.forEach(item => {
        const card = document.createElement('div');
        card.className = 'sample-card';
        card.style.marginBottom = '8px';
        card.innerHTML =
          '<div class="sample-title">' + escapeHtml(item.title) + '</div>' +
          '<div class="sample-preview">' + escapeHtml(item.preview) + '</div>';
        card.addEventListener('click', () => submitText(item.preview));
        sampleCardsEl.appendChild(card);
      });
    }

    function renderChat() {
      chatMessagesEl.innerHTML = '';
      for (const msg of state.chatHistory) {
        const div = document.createElement('div');
        div.className = 'bubble ' + (msg.sender === 'assistant' ? 'assistant' : 'user');
        div.innerHTML =
          '<div class="bubble-meta">' + escapeHtml(msg.label) + '</div>' +
          escapeHtml(msg.text);
        chatMessagesEl.appendChild(div);
      }
      const scroller = document.getElementById('chatScroll');
      scroller.scrollTop = scroller.scrollHeight;
    }

    function renderFormTab() {
      const data = state.extractedData || createEmptyData();
      const stats = computeMandatoryStats(data);
      const pct = stats.total ? Math.round((stats.filled / stats.total) * 100) : 0;

      document.getElementById('stepCollect').classList.toggle('active', stats.filled < stats.total);
      document.getElementById('stepReview').classList.toggle('active', stats.filled === stats.total);

      let html = '';
      if (state.validationErrors) {
        html +=
          '<div class="error-banner"><strong>Rejected by Schema Contract:</strong><br>' +
          state.validationErrors.map(escapeHtml).join('<br>') +
          '</div>';
      }

      html +=
        '<div class="progress-row">' +
        '<span>' + stats.filled + '/' + stats.total + ' mandatory <span class="req-star">*</span> fields</span>' +
        '<div class="progress-track"><div class="progress-fill" style="width:' + pct + '%"></div></div>' +
        '</div>';

      if (stats.missingLabels.length > 0) {
        html +=
          '<div class="attention-box">' +
          '<div class="attention-title">NEEDS YOUR ATTENTION</div>' +
          '<div class="attention-text"><strong>' + stats.missingLabels.length + ' mandatory <span class="req-star">*</span> missing:</strong> ' +
          escapeHtml(stats.missingLabels.join(', ')) + '</div>' +
          '</div>';
      } else {
        html +=
          '<div class="attention-box all-good">' +
          '<div class="attention-title">READY FOR REVIEW</div>' +
          '<div class="attention-text">All mandatory <span class="req-star">*</span> fields are captured and verified.</div>' +
          '</div>';
      }

      formTabBodyEl.innerHTML = html;

      for (const sec of getSections()) {
        const titleEl = document.createElement('div');
        titleEl.className = 'section-title';
        titleEl.textContent = sec.title;
        formTabBodyEl.appendChild(titleEl);

        const grid = document.createElement('div');
        grid.className = 'field-grid' + (sec.cols === 2 ? ' two-col' : '');

        for (const f of sec.fields) {
          const field = getFieldByPath(data, f.path);
          const displayVal =
            field.value === null || field.value === undefined
              ? ''
              : Array.isArray(field.value)
                ? field.value.join(', ')
                : String(field.value);

          const card = document.createElement('div');
          card.className = 'field-card' + (state.selectedPath === f.path ? ' selected' : '');

          const spanText = field.sourceSpan
            ? 'Span [' + field.sourceSpan.start + '..' + field.sourceSpan.end + ']: "' + field.sourceSpan.text + '"'
            : field.state === 'inferred'
              ? 'Derived from context'
              : field.state === 'manual'
                ? 'Entered manually'
                : 'Not found in transcript';

          card.innerHTML =
            '<div class="field-head">' +
              '<span class="field-label">' + escapeHtml(f.label) + (f.mandatory ? ' <span class="req-star">*</span>' : '') + '</span>' +
              '<span class="state-badge state-' + field.state + '" title="Click to inspect span">' + escapeHtml(field.state) + '</span>' +
            '</div>' +
            '<div class="field-input-row">' +
              '<input type="text" value="' + escapeHtml(displayVal) + '" placeholder="' + escapeHtml(f.placeholder) + '" />' +
              '<button class="save-btn" type="button">Save</button>' +
            '</div>' +
            '<div class="span-link">' + escapeHtml(spanText) + '</div>';

          const inputEl = card.querySelector('input');
          const saveBtn = card.querySelector('.save-btn');
          const badgeEl = card.querySelector('.state-badge');

          saveBtn.addEventListener('click', () => {
            if (!state.extractedData) state.extractedData = createEmptyData();
            setManualFieldByPath(state.extractedData, f.path, inputEl.value);
            renderFormTab();
            renderTraceTab();
          });

          badgeEl.addEventListener('click', () => {
            state.selectedPath = f.path;
            state.selectedSpan = field.sourceSpan;
            switchTab('trace');
          });

          grid.appendChild(card);
        }
        formTabBodyEl.appendChild(grid);
      }

      if (state.useCase === 'clinical_consultation') {
        const medsTitle = document.createElement('div');
        medsTitle.className = 'section-title';
        medsTitle.textContent = 'MEDICATIONS';
        formTabBodyEl.appendChild(medsTitle);

        const meds = Array.isArray(data.medications) ? data.medications : [];
        if (!meds.length) {
          const emptyMed = document.createElement('div');
          emptyMed.style.fontSize = '12.5px';
          emptyMed.style.color = 'var(--muted)';
          emptyMed.textContent = 'Nothing recorded';
          formTabBodyEl.appendChild(emptyMed);
        } else {
          const medGrid = document.createElement('div');
          medGrid.className = 'field-grid';
          meds.forEach((m, idx) => {
            const card = document.createElement('div');
            card.className = 'field-card';
            card.innerHTML =
              '<div class="field-head">' +
                '<span class="field-label">Medication #' + (idx + 1) + '</span>' +
                '<span class="state-badge state-' + m.name.state + '">' + escapeHtml(m.name.state) + '</span>' +
              '</div>' +
              '<div style="font-size:13px;font-weight:700;">' + escapeHtml(m.name.value || '') + '</div>' +
              '<div style="font-size:12px;color:var(--muted);">' + escapeHtml((m.dosage.value || '') + ' · ' + (m.frequency.value || '')) + '</div>';
            medGrid.appendChild(card);
          });
          formTabBodyEl.appendChild(medGrid);
        }
      }
    }

    function renderTraceTab() {
      const fullText = state.transcriptParts.join('\\n');
      const s = state.validationSummary || { extracted: 0, inferred: 0, missing: 0 };

      let highlightedHtml = escapeHtml(fullText || 'No transcript submitted yet.');
      if (fullText && state.selectedSpan && typeof state.selectedSpan.start === 'number') {
        const sp = state.selectedSpan;
        highlightedHtml =
          escapeHtml(fullText.slice(0, sp.start)) +
          '<mark>' + escapeHtml(fullText.slice(sp.start, sp.end)) + '</mark>' +
          escapeHtml(fullText.slice(sp.end));
      }

      traceTabBodyEl.innerHTML =
        '<div class="summary-pills">' +
          '<span class="state-badge state-extracted" style="padding:5px 10px;">Extracted: ' + s.extracted + '</span>' +
          '<span class="state-badge state-inferred" style="padding:5px 10px;">Inferred: ' + s.inferred + '</span>' +
          '<span class="state-badge state-missing" style="padding:5px 10px;">Missing: ' + s.missing + '</span>' +
          '<button class="btn-danger" id="testMalformedBtn" type="button" style="margin-left:auto;">Test Malformed Rejection</button>' +
        '</div>' +
        '<div class="panel-box">' +
          '<h4>Source Span Traceability ' + (state.selectedPath ? '(' + escapeHtml(state.selectedPath) + ')' : '') + '</h4>' +
          '<div class="span-preview">' + highlightedHtml + '</div>' +
        '</div>' +
        '<div class="panel-box">' +
          '<h4>Validated JSON Contract</h4>' +
          '<pre class="json-pre">' + escapeHtml(JSON.stringify(state.validationErrors ? { ok: false, errors: state.validationErrors } : state.extractedData || {}, null, 2)) + '</pre>' +
        '</div>';

      document.getElementById('testMalformedBtn').addEventListener('click', () => runMalformedTest());
    }

    function switchTab(tab) {
      state.activeTab = tab;
      tabFormBtn.classList.toggle('active', tab === 'form');
      tabTraceBtn.classList.toggle('active', tab === 'trace');
      formTabBodyEl.style.display = tab === 'form' ? 'flex' : 'none';
      traceTabBodyEl.style.display = tab === 'trace' ? 'flex' : 'none';
      if (tab === 'trace') renderTraceTab();
    }

    async function runMalformedTest() {
      const text = state.transcriptParts.join('\\n') || SAMPLES[state.useCase][0].preview;
      const res = await fetch('/api/extract', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ useCase: state.useCase, inputText: text, simulateMalformedOutput: true })
      });
      const data = await res.json();
      state.validationErrors = data.errors || [data.error || 'Malformed JSON rejected'];
      renderFormTab();
      renderTraceTab();
    }

    async function submitText(rawText) {
      const text = rawText.trim();
      if (!text) return;
      state.transcriptParts.push(text);
      state.chatHistory.push({ sender: 'user', label: state.role, text });
      composerInputEl.value = '';
      renderChat();

      const combined = state.transcriptParts.join('\\n');
      const res = await fetch('/api/extract', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ useCase: state.useCase, inputText: combined, simulateMalformedOutput: false })
      });
      const data = await res.json();

      if (!data.ok) {
        state.validationErrors = data.errors || [data.error || 'Validation failed'];
        state.chatHistory.push({
          sender: 'assistant',
          label: 'Understanding Layer (Rejected)',
          text: 'Malformed output rejected: ' + state.validationErrors.join('; ')
        });
      } else {
        state.validationErrors = null;
        state.extractedData = data.data;
        state.validationSummary = data.validationSummary;
        const stats = computeMandatoryStats(data.data);
        const reply =
          stats.missingLabels.length > 0
            ? 'Understood! Captured ' + data.validationSummary.extracted + ' extracted and ' + data.validationSummary.inferred + ' inferred fields. Still missing ' + stats.missingLabels.length + ' mandatory items: ' + stats.missingLabels.join(', ') + '. Please provide them.'
            : 'All ' + stats.total + ' mandatory fields are captured and validated. You can inspect spans in "How it was understood".';
        state.chatHistory.push({ sender: 'assistant', label: 'Scribe', text: reply });
      }

      renderChat();
      renderFormTab();
      if (state.activeTab === 'trace') renderTraceTab();
    }

    function resetSession() {
      state.transcriptParts = [];
      state.chatHistory = [];
      state.extractedData = null;
      state.validationSummary = null;
      state.validationErrors = null;
      state.selectedSpan = null;
      state.selectedPath = null;
      renderHeaderLabels();
      renderSamples();
      renderChat();
      renderFormTab();
      renderTraceTab();
    }

    document.querySelectorAll('.seg-btn').forEach(btn => {
      btn.addEventListener('click', () => {
        document.querySelectorAll('.seg-btn').forEach(b => b.classList.remove('active'));
        btn.classList.add('active');
        state.useCase = btn.dataset.usecase;
        resetSession();
      });
    });

    [roleLeftBtn, roleRightBtn].forEach(btn => {
      btn.addEventListener('click', () => {
        roleLeftBtn.classList.remove('active');
        roleRightBtn.classList.remove('active');
        btn.classList.add('active');
        state.role = btn.textContent;
        composerInputEl.placeholder = 'Type as ' + state.role.toLowerCase() + '... (Enter to send, Shift+Enter for a new line)';
      });
    });

    tabFormBtn.addEventListener('click', () => switchTab('form'));
    tabTraceBtn.addEventListener('click', () => switchTab('trace'));
    resetBtnEl.addEventListener('click', resetSession);
    document.getElementById('sendBtn').addEventListener('click', () => submitText(composerInputEl.value));
    composerInputEl.addEventListener('keydown', e => {
      if (e.key === 'Enter' && !e.shiftKey) {
        e.preventDefault();
        submitText(composerInputEl.value);
      }
    });

    // Browser Voice Dictation
    let recognition = null;
    micBtn.addEventListener('click', () => {
      const SpeechRec = window.SpeechRecognition || window.webkitSpeechRecognition;
      if (!SpeechRec) {
        alert('Browser SpeechRecognition is unavailable here. Use Chrome or type/paste text.');
        return;
      }
      if (recognition) {
        recognition.stop();
        recognition = null;
        micBtn.classList.remove('recording');
        micBtn.textContent = 'Mic';
        return;
      }
      recognition = new SpeechRec();
      recognition.lang = 'en-IN';
      recognition.continuous = true;
      recognition.interimResults = false;
      recognition.onresult = event => {
        const last = event.results[event.results.length - 1][0].transcript;
        composerInputEl.value = (composerInputEl.value + ' ' + last).trim();
      };
      recognition.onend = () => {
        micBtn.classList.remove('recording');
        micBtn.textContent = 'Mic';
        recognition = null;
      };
      recognition.start();
      micBtn.classList.add('recording');
      micBtn.textContent = 'Stop';
    });

    resetSession();
  </script>
</body>
</html>`
}
