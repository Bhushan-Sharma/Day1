export function renderWebUi(options: { provider: string; clinicalSample: string; enterpriseSample: string }): string {
  const { provider, clinicalSample, enterpriseSample } = options
  const safeClinical = JSON.stringify(clinicalSample)
  const safeEnterprise = JSON.stringify(enterpriseSample)

  return `<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>Day 2: Understanding Layer - Typed Traceable JSON</title>
  <style>
    :root {
      --bg: #0f172a;
      --panel: #1e293b;
      --border: #334155;
      --text: #f8fafc;
      --muted: #94a3b8;
      --accent: #38bdf8;
      --green: #34d399;
      --amber: #fbbf24;
      --red: #f87171;
    }
    * { box-sizing: border-box; }
    body {
      margin: 0;
      font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
      background: var(--bg);
      color: var(--text);
      min-height: 100vh;
      display: flex;
      flex-direction: column;
    }
    header {
      padding: 14px 20px;
      border-bottom: 1px solid var(--border);
      background: #0b1220;
      display: flex;
      justify-content: space-between;
      align-items: center;
      flex-wrap: wrap;
      gap: 10px;
    }
    header h1 { margin: 0; font-size: 16px; }
    .badge {
      font-size: 12px;
      padding: 4px 10px;
      border-radius: 999px;
      background: rgba(56, 189, 248, 0.15);
      color: var(--accent);
      border: 1px solid rgba(56, 189, 248, 0.35);
    }
    .grid {
      flex: 1;
      display: grid;
      grid-template-columns: 1fr 1.25fr;
      min-height: 0;
    }
    .left, .right {
      padding: 16px;
      display: flex;
      flex-direction: column;
      gap: 12px;
      min-height: 0;
      overflow-y: auto;
    }
    .left { border-right: 1px solid var(--border); }
    .toolbar {
      display: flex;
      gap: 8px;
      flex-wrap: wrap;
      align-items: center;
    }
    select, button {
      padding: 8px 12px;
      border-radius: 8px;
      font-size: 13px;
      cursor: pointer;
    }
    select {
      background: var(--panel);
      color: var(--text);
      border: 1px solid var(--border);
    }
    button {
      border: none;
      background: var(--accent);
      color: #082f49;
      font-weight: 600;
    }
    button.secondary {
      background: var(--panel);
      color: var(--text);
      border: 1px solid var(--border);
    }
    button.danger {
      background: rgba(248, 113, 113, 0.15);
      color: var(--red);
      border: 1px solid rgba(248, 113, 113, 0.4);
    }
    textarea {
      width: 100%;
      min-height: 150px;
      padding: 12px;
      border-radius: 8px;
      border: 1px solid var(--border);
      background: var(--panel);
      color: var(--text);
      font-size: 14px;
      line-height: 1.5;
      resize: vertical;
    }
    .box {
      background: #0b1220;
      border: 1px solid var(--border);
      border-radius: 8px;
      padding: 12px;
    }
    .box h3 {
      margin: 0 0 8px 0;
      font-size: 12px;
      text-transform: uppercase;
      letter-spacing: 0.05em;
      color: var(--muted);
    }
    .span-preview {
      font-size: 13px;
      line-height: 1.6;
      white-space: pre-wrap;
    }
    mark {
      background: rgba(251, 191, 36, 0.35);
      color: #fef08a;
      padding: 1px 3px;
      border-radius: 4px;
    }
    .summary {
      display: flex;
      gap: 10px;
      flex-wrap: wrap;
    }
    .pill {
      font-size: 12px;
      padding: 4px 10px;
      border-radius: 999px;
      font-weight: 600;
    }
    .state-extracted { background: rgba(52, 211, 153, 0.15); color: var(--green); border: 1px solid rgba(52, 211, 153, 0.35); }
    .state-inferred { background: rgba(251, 191, 36, 0.15); color: var(--amber); border: 1px solid rgba(251, 191, 36, 0.35); }
    .state-missing { background: rgba(148, 163, 184, 0.15); color: var(--muted); border: 1px solid rgba(148, 163, 184, 0.3); }
    table {
      width: 100%;
      border-collapse: collapse;
      font-size: 13px;
    }
    th, td {
      text-align: left;
      padding: 8px;
      border-bottom: 1px solid var(--border);
      vertical-align: top;
    }
    tr.clickable:hover { background: rgba(56, 189, 248, 0.08); cursor: pointer; }
    pre {
      margin: 0;
      white-space: pre-wrap;
      word-break: break-word;
      font-size: 12px;
      color: var(--green);
      max-height: 280px;
      overflow-y: auto;
    }
    .error-box {
      background: rgba(248, 113, 113, 0.1);
      border: 1px solid rgba(248, 113, 113, 0.4);
      color: var(--red);
      padding: 12px;
      border-radius: 8px;
      font-size: 13px;
    }
    @media (max-width: 960px) {
      .grid { grid-template-columns: 1fr; }
      .left { border-right: none; border-bottom: 1px solid var(--border); }
    }
  </style>
</head>
<body>
  <header>
    <h1>Day 2: Understanding Layer (Typed, Validated, Traceable JSON)</h1>
    <span class="badge">Provider: ${provider}</span>
  </header>

  <div class="grid">
    <section class="left">
      <div class="toolbar">
        <select id="useCase">
          <option value="clinical_consultation">Use Case 1: Clinical Consultation (Healthcare)</option>
          <option value="enterprise_quote">Use Case 2: Enterprise Quote Email (Logistics)</option>
        </select>
        <button class="secondary" id="loadSampleBtn" type="button">Load Sample</button>
        <button class="secondary" id="micBtn" type="button">Voice Dictation</button>
      </div>

      <textarea id="inputText" placeholder="Paste speech transcript or email text here..."></textarea>

      <div class="toolbar">
        <button id="extractBtn" type="button">Extract & Validate JSON</button>
        <button class="danger" id="malformedBtn" type="button">Test Malformed Output Rejection</button>
      </div>

      <div class="box">
        <h3>Source Span Traceability Preview (click any row on the right to highlight)</h3>
        <div class="span-preview" id="spanPreview"></div>
      </div>
    </section>

    <section class="right">
      <div id="statusArea"></div>
      <div class="box">
        <h3>Extracted Fields (Extracted / Inferred / Missing + Source Span)</h3>
        <div id="fieldsTableWrap"><span style="color:var(--muted);font-size:13px;">Run extraction to inspect fields.</span></div>
      </div>
      <div class="box">
        <h3>Validated JSON Contract</h3>
        <pre id="jsonOut">{}</pre>
      </div>
    </section>
  </div>

  <script>
    const SAMPLES = {
      clinical_consultation: ${safeClinical},
      enterprise_quote: ${safeEnterprise}
    };

    const useCaseEl = document.getElementById('useCase');
    const inputTextEl = document.getElementById('inputText');
    const spanPreviewEl = document.getElementById('spanPreview');
    const statusAreaEl = document.getElementById('statusArea');
    const fieldsTableWrapEl = document.getElementById('fieldsTableWrap');
    const jsonOutEl = document.getElementById('jsonOut');
    const micBtn = document.getElementById('micBtn');

    function escapeHtml(str) {
      return str.replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;');
    }

    function renderHighlight(span) {
      const text = inputTextEl.value;
      if (!span || typeof span.start !== 'number' || typeof span.end !== 'number') {
        spanPreviewEl.textContent = text;
        return;
      }
      const before = escapeHtml(text.slice(0, span.start));
      const mid = escapeHtml(text.slice(span.start, span.end));
      const after = escapeHtml(text.slice(span.end));
      spanPreviewEl.innerHTML = before + '<mark>' + mid + '</mark>' + after;
    }

    function flattenFields(data, prefix = '') {
      const rows = [];
      for (const [key, val] of Object.entries(data)) {
        const path = prefix ? prefix + '.' + key : key;
        if (val && typeof val === 'object' && 'state' in val && 'value' in val) {
          rows.push({ path, field: val });
        } else if (Array.isArray(val)) {
          val.forEach((item, idx) => {
            rows.push(...flattenFields(item, path + '[' + idx + ']'));
          });
        } else if (val && typeof val === 'object') {
          rows.push(...flattenFields(val, path));
        }
      }
      return rows;
    }

    function renderTable(data) {
      const rows = flattenFields(data);
      const table = document.createElement('table');
      table.innerHTML = '<thead><tr><th>Field</th><th>Value</th><th>State</th><th>Source Span</th></tr></thead>';
      const tbody = document.createElement('tbody');

      for (const row of rows) {
        const tr = document.createElement('tr');
        if (row.field.sourceSpan) tr.className = 'clickable';
        const spanLabel = row.field.sourceSpan
          ? '[' + row.field.sourceSpan.start + '..' + row.field.sourceSpan.end + '] "' + row.field.sourceSpan.text + '"'
          : '-';
        const valueLabel = row.field.value === null ? 'null' : JSON.stringify(row.field.value);
        tr.innerHTML =
          '<td><code>' + escapeHtml(row.path) + '</code></td>' +
          '<td>' + escapeHtml(valueLabel) + '</td>' +
          '<td><span class="pill state-' + row.field.state + '">' + row.field.state.toUpperCase() + '</span></td>' +
          '<td style="color:var(--muted);font-size:12px;">' + escapeHtml(spanLabel) + '</td>';
        tr.addEventListener('click', () => renderHighlight(row.field.sourceSpan));
        tbody.appendChild(tr);
      }
      table.appendChild(tbody);
      fieldsTableWrapEl.innerHTML = '';
      fieldsTableWrapEl.appendChild(table);
    }

    async function runExtract(simulateMalformedOutput) {
      renderHighlight(null);
      const res = await fetch('/api/extract', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          useCase: useCaseEl.value,
          inputText: inputTextEl.value,
          simulateMalformedOutput
        })
      });
      const data = await res.json();
      jsonOutEl.textContent = JSON.stringify(data, null, 2);

      if (!data.ok) {
        statusAreaEl.innerHTML =
          '<div class="error-box"><strong>Rejected (Schema Validation Failed):</strong><br>' +
          (data.errors || [data.error]).map(escapeHtml).join('<br>') +
          '</div>';
        fieldsTableWrapEl.innerHTML = '<span style="color:var(--red);font-size:13px;">Rejected before downstream use.</span>';
        return;
      }

      const s = data.validationSummary;
      statusAreaEl.innerHTML =
        '<div class="summary">' +
        '<span class="pill state-extracted">Extracted: ' + s.extracted + '</span>' +
        '<span class="pill state-inferred">Inferred: ' + s.inferred + '</span>' +
        '<span class="pill state-missing">Missing: ' + s.missing + '</span>' +
        '</div>';
      renderTable(data.data);
    }

    document.getElementById('loadSampleBtn').addEventListener('click', () => {
      inputTextEl.value = SAMPLES[useCaseEl.value];
      renderHighlight(null);
    });
    useCaseEl.addEventListener('change', () => {
      inputTextEl.value = SAMPLES[useCaseEl.value];
      renderHighlight(null);
    });
    document.getElementById('extractBtn').addEventListener('click', () => runExtract(false));
    document.getElementById('malformedBtn').addEventListener('click', () => runExtract(true));

    // Optional browser voice dictation
    let recognition = null;
    micBtn.addEventListener('click', () => {
      const SpeechRec = window.SpeechRecognition || window.webkitSpeechRecognition;
      if (!SpeechRec) {
        alert('Browser SpeechRecognition is unavailable here. Paste text directly or use Chrome.');
        return;
      }
      if (recognition) {
        recognition.stop();
        recognition = null;
        micBtn.textContent = 'Voice Dictation';
        return;
      }
      recognition = new SpeechRec();
      recognition.lang = 'en-IN';
      recognition.continuous = true;
      recognition.interimResults = false;
      recognition.onresult = (event) => {
        const last = event.results[event.results.length - 1][0].transcript;
        inputTextEl.value = (inputTextEl.value + ' ' + last).trim();
        renderHighlight(null);
      };
      recognition.onend = () => {
        micBtn.textContent = 'Voice Dictation';
        recognition = null;
      };
      recognition.start();
      micBtn.textContent = 'Stop Mic';
    });

    inputTextEl.value = SAMPLES.clinical_consultation;
    renderHighlight(null);
  </script>
</body>
</html>`
}
