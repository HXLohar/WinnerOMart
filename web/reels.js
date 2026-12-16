'use strict';

// Presentation only. Each row describes a floor's repeating visual rhythm.
// These tracks have no relationship to the Python RNG or its payout strips.
const DISPLAY_STRIPS = [
  'M1 L1 M4 L3 M3 L2 H1 L4 M2 W M1 L2 M4 L1 M3 L3 M2 L4',
  'M2 L3 M1 W H1 L2 M4 L1 M3 L4 W M2 M4 L3 H1 L2 M1 L4',
  'MYSTERY L4 M3 M1 MYSTERY L1 H1 M2 W L2 MYSTERY M4 L3 MYSTERY M2 L1 M3 L2',
  'L2 M1 H1 M3 L1 M2 W L4 M4 L3 M1 H1 L2 M4 L1 M2 M3 L4',
  'M4 M2 H1 M1 W M3 M2 M1 M4 H1 M3 M1 W M4 M3 H1 M2 M4',
  'M3 L4 H1 M2 L1 M4 M1 L2 W M3 L3 M2 H1 L4 M4 L2 M1 L1',
  'H1 MYSTERY M1 M2 W M4 MYSTERY M3 M1 H1 MYSTERY M2 M4 W M3 MYSTERY M1 M4'
].map((pattern, floor) => Array.from({length: 6}, (_, col) => {
  const strip = pattern.split(' ');
  // Offset and reverse alternate reels to break up repeated diagonals.
  const offset = col * 5 % strip.length;
  strip.push(...strip.splice(0, offset));
  if (col % 2) strip.reverse();
  if (floor >= 5 && col >= 1 && col <= 4) strip.splice(6 + col, 0, 'WHEEL_UPGRADE');
  if (floor ? col === 5 : col > 0) strip.splice(2 + col, 0, 'S');
  return strip;
}));

function planStops(grid) {
  let time = 0, scatters = 0;
  return grid.map((column, col) => {
    const anticipate = scatters >= 2;
    time += col === 0 ? 720 : anticipate ? 1120 : 165;
    scatters += column.filter(symbol => symbol === 'S').length;
    return {time, anticipate};
  });
}

function rollReel(reel, target, strip, col, turn, stop) {
  const delay = col * 32;
  const brake = stop.anticipate ? 1020 : 190;
  const cruise = stop.time - delay - brake - 100;
  const run = Math.round(cruise / 50) - 1;
  const approach = stop.anticipate ? 10 : 2;
  const distance = run + approach;
  const track = node('div', undefined, 'reel-track');
  // Downward motion: the four authoritative result cells enter from above.
  // Copy only intermediate artwork from the repeating strip, never search for a stop.
  track.append(...target.children);
  const offset = (turn * 7 + col * 3) % strip.length;
  for (let n = 0; n < distance - 4; n++) {
    const symbol = strip[(offset + n) % strip.length];
    const image = node('img', undefined, 'passing-symbol');
    image.src = 'assets/symbol-' + symbol + '.png';
    image.alt = '';
    track.append(image);
  }
  track.append(...reel.children);
  reel.append(track);
  reel.classList.add('rolling');
  const duration = stop.time - delay;
  const frame = (ms, rows, easing = 'linear') => ({
    offset: ms / duration, transform: 'translateY(' + (-25 * rows) + '%)', easing
  });
  return track.animate([
    frame(0, distance, 'cubic-bezier(.45,0,.75,.5)'),
    frame(110, distance - 1),
    frame(cruise, approach, 'cubic-bezier(.33,.67,.66,1)'),
    frame(duration - 100, -.075, 'ease-out'),
    frame(duration, 0)
  ], {duration, delay, fill:'both'});
}

// Simulate in cell widths per 1/60 s. Interpolating these samples keeps
// gravity and drag consistent on 60 Hz, 120 Hz and slower displays.
const STAR_STEPS = 48;
function starPath(angle) {
  let x = 0, y = 0;
  let vx = .112 * Math.cos(angle), vy = .112 * Math.sin(angle);
  const frames = [];
  for (let step = 0; step <= STAR_STEPS; step++) {
    frames.push({x, y});
    x += vx;
    y += vy;
    vx *= .9;
    vy += .0054;
  }
  return frames;
}

function burstScatter(cell) {
  const box = cell.getBoundingClientRect();
  const unit = Math.min(box.width, box.height);
  const burst = node('div', undefined, 'scatter-burst');
  burst.setAttribute('aria-hidden', 'true');
  Object.assign(burst.style, {
    left: box.left + box.width / 2 + 'px', top: box.top + box.height / 2 + 'px',
    fontSize: unit + 'px'
  });
  document.body.append(burst);
  const flights = [];
  const count = 18;
  for (let i = 0; i < count; i++) {
    const star = node('span');
    burst.append(star);
    const angle = (i + .3) * 2 * Math.PI / count;
    const frames = starPath(angle).map(({x, y}, step) => {
      const t = step / STAR_STEPS;
      const spin = angle + (i % 2 ? 1 : -1) * t * 5;
      return {
        transform: `translate(${x}em, ${y}em) rotate(${spin}rad) scale(${1 - .65*t*t})`,
        opacity: Math.min(1, (1 - t) * 2.6)
      };
    });
    flights.push(star.animate(frames, STAR_STEPS * 1000 / 60).finished);
  }
  return Promise.allSettled(flights).then(() => burst.remove());
}

async function spinReels(round, turn) {
  const board = $('board');
  const grid = round.original;
  const stops = planStops(grid);
  const reels = [...board.children];
  const animations = [];
  const reduced = matchMedia('(prefers-reduced-motion: reduce)').matches;
  $('line-overlay').replaceChildren();
  board.querySelectorAll('.winning').forEach(cell => cell.classList.remove('winning'));
  board.setAttribute('aria-busy','true');
  try {
    if (reduced) {
      await pause(30);
      return;
    }
    reels.forEach((reel, col) => {
      const target = makeReel(grid[col], col, round.coin_cells, round.multipliers);
      animations.push(rollReel(reel, target, DISPLAY_STRIPS[round.floor][col], col, turn, stops[col]));
    });
    let lastBurst;
    for (const [col, reel] of reels.entries()) {
      if (stops[col].anticipate) {
        board.classList.add('anticipating');
        reel.classList.add('spotlight');
      }
      await animations[col].finished;
      const track = reel.firstElementChild;
      reel.replaceChildren(...Array.from(track.children).slice(0,4));
      reel.classList.remove('rolling','spotlight');
      reel.classList.add('landed');
      animations[col].cancel();
      // Only an actual stopped star counts. Neither passing art nor the
      // previous spin's cells can trigger this effect.
      if (stops[col].anticipate) {
        const scatter = reel.querySelector('.scatter');
        if (scatter) lastBurst = burstScatter(scatter);
      }
    }
    if (lastBurst) await lastBurst;
    else if (stops.some(stop => stop.anticipate)) await pause(180);
  } finally {
    animations.forEach(animation => animation.cancel());
    board.classList.remove('anticipating');
    board.removeAttribute('aria-busy');
    drawBoard(grid, round.coin_cells, round.multipliers);
  }
}
