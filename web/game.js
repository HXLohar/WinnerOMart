'use strict';
const $ = id => document.getElementById(id);
const SYMBOLS = {
  H1: ['神秘店員', 'high'], M1: ['藍色牛奶盒', 'medium'],
  M2: ['綠色汽水罐', 'medium'], M3: ['葡萄飲料', 'medium'], M4: ['紅色杯麵', 'medium'],
  L1: ['A', 'low'], L2: ['K', 'low'], L3: ['Q', 'low'], L4: ['J', 'low'],
  W: ['彩虹 WILD', 'wild'], S: ['BONUS 金星（Scatter）', 'scatter'],
  MYSTERY: ['MYSTERY', 'mystery'], WHEEL_UPGRADE: ['UPGRADE', 'upgrade'],
};
const FEATURES = ['', '展開 Wild · 保證到貨', '神秘貨架 · 6–12 個驚喜', '倍數促銷 · 限時加倍', '精品專區 · 只留好貨', '幸運轉盤 · 立即開獎'];
const FLOOR_EFFECTS = ['', '所有 Wild 展開整軸', '每轉 4–12 個 Mystery', '中獎符號累積倍數', '移除 A、K、Q、J', '升級轉盤，層末開獎', '前五層功能一次到齊'];
let state = null, rules = null, busy = true, turn = 0;
let bonusTimer = null, autoStopped = false;
const pause = ms => new Promise(resolve => setTimeout(resolve, matchMedia('(prefers-reduced-motion: reduce)').matches ? Math.min(ms, 30) : ms));
const number = value => Number(value).toLocaleString('zh-TW', {maximumFractionDigits: 2});
const label = symbol => SYMBOLS[symbol]?.[0] || symbol;

function node(tag, text, className) {
  const el = document.createElement(tag);
  if (text !== undefined) el.textContent = text;
  if (className) el.className = className;
  return el;
}
function status(text, error = false) {
  $('status').textContent = text;
  $('status').classList.toggle('error', error);
}
let autoRemaining = 0;
function updateControls() {
  const automatic = autoRemaining > 0;
  const floor = Boolean(state?.floor);
  document.body.classList.toggle('autoplay', automatic);
  document.body.classList.toggle('retry', floor && autoStopped);
  $('auto-count').textContent = autoRemaining;
  $('auto-open').disabled = !automatic && (busy || floor);
  $('auto-open').ariaLabel = automatic ? '停止自動旋轉，剩餘 ' + autoRemaining + ' 次' : '自動旋轉';
  for (const id of ['reset','test-apply','board-apply']) $(id).disabled = busy;
  for (const id of ['bet','bet-open','buy-open']) $(id).disabled = busy || floor || automatic;
  for (const button of document.querySelectorAll('[data-buy]')) {
    button.disabled = $('buy-open').disabled || Number(state.balance) < state.bet * rules.bonus_buy_costs[button.dataset.buy];
  }
  $('spin').disabled = busy || automatic || (floor && !autoStopped);
}
function lock(value) {
  busy = value;
  clearTimeout(bonusTimer);
  updateControls();
  if (!value) scheduleBonus();
}
// Only one scheduler owns the bridge. Free spins take priority over paid turns.
function canSchedule() {
  return !busy && !autoStopped && (state?.floor || autoRemaining) && !document.querySelector('dialog[open]');
}
function scheduleBonus() {
  clearTimeout(bonusTimer);
  if (!canSchedule()) return;
  if (!state.floor && Number(state.balance) < Number(state.bet)) {
    autoRemaining = 0;
    updateControls();
    status('餘額不足，自動旋轉已停止。', true);
    return;
  }
  bonusTimer = setTimeout(() => { if (canSchedule()) spin(); }, 200);
}
function drawSpin(floor, index = 1, total = 5) {
  $('spin-index').textContent = index;
  $('spin-total').textContent = total;
  $('spin').ariaLabel = floor ? '繼續免費旋轉' : '旋轉';
}
const scenes = Array.from({length:7}, (_,floor) => {
  const img = new Image();
  img.src = 'assets/floor-' + floor + '.webp';
  return img;
});
function showScene(floor) {
  document.body.dataset.floor = floor;
  document.body.classList.toggle('bonus', Boolean(floor));
  const scene = document.querySelector('.store-scene');
  scene.style.backgroundImage = 'url("' + scenes[floor].src + '"), url("' + scenes[0].src + '")';
  $('floor-title').textContent = floor + 'F · ' + rules.floors[floor];
  for (const item of document.querySelectorAll('[data-level]')) {
    item.classList.toggle('active', Number(item.dataset.level) === floor);
  }
}
async function api(method, ...args) {
  const response = await window.pywebview.api[method](...args);
  if (!response.ok) throw new Error(response.error);
  return response.state;
}
function makeReel(column, col, coins, multipliers) {
  const reel = node('div', undefined, 'reel');
  column.forEach((symbol, row) => {
    const [title, kind] = SYMBOLS[symbol];
    const cell = node('div', undefined, `cell ${kind}`);
    cell.dataset.symbol = symbol;
    cell.dataset.col = col; cell.dataset.row = row;
    cell.setAttribute('aria-label', `軸 ${col + 1} 列 ${row + 1}：${title}`);
    const image = node('img', undefined, 'art product-art');
    image.src = `assets/symbol-${symbol}.png`;
    image.alt = ''; image.draggable = false;
    cell.append(image);
    cell.append(node('span', title, 'symbol-name'));
    if (coins.some(([c, r]) => c === col && r === row)) {
      const coin = node('img', undefined, 'coin');
      coin.src = 'assets/symbol-COIN.png'; coin.alt = '附著金幣'; coin.draggable = false;
      cell.append(coin);
      cell.setAttribute('aria-label', `軸 ${col + 1} 列 ${row + 1}：${title}，附有金幣`);
    }
    if (multipliers[symbol] > 0) cell.append(node('span', `×${multipliers[symbol]}`, 'times'));
    reel.append(cell);
  });
  return reel;
}
function drawBoard(grid, coins = [], multipliers = {}) {
  $('board').replaceChildren();
  $('line-overlay').replaceChildren();
  grid.forEach((column, col) => {
    $('board').append(makeReel(column, col, coins, multipliers));
  });
  $('board').setAttribute('aria-label', grid.map((col, i) => `軸${i + 1}：${col.map(label).join('、')}`).join('；'));
}
function showLine(win) {
  const svg = $('line-overlay'); svg.replaceChildren();
  const line = document.createElementNS('http://www.w3.org/2000/svg', 'polyline');
  line.setAttribute('points', rules.paylines[win.line - 1].map((row, col) => `${col * 100 + 50},${row * 100 + 50}`).join(' '));
  svg.append(line);
  document.querySelectorAll('.cell').forEach(cell => cell.classList.remove('winning'));
  for (const [col, row] of win.cells) document.querySelector(`.cell[data-col="${col}"][data-row="${row}"]`).classList.add('winning');
}
function drawWheel(wheel, path = []) {
  $('wheel-card').hidden = !wheel;
  if (!wheel) return;
  $('wheel-center').textContent = `${number(wheel.center)}×`;
  $('wheel-status').textContent = wheel.can_upgrade ? '可升級' : '已達升級上限';
  $('wheel-rings').replaceChildren();
  wheel.rings.forEach((values, ringIndex) => {
    const ring = node('div', undefined, 'ring');
    ring.append(node('span', `${ringIndex + 1}圈`, 'ring-label'));
    const segments = node('div', undefined, 'segments');
    values.forEach((value, i) => {
      const selected = path.some(p => p.ring === ringIndex + 1 && p.index === i);
      segments.append(node('span', value === 'A' ? '↑' : `${value}`, `segment${value === 'A' ? ' arrow' : ''}${selected ? ' selected' : ''}`));
    });
    ring.append(segments); $('wheel-rings').append(ring);
  });
}
function drawCoins(total) {
  $('coin-count').textContent = `${total}/5`;
  $('coin-progress').replaceChildren(...Array.from({length: 5}, (_, i) => node('span', i < total ? 'C' : '·', `coin-slot${i < total ? ' collected' : ''}`)));
}
function render(current) {
  state = current;
  showScene(current.floor);
  const round = current.last_result;
  $('balance').textContent = number(current.balance);
  $('bet').textContent = number(current.bet);
  $('bonus-total').textContent = number(current.bonus_total);
  $('bonus-total').parentElement.hidden = !current.floor && !round?.floor;
  $('win').textContent = number(round?.total || 0);
  $('win').parentElement.hidden = Boolean(current.floor || round?.floor || !Number(round?.total));
  $('location').textContent = current.floor ? `FLOOR ${current.floor} / ${current.floor_name}` : 'GROUND FLOOR / 大廳';
  $('testing-tag').hidden = !current.testing;
  drawSpin(current.floor, Math.max(1, current.floor_spins_played), current.floor_spins_total);
  $('buffs').replaceChildren(...current.buffs.map(buff => node('span', rules.buffs[buff])));
  drawCoins(current.coins);
  $('coin-counter').hidden = !current.floor || current.floor === 6;
  for (const item of document.querySelectorAll('.floor')) item.classList.toggle('active', Number(item.dataset.floor) === current.floor);
  const values = current.floor === 3 || current.floor === 6 ? current.multipliers : (round?.feature === 3 ? round.multipliers : null);
  $('multiplier-card').hidden = !values;
  $('multiplier-note').textContent = round?.feature === 3 && !current.floor ? '僅本轉' : '下轉適用';
  $('multipliers').replaceChildren();
  if (values) for (const [symbol, value] of Object.entries(values)) {
    const entry = node('div', label(symbol)); entry.append(node('strong', `×${Math.max(1, value)}`)); $('multipliers').append(entry);
  }
  const wheelEvent = round?.events.find(event => event.type === 'wheel');
  drawWheel(current.wheel || wheelEvent?.wheel || round?.wheel, current.wheel ? [] : wheelEvent?.path || []);
  const indicatorWheel = current.wheel || wheelEvent?.wheel;
  $('feature-indicator').textContent = values ? `符號倍數最高 ×${Math.max(1, ...Object.values(values))} · 點擊「本轉明細」查看` : indicatorWheel ? `轉盤中心獎 ${number(indicatorWheel.center)}× · 點擊「本轉明細」查看` : '收集 3 個以上 BONUS 金星 開啟免費旋轉';
  $('round-label').textContent = round?.purchase ? `購買 ${round.purchase}S 免費旋轉` : round ? `上轉：${round.floor ? round.floor + 'F' : '主遊戲'}${round.feature ? ' · 功能 ' + round.feature : ''}` : '準備旋轉';
  $('mode-label').textContent = current.floor ? `BONUS BUNDLE / ${current.floor}F` : round?.feature ? `SPECIAL OFFER / FEATURE ${round.feature}` : 'WELCOME TO THE STORE';
  $('feature-title').textContent = current.floor ? FLOOR_EFFECTS[current.floor] : round?.feature ? FEATURES[round.feature] : '今日的驚喜，正在上架。';
  $('wins').replaceChildren();
  if (round) {
    drawBoard(round.grid, [], round.multipliers);
    round.wins.forEach(win => {
      const button = node('button', `線 ${win.line} · ${win.count} 連 · +${number(win.amount)}`);
      button.addEventListener('click', () => {if (!busy) showLine(win);});
      $('wins').append(button);
    });
    $('events').replaceChildren(...round.events.map(event => node('li', describe(event))));
    if (!round.events.length) $('events').append(node('li', '本轉未中獎。下次上架見。'));
    $('receipt-time').textContent = round.purchase ? '購買' : `#${turn}`;
    if (round.wins.length) showLine(round.wins[0]);
  } else {
    drawBoard(Array.from({length: 6}, (_, col) => Array.from({length: 4}, (_, row) => [
      ['L1','M2','L4','M1'], ['M1','L3','M3','L2'], ['M2','H1','W','L1'],
      ['L2','M4','M2','L4'], ['M3','L1','L3','M3'], ['L4','L2','M1','S']
    ][col][row])));
    $('events').replaceChildren(node('li', '歡迎光臨。請按旋轉開始。'));
    $('receipt-time').textContent = '—';
  }
  updateControls();
}
function describe(event) {
  switch (event.type) {
    case 'reels_stop': return '轉軸停止，依序結算本轉事件。';
    case 'feature': return `限時促銷：${FEATURES[event.feature]}`;
    case 'mystery': return `${event.count} 個 Mystery 揭示為${label(event.symbol)}${event.wilds ? `，其中 ${event.wilds} 個變成 Wild` : ''}。`;
    case 'wild_expand': return `軸 ${event.reels.join('、')} 的 Wild 展開整軸。`;
    case 'coins': return `收集 ${event.count} 個金幣，進度 ${event.total}/5。`;
    case 'wheel_upgrade': return `轉盤升級一次，調整 ${event.changes.length} 個項目。`;
    case 'lines': return event.count ? `${event.count} 條線中獎，獲得 ${number(event.amount)} 點。` : '本轉沒有線獎。';
    case 'main_multipliers': return '本轉隨機符號倍數已套用。';
    case 'multipliers': return '符號倍數已累積，下轉生效。';
    case 'scatter': return `Scatter 追加 ${event.extra} 次免費旋轉。`;
    case 'wheel': return `轉盤開獎 ${number(event.multiplier)}×，獲得 ${number(event.amount)} 點。`;
    case 'elevator': return event.to ? `電梯由 ${event.from}F 前往 ${event.to}F！本層倍數與轉盤重新初始化。` : '電梯故障，返回大廳。';
    case 'bonus_start': return `免費旋轉開始於 ${event.floor}F；增益：${event.buffs.map(buff => rules.buffs[buff]).join('、')}。`;
    case 'bonus_purchase': return `購買 ${event.scatters}S 免費旋轉，總費用 ${number(event.cost)} 點。`;
    case 'bonus_end': return `免費旋轉結束，累計獲得 ${number(event.total)} 點。`;
    default: return '';
  }
}
async function elevator(next) {
  const doors = node('div', undefined, 'lift');
  const destination = next.floor ? next.floor + 'F · ' + rules.floors[next.floor] : 'G · 大廳';
  doors.append(node('strong', destination));
  document.body.append(doors);
  try {
    await Promise.all([pause(470), Promise.race([scenes[next.floor].decode().catch(() => {}), pause(1300)])]);
    render(next);
    await pause(550);
    doors.classList.add('opening');
    await pause(460);
  } finally { doors.remove(); }
}
async function collectCoins(event) {
  const slots = document.querySelectorAll('.coin-slot:not(.collected)');
  const flights = [];
  document.querySelectorAll('.cell .coin').forEach((coin, i) => {
    if (!slots[i]) return;
    const from = coin.getBoundingClientRect(), to = slots[i].getBoundingClientRect();
    const flying = coin.cloneNode();
    flying.className = 'flying';
    Object.assign(flying.style, {left: from.left+'px', top: from.top+'px', width: from.width+'px'});
    document.body.append(flying);
    coin.hidden = true;
    const dx = to.left - from.left, dy = to.top - from.top;
    const short = matchMedia('(prefers-reduced-motion: reduce)').matches;
    const animation = flying.animate([
      {transform:'translate(0,0)'},
      {transform:'translate('+dx*.55+'px,'+(dy*.5-60)+'px) scale(1.45)'},
      {transform:'translate('+dx+'px,'+dy+'px) scale('+to.width/from.width+')'}
    ], {duration:short ? 1 : 530, delay:short ? 0 : i*70, easing:'ease-in-out'});
    flights.push(animation.finished.finally(() => flying.remove()));
  });
  await Promise.allSettled(flights);
  drawCoins(event.total);
}
async function animateRound(next) {
  const round = next.last_result;
  if (round.purchase) drawBoard(round.original, round.coin_cells, round.multipliers);
  else await spinReels(round, turn);
  await pause(160);
  for (const event of round.events) {
    status(describe(event));
    if (event.type === 'reels_stop') continue;
    if (event.type === 'mystery') {
      drawBoard(event.grid, round.coin_cells, round.multipliers);
      await pause(500);
    }
    if (event.type === 'coins') {
      await collectCoins(event);
      drawBoard(round.revealed, [], round.multipliers);
    }
    if (event.type === 'wild_expand') {
      drawBoard(event.grid, [], round.multipliers);
      $('board').classList.add('expanding');
      await pause(400);
      $('board').classList.remove('expanding');
    }
    if (event.type === 'wheel_upgrade') {
      $('board').classList.add('upgrading');
      await pause(300);
      $('board').classList.remove('upgrading');
    }
    if (event.type === 'lines') {
      $('win').textContent = number(event.amount);
      if (!round.floor) {
        $('win').parentElement.hidden = !Number(event.amount);
        $('bonus-total').parentElement.hidden = true;
      }
      if (round.wins.length) showLine(round.wins[0]);
    }
    if (event.type === 'scatter') {
      drawSpin(round.floor, round.spin_number, round.spin_total);
      $('spin-total').animate([{color:'#ffe08a',scale:'1.25'},{color:'white',scale:'1'}], {duration:400});
    }
    if (event.type === 'bonus_end' || (event.type === 'elevator' && !event.to)) {
      const end = event.type === 'bonus_end';
      const toast = node('div', end ? 'TOTAL WIN  ' + number(event.total) : '電梯故障', 'award');
      if (end) $('bonus-total').textContent = number(event.total);
      document.body.append(toast);
      await pause(end ? 1500 : 850);
      toast.remove();
    }
    if (event.type === 'wheel') {
      $('wheel-path').textContent = ''; $('wheel-award').textContent = '…'; $('wheel-dialog').showModal();
      try {
        const path = [];
        for (const stop of event.path) {
          path.push(`${stop.ring}圈 → ${stop.value === 'A' ? '↑' : stop.value + '×'}`);
          $('wheel-path').textContent = path.join('  /  ');
          drawWheel(event.wheel, event.path.filter(p => p.ring <= stop.ring));
          await pause(400);
        }
        $('wheel-award').textContent = `+${number(event.amount)}`;
        await pause(1100);
      } finally { $('wheel-dialog').close(); }
    } else await pause(250);
  }
  if (state.floor !== next.floor) await elevator(next);
  else render(next);
}
async function spin() {
  if (busy) return;
  const paidAuto = !state.floor && autoRemaining > 0;
  autoStopped = false;
  if (state.floor) drawSpin(state.floor, state.floor_spins_played + 1, state.floor_spins_total);
  lock(true); status('貨架補貨中…');
  try {
    const result = await api('spin');
    if (paidAuto && autoRemaining) {
      autoRemaining--;
      updateControls();
    }
    if (result.last_result.floor) drawSpin(result.last_result.floor, result.last_result.spin_number, state.floor_spins_total);
    turn += 1;
    await animateRound(result);
    status(`本轉獲得 ${number(result.last_result.total)} 點。${result.floor ? `目前 ${result.floor}F，剩餘 ${result.spins_left} 轉。` : '準備好下一次驚喜了嗎？'}`);
  } catch (error) {
    autoRemaining = 0;
    autoStopped = true;
    try { render(await api('get_state')); } catch (_) { /* Preserve the last visible state if the bridge is unavailable. */ }
    status(error.message, true);
  } finally { lock(false); }
}
function showBuyOptions() {
  if (busy || state.floor) return;
  $('buy-bet').textContent = `總投注 ${number(state.bet)} 點 · 模擬餘額 ${number(state.balance)} 點`;
  $('buy-message').textContent = '';
  $('buy-options').replaceChildren();
  for (const [scatters, multiplier] of Object.entries(rules.bonus_buy_costs)) {
    const count = Number(scatters), cost = Number(state.bet) * multiplier;
    const card = node('div', undefined, 'buy-option');
    card.append(node('span', scatters + ' × BONUS', 'eyebrow'),
      node('h3', `${['普通', '高級', '超級'][count - 3]}免費旋轉`),
      node('p', `${count - 2} 種隨機增益`, 'muted'),
      node('strong', `${multiplier}×`, 'buy-multiplier'));
    const button = node('button', `購買 · ${number(cost)} 點`, 'primary');
    button.dataset.buy = scatters;
    button.disabled = Number(state.balance) < cost;
    if (button.disabled) button.textContent = `餘額不足 · 需 ${number(cost)} 點`;
    button.addEventListener('click', () => buyBonus(count));
    const badge = node('img', undefined, 'purchase-art');
    badge.src = 'assets/symbol-S.png'; badge.alt = '';
    card.prepend(badge);
    card.append(button); $('buy-options').append(card);
  }
  $('buy-dialog').showModal();
}
async function buyBonus(scatters) {
  if (busy) return;
  lock(true);
  try {
    const result = await api('buy_bonus', scatters);
    autoStopped = false;
    $('buy-dialog').close();
    await animateRound(result);
    status(`已購買 ${scatters}S 免費旋轉。目前 ${result.floor}F，剩餘 ${result.spins_left} 轉。`);
  } catch (error) {
    try {render(await api('get_state'));} catch (_) { /* Keep the visible state if disconnected. */ }
    $('buy-message').textContent = error.message;
    status(error.message, true);
  } finally {lock(false);}
}
function makeRules() {
  const content = $('rules-content'); content.className = 'rules-copy';
  const paragraphs = [
    ['基本玩法', '金色 BONUS 星星為 Scatter，彩虹 W 為 Wild。六軸四列，20 條固定支付線；從左至右連續 3–6 個同種符號中獎。總投注為 base bet；每條線直接乘下表倍率，不除以 20。Wild 代替普通符號，僅六連 Wild 自身支付 100×；首個非 Wild 是特殊符號時不支付。'],
    ['主遊戲限時功能 · 合計 1%', '五種功能各 0.20%，只作用於當轉，且不出 Scatter 或金幣。① 保證至少一個 Wild 並展開整軸。② 6–12 個 Mystery。③ 隨機選 3–6 種普通符號，各獲得 5／10／15／25／30／50／100 倍，均勻抽取。④ 移除 A／K／Q／J。⑤ 全新轉盤；0–4 個升級符號的暫定機率為 59%／40%／0.8%／0.15%／0.05%，軸 2–5 可出現，轉後立即開獎。'],
    ['免費旋轉與增益', '3／4／5 個 Scatter 觸發免費旋轉，分別隨機、不重複選 1／2／3 種增益：每層 6 轉、電梯不故障、每層起始 1 金幣、Scatter +3 轉。通常每層 5 轉、0 金幣，Scatter +2 轉。起始樓層機率：1–6F 為 81%／15%／2.7%／1.1%／0.19%／0.01%。'],
    ['購買免費旋轉', Object.entries(rules.bonus_buy_costs).map(([scatters, cost]) => `${scatters}S：總費用 ${cost}× 總投注，獲得 ${Number(scatters) - 2} 種隨機增益`).join('；') + '。直接使用相同的免費旋轉規則與起始樓層機率，不另扣主遊戲投注，也不結算主遊戲線獎。免費旋轉期間不能再購買。'],
    ['六層效果', '1F：Wild 展開。2F：每轉 4–12 Mystery。3F：中獎符號累積倍數。4F：移除低符號。5F：升級轉盤，層末開獎。6F：包含前五層全部效果，但不出金幣。Mystery 每轉共同揭示為一種普通符號，5% 機率其中 1–3 格改為 Wild。6F 不揭示低符號。'],
    ['倍數結算', '3F／6F 每種符號累積值從 0 開始，未累積時按 ×1。先用轉前倍數支付全轉，再依該符號本轉最長的 3／4／5／6 連各加 5／10／15／25，一種符號只加一次。整線 Wild 按最高轉前倍數支付，然後所有普通符號各加 25；同轉略過其他倍數增長。'],
    ['金幣與電梯', `金幣附著於符號右下角，僅免費旋轉 1–5F 出現，每個可附著格機率 ${number(rules.coin_chance * 100)}%。先收集並移除金幣，再展開 Wild；金幣不複製。收滿 5 個後停止生成，層末才搭電梯；金幣未滿則結束。1–4F 電梯故障率 25%，5F 為 30%；安全電梯排除故障後按剩餘權重抽選。展開 Wild 不與 Scatter、升級符號同軸。各層狀態不結轉。`],
    ['轉盤', `前三圈各 16 格、第四圈 10 格，各格等機率。↑ 前往下一圈；第四圈 ↑ 支付中心獎，只支付最後獎項。每次升級各圈抽取 5／3／2／1 個非 ↑ 可升級位置，提升至最高值或 ↑。免費旋轉各圈最高值 ${rules.wheel_rules.bonus.maximums.join("／")}；主遊戲為 ${rules.wheel_rules.main.maximums.join("／")}；免費旋轉各圈 ↑ 上限 ${rules.wheel_rules.bonus.arrow_caps.join("／")}；主遊戲為 ${rules.wheel_rules.main.arrow_caps.join("／")}。最高值與 ↑ 的抽選比例為 15:85／30:70／60:30／90:10，上限優先。免費旋轉中心初始 ${rules.wheel_rules.bonus.center}，每次有效升級 15% 加同額、上限 ${rules.wheel_rules.bonus.center * 4}；主遊戲中心初始與加值為 ${rules.wheel_rules.main.center}、上限 ${rules.wheel_rules.main.center * 4}。所有位置都為 ↑ 或該圈最高值時停止出現升級符號。5F 轉盤先於電梯結算；6F 結算轉盤後結束。`],
    ['暫定生成參數', '普通符號軸帶含 4／5 格同種符號的連續區段，隨機停止後顯示相鄰 4 格；Wild 獨立生成，保留原有展開機率。主遊戲軸 2–6 各有 8% 機率生成一個 Scatter；免費旋轉每轉 3% 機率在軸 6 生成一個。獎勵回合轉盤升級每個可用格 2%。符號使用以下相對權重；特殊符號先安排以符合互斥限制，因此有效頻率會受樓層影響。這些參數未做 RTP 校準。'],
  ];
  for (const [heading, text] of paragraphs) content.append(node('h3', heading), node('p', text));
  content.append(node('p', Object.entries(rules.weights).map(([s, w]) => `${s}: ${w}`).join(' · ')));
  content.append(node('h3', '支付表 · 每條線 × 總投注'));
  const table = node('table'); const head = node('tr');
  for (const text of ['符號', '3 連', '4 連', '5 連', '6 連']) head.append(node('th', text));
  table.append(head);
  for (const [symbol, pays] of Object.entries({...rules.paytable, W: ['—', '—', '—', '100']})) {
    const row = node('tr'); for (const text of [`${symbol} ${label(symbol)}`, ...pays]) row.append(node('td', text)); table.append(row);
  }
  content.append(table, node('h3', '20 條支付線 · 依提供的參考圖'));
  const gallery = node('div', undefined, 'line-gallery');
  rules.paylines.forEach((rows, index) => {
    const tile = node('div', `線 ${index + 1} · ${rows.map(r => r + 1).join('')}`, 'line-tile');
    const svg = document.createElementNS('http://www.w3.org/2000/svg', 'svg'); svg.setAttribute('viewBox', '0 0 120 80');
    for (let col = 0; col <= 6; col++) {const l = document.createElementNS(svg.namespaceURI, 'line'); l.setAttribute('x1', col * 20); l.setAttribute('x2', col * 20); l.setAttribute('y1', 0); l.setAttribute('y2', 80); svg.append(l);}
    for (let row = 0; row <= 4; row++) {const l = document.createElementNS(svg.namespaceURI, 'line'); l.setAttribute('x1', 0); l.setAttribute('x2', 120); l.setAttribute('y1', row * 20); l.setAttribute('y2', row * 20); svg.append(l);}
    const line = document.createElementNS(svg.namespaceURI, 'polyline'); line.setAttribute('points', rows.map((r, c) => `${c * 20 + 10},${r * 20 + 10}`).join(' ')); svg.append(line); tile.append(svg); gallery.append(tile);
  });
  content.append(gallery);
}
async function boot() {
  try {
    rules = await window.pywebview.api.rules();
    for (let floor = 6; floor >= 0; floor--) {
      const item = node('div', undefined, 'floor'); item.dataset.floor = floor;
      item.append(node('strong', floor ? `${floor}F` : 'G'), node('span', rules.floors[floor])); $('floors').append(item);
    }
    makeRules(); render(await api('get_state')); lock(false); status('歡迎光臨。按旋轉，看看今天的促銷。'); window.gameReady = true;
  } catch (error) { status(`啟動失敗：${error.message}`, true); }
}
$('spin').addEventListener('click', spin);
$('buy-open').addEventListener('click', showBuyOptions);
$('menu-open').onclick = () => $('menu-dialog').showModal();
$('auto-open').onclick = () => {
  if (autoRemaining) {
    autoRemaining = 0;
    updateControls();
    scheduleBonus();
  } else $('auto-dialog').showModal();
};
for (const button of document.querySelectorAll('[data-auto]')) {
  button.onclick = () => {
    if (busy || state.floor || autoRemaining) return;
    autoRemaining = Number(button.dataset.auto);
    autoStopped = false;
    $('auto-dialog').close();
    lock(false);
  };
}
$('bet').onclick = $('bet-open').onclick = () => {
  for (const button of document.querySelectorAll('[data-bet]')) {
    button.setAttribute('aria-pressed', Number(button.dataset.bet) === Number(state.bet));
  }
  $('bet-dialog').showModal();
};
for (const button of document.querySelectorAll('[data-bet]')) {
  button.onclick = async () => {
    if (busy || state.floor || autoRemaining) return;
    lock(true);
    $('bet-dialog').close();
    try { render(await api('set_bet', button.dataset.bet)); }
    catch (error) { status(error.message, true); }
    finally { lock(false); }
  };
}
for (const name of ['rules', 'test', 'details']) $(name + '-open').onclick = () => {
  $('menu-dialog').close();
  $(name + '-dialog').showModal();
};
for (const button of document.querySelectorAll('[data-close]')) button.addEventListener('click', () => $(button.dataset.close).close());
for (const dialog of document.querySelectorAll('dialog')) {
  dialog.addEventListener('close', scheduleBonus);
}
$('reset').addEventListener('click', () => {if (!busy) { $('menu-dialog').close(); $('reset-dialog').showModal(); }});
$('reset-confirm').addEventListener('click', async () => {
  $('reset-dialog').close(); lock(true);
  try {autoRemaining = 0; turn = 0; render(await api('reset')); autoStopped = false; status('遊戲已重設。歡迎再次光臨。');} catch(error) {status(error.message, true);} finally {lock(false);}
});
$('test-floor').addEventListener('change', () => {
  const bonus = $('test-floor').value !== '0'; $('test-feature').disabled = bonus;
  if (bonus) $('test-feature').value = 'random';
});
$('test-apply').addEventListener('click', async () => {
  if (busy) return;
  lock(true);
  try {
    const seed = Number($('test-seed').value);
    if (!$('test-seed').value.trim() || !Number.isSafeInteger(seed)) throw new Error('請輸入安全範圍內的整數種子。');
    const buffs = [...document.querySelectorAll('#test-dialog input[type=checkbox]:checked')].map(input => input.value);
    const feature = $('test-feature').value === 'random' ? null : Number($('test-feature').value);
    const result = await api('configure_test', seed, Number($('test-floor').value), buffs, feature);
    autoRemaining = 0; turn = 0; render(result); autoStopped = false; $('test-message').textContent = '設定已套用，遊戲已重設。'; status('測試模式已啟用。');
  } catch(error) {$('test-message').textContent = error.message;} finally {lock(false);}
});
$('board-apply').addEventListener('click', async () => {
  if (busy) return;
  lock(true);
  try {
    const rows = $('test-board').value.trim().split(/\r?\n/).map(row => row.trim().split(/\s+/).map(s => s === '?' ? 'MYSTERY' : s === 'U' ? 'WHEEL_UPGRADE' : s.toUpperCase()));
    render(await api('queue_board', rows)); $('test-message').textContent = '盤面已排入下一轉。';
  } catch(error) {$('test-message').textContent = error.message;} finally {lock(false);}
});
window.addEventListener('pywebviewready', boot, {once: true});
