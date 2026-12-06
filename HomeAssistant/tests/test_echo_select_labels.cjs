const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');
let Card;
vm.runInNewContext(fs.readFileSync(__dirname + '/../frontend/echo-select-row.js', 'utf8'), {
  HTMLElement: class {},
  window: {loadCardHelpers: () => new Promise(() => {})},
  customElements: {get: () => undefined, define: (_, c) => {Card = c}},
});
const card = Object.create(Card.prototype);
for (const entity of ['input_select.echo_media_player', 'input_select.echo_show_7_owner_media_player']) {
  card._config = {entity};
  assert.equal(card._optionLabel('Kitchen'), 'Kitchen - Sonos');
  assert.equal(card._optionLabel('Kitchen - Echo Show 8'), 'Kitchen - Echo Show 8');
}
card._config = {entity: 'select.echo_recent_music'};
assert.equal(card._optionLabel('Kitchen'), 'Kitchen');
card._config = {entity: 'input_select.echo_media_player', option_labels: {Kitchen: 'Custom label'}};
assert.equal(card._optionLabel('Kitchen'), 'Custom label');
console.log('Speaker labels clarified without changing helper values or recent music names');
