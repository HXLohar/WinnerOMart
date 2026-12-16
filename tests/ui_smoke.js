// Runs in the isolated pywebview --smoke window.
(async () => {
  const check = (ok, message) => { if (!ok) throw new Error(message); };
  const wait = ms => new Promise(resolve => setTimeout(resolve, ms));
  const until = async (test, message) => {
    for (let i = 0; i < 300; i++) { if (test()) return; await wait(20); }
    throw new Error(message);
  };
  // The strips are visual only: a forced four-of-a-kind need not exist in them.
  check(DISPLAY_STRIPS.length === 7, 'Missing lobby or bonus strips');
  for (const [floor, strips] of DISPLAY_STRIPS.entries()) {
    check(strips.length === 6, 'Missing reel');
    for (const [col, strip] of strips.entries()) {
      check(strip.length && strip.every(s => SYMBOLS[s]), 'Invalid animation strip');
      check(strip.includes('S') === (floor ? col === 5 : col > 0), 'Invalid Scatter reel');
      check(strip.includes('WHEEL_UPGRADE') === (floor >= 5 && col > 0 && col < 5), 'Invalid wheel reel');
      if (floor === 4 || floor === 6) check(!strip.some(s => s.startsWith('L')), 'Unexpected low symbol');
    }
  }
  const grid = Array.from({length:6}, () => Array(4).fill('M1'));
  grid[1][1] = grid[5][2] = 'S';
  check(!planStops(grid).some(stop => stop.anticipate), 'Last reel must not anticipate itself');
  grid[2][3] = 'S';
  check(planStops(grid).map(stop => +stop.anticipate).join('') === '000111', 'Incorrect anticipation timing');
  const path = starPath(Math.PI / 4);
  const dx = path[1].x, dy = path[1].y;
  check(Math.abs(path[2].x - dx - .9 * dx) < 1e-9, 'Star horizontal drag');
  check(Math.abs(path[2].y - 2 * dy - .0054) < 1e-9, 'Star gravity');
  grid[3][0] = grid[4][2] = 'S';
  const nativeMedia = window.matchMedia;
  window.matchMedia = () => ({matches: false});
  const rolling = spinReels({floor:0, original:grid, coin_cells:[], multipliers:{}}, 1);
  const tracks = document.querySelectorAll('.reel-track');
  check(tracks.length === 6, 'Every reel must animate');
  for (const track of tracks) track.getAnimations()[0].finish();
  await wait(0);
  check(document.querySelectorAll('.scatter-burst').length === 3, 'Only scatters 3, 4 and 5 burst');
  await rolling;
  check(!document.querySelector('.reel-track,.spotlight,.anticipating,.scatter-burst'), 'Animation cleanup failed');
  for (const cell of document.querySelectorAll('#board .cell')) {
    check(cell.dataset.symbol === grid[cell.dataset.col][cell.dataset.row], 'Off-strip result mismatch');
  }
  render(state);
  window.matchMedia = () => ({matches: true});
  check($('coin-counter').hidden, 'Coins must be hidden in the base game');
  check($('feature-title').closest('dialog'), 'Feature text must stay in details');
  check($('buy-open').querySelector('svg'), 'Bonus buy must use a cart icon');
  for (const [id, bet] of [['bet-open',10],['bet',5]]) {
    $(id).click();
    document.querySelector('[data-bet="' + bet + '"]').click();
    await until(() => !busy && Number(state.bet) === bet, 'Bet update failed');
    check($('bet').textContent === String(bet), 'Bet label mismatch');
  }
  showBuyOptions();
  check($('buy-dialog').open && document.querySelectorAll('[data-buy]').length === 3, 'Cart must open all three purchases');
  $('buy-dialog').close();
  $('details-dialog').showModal();
  render(await api('configure_test', 42, 1, [], null));
  lock(false);
  check([$('spin-index').textContent, $('spin-total').textContent].join('/') === '1/5', 'Bonus must start at 1/5');
  check(!$('coin-counter').hidden, 'Coins must be visible during collecting floors');
  await wait(300);
  check(state.floor_spins_played === 0, 'Open dialogs must pause autoplay');
  const rows = Array.from({length: 4}, () => Array(6).fill('L1'));
  rows[0][5] = 'S';
  render(await api('queue_board', rows));
  $('details-dialog').close();
  await wait(100);
  check(!busy && state.floor_spins_played === 0, 'Autoplay must wait before the next spin');
  await until(() => busy, 'Bonus did not automatically start');
  $('details-dialog').showModal();
  await until(() => !busy, 'Automatic spin did not finish');
  check(state.floor_spins_played === 1 && state.floor_spins_total === 7, 'Scatter must update the total to seven');
  check([$('spin-index').textContent, $('spin-total').textContent].join('/') === '1/7', 'Completed first spin must show 1/7');
  await wait(300);
  check(state.floor_spins_played === 1, 'Autoplay must stay paused while details are open');
  $('details-dialog').close();
  await until(() => busy, 'Closing details must resume autoplay');
  $('details-dialog').showModal();
  await until(() => !busy, 'Resumed spin did not finish');
  check(state.floor_spins_played === 2, 'Autoplay must advance exactly once');
  render(await api('configure_test', 42, 6, [], null)); lock(false);
  check($('coin-counter').hidden, 'Floor six does not collect coins');
  render(await api('reset')); lock(false);
  $('details-dialog').close();
  await wait(300);
  check(!busy && !state.last_result, 'Base game must not auto spin');
  render(await api('configure_test',285,0,[],null));
  lock(false);
  for (const count of [10,25,50,100]) {
    $('auto-open').click();
    document.querySelector('[data-auto="' + count + '"]').click();
    check(autoRemaining === count && $('bet').disabled, 'AUTO controls out of sync');
    $('auto-open').click();
    check(!autoRemaining && !$('bet').disabled, 'Stop failed');
  }
  $('auto-open').click();
  document.querySelector('[data-auto="10"]').click();
  await until(() => busy, 'AUTO did not start');
  $('auto-open').click();
  await until(() => !busy && !state.floor, 'Stop must settle an in-flight spin');
  const settled = turn;
  await wait(350);
  check(turn === settled && !autoRemaining, 'Stop scheduled another paid spin');
  // Seed 285 produces a 1F -> 3F bonus on the 13th paid spin.
  render(await api('configure_test',285,0,[],null));
  turn = 0;
  lock(false);
  $('auto-open').click();
  document.querySelector('[data-auto="50"]').click();
  await until(() => state.floor === 1 && !busy, 'AUTO did not enter 1F');
  check(turn === 13 && autoRemaining === 37, 'Wrong count entering free spins');
  check(document.querySelector('[data-level="1"]').classList.contains('active'), 'Floor not lit');
  await until(() => state.floor === 3 && !busy, 'Elevator did not reach 3F');
  check(autoRemaining === 37 && $('floor-title').textContent.includes('3F'), 'Free spin consumed AUTO');
  await until(() => !busy && state.floor === 0, 'Bonus did not finish');
  check(autoRemaining === 37, 'Paid spin count changed during bonus');
  await until(() => autoRemaining === 36, 'Paid spins failed to resume');
  $('auto-open').click();
  await until(() => !busy, 'Resumed spin not settled');
  check(turn === 24 && !autoRemaining, 'Wrong paid turn count after resuming');
  window.matchMedia = nativeMedia;
  return 'UI_FLOW_OK';
})().then(result => { window.uiSmokeResult = result; })
  .catch(error => { window.uiSmokeError = error.message; });
