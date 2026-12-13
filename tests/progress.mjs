// Exercise the exact inline script used when opening Progress.html as a local file.
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { createHash } from "node:crypto";
import vm from "node:vm";

const read = path => readFileSync(new URL(path, import.meta.url), "utf8");
const source = read("progress_examples.json");
assert.equal(createHash("sha256").update(source).digest("hex"),
  "89e7f17656fa0e67ce910fe96fdd816336a5f56061a7b7a75fcd2b53c09f4faa");
const data = JSON.parse(source);
const markup = read("../Progress.html");
const code = markup.split("<script>")[1].split("</script>")[0];
const context = vm.createContext({ AbortSignal });
const tracker = vm.runInContext(code +
  "\n({snapshot,workSnapshot,pullSnapshot,registerFromIssue,combine,loadWork,loadPulls,render})", context);

class Element {
  children = [];
  content = "";
  constructor(tag) { this.tag = tag; }
  get childElementCount() { return this.children.length; }
  get textContent() { return this.content + this.children.map(x => x.textContent ?? x).join(""); }
  set textContent(value) { this.replaceChildren(); this.content = value; }
  append(...children) { this.children.push(...children); }
  replaceChildren() { this.children = []; this.content = ""; }
  toggleAttribute() {}
  set innerHTML(_) { throw Error("Untrusted markup"); }
}
const nodes = Object.fromEntries(["work","evidence","workStatus","evidenceStatus","changes","empty"]
  .map(id => [id, new Element("div")]));
context.document = {getElementById:id => nodes[id],createElement:tag => new Element(tag)};

function checkCounts(actual, expected, label) {
  for (const [key, value] of Object.entries(expected)) {
    assert.equal(key === "status" || key === "as_of" ? actual[key] : actual.counts?.[key] ?? null,
                 value, label + " " + key);
  }
}
const unavailable = {status:"unavailable",as_of:null};
let checks = 0;
assert.equal(data.cases.length,24);
for (const c of data.cases) {
  let work = unavailable, evidence = unavailable;
  assert.equal(c.reads.length,c.expect.length);
  for (const [index,read] of c.reads.entries()) {
    const expected = c.expect[index];
    if (read.register) work = await tracker.snapshot(work, () => {
      if (read.register === "FAILED") throw new Error("unavailable");
      return tracker.workSnapshot(data.registers[read.register]);
    },index+1);
    if (read.pulls) evidence = await tracker.snapshot(evidence, () => tracker.pullSnapshot(async page => {
      const batch = read.pulls[page-1];
      if (batch === "FAILED" || batch === "NEVER_ARRIVED") throw new Error("missing");
      const list = Array.isArray(batch) ? batch.map(key => data.pull_requests[key]) : {};
      return {list,more:page < read.pulls.length};
    }),index+1);
    if (expected.work) checkCounts(work,expected.work,c.id);
    if (expected.evidence) checkCounts(evidence,expected.evidence,c.id);
    if (expected.classes) {
      const entries = Array.from(evidence.rows, ([key,value]) => [key,value.state]);
      assert.deepEqual(Object.fromEntries(entries),expected.classes,c.id);
    }
    if (expected.items) {
      const rows = tracker.combine(work,evidence);
      for (const [key,item] of Object.entries(expected.items)) {
        const linked = Array.from(rows).filter(r => r.registered.some(x => x.key === key));
        assert.equal(linked[0].registered.find(x => x.key === key).marked_done,item.marked_done);
        assert.deepEqual(linked.filter(r => r.number).map(r => r.state),item.evidence);
      }
    }
    tracker.render(work,evidence,"all");
    const text = Object.values(nodes).map(n => n.textContent).join(" ");
    if (expected.percentage_shown === false) assert.ok(!text.includes("%"));
    for (const part of expected.page_must_not_contain ?? []) assert.ok(!text.includes(part));
    if (expected.visible_title) {
      assert.ok(nodes.changes.textContent.includes(expected.visible_title));
      const link = nodes.changes.children[0].children[0].children[1];
      assert.equal(link.childElementCount,expected.elements_made_from_title);
    }
    checks++;
  }
}
assert.equal(checks,35);

const home = "https://github.com/dfakkeldy/freebid-civil";
const url = "https://api.github.com/repos/dfakkeldy/freebid-civil";
const header = "| UTC date | Stage and owner | Change | Evidence | Next |\n|---|---|---|---|---|";
const row = "| 2030-01-01 | 1 | [#5 · Sample change](" + home + "/pull/5) | Reviewed | [Merged abc](" + home + "/commit/abc) |";
const issue = {number:1, body:"# Progress\n\n" + header + "\n" + row + "\n\nEarlier notes"};
const parsed = tracker.registerFromIssue(issue);
assert.equal(parsed.items[0].marked_done,true);
assert.throws(() => tracker.registerFromIssue({...issue,body:header + "\n\n" + row}));
assert.equal(parsed.items[0].pull_requests[0],5);
assert.throws(() => tracker.registerFromIssue({...issue,body:issue.body.replace(home,"elsewhere")}));
assert.throws(() => tracker.registerFromIssue({...issue,body:"No register"}));
assert.equal(tracker.registerFromIssue({...issue,body:header}).items.length,0);
const calls = [];
context.fetch = async (path, options) => {
  calls.push(path);
  assert.ok(path.startsWith(url + "/"));
  assert.equal(options.credentials,"omit");
  assert.equal(options.redirect,"error");
  if (path.endsWith("/issues/1")) return {ok:true,json:async () => issue};
  const more = path.endsWith("page=1");
  return {
    ok:true,headers:{get:() => more ? '<https://other.invalid/>; rel="next"' : null},
    json:async () => [data.pull_requests[more ? "OPEN" : "MERGED"]]
  };
};
const register = await tracker.loadWork();
const evidence = await tracker.loadPulls();
assert.equal(calls.length,3);
assert.ok(calls[2].endsWith("page=2"));
assert.equal(evidence.counts.total,2);
tracker.render(register,evidence,"open");
assert.equal(nodes.changes.childElementCount,1);
assert.ok(nodes.changes.textContent.includes("#2"));
tracker.render(register,evidence,"draft");
assert.equal(nodes.changes.childElementCount,0);
assert.equal(nodes.empty.hidden,false);
console.log("Passed 24 progress examples, 35 reads, register parsing, repository scope, pagination and filtering.");
