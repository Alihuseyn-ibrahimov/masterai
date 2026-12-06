import test from 'node:test';
import assert from 'node:assert/strict';
import { followupBody, followupSummary } from '../assets/js/followup.js';

test('followupBody: defolt, sərhəd və yararsız dəyər', () => {
  assert.deepEqual(followupBody('', ''), { question_count: 10, due_days: 3 });
  assert.deepEqual(followupBody('2', '99'), { question_count: 3, due_days: 14 });
  assert.deepEqual(followupBody('100', '0'), { question_count: 30, due_days: 1 });
  assert.deepEqual(followupBody('abc', '2.5'), { question_count: 10, due_days: 3 });
  assert.deepEqual(followupBody('12', '5'), { question_count: 12, due_days: 5 });
});

test('followupSummary: başlıq, say və tarix mətndədir', () => {
  const text = followupSummary({ title: 'Təkrar', question_count: 8, missed_count: 5, due_date: '2026-12-09' });
  assert.ok(text.includes('Təkrar') && text.includes('8 sual') && text.includes('5 səhv') && text.includes('2026-12-09'));
});
