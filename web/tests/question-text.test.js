import { describe, test } from 'node:test';
import assert from 'node:assert/strict';

import { renderQuestionText, splitInline, splitQuestion } from '../assets/js/question-text.js';

// Kiçik saxta DOM: yalnız renderQuestionText-in işlətdiyi hissə.
function fakeDoc() {
  const make = (tag) => ({
    tagName: tag, className: '', children: [], textContent: '',
    append(...nodes) { this.children.push(...nodes); },
    replaceChildren() { this.children = []; },
  });
  return { createElement: make, createTextNode: (value) => ({ tagName: '#text', textContent: value }) };
}

describe('sual mətnində kod', () => {
  test('``` bloku ayrıca kod hissəsidir, girinti qalır', () => {
    const parts = splitQuestion('Bu kod nə çap edir?\n\n```py\nif x > 5:\n    print("B")\n```');
    assert.deepEqual(parts, [
      { kind: 'text', value: 'Bu kod nə çap edir?' },
      { kind: 'code', value: 'if x > 5:\n    print("B")' },
    ]);
  });

  test('kodsuz mətn olduğu kimi qalır', () => {
    assert.deepEqual(splitQuestion('Sadə sual?'), [{ kind: 'text', value: 'Sadə sual?' }]);
  });

  test('blokdan sonrakı mətn də saxlanılır', () => {
    const parts = splitQuestion('a\n```\nx = 1\n```\nb');
    assert.deepEqual(parts.map((p) => p.kind), ['text', 'code', 'text']);
  });

  test('tək dırnaq sətir içi koddur', () => {
    assert.deepEqual(splitInline('input() nə qaytarır: `str`?'), [
      { kind: 'text', value: 'input() nə qaytarır: ' },
      { kind: 'inline', value: 'str' },
      { kind: 'text', value: '?' },
    ]);
  });

  test('render elementləri textContent ilə yazır', () => {
    const doc = fakeDoc();
    const el = doc.createElement('h2');
    renderQuestionText(el, 'Nə çap edir `x`?\n```py\nprint(1)\n```', doc);
    assert.equal(el.children.length, 2);
    const [text, code] = el.children;
    assert.equal(text.className, 'question-text');
    assert.equal(text.children[1].className, 'question-code--inline');
    assert.equal(text.children[1].textContent, 'x');
    assert.equal(code.tagName, 'code');
    assert.equal(code.className, 'question-code');
    assert.equal(code.textContent, 'print(1)');
  });

  test('HTML işarələri mətn kimi qalır', () => {
    const doc = fakeDoc();
    const el = doc.createElement('p');
    renderQuestionText(el, '<img src=x onerror=alert(1)>', doc);
    assert.equal(el.children[0].children[0].textContent, '<img src=x onerror=alert(1)>');
  });
});
