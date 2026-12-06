/* MasterAI maskotu: eynəkli fil (2026-12-06; əvvəl bayquş idi, 2026-11-02
 * «Dəftər + maskot» Faza 2). API və vəziyyətlər dəyişmədi, yalnız forma.
 *
 * NİYƏ: sayt «əsl tədris tətbiqi» hissi versin deyə məhsulun öz personajı
 * olmalıdır. Fil boş siyahıda, AI hazırlayanda və quiz cavabında
 * reaksiya verir; masaüstündə gözləri kursoru izləyir. İlham: MotionSites
 * «Playful Idea» (orada video kadrları çəkilir, burada SVG - fayl kiçik,
 * kitabxana yoxdur).
 *
 * İstifadə:
 *   <span class="mascot" data-mascot="idle"></span>
 *   mountMascots(document, window)        // hamısını çəkir, gözləri izlədir
 *   setMascotState(el, 'happy')           // reaksiya
 *
 * Rənglər CSS-dədir (`.mascot__*`, tokenlərlə); burada yalnız forma.
 * Maskot bəzəkdir: `aria-hidden`. Mənası olan yerdə yanında mətn olmalıdır.
 */

/** Vəziyyətlər: gözləyir, sevinir (düzgün), təəccüblənir (səhv),
 *  düşünür (AI hazırlayır), yatır (boş siyahı). */
export const MASCOT_STATES = ['idle', 'happy', 'surprised', 'thinking', 'sleep'];

/** Göz yuvalarının mərkəzi və bəbəyin gedə biləcəyi radius (viewBox vahidi). */
export const EYES = [{ x: 42, y: 56 }, { x: 78, y: 56 }];
export const PUPIL_RANGE = 5;
/** Kursor bu qədər piksel uzaqda olanda bəbək tam kənara çatır. */
const FULL_LOOK_DISTANCE = 240;

/** Vəziyyətə görə sabit baxış (izləmə yalnız `idle`-da işləyir). */
const FIXED_LOOK = {
  thinking: { x: 3, y: -4 },
  surprised: { x: 0, y: 0 },
};

export function normalizeState(state) {
  return MASCOT_STATES.includes(state) ? state : 'idle';
}

/**
 * Bəbəyin sürüşməsi: göz mərkəzindən kursora istiqamət, uzunluğu
 * məsafə ilə artır və `range`-də kəsilir (yaxın kursor - kiçik hərəkət,
 * əks halda göz ən kiçik hərəkətdə «tullanar»).
 */
export function pupilOffset(dx, dy, range = PUPIL_RANGE, full = FULL_LOOK_DISTANCE) {
  const distance = Math.hypot(dx, dy);
  if (distance < 1) return { x: 0, y: 0 };
  const length = range * Math.min(1, distance / full);
  return { x: (dx / distance) * length, y: (dy / distance) * length };
}

const SVG = `
<svg viewBox="0 0 120 130" aria-hidden="true" focusable="false">
  <g class="mascot__figure">
    <g class="mascot__ear mascot__ear--left">
      <path class="mascot__ear-outer" d="M34 30 C12 12 -4 34 0 60 C3 84 18 100 34 88 Z"/>
      <path class="mascot__ear-inner" d="M28 40 C14 30 6 44 8 62 C10 77 18 86 28 80 Z"/>
    </g>
    <g class="mascot__ear mascot__ear--right">
      <path class="mascot__ear-outer" d="M86 30 C108 12 124 34 120 60 C117 84 102 100 86 88 Z"/>
      <path class="mascot__ear-inner" d="M92 40 C106 30 114 44 112 62 C110 77 102 86 92 80 Z"/>
    </g>
    <path class="mascot__body" d="M60 16 C86 16 100 34 100 58 C100 74 96 84 91 92 C96 102 98 112 96 120 Q95 126 88 126 L32 126 Q25 126 24 120 C22 112 24 102 29 92 C24 84 20 74 20 58 C20 34 34 16 60 16 Z"/>
    <ellipse class="mascot__belly" cx="60" cy="110" rx="20" ry="13"/>
    <path class="mascot__toes" d="M30 126 a5 5 0 0 1 10 0 Z M80 126 a5 5 0 0 1 10 0 Z"/>
    <path class="mascot__tusk" d="M49 74 C43 80 43 88 47 92 C49 86 51 81 54 77 Z"/>
    <path class="mascot__tusk" d="M71 74 C77 80 77 88 73 92 C71 86 69 81 66 77 Z"/>
    <circle class="mascot__socket" cx="42" cy="56" r="15"/>
    <circle class="mascot__socket" cx="78" cy="56" r="15"/>
    <path class="mascot__bridge" d="M57 55 Q60 51 63 55"/>
    <g class="mascot__look">
      <g class="mascot__pupil"><circle cx="42" cy="56" r="6"/><circle class="mascot__glint" cx="44" cy="54" r="2"/></g>
      <g class="mascot__pupil"><circle cx="78" cy="56" r="6"/><circle class="mascot__glint" cx="80" cy="54" r="2"/></g>
    </g>
    <path class="mascot__lids mascot__lids--happy" d="M33 59 Q42 49 51 59 M69 59 Q78 49 87 59"/>
    <path class="mascot__lids mascot__lids--sleep" d="M33 56 Q42 62 51 56 M69 56 Q78 62 87 56"/>
    <g class="mascot__trunk">
      <path class="mascot__trunk-shape" d="M53 68 C51 82 51 94 55 101 C58 107 67 109 71 103 C73 99 70 96 67 98 C63 101 61 96 61 90 C61 82 64 75 67 68 Z"/>
      <path class="mascot__wrinkles" d="M53 80 h8 M53 88 h8"/>
    </g>
    <g class="mascot__trunk-up">
      <path class="mascot__mouth" d="M54 92 a6 7 0 0 0 12 0 Z"/>
      <path class="mascot__trunk-shape" d="M53 68 C52 78 56 88 64 88 C74 88 84 84 90 76 C93 72 89 69 86 72 C80 78 72 80 66 78 C63 77 64 71 67 68 Z"/>
    </g>
  </g>
  <g class="mascot__extra mascot__extra--thinking">
    <circle cx="100" cy="14" r="2.5"/><circle cx="108" cy="9" r="3"/><circle cx="116" cy="3" r="3.5"/>
  </g>
  <path class="mascot__extra mascot__extra--sleep" d="M100 4 h9 l-9 9 h9"/>
</svg>`;

/** Yer tutucunun içinə fili çəkir (bir dəfə). Statik markap: istifadəçi
 *  mətni yoxdur. */
export function renderMascot(el) {
  if (!el.querySelector('svg')) el.innerHTML = SVG;
  el.setAttribute('aria-hidden', 'true');
  setMascotState(el, el.dataset.mascot);
  return el;
}

function placePupils(el, offsets) {
  el.querySelectorAll('.mascot__pupil').forEach((pupil, i) => {
    const o = offsets[i] || { x: 0, y: 0 };
    pupil.style.transform = `translate(${o.x.toFixed(2)}px, ${o.y.toFixed(2)}px)`;
  });
}

export function setMascotState(el, state) {
  const next = normalizeState(state);
  el.dataset.mascot = next;
  const fixed = FIXED_LOOK[next];
  if (fixed) placePupils(el, [fixed, fixed]);
  else if (next !== 'idle') placePupils(el, []);
  // Reaksiya animasiyasını yenidən başlat (eyni vəziyyət ard-arda gələndə).
  el.classList.remove('mascot--react');
  void el.offsetWidth;
  el.classList.add('mascot--react');
  return next;
}

/** Ekran koordinatında kursora görə hər iki bəbəyin yeri. */
export function lookAt(rect, pointer, viewBox = { width: 120, height: 130 }) {
  const scale = rect.width / viewBox.width;
  return EYES.map((eye) => {
    const cx = rect.left + eye.x * scale;
    const cy = rect.top + eye.y * scale;
    return pupilOffset(pointer.x - cx, pointer.y - cy);
  });
}

function canFollow(win) {
  if (!win.matchMedia) return false;
  return win.matchMedia('(hover: hover) and (pointer: fine)').matches
    && !win.matchMedia('(prefers-reduced-motion: reduce)').matches;
}

/** Masaüstündə bütün maskotların gözləri kursoru izləyir. Telefonda və
 *  «hərəkəti azalt»da heç nə qoşulmur. Dayandırmaq üçün funksiya qaytarır. */
export function followPointer(doc = document, win = window) {
  if (!canFollow(win)) return () => {};
  let pointer = null;
  let frame = 0;
  const update = () => {
    frame = 0;
    if (!pointer) return;
    doc.querySelectorAll('.mascot[data-mascot="idle"]').forEach((el) => {
      const rect = el.getBoundingClientRect();
      if (rect.bottom < 0 || rect.top > win.innerHeight) return;
      placePupils(el, lookAt(rect, pointer));
    });
  };
  const move = (event) => {
    pointer = { x: event.clientX, y: event.clientY };
    if (!frame) frame = win.requestAnimationFrame(update);
  };
  win.addEventListener('pointermove', move, { passive: true });
  return () => {
    win.removeEventListener('pointermove', move);
    if (frame) win.cancelAnimationFrame(frame);
  };
}

export function mountMascots(doc = document, win = window) {
  doc.querySelectorAll('[data-mascot]').forEach(renderMascot);
  return followPointer(doc, win);
}

/**
 * Boş siyahı: yatan fil + başlıq + izah (Faza 4). Əvvəl hər səhifə öz
 * `state__icon` ikonunu `innerHTML` ilə yazırdı. Mətn `textContent` ilə
 * gedir, fil dərhal çəkilir (ayrıca `mountMascots` lazım deyil).
 */
export function createEmptyState({ title, text = '', state = 'sleep' }, doc = document) {
  const box = doc.createElement('div');
  box.className = 'state';
  const mascot = doc.createElement('span');
  mascot.className = 'mascot state__mascot';
  mascot.dataset.mascot = state;
  renderMascot(mascot);
  const heading = doc.createElement('div');
  heading.className = 'state__title';
  heading.textContent = title;
  box.append(mascot, heading);
  if (text) {
    const hint = doc.createElement('div');
    hint.className = 'state__text';
    hint.textContent = text;
    box.append(hint);
  }
  return box;
}

/**
 * «AI hazırlayır» sətri: düşünən fil + izah (Faza 5). Sual bankı,
 * xülasə və AI yoxlaması fonda gedəndə müəllim boş gözləmir, kimin
 * işlədiyini görür. Mətn `textContent` ilə gedir.
 */
export function createThinking(text, doc = document) {
  const row = doc.createElement('div');
  row.className = 'thinking';
  const mascot = doc.createElement('span');
  mascot.className = 'mascot thinking__mascot';
  mascot.dataset.mascot = 'thinking';
  renderMascot(mascot);
  const line = doc.createElement('p');
  line.className = 'thinking__text';
  line.textContent = text;
  row.append(mascot, line);
  return row;
}
