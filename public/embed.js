/*
 * Reserva website widget. Add before </body>:
 *   <script src="https://YOUR-SERVER/embed.js" data-business="smile-studio"></script>
 * Optional: data-label="Book a visit"  data-accent="#0f766e"  data-position="left"
 */
(function () {
  var script = document.currentScript;
  if (!script) return;
  var business = script.getAttribute('data-business');
  if (!business) { console.error('[reserva] data-business is missing'); return; }
  var base = new URL(script.src).origin;
  var label = script.getAttribute('data-label') || 'Book now';
  var left = script.getAttribute('data-position') === 'left';
  var storeKey = 'reserva:widget:' + business;
  var conversation = localStorage.getItem(storeKey);
  if (!conversation) {
    conversation = (window.crypto && crypto.randomUUID) ? crypto.randomUUID() : String(Math.random()).slice(2) + Date.now();
    localStorage.setItem(storeKey, conversation);
  }

  var host = document.createElement('div');
  host.style.cssText = 'position:fixed;bottom:20px;' + (left ? 'left' : 'right') + ':20px;z-index:2147483000;';
  document.body.appendChild(host);
  var root = host.attachShadow({ mode: 'open' });

  root.innerHTML =
    '<style>' +
    ':host{all:initial;font-family:ui-sans-serif,system-ui,-apple-system,"Segoe UI",Roboto,sans-serif}' +
    '.launch{display:flex;align-items:center;gap:8px;border:0;border-radius:999px;padding:12px 18px;background:var(--a);color:#fff;font:600 15px inherit;cursor:pointer;box-shadow:0 6px 20px rgba(0,0,0,.18)}' +
    '.panel{display:none;flex-direction:column;width:min(370px,calc(100vw - 32px));height:min(560px,calc(100vh - 110px));background:#fff;border-radius:16px;box-shadow:0 12px 40px rgba(0,0,0,.22);overflow:hidden;margin-bottom:12px}' +
    '.open .panel{display:flex}' +
    '.head{background:var(--a);color:#fff;padding:14px 16px;display:flex;align-items:center;justify-content:space-between}' +
    '.head b{font-size:15px}.head small{display:block;opacity:.85;font-size:12px}' +
    '.x{background:none;border:0;color:#fff;font-size:22px;cursor:pointer;line-height:1}' +
    '.log{flex:1;overflow:auto;padding:14px;display:flex;flex-direction:column;gap:8px;background:#fafaf8}' +
    '.m{max-width:82%;padding:9px 12px;border-radius:14px;font-size:14px;line-height:1.45;white-space:pre-wrap;word-wrap:break-word}' +
    '.u{align-self:flex-end;background:var(--a);color:#fff;border-bottom-right-radius:4px}' +
    '.b{align-self:flex-start;background:#fff;border:1px solid #e6e3dc;color:#1c1b19;border-bottom-left-radius:4px}' +
    '.t{align-self:flex-start;font-size:12px;color:#888}' +
    'form{display:flex;gap:8px;padding:10px;border-top:1px solid #eee}' +
    'input{flex:1;border:1px solid #ddd;border-radius:10px;padding:10px 12px;font:14px inherit;outline:none}' +
    'input:focus{border-color:var(--a)}' +
    'form button{border:0;border-radius:10px;background:var(--a);color:#fff;padding:0 14px;font:600 14px inherit;cursor:pointer}' +
    '</style>' +
    '<div class="wrap"><div class="panel"><div class="head"><div><b class="title">…</b><small class="sub"></small></div><button class="x" aria-label="Close">×</button></div>' +
    '<div class="log"></div><form><input placeholder="Type a message…" maxlength="1200"><button>Send</button></form></div>' +
    '<button class="launch"><span>💬</span><span class="lbl"></span></button></div>';

  var wrap = root.querySelector('.wrap');
  var log = root.querySelector('.log');
  var input = root.querySelector('input');
  root.querySelector('.lbl').textContent = label;
  wrap.style.setProperty('--a', script.getAttribute('data-accent') || '#4f46e5');
  wrap.style.display = 'flex';
  wrap.style.flexDirection = 'column';
  wrap.style.alignItems = left ? 'flex-start' : 'flex-end';

  var greeted = false;
  var profile = null;

  function add(cls, text) {
    var d = document.createElement('div');
    d.className = 'm ' + cls;
    d.textContent = text;
    log.appendChild(d);
    log.scrollTop = log.scrollHeight;
    return d;
  }

  fetch(base + '/api/' + encodeURIComponent(business) + '/profile').then(function (r) { return r.json(); }).then(function (p) {
    profile = p;
    root.querySelector('.title').textContent = p.assistant_name + ' · ' + p.name;
    root.querySelector('.sub').textContent = 'Usually replies in a few seconds';
    if (!script.getAttribute('data-accent') && p.accent) wrap.style.setProperty('--a', p.accent);
  }).catch(function () {});

  function toggle() {
    wrap.classList.toggle('open');
    if (wrap.classList.contains('open')) {
      if (!greeted) {
        greeted = true;
        add('b', 'Hi! ' + (profile ? "I'm " + profile.assistant_name + '. ' : '') + 'How can I help you today?');
      }
      input.focus();
    }
  }
  root.querySelector('.launch').onclick = toggle;
  root.querySelector('.x').onclick = toggle;

  root.querySelector('form').onsubmit = function (e) {
    e.preventDefault();
    var text = input.value.trim();
    if (!text) return;
    input.value = '';
    add('u', text);
    var typing = document.createElement('div');
    typing.className = 't';
    typing.textContent = 'typing…';
    log.appendChild(typing);
    fetch(base + '/api/' + encodeURIComponent(business) + '/messages', {
      method: 'POST',
      headers: { 'content-type': 'application/json' },
      body: JSON.stringify({ conversation_id: conversation, text: text })
    }).then(function (r) { return r.json(); }).then(function (d) {
      typing.remove();
      add('b', d.reply || 'Sorry, something went wrong. Please try again.');
    }).catch(function () {
      typing.remove();
      add('b', 'Connection problem. Please try again.');
    });
  };
})();
