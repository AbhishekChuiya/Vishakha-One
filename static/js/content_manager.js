document.addEventListener('DOMContentLoaded', () => {
  const form = document.querySelector('.cm-editor');
  if (form) {
    const advanced = document.querySelector('#cm-advanced-fields');
    if (advanced) form.querySelectorAll('.cm-advanced-field').forEach(field => advanced.appendChild(field));
    // After a failed save: open "Advanced options" if the problem is inside it, mark the fields and bring the summary into view.
    const summary = document.getElementById('cm-errors');
    if (summary) {
      form.querySelectorAll('.cm-field').forEach(f => { if (f.querySelector('.cm-error')) f.classList.add('cm-has-error'); });
      const hidden = document.querySelector('.cm-advanced .cm-error');
      if (hidden) { const d = document.querySelector('.cm-advanced'); if (d) d.open = true; }
      summary.scrollIntoView({ block: 'start' }); summary.focus({ preventScroll: true });
      summary.querySelectorAll('[data-goto]').forEach(a => a.addEventListener('click', e => {
        const el = document.getElementById(a.dataset.goto); if (!el) return;
        e.preventDefault(); const d = el.closest('details'); if (d) d.open = true;
        el.scrollIntoView({ block: 'center', behavior: 'smooth' }); el.focus({ preventScroll: true });
      }));
    }
    const schedule = form.querySelector('[name="save_action"][value="schedule"]');
    if (schedule) schedule.addEventListener('click', () => {
      const details = document.querySelector('.cm-advanced');
      if (details) details.open = true;
    });
    form.querySelectorAll('input[type="file"]').forEach(input => {
      input.addEventListener('change', () => {
        const target = form.querySelector('[data-preview-for="' + input.id + '"]');
        if (!target) return;
        const file = input.files && input.files[0];
        if (!file) { target.hidden = true; return; }
        if (target.tagName === 'IMG') {
          if (!file.type.startsWith('image/')) { target.hidden = true; return; }
          if (target.dataset.objectUrl) URL.revokeObjectURL(target.dataset.objectUrl);
          const url = URL.createObjectURL(file);
          target.dataset.objectUrl = url;
          target.src = url;
          target.hidden = false;
        } else target.textContent = 'Selected: ' + file.name;
      });
    });
    const publish = form.querySelector('[data-confirm-publish]');
    if (publish) publish.addEventListener('click', event => {
      if (!window.confirm('Publish this content to the employee portal now?')) event.preventDefault();
    });
    form.addEventListener('submit', event => {
      if (event.defaultPrevented) return;
      const button = event.submitter;
      // A disabled submit button is NOT included in POST. Previously this
      // caused Publish now to silently fall back to draft.
      if (button && button.name === 'save_action') {
        let hidden = form.querySelector('input[type="hidden"][name="save_action"]');
        if (!hidden) {
          hidden = document.createElement('input');
          hidden.type = 'hidden'; hidden.name = 'save_action'; form.appendChild(hidden);
        }
        hidden.value = button.value;
      }
      if (button) {
        button.textContent = 'Saving…';
        // Delay disabling until the browser has collected form values.
        setTimeout(() => { button.disabled = true; }, 0);
      }
    });
  }
  document.querySelectorAll('[data-confirm-toggle]').forEach(button => {
    button.addEventListener('click', event => {
      const action = button.dataset.confirmToggle;
      if (!window.confirm(action === 'publish' ? 'Publish this item now?' : 'Unpublish this item? Employees will no longer see it.')) event.preventDefault();
    });
  });
});

document.querySelectorAll('[data-toggle-password]').forEach(btn => btn.addEventListener('click', () => { const input = document.getElementById('id_password'); if (!input) return; input.type = input.type === 'password' ? 'text' : 'password'; btn.textContent = input.type === 'password' ? 'Show' : 'Hide'; }));


// ---- polls / surveys / quizzes: question editor ----
document.addEventListener('DOMContentLoaded', () => {
  const box = document.querySelector('[data-questions]'); if (!box) return;
  const kind = document.querySelector('[name="kind"]');
  const qs = Array.from(box.querySelectorAll('[data-q]'));
  const filled = q => Array.from(q.querySelectorAll('input[type=text], textarea, input[type=number]')).some(i => i.value.trim());
  const hasError = q => q.querySelector('.cm-error');
  let shown = 0;
  qs.forEach(q => { if (filled(q) || hasError(q)) shown++; });
  shown = Math.max(shown, 1);
  const refresh = () => {
    qs.forEach((q, i) => { q.hidden = i >= shown; });
    const add = box.querySelector('[data-add-question]'); if (add) add.hidden = shown >= qs.length;
  };
  const sync = () => {
    const quiz = kind && kind.value === 'quiz';
    qs.forEach(q => {
      const type = q.querySelector('select'); const text = type && type.value === 'text';
      const opts = q.querySelector('[data-options]'), cor = q.querySelector('[data-correct]');
      if (opts) opts.hidden = !!text; if (cor) cor.hidden = !!text || !quiz;
    });
    const anon = document.querySelector('[name="anonymous"]'); const wrap = anon && anon.closest('.cm-field');
    if (wrap) wrap.hidden = quiz;
    const show = document.querySelector('[name="show_correct_answers"]'); const w2 = show && show.closest('.cm-field');
    if (w2) w2.hidden = !quiz;
  };
  box.addEventListener('change', sync); if (kind) kind.addEventListener('change', sync);
  const add = box.querySelector('[data-add-question]'); if (add) add.addEventListener('click', () => { shown = Math.min(shown + 1, qs.length); refresh(); });
  refresh(); sync();
});


// ---- bulk select: tick rows (shift-click ticks a range), act on all ticked items ----
document.addEventListener('DOMContentLoaded', () => {
  const bar = document.querySelector('[data-bulk]'); if (!bar) return;
  const items = Array.from(document.querySelectorAll('[data-bulk-item]'));
  const all = document.querySelector('[data-bulk-all]');
  const count = bar.querySelector('[data-bulk-count]');
  let last = null;
  const refresh = () => {
    const ticked = items.filter(i => i.checked);
    count.textContent = ticked.length; bar.hidden = ticked.length === 0;
    items.forEach(i => { const tr = i.closest('tr'); if (tr) tr.classList.toggle('is-selected', i.checked); });
    if (all) { all.checked = ticked.length > 0 && ticked.length === items.length; all.indeterminate = ticked.length > 0 && ticked.length < items.length; }
  };
  items.forEach((i, n) => i.addEventListener('click', e => {
    if (e.shiftKey && last !== null) { const [a, b] = [Math.min(last, n), Math.max(last, n)]; for (let k = a; k <= b; k++) items[k].checked = i.checked; }
    last = n; refresh();
  }));
  if (all) all.addEventListener('change', () => { items.forEach(i => { i.checked = all.checked; }); refresh(); });
  const clear = bar.querySelector('[data-bulk-clear]'); if (clear) clear.addEventListener('click', () => { items.forEach(i => { i.checked = false; }); refresh(); });
  bar.addEventListener('submit', e => {
    const btn = e.submitter; const msg = btn && btn.getAttribute('data-confirm');
    if (msg && !window.confirm(msg)) e.preventDefault();
  });
  refresh();
});
