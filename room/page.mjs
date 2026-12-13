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
    <div id="parts"></div>
    <div id="records"></div>
  </main>
</body>
</html>`;

// Served at one authenticated URL. Only constants go into this program.
// Record text is assigned to text nodes and form values, never parsed as markup.
// 'Saved' is only ever said after the store's own answer.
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

function make(tag, text, className) {
  const element = document.createElement(tag);
  if (text !== undefined) element.textContent = text;
  if (className) element.className = className;
  return element;
}

// Words from the store, kept apart from the text around them. A right-to-left
// mark inside them can't reorder anything outside.
function quoted(text, className) {
  const paragraph = make('p', undefined, className);
  paragraph.append(make('bdi', text));
  return paragraph;
}

function statusLine() {
  const status = make('p', '', 'state');
  status.setAttribute('role', 'status');
  return status;
}

function makeButton(text, className) {
  const button = make('button', text, className);
  button.type = 'button';
  return button;
}

const who = save => save.mine ? 'You' : 'Another reviewer';
function when(saved) {
  const time = new Date(saved);
  return Number.isNaN(time.getTime()) ? saved :
    time.toLocaleString('en-CA', { dateStyle: 'medium', timeStyle: 'short' });
}

// Words not yet in the store, by place. They outlive any redraw of a part.
const typed = new Map();
// One key for each thing to save. It is used again only to retry that exact thing.
const keys = new Map();
// Saves still waiting for the store. A part is not redrawn until they are done.
const waiting = new Set();

function send(place, path, content) {
  const answer = sendOnce(place, path, content);
  waiting.add(answer);
  return answer.finally(() => waiting.delete(answer));
}

async function sendOnce(place, path, content) {
  const exact = JSON.stringify([path, content]);
  if (keys.get(place)?.exact !== exact) keys.set(place, { exact, key: crypto.randomUUID() });
  try {
    const response = await fetch(path, {
      ...options, method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ ...content, save_key: keys.get(place).key }),
    });
    const answer = await response.json();
    if (response.ok && answer.saved === true) {
      keys.delete(place);
      typed.delete(place);
      return answer;
    }
    // The store looked and said no, so nothing is saved under this key.
    if (response.status === 409) keys.delete(place);
    return {
      why: response.status === 409 ? answer.error :
        response.status === 403 ? 'Not saved. Your sign-in may have run out.' :
        response.status === 404 ? 'Not saved. This is no longer here.' : 'Not saved. Please try again.',
      moved: response.status === 409 || response.status === 404,
    };
  } catch {
    return { why: 'Not saved. Please try again.' };
  }
}

function showComment(comment, words) {
  const item = make('div', undefined, 'comment');
  item.append(make('p', who(comment) + ', ' + when(comment.created_at) + ', on version ' + comment.version, 'by'));
  item.append(quoted(comment.text, 'words'));
  if (words !== undefined && comment.row_words !== words) {
    item.append(make('p', 'The row said then:', 'by'), quoted(comment.row_words, 'then'));
  }
  return item;
}

function commentBox(view, row, list) {
  const place = view.part.id + '/' + (row ? row.id : '');
  const name = 'Comment on ' + (row ? row.label : view.part.name);
  const box = make('div', undefined, 'write');
  const input = make('textarea');
  input.setAttribute('aria-label', name);
  input.value = typed.get(place) ?? '';
  const button = makeButton('Save comment');
  const status = statusLine();
  const look = makeButton('Show this part as it is now', 'quiet');
  look.hidden = true;
  look.onclick = () => view.redraw();
  if (input.value) status.textContent = 'Not saved yet.';
  view.places.add(place);
  input.oninput = () => {
    if (input.value) typed.set(place, input.value);
    else typed.delete(place);
    status.textContent = input.value ? 'Not saved yet.' : '';
  };
  button.onclick = async () => {
    const text = input.value;
    const length = [...text].length;
    if (!text.trim()) {
      status.textContent = 'Not saved. Write something first.';
      return;
    }
    if (length > 4000) {
      status.textContent = 'Not saved. The limit is 4,000 characters and this has ' + length.toLocaleString('en-CA') + '.';
      return;
    }
    input.readOnly = button.disabled = true;
    status.textContent = 'Saving…';
    const answer = await send(place, '/api/parts/' + view.part.id + '/comments',
      { version: view.part.version, row_id: row ? row.id : null, text });
    if (answer.comment) {
      input.value = '';
      list.append(showComment(answer.comment, row?.text));
      status.textContent = 'Comment saved.';
    } else {
      status.textContent = answer.why + ' Your words are still here.';
    }
    look.hidden = !answer.moved;
    input.readOnly = button.disabled = false;
  };
  box.append(input, button, status, look);
  return box;
}

function markArea(view) {
  const { part } = view;
  const area = make('div', undefined, 'mark');
  const line = make('p');
  const button = makeButton('');
  const status = statusLine();
  const look = makeButton('Show this part as it is now', 'quiet');
  look.hidden = true;
  look.onclick = () => view.redraw();
  const history = make('details');
  const acts = make('div');
  history.append(make('summary', 'Who said what, and when'), acts);
  function show() {
    button.textContent = part.you_marked ? 'Take it back' : 'Looks right';
    button.className = part.you_marked ? 'quiet' : '';
    line.textContent = part.you_marked ? 'You said this looks right.' :
      part.changed_since_you_marked ? 'This part has changed since you said it looks right.' : '';
    line.hidden = !line.textContent;
    view.note(part);
    history.hidden = !part.marks.length;
    acts.replaceChildren(...part.marks.map(mark => make('p', who(mark) +
      (mark.action === 'looks_right' ? ' said version ' + mark.version + ' looks right, ' :
        ' took back the mark on version ' + mark.version + ', ') + when(mark.created_at), 'by')));
  }
  button.onclick = async () => {
    button.disabled = true;
    status.textContent = 'Saving…';
    const answer = await send(part.id + '/mark/', '/api/parts/' + part.id +
      (part.you_marked ? '/take-back' : '/looks-right'), { version: part.version });
    if (answer.mark) {
      part.marks.push(answer.mark);
      part.you_marked = answer.mark.action === 'looks_right';
      part.changed_since_you_marked = false;
      status.textContent = part.you_marked ? 'Saved. Thank you.' : 'Saved. Your mark is taken back.';
      show();
    } else {
      status.textContent = answer.why;
    }
    look.hidden = !answer.moved;
    button.disabled = false;
  };
  show();
  area.append(line, button, status, look, history);
  return area;
}

function drawPart(view, body) {
  const { part } = view;
  const on = id => part.comments.filter(comment => comment.row_id === id);
  body.append(make('p', 'Version ' + part.version, 'by'), markArea(view));
  for (const row of part.rows) {
    const item = make('div', undefined, 'row');
    const list = make('div');
    list.append(...on(row.id).map(comment => showComment(comment, row.text)));
    const write = make('details');
    write.append(make('summary', 'Comment on ' + row.label), commentBox(view, row, list));
    if (typed.has(part.id + '/' + row.id)) write.setAttribute('open', '');
    item.append(make('h3', row.label), quoted(row.text, 'words'), list, write);
    body.append(item);
  }
  for (const id of new Set(part.comments.filter(comment => comment.row_removed).map(comment => comment.row_id))) {
    const item = make('div', undefined, 'row');
    const [first, ...more] = on(id);
    item.append(make('h3', 'Row removed'), make('p', 'It said:', 'by'), quoted(first.row_words, 'then'),
      showComment(first), ...more.map(comment => showComment(comment, first.row_words)));
    body.append(item);
  }
  const whole = make('div', undefined, 'row');
  const list = make('div');
  list.append(...on(null).map(comment => showComment(comment)));
  whole.append(make('h3', 'The whole part'), list, commentBox(view, null, list));
  body.append(whole);
}

// Words typed for a row that is gone, or for a part we are working on again.
function leftOver(view) {
  for (const [place, text] of typed) {
    if (!place.startsWith(view.part.id + '/') || view.places.has(place)) continue;
    const item = make('div', undefined, 'row');
    const input = make('textarea');
    input.setAttribute('aria-label', 'Your words, not saved');
    input.value = text;
    input.readOnly = true;
    item.append(make('p', 'Not saved. What you wrote about is no longer here, so copy your words if you need them.', 'by'), input);
    view.section.append(item);
  }
}

function showPart(listed, section) {
  section.replaceChildren();
  const title = make('h2');
  const view = { part: listed, section, places: new Set() };
  if (listed.state !== 'ready') {
    section.className = 'working';
    title.textContent = listed.name;
    section.append(title, make('p', listed.status_text));
    leftOver(view);
    return view;
  }
  section.className = 'part';
  const button = makeButton(listed.name, 'open');
  const note = make('p', '', 'note');
  const body = make('div');
  body.id = 'part-' + listed.id;
  body.hidden = true;
  button.setAttribute('aria-controls', body.id);
  button.setAttribute('aria-expanded', 'false');
  view.note = part => {
    note.textContent = part.changed_since_you_marked ? part.mark_notice :
      part.you_marked ? 'you said it looks right' : 'ready to look at';
  };
  view.note(listed);
  view.redraw = async () => {
    await Promise.all(waiting);
    const response = await fetch('/api/parts/' + listed.id, options).catch(() => null);
    const part = response?.ok ? await response.json().catch(() => null) : null;
    if (!part) {
      body.replaceChildren(make('p', 'This part could not be opened. Please try again.'));
      if (typed.size) body.append(make('p', 'Your words are not saved, but the page still has them.'));
      return;
    }
    const fresh = showPart(part, section);
    if (part.state === 'ready') fresh.open(part);
  };
  view.open = part => {
    view.part = part;
    body.replaceChildren();
    drawPart(view, body);
    leftOver(view);
    body.hidden = false;
    button.setAttribute('aria-expanded', 'true');
    button.focus();
  };
  button.onclick = async () => {
    if (!body.hidden) {
      body.hidden = true;
      button.setAttribute('aria-expanded', 'false');
    } else if (view.part.rows) {
      body.hidden = false;
      button.setAttribute('aria-expanded', 'true');
    } else {
      body.hidden = false;
      body.replaceChildren(make('p', 'Opening…'));
      await view.redraw();
    }
  };
  title.append(button);
  section.append(title, note, body);
  return view;
}

function showParts(parts) {
  if (!parts.length) return;
  const place = document.getElementById('parts');
  for (const part of parts) {
    const section = make('section');
    place.append(section);
    showPart(part, section);
  }
  // Ask before leaving with words that are not in the store.
  globalThis.onbeforeunload = event => { if (typed.size) event.preventDefault(); };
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
    const { records, drafts, part_rows } = await response.json();
    const listed = await fetch('/api/parts', options);
    if (!listed.ok) throw new Error();
    const { parts } = await listed.json();
    showParts(parts);
    for (const [id, value] of Object.entries(records)) {
      if (!part_rows.includes(id)) showRecord(id, value, drafts.includes(id));
    }
    status.textContent = parts.length ? 'Open a part to look at it.' :
      drafts.length ? 'Only drafts can be changed.' : 'No editable drafts.';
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
h2 button { width:100%; text-align:left; font-size:18px }
h3 { margin:0 0 6px; font-size:16px; overflow-wrap:anywhere }
bdi { unicode-bidi:isolate }
[hidden] { display:none }
.working { display:flex; flex-wrap:wrap; gap:4px 12px; color:#46616b }
.working h2 { margin:0; font-size:16px }
.working .row { flex-basis:100% }
.quiet { background:white; color:#006756; border:1px solid #006756 }
.quiet:hover { color:white }
.row { margin-top:22px; padding-top:16px; border-top:1px solid #dbe6e6 }
.mark, .comment, .write { margin-top:14px }
.comment { padding-left:14px; border-left:3px solid #bccfcf }
.then { padding:6px 10px; background:#f0f4f4 }
.by, .note, .state { color:#46616b; font-size:14px }
.state { min-height:1.55em; margin:8px 0 }
summary { min-height:46px; padding:11px 0; color:#006756; font-weight:600; cursor:pointer }
span[role=status] { display:inline-block; margin:10px 0 0 12px; font-size:14px }
:focus-visible { outline:3px solid #b64f10; outline-offset:4px }
@media(max-width:760px) { main { margin:0; min-height:100vh; padding-top:22px } }
`;
