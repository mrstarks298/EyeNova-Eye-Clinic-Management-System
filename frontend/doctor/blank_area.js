'use strict';
// Finds the largest empty rectangle on a picture of prescription paper.
// Taken from the method in the source file. Used by prescription_paper.js.
//
// How it works:
//   1. inkGrid()  - shrinks the picture to small squares and marks the printed ones
//   2. largest()  - finds the biggest rectangle of unmarked squares
(() => {
  const GRID_WIDTH = 160;
  const SAMPLES = 3; // each small square is checked at 3 x 3 points
  const EDGE = 2; // squares at the page edge are never used

  // Marks every small square that has printing on it (darker or more coloured than the paper).
  function inkGrid(image) {
    const height = Math.max(
      40,
      Math.round((GRID_WIDTH * image.naturalHeight) / image.naturalWidth),
    );
    const canvas = document.createElement('canvas');
    canvas.width = GRID_WIDTH * SAMPLES;
    canvas.height = height * SAMPLES;
    const context = canvas.getContext('2d');
    context.fillStyle = '#fff';
    context.fillRect(0, 0, canvas.width, canvas.height);
    context.drawImage(image, 0, 0, canvas.width, canvas.height);
    const data = context.getImageData(0, 0, canvas.width, canvas.height).data;
    const light = new Uint8Array(canvas.width * canvas.height);
    const counts = new Uint32Array(256);
    for (let i = 0; i < light.length; i++) {
      light[i] = (data[i * 4] * 299 + data[i * 4 + 1] * 587 + data[i * 4 + 2] * 114) / 1000;
      counts[light[i]]++;
    }
    // The paper's own brightness is the middle value of the whole picture.
    let seen = 0,
      paper = 255;
    for (let value = 0; value < 256; value++) {
      seen += counts[value];
      if (seen >= light.length / 2) {
        paper = value;
        break;
      }
    }
    const darkest = Math.max(paper, 170) - 45;
    const ink = new Uint8Array(GRID_WIDTH * height);
    for (let gy = 0; gy < height; gy++) {
      for (let gx = 0; gx < GRID_WIDTH; gx++) {
        if (gx < EDGE || gy < EDGE || gx >= GRID_WIDTH - EDGE || gy >= height - EDGE) {
          ink[gy * GRID_WIDTH + gx] = 1;
          continue;
        }
        let marked = 0;
        for (let y = 0; y < SAMPLES; y++) {
          for (let x = 0; x < SAMPLES; x++) {
            const point = (gy * SAMPLES + y) * canvas.width + gx * SAMPLES + x;
            const [r, g, b] = data.subarray(point * 4, point * 4 + 3);
            if (light[point] < darkest || Math.max(r, g, b) - Math.min(r, g, b) > 50) marked++;
          }
        }
        ink[gy * GRID_WIDTH + gx] = marked >= 2 ? 1 : 0;
      }
    }
    return { ink, height };
  }

  // Row by row, finds the largest rectangle without ink.
  function largest({ ink, height }) {
    const columns = new Int32Array(GRID_WIDTH);
    let best = { area: 0 };
    for (let y = 0; y < height; y++) {
      for (let x = 0; x < GRID_WIDTH; x++)
        columns[x] = ink[y * GRID_WIDTH + x] ? 0 : columns[x] + 1;
      const stack = [];
      for (let x = 0; x <= GRID_WIDTH; x++) {
        const tall = x < GRID_WIDTH ? columns[x] : 0;
        let start = x;
        while (stack.length && stack[stack.length - 1][1] >= tall) {
          const [left, rows] = stack.pop();
          const area = rows * (x - left);
          if (area > best.area) best = { area, x: left, width: x - left, rows, y: y - rows + 1 };
          start = left;
        }
        stack.push([start, tall]);
      }
    }
    return best;
  }

  // Returns the empty area in percent of the page, or null when none is clear enough.
  function find(image) {
    const grid = inkGrid(image);
    const best = largest(grid);
    if (best.area < GRID_WIDTH * grid.height * 0.06) return null;
    const percent = (value, total) => Math.round((value / total) * 1000) / 10;
    return {
      left: percent(best.x + 1, GRID_WIDTH),
      top: percent(best.y + 1, grid.height),
      width: percent(best.width - 2, GRID_WIDTH),
      height: percent(best.rows - 2, grid.height),
    };
  }

  window.EyeNovaBlankArea = { find };
})();
