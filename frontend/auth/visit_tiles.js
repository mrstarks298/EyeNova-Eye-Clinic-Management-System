'use strict';
// Earlier visits as small calendar squares, newest first. Clicking a date shows that visit
// below the squares; clicking it again closes it. Used by the doctor's "Last visit" panel and
// by the staff's patient screen. Styled by visit_tiles.css.
(() => {
  // Makes a button of the given class that runs onClick.
  function button(className, onClick) {
    const node = document.createElement('button');
    node.type = 'button';
    node.className = className;
    node.addEventListener('click', onClick);
    return node;
  }

  // One square: the month above the day number. date: 'yyyy-mm-dd'.
  function tile(date, onClick) {
    const day = new Date(`${date}T12:00:00`);
    const square = button('date-tile', onClick);
    square.setAttribute('aria-label', date.split('-').reverse().join('-'));
    square.setAttribute('aria-pressed', 'false');
    const month = document.createElement('small');
    month.textContent = day.toLocaleDateString('en-GB', { month: 'short', year: '2-digit' });
    const number = document.createElement('b');
    number.textContent = day.getDate();
    square.append(month, number);
    return square;
  }

  // Keeps the squares after the first `count` behind an "Older" button.
  function hideOlder(row, squares, count) {
    const older = squares.slice(count);
    if (!older.length) return;
    older.forEach((square) => (square.hidden = true));
    const more = button('ghost', () => {
      older.forEach((square) => (square.hidden = false));
      more.remove();
    });
    more.textContent = `Older (${older.length})`;
    row.append(more);
  }

  // Draws the squares in `container`. visits: [{ date: 'yyyy-mm-dd', body: element }].
  function show(container, visits, count = 5) {
    const row = document.createElement('div');
    row.className = 'date-tiles';
    const opened = document.createElement('div');
    const squares = visits.map(({ date, body }) => {
      const square = tile(date, () => {
        const open = square.getAttribute('aria-pressed') !== 'true';
        squares.forEach((other) =>
          other.setAttribute('aria-pressed', String(open && other === square)),
        );
        opened.replaceChildren(...(open ? [body] : []));
      });
      return square;
    });
    row.append(...squares);
    hideOlder(row, squares, count);
    container.replaceChildren(row, opened);
  }

  window.EyeNovaVisitTiles = { show };
})();
