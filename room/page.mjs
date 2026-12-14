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

async function ask(path, more) {
  try {
    // It always ends, so a part can't stay busy for good.
    const response = await fetch(path, { ...options, signal: AbortSignal.timeout(20000), ...more });
    const answer = await response.json();
    // Status 0 is no answer at all, or one that did not come from the store.
    return answer !== null && typeof answer === 'object' ? { status: response.status, answer } : { status: 0 };
  } catch {
    return { status: 0 };
  }
}

async function send(path, content) {
  const { status, answer } = await ask(path, {
    method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(content),
  });
  const saved = status === 200 && answer.saved === true;
  return { status, saved,
    // The store may have it all the same, so only the same key is safe to send again.
    unsure: !saved && (status === 0 || status === 200 || status >= 500),
    why: status === 409 ? answer.error :
      status === 403 ? 'Not saved. Your sign-in may have run out.' :
      status === 404 ? 'Not saved. This is no longer here.' : 'Not saved. Please try again.' };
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

// A part does one thing at a time: open, save or read. Until that has ended its
// buttons do nothing, so no answer can come late and speak for something newer.
// Nobody is stopped from typing, except in the box that is being saved. The
// actor is the box, or the mark, that is saving.
async function act(view, work, actor = null) {
  if (view.busy) return;
  view.busy = true;
  view.actor = actor;
  view.section.setAttribute('aria-busy', 'true');
  const inside = view.section.contains(document.activeElement);
  forget(view);
  try {
    await work();
  } finally {
    view.busy = false;
    view.actor = null;
    for (const box of boxesOf(view)) box.lock();
    view.section.setAttribute('aria-busy', 'false');
    // If what they pressed has gone, a keyboard keeps its place in this part.
    const at = document.activeElement;
    if (inside && (at === document.body || at.hidden || !at.isConnected)) view.place().focus({ preventScroll: true });
  }
}

// What was said about an earlier act goes. Two things stay: words that are not
// saved, and a save that the page has not been able to show. The second goes
// too once the part has been read.
function forget(view, read = false) {
  for (const box of boxesOf(view)) {
    if (read) box.unseen = false;
    if (box === view.actor || box.unseen || box.input.value) continue;
    box.status.textContent = '';
    box.look.hidden = true;
  }
  view.mark.forget(read);
}

// Comment boxes by place. A box is made once and outlives every redraw, with
// its words in it. Only the store's answer that it has the words empties it.
const boxes = new Map();
const boxesOf = view => [...boxes.values()].filter(box => box.view === view);

function boxFor(view, id) {
  const place = view.id + '/' + (id ?? '');
  if (boxes.has(place)) return boxes.get(place);
  const element = make('div', undefined, 'write');
  const input = make('textarea');
  const button = makeButton('Save comment');
  const status = statusLine();
  const look = lookButton(view, why => {
    status.textContent = why + (input.value ? ' Your words are still here, not saved.' : '');
  });
  // Unseen: the store has it, and the page has not shown it yet.
  const box = { view, element, input, status, look, placed: false, attempt: null, unseen: false };
  box.lock = () => {
    input.readOnly = view.actor === box || !box.placed;
    button.hidden = !box.placed;
    input.hidden = !box.placed && !input.value;
  };
  input.oninput = () => { status.textContent = input.value ? 'Not saved yet.' : ''; };
  button.onclick = () => act(view, () => saveComment(view, box, id), box);
  element.append(input, button, status, look);
  boxes.set(place, box);
  return box;
}

// In its own row, where it can be saved.
function placeBox(view, id, name) {
  const box = boxFor(view, id);
  box.placed = true;
  box.input.setAttribute('aria-label', name);
  if (view.actor !== box) box.status.textContent = box.input.value ? 'Not saved yet.' : '';
  box.look.hidden = true;
  box.lock();
  return box.element;
}

// Unsaved words with no row to go to now stay on the page, below the rest. So
// does what is being said about the save that is just ending.
function keepWords(view, why) {
  const kept = boxesOf(view).filter(box => !box.placed && (box.input.value || box === view.actor));
  for (const box of kept) {
    box.input.setAttribute('aria-label', 'Your words, not saved');
    box.look.hidden = true;
    box.lock();
  }
  view.kept.hidden = !kept.length;
  view.kept.replaceChildren(...kept.some(box => box.input.value) ? [make('p', why, 'by')] : [],
    ...kept.map(box => box.element));
}
const noPlace = 'Not saved. What you wrote about is no longer here, so copy your words if you need them.';

async function saveComment(view, box, row_id) {
  const { input, status } = box;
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
  // The same words keep their key, whatever version they end up on.
  if (box.attempt?.text !== text) box.attempt = { text, key: crypto.randomUUID(), unsure: null };
  const { attempt } = box;
  const { version } = view.part;
  const sendFor = async version => {
    const answer = await send('/api/parts/' + view.id + '/comments', { version, row_id, text, save_key: attempt.key });
    if (answer.unsure) attempt.unsure = version;
    else if (answer.status === 409) attempt.unsure = null;
    return answer;
  };
  box.lock();
  box.look.hidden = true;
  status.textContent = 'Saving…';
  // If an answer was lost on an older version, ask about that one first. The
  // store says it has it, or that it can't take it any more. Never both.
  let answer = attempt.unsure !== null && attempt.unsure !== version ? await sendFor(attempt.unsure) : null;
  if (!answer || answer.status === 409) answer = await sendFor(version);
  if (answer.saved) {
    box.attempt = null;
    input.value = '';
  }
  status.textContent = answer.saved ? 'Comment saved.' : answer.why + ' Your words are still here.';
  box.look.hidden = answer.status !== 409;
  const outcome = await afterSave(view, answer);
  if (!outcome) return;
  box.unseen = outcome in notShown;
  status.textContent = 'Comment saved.' + (notShown[outcome] ?? '');
  box.look.hidden = !box.unseen;
}

// Why a save is not on the page, by what reading the part again came to.
const notShown = {
  changed: ' This part has changed since you opened it.',
  failed: ' The page could not show it yet.',
};

// A receipt says only that the store has it. What is true now is read again.
// Gives what that read came to, or nothing if the store did not save.
async function afterSave(view, answer) {
  if (answer.status === 404) {
    clearPart(view, 'This is no longer here.');
    await read(view, true);
    return;
  }
  headline(view);
  return answer.saved ? read(view) : undefined;
}

function lookButton(view, failed) {
  const look = makeButton('Show this part as it is now', 'quiet');
  look.hidden = true;
  look.onclick = () => act(view, async () => {
    unfold(view, true);
    const outcome = await read(view, true);
    if (outcome === 'shown') view.button.focus();
    if (outcome !== 'failed' || !(view.part || isWorking(view))) return;
    failed('This part could not be opened. Please try again.');
    look.hidden = false;
  });
  return look;
}

function markArea(view) {
  const area = make('div', undefined, 'mark');
  const line = make('p');
  const button = makeButton('');
  const status = statusLine();
  const look = lookButton(view, why => { status.textContent = why; });
  const history = make('details');
  const acts = make('div');
  history.append(make('summary', 'Who said what, and when'), acts);
  let attempt = null;
  // As for a box: the store has it, and the page has not shown it yet.
  let unseen = false;
  function forget(read) {
    if (read) unseen = false;
    if (view.actor === area || unseen) return;
    status.textContent = '';
    look.hidden = true;
  }
  function show() {
    const { part } = view;
    button.textContent = part.you_marked ? 'Take it back' : 'Looks right';
    button.className = part.you_marked ? 'quiet' : '';
    button.hidden = false;
    line.textContent = part.you_marked ? 'You said this looks right.' :
      part.changed_since_you_marked ? 'This part has changed since you said it looks right.' : '';
    line.hidden = !line.textContent;
    history.hidden = !part.marks.length;
    acts.replaceChildren(...part.marks.map(mark => make('p', who(mark) +
      (mark.action === 'looks_right' ? ' said version ' + mark.version + ' looks right, ' :
        ' took back the mark on version ' + mark.version + ', ') + when(mark.created_at), 'by')));
  }
  button.onclick = () => act(view, async () => {
    const { version, you_marked } = view.part;
    const action = you_marked ? 'take-back' : 'looks-right';
    if (attempt?.action !== action || attempt.version !== version) attempt = { action, version, key: crypto.randomUUID() };
    look.hidden = true;
    status.textContent = 'Saving…';
    const answer = await send('/api/parts/' + view.id + '/' + action, { version, save_key: attempt.key });
    if (answer.saved || answer.status === 409) attempt = null;
    status.textContent = answer.saved ? 'Saved.' : answer.why;
    look.hidden = answer.status !== 409;
    if (answer.saved) {
      // Say nothing about the mark until it has been read again.
      view.part = { ...view.part, you_marked: false, changed_since_you_marked: false };
      line.hidden = true;
    }
    const outcome = await afterSave(view, answer);
    if (!outcome) return;
    unseen = button.hidden = outcome in notShown;
    look.hidden = !unseen;
    status.textContent = outcome !== 'shown' ? 'Saved.' + (notShown[outcome] ?? '') : you_marked ?
      view.part.you_marked ? 'Saved. You said it looks right again after that.' : 'Saved. Your mark is taken back.' :
      view.part.you_marked ? 'Saved. Thank you.' : 'Your mark was saved, and was taken back after that.';
  }, area);
  area.append(line, button, status, look, history);
  return { area, show, forget };
}

// The line under the name of a ready part.
function headline(view) {
  const unsaved = boxesOf(view).some(box => box.input.value);
  if (view.part) {
    view.note = view.part.changed_since_you_marked ? view.part.mark_notice :
      view.part.you_marked ? 'you said it looks right' : 'ready to look at';
  }
  view.line.textContent = view.note + (view.body.hidden && unsaved ? ', and you have words here that are not saved' : '');
}

// Comments and marks, put in place without moving a box someone may be typing in.
function fillPart(view) {
  const { part } = view;
  const on = id => part.comments.filter(comment => comment.row_id === id);
  for (const { id, words, list } of view.lists) {
    list.replaceChildren(...on(id).map(comment => showComment(comment, words)));
  }
  view.gone.replaceChildren(...[...new Set(part.comments.filter(comment => comment.row_removed)
    .map(comment => comment.row_id))].map(id => {
    const item = make('div', undefined, 'row');
    const [first, ...more] = on(id);
    item.append(make('h3', 'Row removed'), make('p', 'It said:', 'by'), quoted(first.row_words, 'then'),
      showComment(first), ...more.map(comment => showComment(comment, first.row_words)));
    return item;
  }));
}

function drawPart(view, part) {
  emptyPart(view);
  view.part = part;
  showAsReady(view);
  view.gone = make('div');
  view.content.append(make('p', 'Version ' + part.version, 'by'), view.mark.area);
  for (const row of part.rows) {
    const item = make('div', undefined, 'row');
    const list = make('div');
    view.lists.push({ id: row.id, words: row.text, list });
    const write = make('details');
    write.append(make('summary', 'Comment on ' + row.label), placeBox(view, row.id, 'Comment on ' + row.label));
    if (boxFor(view, row.id).input.value) write.setAttribute('open', '');
    item.append(make('h3', row.label), quoted(row.text, 'words'), list, write);
    view.content.append(item);
  }
  const whole = make('div', undefined, 'row');
  const list = make('div');
  view.lists.push({ id: null, list });
  whole.append(make('h3', 'The whole part'), list, placeBox(view, null, 'Comment on ' + view.name));
  view.content.append(view.gone, whole);
  fillPart(view);
  view.mark.show();
  headline(view);
  keepWords(view, noPlace);
}

// Forget everything that was shown, except the person's own unsaved words.
function emptyPart(view) {
  view.part = null;
  view.lists = [];
  view.content.replaceChildren();
  for (const box of boxesOf(view)) box.placed = false;
}

function clearPart(view, why, ...more) {
  emptyPart(view);
  view.note = 'ready to look at';
  view.content.append(make('p', why), ...more);
  headline(view);
  keepWords(view, 'Not saved. Your words go back to their place when this part opens again.');
}

function unfold(view, open) {
  view.body.hidden = !open;
  view.button.setAttribute('aria-expanded', String(open));
}

function showAsReady(view) {
  if (view.section.className === 'part') return;
  view.section.className = 'part';
  view.place = () => view.button;
  view.title.replaceChildren(view.button);
  view.section.replaceChildren(view.title, view.line, view.body);
  view.body.append(view.kept);
}

const isWorking = view => view.section.className === 'working';

function showAsWorking(view, why) {
  emptyPart(view);
  view.section.className = 'working';
  view.title.replaceChildren();
  view.title.textContent = view.name;
  keepWords(view, noPlace);
  const status = statusLine();
  const look = lookButton(view, why => { status.textContent = why; });
  look.hidden = false;
  view.section.replaceChildren(view.title, make('p', why), ...view.kept.hidden ? [] : [view.kept, look, status]);
  view.place = () => view.kept.hidden ? view.title : look;
}

/**
 * Read a part again and show it. Only inside act, so never two at once. Open is
 * true when the person asked to see the part as it is now. Otherwise a newer
 * version is only pointed out, never swapped in under what they are doing.
 */
async function read(view, open = false) {
  const { status, answer } = await ask('/api/parts/' + view.id);
  if (status === 404 || (status === 200 && answer.state === 'working')) {
    showAsWorking(view, status === 404 ? 'This is not here now.' : answer.status_text);
    return 'gone';
  }
  if (status !== 200 || answer.state !== 'ready') {
    // Words in an open part stay in their boxes. A part last seen as working
    // stays so. With neither, say that it could not be opened.
    if ((view.part && status !== 403) || isWorking(view)) return 'failed';
    const again = makeButton('Try again', 'quiet');
    again.onclick = () => openPart(view);
    unfold(view, true);
    clearPart(view, 'This part could not be opened. ' +
      (status === 403 ? 'Your sign-in may have run out. Sign in again in another tab, then try again.' : 'Please try again.'), again);
    return 'failed';
  }
  if (view.part && !open && answer.version !== view.part.version) return 'changed';
  if (open || !view.part) drawPart(view, answer);
  else {
    view.part = answer;
    fillPart(view);
    view.mark.show();
    headline(view);
  }
  forget(view, true);
  return 'shown';
}

// Opening always asks the store. What was shown before is never shown again.
const openPart = view => act(view, async () => {
  unfold(view, true);
  clearPart(view, 'Opening…');
  if (await read(view, true) === 'shown') view.button.focus();
});

function closePart(view) {
  if (view.busy) return;
  unfold(view, false);
  headline(view);
  const { note } = view;
  emptyPart(view);
  view.note = note;
}

function showPart(listed, section) {
  const view = { id: listed.id, name: listed.name, section, title: make('h2'), button: makeButton(listed.name, 'open'),
    line: make('p', '', 'note'), body: make('div'), content: make('div'), kept: make('div', undefined, 'row'),
    gone: null, part: null, lists: [], mark: null, note: '', busy: false, actor: null, place: null };
  view.title.setAttribute('tabindex', '-1');
  view.mark = markArea(view);
  view.body.id = 'part-' + listed.id;
  view.kept.hidden = true;
  view.body.append(view.content);
  view.button.setAttribute('aria-controls', view.body.id);
  unfold(view, false);
  view.button.onclick = () => view.body.hidden ? openPart(view) : closePart(view);
  if (listed.state !== 'ready') return showAsWorking(view, listed.status_text);
  showAsReady(view);
  view.note = listed.changed_since_you_marked ? listed.mark_notice :
    listed.you_marked ? 'you said it looks right' : 'ready to look at';
  headline(view);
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
  globalThis.onbeforeunload = event => {
    if ([...boxes.values()].some(box => box.input.value)) event.preventDefault();
  };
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
button:disabled, [aria-busy=true] button { cursor:progress; background:#46616b }
[aria-busy=true] button.quiet { background:white; color:#46616b; border-color:#46616b }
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
