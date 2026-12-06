// Sual mətnində kod (2026-12-06). Notion-dan gələn Python sualları
// «Bu kod nə çap edir?» + ```py ... ``` blokundan ibarətdir. Əvvəl mətn
// `textContent` ilə yazılırdı və sətir sınmaları/girintilər itirdi: kod
// oxunmaz olurdu. İndi ``` blok kod sətirlərini, `tək` dırnaq isə sətir
// içi kodu ayırır. Hər hissə yenə `textContent` ilə yazılır (innerHTML yox).

const FENCE = /```[\w+-]*[ \t]*\n?([\s\S]*?)```/g;
const INLINE = /`([^`\n]+)`/g;

export function splitQuestion(text) {
  const parts = [];
  const source = String(text ?? '');
  let last = 0;
  for (const match of source.matchAll(FENCE)) {
    if (match.index > last) parts.push({ kind: 'text', value: source.slice(last, match.index) });
    parts.push({ kind: 'code', value: match[1].replace(/\n+$/, '') });
    last = match.index + match[0].length;
  }
  if (last < source.length) parts.push({ kind: 'text', value: source.slice(last) });
  return parts
    .map((p) => (p.kind === 'text' ? { kind: 'text', value: p.value.replace(/^\n+|\n+$/g, '') } : p))
    .filter((p) => p.value.length > 0);
}

export function splitInline(text) {
  const parts = [];
  let last = 0;
  for (const match of text.matchAll(INLINE)) {
    if (match.index > last) parts.push({ kind: 'text', value: text.slice(last, match.index) });
    parts.push({ kind: 'inline', value: match[1] });
    last = match.index + match[0].length;
  }
  if (last < text.length) parts.push({ kind: 'text', value: text.slice(last) });
  return parts;
}

// `el` - <h2 class="quiz-question"> və ya <p>; içinə yalnız <span>/<code>
// qoyulur (başlıq elementində <pre> keçərsiz HTML olardı).
export function renderQuestionText(el, text, doc = globalThis.document) {
  el.replaceChildren();
  for (const part of splitQuestion(text)) {
    if (part.kind === 'code') {
      const code = doc.createElement('code');
      code.className = 'question-code';
      code.textContent = part.value;
      el.append(code);
      continue;
    }
    const span = doc.createElement('span');
    span.className = 'question-text';
    for (const piece of splitInline(part.value)) {
      if (piece.kind === 'inline') {
        const code = doc.createElement('code');
        code.className = 'question-code--inline';
        code.textContent = piece.value;
        span.append(code);
      } else {
        span.append(doc.createTextNode(piece.value));
      }
    }
    el.append(span);
  }
}
