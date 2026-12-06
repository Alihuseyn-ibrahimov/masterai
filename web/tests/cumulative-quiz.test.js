import { describe, test } from 'node:test';
import assert from 'node:assert/strict';

import {
  cumulativeBody, cumulativeSources, defaultTitle, notionSyncSummary, orderedSelection, perSourceLine,
} from '../assets/js/cumulative-quiz.js';

const bank = (id, created, extra = {}) => ({
  id, title: `Dərs ${id}`, status: 'ready', bank_kind: 'practice', question_count: 10,
  material_kind: 'import', created_at: created, ...extra,
});

describe('təkrar quiz forması', () => {
  test('mənbələr köhnədən təzəyə, yalnız uyğun banklar', () => {
    const sets = [
      bank(3, '2026-12-03'), bank(1, '2026-12-01'), bank(2, '2026-12-02'),
      bank(4, '2026-12-04', { material_kind: 'cumulative' }),
      bank(5, '2026-12-05', { status: 'processing' }),
      bank(6, '2026-12-06', { question_count: 0 }),
      bank(7, '2026-12-07', { bank_kind: 'reading' }),
    ];
    assert.deepEqual(cumulativeSources(sets).map((s) => s.id), [1, 2, 3]);
  });

  test('seçim siyahı sırası ilə gedir, klik sırası ilə yox', () => {
    const sources = cumulativeSources([bank(1, 'a'), bank(2, 'b'), bank(3, 'c')]);
    assert.deepEqual(orderedSelection(sources, ['3', '1']), [1, 3]);
  });

  test('sorğu gövdəsi', () => {
    assert.deepEqual(cumulativeBody({ title: ' T ', ids: [1, 2], count: '12' }), {
      title: 'T', source_question_set_ids: [1, 2], question_count: 12,
    });
  });

  test('defolt başlıq tarixlidir', () => {
    assert.equal(defaultTitle(new Date(2026, 11, 6)), 'Təkrar quiz · 06.12.2026');
  });

  test('hər bankdan neçə sual', () => {
    const sources = [bank(1, 'a'), bank(2, 'b')];
    assert.equal(perSourceLine(sources, [1, 2], [3, 5]), 'Dərs 1: 3 · Dərs 2: 5');
  });
});

describe('Notion sinxronu', () => {
  const lesson = (n, count, created = 0, updated = 0, deleted = 0) => ({
    lesson: n, question_set: { question_count: count }, created, updated, deleted,
  });

  test('dəyişiklik sayı və dərslər', () => {
    assert.equal(
      notionSyncSummary({ lessons: [lesson(2, 20, 1), lesson(3, 30, 0, 2)], skipped: [] }),
      'Yeniləndi (3 dəyişiklik). Dərs 2: 20 · Dərs 3: 30',
    );
  });

  test('dəyişiklik yoxdur, atlanan sətirlər göstərilir', () => {
    const text = notionSyncSummary({
      lessons: [lesson(2, 20)],
      skipped: [{ key: 'q2-21', error: 'Açar boşdur' }],
    });
    assert.equal(text, 'Dəyişiklik yoxdur. Dərs 2: 20 1 sətir atlandı: q2-21 (Açar boşdur)');
  });

  test('boş nəticə', () => {
    assert.equal(notionSyncSummary({ lessons: [], skipped: [] }), 'Notion-da hazır sual tapılmadı.');
  });
});
