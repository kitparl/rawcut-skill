/** Test timeline event handlers without a browser, disk writes or a network. */
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import vm from 'node:vm';

const html = readFileSync(new URL('../scripts/rawcut/review.html', import.meta.url), 'utf8');
const script = html.split('<script>')[1].split('</script>')[0];
class Element {
  children = [];
  style = {};
  value = '';
  currentTime = 0;
  clientWidth = 800;
  pause() { this.paused = true; }
  focus() { document.activeElement = this; this.onfocus(); }
  getBoundingClientRect() { return {left: 5}; }
  append(...items) { this.children.push(...items); }
  replaceChildren() { this.children = []; }
  querySelectorAll() { return []; }
}

const form = new Element();
const nodes = Object.fromEntries([...html.matchAll(/id="([^"]+)"/g)].map(([, id]) => [id, new Element()]));
const notes = [];
const document = {
  getElementById: id => nodes[id],
  createElement: () => new Element(),
  querySelector: sel => sel === 'form' ? form : null,
};
async function fetch(path, options) {
  assert.equal(path, 'comments');
  if (!options) return {json: async () => ({video:'v.mp4', comments:[...notes], duration:10})};
  const data = JSON.parse(options.body);
  notes.push(data);
  return {ok:true, json:async () => data};
}
vm.runInNewContext(script, {document, fetch});
await new Promise(resolve => setImmediate(resolve));
nodes.rail.onclick({clientX:205});
assert.equal(nodes.player.currentTime, 2.5);
assert.equal(nodes.player.paused, true);
assert.equal(nodes.stamp.textContent, '00:02.50');
nodes.player.onseeked();
nodes.note.value = '<strong>Increase type</strong>';
nodes.player.currentTime = 5;
nodes.player.ontimeupdate();
await form.onsubmit({preventDefault() {}});
assert.deepEqual(notes, [{seconds:2.5, text:'<strong>Increase type</strong>'}]);
assert.equal(nodes.list.children.length, 1);
assert.equal(nodes.list.children[0].children[1], '\n<strong>Increase type</strong>');
nodes.list.children[0].onclick({stopPropagation() {}});
assert.equal(nodes.player.currentTime, 2.5);
nodes.player.currentTime = 8;
document.onkeydown({key:'c', preventDefault() {}});
assert.equal(nodes.stamp.textContent, '00:08.00');
