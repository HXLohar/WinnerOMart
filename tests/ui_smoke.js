// Runs in the isolated pywebview --smoke window.
(async () => {
  const check = (ok, message) => { if (!ok) throw new Error(message); };
  const wait = ms => new Promise(resolve => setTimeout(resolve, ms));
  const until = async (test, message) => {
    for (let i = 0; i < 300; i++) { if (test()) return; await wait(20); }
    throw new Error(message);
  };
  window.matchMedia = () => ({matches: true});
  check($('coin-counter').hidden, 'Coins must be hidden in the base game');
  check($('feature-title').closest('dialog'), 'Feature text must stay in details');
  check($('buy-open').querySelector('svg'), 'Bonus buy must use a cart icon');
  showBuyOptions();
  check($('buy-dialog').open && document.querySelectorAll('[data-buy]').length === 3, 'Cart must open all three purchases');
  $('buy-dialog').close();
  $('details-dialog').showModal();
  render(await api('configure_test', 42, 1, [], null));
  lock(false);
  check($('spin').textContent === '1/5', 'Bonus must start at 1/5');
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
  check($('spin').textContent === '1/7', 'Completed first spin must show 1/7');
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
  return 'UI_FLOW_OK';
})().then(result => { window.uiSmokeResult = result; })
  .catch(error => { window.uiSmokeError = error.message; });
