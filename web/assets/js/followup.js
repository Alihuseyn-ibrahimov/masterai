/* Quizdən sonra «səhvlərdən ev tapşırığı» - DOM-suz məntiq.
 * Backend: POST /live/sessions/{id}/followup (server/followup.py). */

export const FOLLOWUP_LIMITS = { count: [3, 30], days: [1, 14] };

function clampInt(value, [low, high], fallback) {
  const text = String(value).trim();
  const n = Number(text);
  if (text === '' || !Number.isInteger(n)) return fallback;
  return Math.min(high, Math.max(low, n));
}

/** Forma dəyərlərindən sorğu gövdəsi; yararsız dəyər defolta düşür. */
export function followupBody(countText, daysText) {
  return {
    question_count: clampInt(countText, FOLLOWUP_LIMITS.count, 10),
    due_days: clampInt(daysText, FOLLOWUP_LIMITS.days, 3),
  };
}

/** Uğurlu cavabdan müəllimə göstərilən bir cümlə. */
export function followupSummary(result) {
  const missed = result.missed_count;
  const total = result.question_count;
  const own = missed > 0 ? `${missed} səhv cavablanan sual` : 'səhv sual yoxdur';
  return `Ev tapşırığı verildi: «${result.title}» - ${total} sual (${own}), son tarix ${result.due_date}.`;
}
