// Trusted setup for one local room, by hand. See the README for the steps.
import { existsSync, readFileSync } from 'node:fs';
import { openLocal, upgradeLocal } from './local.mjs';
import { addPart, previewPart, publishPart, readClientText, setPartWorking } from './setup.mjs';

const help = `Use: node room/command.mjs ROOM.sqlite ...
  upgrade                              add parts to a room made before change 2
  add PART                             add a part, as working
  ready PART [ROWS.json]               say what the client would see
  ready PART [ROWS.json] --publish     say it, then publish it
  working PART                         hide a part again
  comments                             read what clients wrote, as labelled data`;

const marks = { new: '+', changed: '~', same: ' ' };
function describe({ name, state, version, rows, removed }) {
  return [
    `${name} is ${state} now. Publishing makes it ready at version ${version}.`,
    `The client will see ${rows.length} ${rows.length === 1 ? 'row' : 'rows'} (+ new, ~ changed):`,
    ...rows.map(row => `${marks[row.change]} ${row.label}  [${row.id}]\n    ${row.text.replaceAll('\n', '\n    ')}`),
    ...removed.length ? ['These rows go. Comments on them stay under "row removed":',
      ...removed.map(row => `- ${row.label}  [${row.id}]`)] : [],
  ].join('\n');
}

async function run([file, action, part, ...rest]) {
  const publish = rest.at(-1) === '--publish';
  if (publish) rest.pop();
  const expected = { upgrade: 0, comments: 0, add: 1, working: 1, ready: 1 };
  const given = part === undefined ? 0 : 1;
  if (!Object.hasOwn(expected, action ?? '') || given !== expected[action] ||
      (publish && action !== 'ready') || rest.length > (action === 'ready' ? 1 : 0) ||
      rest.some(name => name.startsWith('--'))) throw new Error(help);
  // Opening a missing file would quietly make an empty room.
  if (!existsSync(file)) throw new Error('There is no room at ' + file);
  if (action === 'upgrade') {
    upgradeLocal(file);
    return 'Done. This room can hold parts now. Its records are unchanged.';
  }
  const database = openLocal(file);
  try {
    if (action === 'add') return `Added ${(await addPart(database, part)).part}, as working.`;
    if (action === 'working') {
      await setPartWorking(database, part);
      return `${part} is working now. The client sees its name and "still working on it".`;
    }
    if (action === 'comments') return JSON.stringify(await readClientText(database), null, 2);
    // Only a file left out means the staged rows. Whatever a file holds is checked as rows, null included.
    const list = rest.length ? JSON.parse(readFileSync(rest[0], 'utf8')) : undefined;
    const preview = await previewPart(database, part, list);
    console.log(describe(preview));
    if (!publish) return '\nNothing is published. Add --publish to publish exactly this.';
    // Publish the rows just printed, even if someone staged others meanwhile.
    const done = await publishPart(database, part, preview.rows.map(({ id, label, text }) => ({ id, label, text })));
    return `\nPublished. ${preview.name} is ready at version ${done.version}.`;
  } finally {
    database.close();
  }
}

try {
  console.log(await run(process.argv.slice(2)));
} catch (error) {
  console.error(error.message);
  process.exitCode = 1;
}
