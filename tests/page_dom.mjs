// A small stand-in for the parts of a browser page that room/page.mjs uses.
// Text can only become text here. Any attempt to parse markup throws.
export class Element {
  children = [];
  attributes = {};
  words = '';
  className = '';
  id = '';
  type = '';
  value = '';
  hidden = false;
  disabled = false;
  readOnly = false;
  onclick = null;
  oninput = null;
  constructor(tag, page) {
    this.tag = tag;
    this.page = page;
    Object.seal(this);
  }
  append(...nodes) {
    for (const node of nodes) {
      if (!(node instanceof Element)) throw new TypeError('Only elements may be appended');
      node.remove();
      this.children.push(node);
    }
  }
  remove() {
    for (const parent of this.page.made) {
      const at = parent.children.indexOf(this);
      if (at >= 0) parent.children.splice(at, 1);
    }
  }
  replaceChildren(...nodes) { this.children = []; this.words = ''; this.append(...nodes); }
  setAttribute(name, value) {
    if (/^on|^style$|^src|^href/.test(name)) throw new Error('Unexpected attribute ' + name);
    this.attributes[name] = String(value);
  }
  focus() { this.page.focused = this; }
  contains(node) { return [...this.all()].includes(node); }
  get isConnected() { return this.page.roots.some(root => root.contains(this)); }
  get textContent() { return this.words + this.children.map(node => node.textContent).join(''); }
  set textContent(value) { this.children = []; this.words = String(value); }
  set innerHTML(_) { throw new Error('Text was parsed as markup'); }
  set outerHTML(_) { throw new Error('Text was parsed as markup'); }
  insertAdjacentHTML() { throw new Error('Text was parsed as markup'); }

  *all() {
    yield this;
    for (const node of this.children) yield* node.all();
  }
  // What a reader sees. Hidden parts and closed boxes are still found by all().
  get visible() {
    if (this.hidden) return '';
    return [this.words, ...this.children.map(node => node.visible)].filter(Boolean).join('\n');
  }
  get html() {
    const escape = text => String(text).replace(/[&<>"]/g,
      c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' })[c]);
    const names = { id: this.id, class: this.className, type: this.type, ...this.attributes };
    const flags = { hidden: this.hidden, disabled: this.disabled, readonly: this.readOnly };
    return `<${this.tag}` +
      Object.entries(names).filter(([, v]) => v !== '').map(([k, v]) => ` ${k}="${escape(v)}"`).join('') +
      Object.entries(flags).filter(([, v]) => v).map(([k]) => ' ' + k).join('') + '>' +
      escape(this.tag === 'textarea' ? this.value : this.words) +
      this.children.map(node => node.html).join('') + `</${this.tag}>`;
  }
}

export function makePage(ids, policy) {
  const page = { made: [], roots: [], focused: null };
  const make = tag => {
    const element = new Element(tag, page);
    page.made.push(element);
    return element;
  };
  const fixed = Object.fromEntries(ids.map(id => [id, Object.assign(make('div'), { id })]));
  page.roots = Object.values(fixed);
  return {
    page,
    fixed,
    document: {
      createElement: make,
      body: null,
      get activeElement() { return page.focused; },
      getElementById: id => fixed[id] ?? null,
      querySelector: selector => {
        if (selector !== 'meta[http-equiv="Content-Security-Policy"]') throw new Error('Unexpected selector');
        return policy === null ? null : { content: policy };
      },
    },
  };
}
