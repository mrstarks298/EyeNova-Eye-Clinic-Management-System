'use strict';
// Finds the printed line or table cell the doctor pointed at, so that a label fits it by itself.
// Used by paper_marks.js. All places are in percent of the page.
(() => {
  // A pixel darker than this (0 = black, 255 = white) is printed ink.
  const INK = 190;
  // How far from the pointer a line is searched for, as a part of the page height.
  const ABOVE = 0.008;
  const BELOW = 0.02;
  // The tallest space given to a label, and the shortest line worth snapping to, in percent.
  const TALLEST = 3;
  const SHORTEST = 3;

  // Returns a function that tells if a pixel of the picture is ink.
  function inkOf(image) {
    const canvas = document.createElement('canvas');
    canvas.width = image.naturalWidth;
    canvas.height = image.naturalHeight;
    const context = canvas.getContext('2d', { willReadFrequently: true });
    // Transparent parts of a PNG count as white paper.
    context.fillStyle = '#fff';
    context.fillRect(0, 0, canvas.width, canvas.height);
    context.drawImage(image, 0, 0);
    const { data } = context.getImageData(0, 0, canvas.width, canvas.height);
    return (x, y) => {
      const at = (y * canvas.width + x) * 4;
      return 0.3 * data[at] + 0.59 * data[at + 1] + 0.11 * data[at + 2] < INK;
    };
  }

  // The space standing on the line under the point, or null when there is no line there.
  function find(image, point) {
    if (!image.naturalWidth) return null;
    const { naturalWidth: width, naturalHeight: height } = image;
    const isInk = inkOf(image);
    const x = Math.min(width - 1, Math.round((point.x / 100) * width));
    const y = Math.round((point.y / 100) * height);
    const first = Math.max(3, Math.round(y - ABOVE * height));
    const last = Math.min(height - 1, Math.round(y + BELOW * height));

    // Look under the pointer first, then just above it (pointer slightly below the line).
    const rows = [];
    for (let row = y; row <= last; row += 1) rows.push(row);
    for (let row = y - 1; row >= first; row -= 1) rows.push(row);

    for (const line of rows) {
      if (!isInk(x, line)) continue;
      // Look just above the line: the space ends where the line stops or a border starts.
      let clear = line - 1;
      while (clear > line - 4 && isInk(x, clear)) clear -= 1;
      if (isInk(x, clear)) continue;
      const open = (column) => isInk(column, line) && !isInk(column, clear);
      let left = x;
      let right = x;
      while (left > 0 && open(left - 1)) left -= 1;
      while (right < width - 1 && open(right + 1)) right += 1;
      if (((right - left) / width) * 100 < SHORTEST) continue;
      // Upwards until the next ink, for example the top border of a table cell.
      let top = clear;
      while (top > 0 && line - top < (TALLEST / 100) * height && !isInk(x, top - 1)) top -= 1;
      return {
        x: (left / width) * 100,
        y: (top / height) * 100,
        w: ((right - left) / width) * 100,
        h: ((line - top) / height) * 100,
      };
    }
    return null;
  }

  window.EyeNovaPaperSnap = { find };
})();
