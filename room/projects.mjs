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
    key: 'bridge', title: 'Bridge failure', action: 'Explore the evidence',
    summary: 'Amateur reenactment with recreated audio. Cause undetermined.',
    sources: [
      { label: 'Reconstruction', text: 'A film can slow a failure down and show a possible sequence from several angles. The pictures and sound are recreated. They cannot establish the cause.' },
      { label: 'Timing', text: 'Try moving the second truck one second earlier. At an assumed 30 km/h, that puts it about 8.3 metres farther along the deck. Which camera frames could rule that out?' },
      { label: 'Forces', text: 'The truck’s position changes which members carry its load. Compare two positions with the same weight, then change the weight alone. Keep the assumptions beside each result.' },
    ],
  },
  {
    key: 'ls5', title: 'LS5 Job Simulator', action: 'Try a shift',
    summary: 'Try the grout pour. What would your crew do differently?',
    sources: [
      { label: 'Play', text: 'Try a Quick shift or use Sandbox to repeat one task. On the grout pour, watch where the first spill happens. Try again and compare the litres spilled and the number of loads.' },
      { label: 'Training pilot', text: 'Have an experienced operator and a newcomer play the same task separately. Ask each where they hesitated, what cue was missing and what the crew would actually do.' },
      { label: 'Feedback', text: 'Change one cue, then watch a new player try it without coaching. Did the same mistake recur? A field supervisor would need to check the lesson before anyone used it for training.' },
    ],
  },
  {
    key: 'sample', title: 'Sample bid', action: 'Review the bid',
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
// The media host and paths come only from room configuration. The viewer
// runs in an isolated frame and receives no project data or messages.
function player(item, media) {
  const box = make('div', undefined, 'player');
  const base = media + (item.key === 'bridge' ? '/bridge' : '/gameplay');
  const video = make('video');
  video.playsInline = true;
  video.preload = 'none';
  video.poster = base + '.jpg';
  video.setAttribute('aria-label', item.title);
  const play = make('button', undefined, 'play');
  play.type = 'button';
  play.setAttribute('aria-label', 'Play ' + item.title);
  play.onclick = async () => {
    play.hidden = true;
    video.controls = true;
    video.focus();
    try {
      await video.play();
    } catch {
      if (!video.error) {
        video.controls = false;
        play.hidden = false;
        play.focus();
      }
    }
  };
  video.onplay = () => {
    for (const other of content.querySelectorAll('video')) if (other !== video) other.pause();
  };
  video.onerror = () => {
    box.replaceChildren(make('p', 'Video unavailable. You can still explore this example.'));
  };
  video.src = base + '.mp4';
  box.append(video, play);
  return box;
}

function modelPreview(links, media) {
  const panel = make('div', undefined, 'model');
  const stage = make('div', undefined, 'stage');
  const still = make('img');
  still.alt = '';
  still.src = media + '/model.jpg';
  const frame = make('iframe');
  frame.title = 'Interactive bridge reconstruction';
  frame.setAttribute('sandbox', 'allow-scripts');
  frame.referrerPolicy = 'no-referrer';
  frame.src = media + '/model.html';
  const words = make('div');
  words.append(make('h2', 'Inspect the bridge'),
    make('p', 'Drag to rotate the model. Compare the truck positions before and after the drop.'));
  if (links.model) words.append(link('Open full model ↗', links.model, true));
  stage.append(still, frame);
  panel.append(stage, words);
  return panel;
}

function introduction(links, media) {
  const features = make('div', undefined, 'features');
  for (const item of examples.slice(0, 2)) {
    const block = make('div');
    if (media) block.append(player(item, media));
    block.append(make('h2', item.title), make('p', summary(item, links, media)),
      link(item.action + ' →', '#' + item.key));
    features.append(block);
  }
  content.append(features);
  if (media) content.append(modelPreview(links, media));
  const sample = examples[2];
  const row = link('', '#sample');
  row.className = 'sample';
  row.append(make('h2', sample.title), make('span', '$8,700 before tax'), make('strong', sample.action + ' →'));
  content.append(row);
}
function summary(item, links, media) {
  return item.key === 'bridge' && !links.film && !media ?
    'Explore how a reconstruction can test an assumption against the evidence.' : item.summary;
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
  for (const video of content.querySelectorAll('video')) video.pause();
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
    const { projects, links, guide, media } = preview ?? await request('/api/projects');
    if (token !== generation) return;
    statusLine.textContent = '';
    document.querySelector('#guide').hidden = intro || !guide;
    entry('Introduction', '3 examples', '#intro', intro);
    for (const p of projects) entry(p.title, 'Bid for review', '#bid/' + p.key, hash === 'bid/' + p.key);
    if (!projects.length) list.append(make('p', 'No bids listed yet.'));
    if (!preview && !projects.some(p => p.key === 'current')) list.append(link('Open review room →', '/'));
    if (intro && !example) {
      title.textContent = 'Introduction';
      introduction(links, media);
      questions({ title: 'Introduction', sources: examples.map(item =>
        ({ label: item.title, text: summary(item, links, media) })) }, false, token);
    } else if (example) {
      title.textContent = example.title;
      content.append(link('← Introduction', '#intro'));
      if (hash === 'bridge') {
        const names = { model: 'Open full model', film: 'Watch the reenactment', comparison: 'Compare the frames', evidence: 'Read the evidence',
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
:root { --ink:#101d3b; --teal:#006e65; --line:#b7c6ca; --muted:#344753 }
body { margin:0; color:var(--muted); background:#dceceb; font:clamp(16px,1.24vw,18px)/1.35 -apple-system,BlinkMacSystemFont,Arial,sans-serif }
main { margin:1vw auto; width:min(98%,1440px); background:white; padding:0 clamp(16px,1.7vw,28px) 1.5em; border-top:clamp(5px,.55vw,8px) solid var(--teal) }
header { display:flex; align-items:center; justify-content:space-between; border-bottom:1px solid var(--line); padding:.4em 0; color:#4b5766; font-size:1.32em; font-weight:600 }
header strong { font:bold clamp(20px,2.55vw,38px)/1.2 Menlo,monospace; color:#055c59; letter-spacing:.01em; text-transform:uppercase }
.layout { display:grid; grid-template-columns:21% 1fr; margin-top:1.1em }
nav { border-right:1px solid var(--line); padding-right:.7em }
article { padding-left:1.4em; min-width:0 }
h1,h2,h3,nav strong { margin:0; color:var(--ink); font:700 1.34em/1.16 Georgia,serif; letter-spacing:-.025em }
h1 { font-size:clamp(36px,3.55vw,54px); scroll-margin-top:1em; margin-bottom:.24em }
h2 { font-size:clamp(25px,2.23vw,34px) }
p { margin:.26em 0 0; white-space:pre-wrap }
h1,h2,h3,p,nav a { overflow-wrap:anywhere; unicode-bidi:plaintext }
a { color:var(--teal); font-weight:650; text-decoration:none }
a:hover, a:focus-visible { text-decoration:underline }
nav h2 { margin:.2em 0 .55em }
nav a { position:relative; display:block; padding:.78em 1.5em .78em .7em; border-bottom:1px solid var(--line); font-weight:400; color:inherit }
nav strong { display:block; font-size:1.2em; margin-bottom:.24em }
nav span { font-size:.95em }
nav a[aria-current] { background:#d6eeeb }
nav a[aria-current]::after { content:'›'; color:var(--teal); position:absolute; right:.35em; top:50%; transform:translateY(-52%); font-size:1.65em }
article a:not(.sample) { display:inline-block; padding:.5em 0; margin-right:1em; text-decoration:underline; text-underline-offset:.16em }
article a:hover { color:#08493f }
.features,.model { display:grid; grid-template-columns:repeat(2,minmax(0,1fr)); gap:1em; padding-bottom:.18em }
.features > div { display:flex; flex-direction:column; align-items:flex-start }
.features p { flex:1 }
.player { width:100%; position:relative; margin-bottom:.52em; background:#14333a; display:grid; place-items:center; aspect-ratio:16/9; color:white }
.player p { padding:1em }
video { position:absolute; inset:0; display:block; width:100%; height:100% }
.player .play { position:absolute; inset:0; display:grid; place-items:center; width:100%; background:transparent; border-radius:0; padding:0 }
.play::before,.play::after { content:''; grid-area:1/1 }
.play::before { width:clamp(46px,4vw,62px); aspect-ratio:1; border:3px solid white; border-radius:50%; background:#06212e88; box-shadow:0 2px 12px #0004 }
.player .play:hover::before { background:var(--teal) }
.play::after { border:10px solid transparent; border-left:16px solid white; margin-left:15px }
.model,.sample,section,form { border-top:1px solid var(--line) }
.model { grid-template-columns:minmax(0,2fr) 1fr; padding:.8em 0 }
.model h2 { margin:.25em 0 .35em }
.stage { position:relative; aspect-ratio:2.9; background:#e1e9e8 }
.stage img,.stage iframe { position:absolute; inset:0; width:100%; height:100%; border:0; object-fit:cover }
.sample { display:flex; gap:.6em; align-items:center; justify-content:space-between; padding:.6em 0; flex-wrap:wrap }
.sample h2 { font-size:1.5em }
.sample span { font-weight:400; color:var(--muted) }
.sample strong { text-decoration:underline; text-underline-offset:.16em }
section { padding:.85em 0 }
form { padding-top:.65em }
form h2 { font-size:1.55em; margin-bottom:.4em }
input::placeholder { color:var(--muted) }
.entry { display:flex; gap:.6em }
input,button,textarea { color:inherit; font:inherit; border:1px solid #70828c; border-radius:5px; min-height:46px; padding:.38em .8em }
input,textarea { min-width:0; width:100% }
textarea { display:block; margin:.4em 0; min-height:5em; resize:vertical }
button { cursor:pointer; background:var(--teal); border:0; color:white; font-weight:650; padding-inline:1.7em }
button:disabled { background:#526775; cursor:default }
button:not(.play):hover:enabled { background:#064e44 }
#answer:not(:empty),#status:not(:empty),.hint,article > div label { display:block; margin-top:1em }
#answer > p { margin-bottom:.5em; font-weight:bold }
.hint { font-size:.9em }
[hidden] { display:none !important }
:focus-visible { outline:3px solid #b64f10; outline-offset:3px }
h1:focus { outline:none }
@media(max-width:1000px) {
  .layout { grid-template-columns:24% 1fr }
  .model { grid-template-columns:minmax(0,1.5fr) 1fr }
  .stage { aspect-ratio:1.8 }
}
@media(max-width:760px) {
  main { margin:0; width:100%; min-height:100vh; padding:0 16px 30px }
  header { padding:14px 0; flex-wrap:wrap; gap:6px; font-size:16px }
  header strong { font-size:18px }
  .layout { display:block; margin-top:14px }
  nav { border:0; padding:0; margin:0 0 17px }
  nav h2 { margin-bottom:8px; font-size:22px }
  nav a { padding:.5em 1.7em .5em .6em }
  nav strong { font-size:1.08em; margin:0 }
  nav span { font-size:.85em }
  article { padding:0 }
  form h2 { font-size:1.35em }
  button { padding-inline:1em }
  input { padding-inline:.55em }
}
@media(max-width:600px) {
  .features,.model { grid-template-columns:1fr; gap:.55em }
  .stage { aspect-ratio:1.8 }
  .sample h2 { font-size:1.32em }
  .sample { gap:.35em }
}
`;
