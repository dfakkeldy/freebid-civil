// Frame restrictions must also be sent in the response header.
const pagePolicy = "default-src 'none'; script-src 'self'; script-src-attr 'none'; " +
  "style-src 'self'; object-src 'none'; base-uri 'none'; connect-src 'self'; form-action 'self'";
export const policy = pagePolicy + "; frame-ancestors 'none'";

export const page = `<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta http-equiv="Content-Security-Policy" content="${pagePolicy}">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>Review room</title>
  <link rel="stylesheet" href="/room.css">
  <script defer src="/room.js"></script>
</head>
<body>
  <main>
    <header>FreeBid Civil</header>
    <h1>Review room</h1>
    <p id="status" role="status">Loading records…</p>
    <div id="records"></div>
  </main>
</body>
</html>`;

// Served at one authenticated URL. Only constants go into this program.
// Record text is assigned to text nodes and form values, never parsed as markup.
export const script = `'use strict';
const options = { mode: 'same-origin', redirect: 'error', cache: 'no-store' };

function showRecord(id, value, editable) {
  const row = document.createElement('section');
  const title = document.createElement('h2');
  title.textContent = id;
  row.append(title);
  if (editable) {
    const input = document.createElement('textarea');
    input.setAttribute('aria-label', 'Draft ' + id);
    input.value = value;
    const save = document.createElement('button');
    save.type = 'button';
    save.textContent = 'Save draft';
    const status = document.createElement('span');
    status.setAttribute('role', 'status');
    input.oninput = () => { status.textContent = 'Draft not saved'; };
    save.onclick = async () => {
      input.readOnly = save.disabled = true;
      status.textContent = 'Saving…';
      try {
        const response = await fetch('/api/drafts/' + encodeURIComponent(id), {
          ...options, method: 'PUT', headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ value: input.value }),
        });
        if (!response.ok || (await response.json()).saved !== true) throw new Error();
        status.textContent = 'Draft saved';
      } catch {
        status.textContent = 'Draft not saved';
      } finally {
        input.readOnly = save.disabled = false;
      }
    };
    row.append(input, save, status);
  } else {
    const paragraph = document.createElement('p');
    paragraph.textContent = value;
    row.append(paragraph);
  }
  document.getElementById('records').append(row);
}

async function loadRoom() {
  const status = document.getElementById('status');
  try {
    const meta = document.querySelector('meta[http-equiv="Content-Security-Policy"]');
    if (meta?.content !== ${JSON.stringify(pagePolicy)}) throw new Error();
    const response = await fetch('/api/records', options);
    if (!response.ok || response.headers.get('Content-Security-Policy') !== ${JSON.stringify(policy)}) {
      throw new Error();
    }
    const { records, drafts } = await response.json();
    for (const [id, value] of Object.entries(records)) showRecord(id, value, drafts.includes(id));
    status.textContent = drafts.length ? 'Only drafts can be changed.' : 'No editable drafts.';
  } catch {
    status.textContent = 'Room unavailable. Changes are not saved.';
  }
}
loadRoom();`;

// Served by this room only, under the same membership check as the document.
export const styles = `
* { box-sizing:border-box }
body { margin:0; background:#e1e9e8; color:#123443; font:16px/1.55 -apple-system,BlinkMacSystemFont,Arial,sans-serif }
main { max-width:760px; margin:32px auto; padding:36px clamp(20px,6vw,58px) 48px; background:white }
header { border-top:5px solid #006756; padding-top:15px; color:#006756; letter-spacing:.07em; font:bold 14px Menlo,monospace; text-transform:uppercase }
h1 { margin:34px 0 8px; font:700 clamp(38px,6vw,52px)/1.1 Georgia,serif; letter-spacing:-.035em }
h2 { margin:0 0 10px; font-size:18px; overflow-wrap:anywhere }
p { margin:0; white-space:pre-wrap; overflow-wrap:anywhere }
#status { color:#46616b; margin-bottom:26px }
section { padding:21px 0; border-top:1px solid #bccfcf }
textarea { display:block; width:100%; min-height:7em; padding:12px; margin-bottom:12px; font:inherit; color:inherit; background:#f7faf9; border:1px solid #718b92; border-radius:5px; resize:vertical }
button { font-family:inherit; font-size:16px; font-weight:600; background:#006756; color:white; border:0; border-radius:5px; min-height:46px; padding:10px 19px; cursor:pointer }
button:hover { background:#064e44 }
button:disabled { cursor:progress; background:#46616b }
span[role=status] { display:inline-block; margin:10px 0 0 12px; font-size:14px }
:focus-visible { outline:3px solid #b64f10; outline-offset:4px }
@media(max-width:760px) { main { margin:0; min-height:100vh; padding-top:22px } }
`;
