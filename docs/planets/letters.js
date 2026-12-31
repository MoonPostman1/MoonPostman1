(() => {
  const reader = document.querySelector('#mail .mail-reader');
  if (!reader) return;

  const list = reader.querySelector('.mail-list');
  const filter = reader.querySelector('.mail-filter select');
  const count = reader.querySelector('output');
  const entries = [...list.children].map(row => ({
    row,
    letter: row.querySelector('details'),
    heading: row.querySelector('summary')
  }));
  let visible = entries;

  function filterMonth(month) {
    filter.value = month;
    visible = entries.filter(({ row, letter }) => {
      row.hidden = !!month && row.dataset.month !== month;
      if (row.hidden) letter.open = false;
      return !row.hidden;
    });
    count.textContent = month
      ? visible.length + ' / ' + entries.length + ' 篇'
      : '共 ' + entries.length + ' 篇';
    list.scrollTop = 0;
  }

  // Limit scrolling to the mail list, keeping both the sky and the month picker still.
  function reveal(entry, alignTop) {
    const top = entry.row.getBoundingClientRect().top - list.getBoundingClientRect().top;
    const bottom = top + entry.row.offsetHeight;
    if (alignTop || top < 0 || entry.row.offsetHeight >= list.clientHeight) {
      list.scrollTop += top;
    } else if (bottom > list.clientHeight) {
      list.scrollTop += bottom - list.clientHeight;
    }
  }

  function select(entry, focus, alignTop) {
    if (!entry) return false;
    if (entry.row.hidden) filterMonth('');
    for (const other of entries) {
      if (other !== entry && other.letter.open) other.letter.open = false;
    }
    entry.letter.open = true;
    if (focus) entry.heading.focus({ preventScroll: true });
    if (list.clientHeight) reveal(entry, alignTop);
    else requestAnimationFrame(() => {
      if (entry.letter.open && list.clientHeight) reveal(entry, alignTop);
    });
    return true;
  }

  function step(direction, from = visible.find(entry => entry.letter.open)) {
    if (!visible.length || ![1, -1].includes(direction)) return false;
    const start = from ? visible.indexOf(from) : direction === 1 ? -1 : 0;
    return select(visible[(start + direction + visible.length) % visible.length], true, false);
  }

  for (const entry of entries) {
    entry.heading.addEventListener('click', event => {
      event.preventDefault();
      if (entry.letter.open) entry.letter.open = false;
      else select(entry, false, false);
    });
    entry.heading.addEventListener('keydown', event => {
      if (event.altKey || event.ctrlKey || event.metaKey || event.shiftKey) return;
      switch (event.key) {
        case 'ArrowUp': step(-1, entry); break;
        case 'ArrowDown': step(1, entry); break;
        case 'Home': select(visible[0], true, true); break;
        case 'End': select(visible[visible.length - 1], true, true); break;
        default: return;
      }
      event.preventDefault();
      event.stopPropagation();
    });
  }

  filter.addEventListener('change', () => {
    filterMonth(filter.value);
    select(visible[0], false, true);
  });
  filter.addEventListener('keydown', event => {
    if (event.key.startsWith('Arrow')) event.stopPropagation();
  });
  filter.value = '';
  reader.querySelector('.mail-filter').hidden = filter.options.length < 3;

  window.Letters = Object.freeze({
    count: entries.length,
    get index() { return entries.findIndex(entry => entry.letter.open); },
    get visibleCount() { return visible.length; },
    open(index) { return Number.isInteger(index) && select(entries[index], true, true); },
    step
  });
})();
