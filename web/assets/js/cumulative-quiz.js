// «Təkrar quizi yığ» (2026-12-06): dərsdən əvvəl ƏVVƏLKİ dərslərin
// banklarından bir quiz (`POST /live/question-sets/cumulative`). Seçim
// qaydası serverdədir (`server/cumulative_quiz.py`); burada yalnız mənbə
// siyahısı və mətnlər.

import { isLiveEligible } from './bank-card.js';

/** Mənbə ola biləcək banklar, köhnədən təzəyə (sonuncu = son dərs).
 *  Kumulyativ bankın özü mənbə deyil: suallar onsuz da dərs banklarındadır. */
export function cumulativeSources(sets) {
  return sets
    .filter((set) => isLiveEligible(set) && set.material_kind !== 'cumulative')
    .sort((a, b) => (a.created_at < b.created_at ? -1 : a.created_at > b.created_at ? 1 : a.id - b.id));
}

/** Seçilmiş ID-ləri siyahının sırası ilə qaytarır (klik sırası yox). */
export function orderedSelection(sources, selectedIds) {
  const chosen = new Set(selectedIds.map(Number));
  return sources.filter((set) => chosen.has(set.id)).map((set) => set.id);
}

export function cumulativeBody({ title, ids, count }) {
  return {
    title: title.trim(),
    source_question_set_ids: ids,
    question_count: Number(count),
  };
}

export function defaultTitle(now = new Date()) {
  const dd = String(now.getDate()).padStart(2, '0');
  const mm = String(now.getMonth() + 1).padStart(2, '0');
  return `Təkrar quiz · ${dd}.${mm}.${now.getFullYear()}`;
}

/** «Dərs 1: 2 · Dərs 2: 3 · Dərs 3: 5» - hər bankdan neçə sual düşdü. */
export function perSourceLine(sources, ids, perSource) {
  const titles = new Map(sources.map((set) => [set.id, set.title]));
  return ids
    .map((id, i) => `${titles.get(id) ?? `#${id}`}: ${perSource[i] ?? 0}`)
    .join(' · ');
}

/** «Notion-dan yenilə» nəticəsi bir cümlədə (`POST /live/notion/sync`). */
export function notionSyncSummary(result) {
  const lessons = result.lessons ?? [];
  const parts = [];
  if (!lessons.length) parts.push('Notion-da hazır sual tapılmadı.');
  else {
    const changed = lessons.reduce((n, l) => n + l.created + l.updated + l.deleted, 0);
    const list = lessons.map((l) => `Dərs ${l.lesson}: ${l.question_set.question_count}`).join(' · ');
    parts.push(changed ? `Yeniləndi (${changed} dəyişiklik). ${list}` : `Dəyişiklik yoxdur. ${list}`);
  }
  const skipped = result.skipped ?? [];
  if (skipped.length) {
    const first = skipped.slice(0, 3).map((s) => `${s.key ?? '?'} (${s.error})`).join(', ');
    parts.push(`${skipped.length} sətir atlandı: ${first}${skipped.length > 3 ? '…' : ''}`);
  }
  return parts.join(' ');
}
