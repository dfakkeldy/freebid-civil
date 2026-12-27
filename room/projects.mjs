// The same authenticated, no-store shell for every room. No client text in the program.
export const projectPage = `<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>Projects · FreeBid Civil</title>
  <link rel="stylesheet" href="/projects.css">
  <script defer src="/projects.js"></script>
</head>
<body>
  <main>
    <header><strong>FreeBid Civil</strong> Client portal</header>
    <div class="layout">
      <nav aria-label="Projects"><h2>Projects</h2><div id="list"></div></nav>
      <article>
        <h1 tabindex="-1">Introduction</h1>
        <div id="content"></div>
        <form hidden>
          <h2><label for="question">Ask about this project</label></h2>
          <div class="entry">
            <input id="question" required maxlength="500" placeholder="What would you like to know?" autocomplete="off">
            <button>Ask</button>
          </div>
          <p id="guide" class="hint" hidden>Asking shares your question and this bid’s published details with the project assistant.</p>
          <div id="answer" role="status"></div>
        </form>
        <p id="status" role="status">Loading projects…</p>
      </article>
    </div>
  </main>
</body>
</html>`;

export const projectScript = String.raw`'use strict';
const preview = null;
const examples = [
  {
    key: 'bridge', title: 'Bridge failure', action: 'Explore the bridge',
    icon: 'M3 32h74v5H3z M9 32Q40 -3 71 32 M24 20v12 M35 15v17 M45 15v17 M56 20v12 M10 37l-1 12h7l-1-12 M65 37l-1 12h7l-1-12',
    summary: 'Watch a reconstruction and compare the explanation with the evidence.',
    sources: [
      { label: 'Reconstruction', text: 'A film can slow a failure down and show a possible sequence from several angles. The pictures and sound are recreated. They cannot establish the cause.' },
      { label: 'Timing', text: 'Try moving the second truck one second earlier. At an assumed 30 km/h, that puts it about 8.3 metres farther along the deck. Which camera frames could rule that out?' },
      { label: 'Forces', text: 'The truck’s position changes which members carry its load. Compare two positions with the same weight, then change the weight alone. Keep the assumptions beside each result.' },
    ],
  },
  {
    key: 'ls5', title: 'LS5 Job Simulator', action: 'Try a shift',
    icon: 'M12 42h26a7 7 0 0 1 0 14H12a7 7 0 0 1 0-14z M14 49h1m9 0h1m9 0h1 M9 42v-7q0-4 4-4h5v-8q0-3 3-3h11q4 0 4 4v18 M36 22L57 5q4-3 6 2l10 26-5 5-10-24-22 18 M71 32q10 5 1 15H58z',
    summary: 'Try a shift, then tell us where the game differs from the job.',
    sources: [
      { label: 'Play', text: 'Try a Quick shift or use Sandbox to repeat one task. On the grout pour, watch where the first spill happens. Try again and compare the litres spilled and the number of loads.' },
      { label: 'Training pilot', text: 'Have an experienced operator and a newcomer play the same task separately. Ask each where they hesitated, what cue was missing and what the crew would actually do.' },
      { label: 'Feedback', text: 'Change one cue, then watch a new player try it without coaching. Did the same mistake recur? A field supervisor would need to check the lesson before anyone used it for training.' },
    ],
  },
  {
    key: 'sample', title: 'Sample bid', action: 'Review the bid',
    icon: 'M21 5h30l12 12v38H21z M51 5v12h12 M30 27h24 M30 36h24 M30 45h24',
    summary: 'Check a price, trace the quantities and find an open question.',
    sources: [
      { label: 'Scope · sketch A', text: 'Replace the gravel surface on a 100 m by 6 m access road. This is a fictional example.' },
      { label: 'Quantity · sketch A', text: '100 m × 6 m × 0.15 m compacted depth gives 90 m³ of gravel.' },
      { label: 'Price · estimate v2', text: '90 m³ at $80 per m³ is $7,200. Add $1,500 for mobilization for a total of $8,700 before tax.' },
      { label: 'Open question · estimate v2', text: 'Who supplies traffic control? If the contractor supplies it, add $1,200. The revised total would be $9,900 before tax.' },
    ],
  },
];
const list = document.querySelector('#list');
const title = document.querySelector('h1');
const content = document.querySelector('#content');
const form = document.querySelector('form');
const input = document.querySelector('#question');
const answer = document.querySelector('#answer');
const statusLine = document.querySelector('#status');
let feedback = '';
let generation = 0;

function make(tag, text, style) {
  const el = document.createElement(tag);
  if (text !== undefined) el.textContent = text;
  if (style) el.className = style;
  return el;
}
function link(label, href, outside = false) {
  const a = make('a', label);
  a.href = href;
  if (outside) {
    a.target = '_blank';
    a.rel = 'noopener noreferrer';
  }
  return a;
}
function entry(name, detail, hash, selected) {
  const a = link('', hash);
  a.append(make('strong', name), make('span', detail));
  if (selected) a.setAttribute('aria-current', 'page');
  list.append(a);
}
function introduction(links) {
  content.append(make('p', 'Explore the work through three examples.', 'lead'));
  for (const item of examples) {
    const row = link('', '#' + item.key);
    row.className = 'example';
    const svg = document.createElementNS('http://www.w3.org/2000/svg', 'svg');
    svg.setAttribute('viewBox', '0 0 80 60');
    svg.setAttribute('aria-hidden', 'true');
    const path = document.createElementNS(svg.namespaceURI, 'path');
    path.setAttribute('d', item.icon);
    svg.append(path);
    const body = make('div');
    body.append(make('h3', item.title), make('p', summary(item, links)));
    row.append(svg, body, make('strong', item.action + ' →'));
    content.append(row);
  }
}
function summary(item, links) {
  return item.key === 'bridge' && !links.film ?
    'See how a reconstruction can test an assumption against the evidence.' : item.summary;
}
function showSources(parent, rows) {
  for (const row of rows) {
    const block = make('section');
    block.append(make('h3', row.label), make('p', row.text));
    parent.append(block);
  }
}
function practice() {
  content.append(link('Play LS5 ↗', 'https://ls5.fakkeldy.ca/', true),
    link('Practise the pour ↗', 'https://ls5.fakkeldy.ca/?task=pour', true));
  const label = make('label', 'What should the crew do differently?');
  const note = make('textarea');
  note.placeholder = 'Task, what happened, and one thing to change';
  note.value = feedback;
  label.append(note);
  const save = make('button', 'Download feedback');
  save.disabled = !feedback.trim();
  note.oninput = () => {
    feedback = note.value;
    save.disabled = !feedback.trim();
  };
  save.onclick = () => {
    const url = URL.createObjectURL(new Blob(['LS5 playtest\n', feedback], { type: 'text/plain' }));
    const file = link('', url);
    file.download = 'LS5-feedback.txt';
    file.click();
    setTimeout(() => URL.revokeObjectURL(url), 10000);
  };
  content.append(label, save, make('p', 'Keep a copy to discuss with the crew. Nothing is sent.', 'hint'));
}

// Always quote the actual source. A local lookup works without an agent.
function lookup(question, rows) {
  const words = question.toLowerCase().match(/[a-z0-9]+/g) || [];
  const topics = [
    /price|cost|total|how much|budget|amount/,
    /quantit|how many|volume|measure/,
    /\bclos|deadline|\bdue\b|schedule|\bwhen\b|\bdate/,
    /decision|open question|unresolved|confirm|outstanding/,
    /game|play|ls5|train|feedback/,
    /bridge|failure|film|truck|reconstruction/,
  ];
  const q = question.toLowerCase();
  const terms = [...new Set(words.filter(w => w.length > 2 &&
    !/^(what|how|who|when|are|the|for|this|that|can|you|does|our|with|about|and|which|why|there|from)$/.test(w)))];
  return rows.map((row, index) => {
    const label = row.label.toLowerCase();
    const text = label + ' ' + row.text.toLowerCase();
    const score = terms.reduce((n, word) => n + (label.includes(word) ? 4 : text.includes(word) ? 2 : 0), 0)
      + topics.filter(t => t.test(q) && t.test(text)).length;
    return { index, score };
  }).filter(r => r.score).sort((a, b) => b.score - a.score).slice(0, 3).map(r => r.index);
}
async function request(path, init) {
  const response = await fetch(path, { mode: 'same-origin', redirect: 'error', cache: 'no-store',
    signal: AbortSignal.timeout(15000), ...init });
  if (!response.ok) throw new Error();
  return response.json();
}
function questions(project, remote, token, guide = false) {
  form.hidden = false;
  form.onsubmit = async event => {
    event.preventDefault();
    const question = input.value.trim();
    if (!question || input.readOnly) return;
    input.readOnly = true;
    answer.textContent = 'Looking through this project…';
    try {
      let matches = null;
      if (remote && !preview) {
        const data = guide ? await request('/api/projects/' + project.key + '/ask', {
          method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(question),
        }) : await request('/api/projects');
        if (token !== generation) return;
        const latest = guide ? data.project : data.projects.find(p => p.key === project.key);
        if (JSON.stringify(project) !== JSON.stringify(latest)) throw new Error();
        matches = data.matches;
      }
      const indices = matches ?? lookup(question, project.sources);
      answer.replaceChildren(make('p', indices.length ?
        (matches ? 'Agent selections' : 'Matching passages') + ' · ' + project.title :
        'No matching passage in this project. Try a different word or check with the project team.'));
      showSources(answer, indices.map(i => project.sources[i]));
    } catch {
      if (token !== generation) return;
      content.replaceChildren();
      list.replaceChildren();
      title.textContent = 'Projects';
      form.hidden = true;
      statusLine.replaceChildren('Could not verify the latest project. ', link('Reload projects', '/projects'));
    } finally {
      if (token === generation) input.readOnly = false;
    }
  };
}

async function openPage() {
  const token = ++generation;
  const hash = location.hash.slice(1);
  const example = examples.find(item => item.key === hash);
  const intro = !hash || hash === 'intro' || example;
  form.hidden = true;
  input.value = '';
  input.readOnly = false;
  form.onsubmit = null;
  answer.replaceChildren();
  list.replaceChildren();
  content.replaceChildren();
  title.textContent = 'Projects';
  statusLine.textContent = 'Loading projects…';
  try {
    const { projects, links, guide } = preview ?? await request('/api/projects');
    if (token !== generation) return;
    statusLine.textContent = '';
    document.querySelector('#guide').hidden = intro || !guide;
    entry('Introduction', '3 examples', '#intro', intro);
    for (const p of projects) entry(p.title, 'Bid for review', '#bid/' + p.key, hash === 'bid/' + p.key);
    if (!projects.length) list.append(make('p', 'No bids listed yet.'));
    if (!preview && !projects.some(p => p.key === 'current')) list.append(link('Open review room →', '/'));
    if (intro && !example) {
      title.textContent = 'Introduction';
      introduction(links);
      questions({ title: 'Introduction', sources: examples.map(item =>
        ({ label: item.title, text: summary(item, links) })) }, false, token);
    } else if (example) {
      title.textContent = example.title;
      content.append(link('← Introduction', '#intro'));
      if (hash === 'bridge') {
        const names = { film: 'Watch the reenactment', comparison: 'Compare the frames', evidence: 'Read the evidence',
          timing: 'Explore timing', forces: 'Explore forces', steel: 'Examine the steel' };
        const media = make('div');
        for (const [key, label] of Object.entries(names)) {
          if (links[key]) media.append(link(label + ' ↗', links[key], true));
        }
        content.append(media);
      }
      showSources(content, example.sources);
      if (hash === 'ls5') practice();
      questions(example, false, token);
    } else {
      const project = projects.find(p => hash === 'bid/' + p.key);
      if (!project) {
        statusLine.textContent = 'This project is unavailable.';
        return;
      }
      title.textContent = project.title;
      if (project.key === 'current' && !preview) content.append(link('Open review room →', '/'));
      showSources(content, project.sources);
      if (project.sources.length) questions(project, true, token, guide);
      else statusLine.textContent = 'No details shared yet.';
    }
    if (token > 1 || hash) {
      title.focus({ preventScroll: true });
      title.scrollIntoView({ block: 'start' });
    }
  } catch {
    if (token === generation) statusLine.replaceChildren('Projects unavailable. ', link('Try again', '/projects'));
  }
}
window.addEventListener('hashchange', openPage);
window.addEventListener('pageshow', event => { if (event.persisted) openPage(); });
openPage();`;

export const projectStyles = `
* { box-sizing:border-box }
:root { --ink:#0e203b; --teal:#006e60; --line:#b7c6ca; --muted:#415461 }
body { margin:0; color:var(--muted); background:#e1e9e8; font:clamp(16px,1.56vw,24px)/1.3 -apple-system,BlinkMacSystemFont,Arial,sans-serif }
main { margin:3.4vw auto; width:min(92%,1408px); background:white; padding:0 2.6vw 2.7vw; border-top:clamp(5px,.55vw,9px) solid var(--teal) }
header { display:flex; align-items:center; justify-content:space-between; border-bottom:1px solid var(--line); padding:1.45vw 0 1.15vw }
header strong { font:bold clamp(20px,2.55vw,40px)/1.25 Menlo,monospace; color:var(--teal); letter-spacing:.01em; text-transform:uppercase }
.layout { display:grid; grid-template-columns:28.3% 1fr; margin-top:2.8vw }
nav { border-right:1px solid var(--line); padding-right:1.1vw }
article { padding-left:2.4vw; min-width:0 }
h1,h2,h3,nav strong,.lead { margin:0; color:var(--ink); font:700 1.35em/1.18 Georgia,serif; letter-spacing:-.025em }
h1 { font-size:clamp(36px,4.05vw,62px); scroll-margin-top:1em }
h2 { font-size:clamp(28px,3.1vw,48px); margin-bottom:.6em }
p { margin:.2em 0 0; white-space:pre-wrap }
h1,h3,p,nav a { overflow-wrap:anywhere; unicode-bidi:plaintext }
a { color:var(--teal); font-weight:650; text-decoration:none }
a:hover, a:focus-visible { text-decoration:underline }
nav a { position:relative; display:block; padding:.6em 1.8em .6em .75em; border-bottom:1px solid var(--line); font-weight:400; color:inherit }
nav strong { display:block; font-size:1.13em; margin-bottom:.16em }
nav span { font-size:.91em }
nav a[aria-current] { background:#dff0ed }
nav a[aria-current]::after { content:'›'; color:var(--teal); position:absolute; right:.4em; top:50%; transform:translateY(-52%); font-size:1.65em }
.lead { font-size:1.32em; margin:.23em 0 .18em; color:#53636e }
.example { display:grid; grid-template-columns:15% 1fr 26%; gap:3.4%; align-items:center; padding:.94em 0; color:inherit; font-weight:400 }
.example + .example,section { border-top:1px solid var(--line) }
.example strong { color:var(--teal); text-align:right }
.example svg { width:100%; fill:none; stroke:var(--teal); stroke-width:2.2; stroke-linejoin:round; stroke-linecap:round }
.example:hover { text-decoration:none; background:#f6fbfa }
.example:hover strong { text-decoration:underline }
article a:not(.example) { display:inline-block; padding:.65em 0; margin-right:1em }
section { padding:.85em 0 }
form { margin-top:1.2em }
input::placeholder { color:var(--muted) }
form h2 { font-size:1.7em }
.entry { display:flex; gap:.6em }
input,button,textarea { color:inherit; font:inherit; border:1px solid #70828c; border-radius:5px; min-height:46px; padding:.38em .8em }
input,textarea { min-width:0; width:100% }
textarea { display:block; margin:.4em 0; min-height:5em; resize:vertical }
button { cursor:pointer; background:var(--teal); border:0; color:white; font-weight:650; padding-inline:1.7em }
button:disabled { background:#526775; cursor:default }
button:hover:enabled { background:#064e44 }
#answer:not(:empty),#status:not(:empty),.hint,article > div label { display:block; margin-top:1em }
#answer > p { margin-bottom:.5em; font-weight:bold }
.hint { font-size:.9em }
[hidden] { display:none !important }
:focus-visible { outline:3px solid #b64f10; outline-offset:3px }
h1:focus { outline:none }
@media(max-width:900px) {
  .example { grid-template-columns:16% 1fr; gap:.3em 1em }
  .example svg { grid-row:span 2 }
  .example strong { grid-column:2; text-align:left }
}
@media(max-width:700px) {
  main { margin:0; width:100%; min-height:100vh; padding:0 18px 36px }
  header { padding:16px 0; flex-wrap:wrap; gap:6px }
  header strong { font-size:19px }
  .layout { display:block; margin-top:18px }
  nav { border:0; padding:0; margin-bottom:24px }
  nav h2 { margin-bottom:10px }
  nav a { padding:.75em 1.7em .75em .6em }
  nav strong { font-size:1.1em }
  article { padding:0 }
  .lead { font-size:1.15em; margin-top:.5em }
  .example h3 { font-size:1.22em }
  form h2 { font-size:1.45em }
  button { padding-inline:1em }
  input { padding-inline:.55em }
}
`;
