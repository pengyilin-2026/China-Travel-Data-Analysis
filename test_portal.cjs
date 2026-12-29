'use strict';
// 核对八个入口，使用公开报价表独立复算目录上的四格结果。
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const read = (dir, file) => fs.readFileSync(path.join(dir, file), 'utf8').replace(/^\uFEFF/, '');
const reports = path.join(__dirname, 'reports');
const html = read(reports, 'index.html');
const body = html.match(/<body>([\s\S]+)<\/body>/i)?.[1] || '';
const text = s => s.replace(/<[^>]+>/g, '').replace(/\s+/g, ' ').trim();
const numbers = s => (text(s).replace(/,/g, '').match(/\d+(?:\.\d+)?/g) || []).map(Number);

// 对照入口标题和目标页，避免看板更名、链接重复、两个入口指向相反的场景。
const pages = {
  'balance.html': ['内容选题', '两座城，谁排前面'],
  'tradeoffs.html': ['调整金额和时间', '多用 100 元'],
  'dashboard.html': ['备用金', '留出备用金'],
  'ranking.html': ['推荐排序', '前四张'],
  'meet.html': ['双人分摊', '合计够钱'],
  'night.html': ['假期长短', '多住一晚'],
  'switches.html': ['自动换线', '多加 1 元'],
  'calibration.html': ['账单核对', '旅行回来']
};
assert.doesNotMatch(html, /<(?:script|base|link|iframe|object|embed|img)\b|(?:\bon\w+|\bsrc|\bping)\s*=|@import|url\s*\(|https?:\/\//i);
assert.match(body, /模拟评估/);
assert.match(body, /固定估价/);
assert.match(body, /独立虚构样例/);
const links = [...body.matchAll(/<a\b[^>]*\bhref="([^"]+)"[^>]*>([\s\S]*?)<\/a>/gi)];
assert.equal((html.match(/\bhref\s*=/gi) || []).length, links.length);
assert.deepEqual(links.map(m => m[1]).sort(), Object.keys(pages).sort());
for (const [, file, inner] of links) {
  const [label, heading] = pages[file];
  assert.ok(text(inner).includes(label), '入口名称和文件不符 ' + file);
  const target = read(reports, file);
  const title = target.match(/<h1\b[^>]*>([\s\S]*?)<\/h1>/i)?.[1] || '';
  assert.ok(text(title).includes(heading), '请核对目标看板 ' + file);
}

// 这两份公开 CSV 当前没有引号或字段内逗号。输入格式变化时停止并提示复查。
function csv(dir, name) {
  const source = read(dir, name).trim();
  assert.ok(!source.includes('"'), name + ' 需要处理带引号的字段');
  const [keys, ...rows] = source.split(/\r?\n/).map(line => line.split(','));
  return rows.map(r => {
    assert.equal(r.length, keys.length, name + ' 列数不一致');
    return Object.fromEntries(keys.map((key, i) => [key, r[i]]));
  });
}
const routes = csv(path.resolve(reports, '../data'), 'routes.csv');
const grid = csv(reports, 'tradeoff_grid.csv');
assert.equal(routes.length, 105);
assert.equal(new Set(routes.map(r => r.destination)).size, routes.length);
assert.ok(routes.every(r => r.destination && r.destination !== '上饶' && /^\d+$/.test(r.total) &&
  Number(r.hours_display) > 0 && Number.isInteger(r.hours_display * 4)));
const board = read(reports, 'tradeoffs.html');
assert.match(board, /上饶出发 · 两人三天两晚/);
function initial(id) {
  const field = (board.match(/<input\b[^>]*>/g) || []).find(tag => tag.includes('id="' + id + '"'));
  return Number(field?.match(/\bvalue="(\d+)"/)?.[1]);
}
const cash = initial('cash'), minutes = initial('mins'), more = 100, longer = 30;
const curve = csv(reports, 'local_curve.csv');
const budget = Number(curve.find(r => r.pct === '0').available);
assert.equal(cash, Number(curve.find(r => r.pct === '10').available));
assert.equal(minutes, 180);
const fits = (r, b, t) => Number(r.total) <= b && r.hours_display * 60 <= t;
const count = (b, t) => routes.filter(r => fits(r, b, t)).length;
const expected = [[minutes / 60, (minutes + longer) / 60]];
for (const b of [cash, cash + more]) {
  const row = [b];
  for (const t of [minutes, minutes + longer]) {
    const matches = grid.filter(g => +g.budget_yuan === b && +g.max_minutes === t);
    assert.equal(matches.length, 1);
    const n = count(b, t);
    assert.equal(+matches[0].base_count, n, '公开矩阵与逐城计数不符');
    row.push(n);
  }
  expected.push(row);
}
const table = [...body.matchAll(/<tr>([\s\S]*?)<\/tr>/g)].map(m =>
  [...m[1].matchAll(/<t[dh]\b[^>]*>([\s\S]*?)<\/t[dh]>/g)].flatMap(c => numbers(c[1])));
assert.deepEqual(table, expected, '目录页的整团可用额、单程上限或候选数不符');
const [, [, start, time], [, price, both]] = expected;
const extra = routes.filter(r => fits(r, cash + more, minutes + longer) &&
  !fits(r, cash, minutes + longer) && !fits(r, cash + more, minutes));
assert.deepEqual(extra.map(r => r.destination), ['上海']);
assert.equal(price, start);
assert.equal(both - price - time + start, 1);
const snippets = new Map([...body.matchAll(/<p class="(\w+)">([\s\S]*?)<\/p>/g)].map(m => [m[1], m[2]]));
const stat = cls => snippets.get(cls) || '';
assert.deepEqual(numbers(stat('sample')), [routes.length]);
assert.deepEqual(numbers(body.match(/<h1\b[^>]*>([\s\S]*?)<\/h1>/)?.[1] || ''), [more]);
assert.match(body, /单程多留半小时/);
assert.match(stat('answer'), /只加钱，名单不变/);
assert.deepEqual(numbers(stat('answer')), [budget, budget - cash, minutes / 60, time - start]);
assert.match(stat('detail'), /上海/);
assert.deepEqual(numbers(stat('detail')), [Number(extra[0].total) - cash, extra[0].hours_display * 60 - minutes]);
console.log(links.length + ' 个离线看板入口通过，已按 ' + routes.length + ' 城明细和公开矩阵核对四格结果。');
console.log('原条件', start, '只加钱', price, '只加时间', time, '两项都放宽', both, '联合新增', extra[0].destination);
