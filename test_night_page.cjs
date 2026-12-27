// 核对真实看板脚本的滑块、预设按钮与城市选择，返回 401 个状态给 Python 对照 SQL。
const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');
const path = require('node:path');
const html = fs.readFileSync(process.argv[2] || path.join(__dirname, 'reports/night.html'), 'utf8');
const scripts = [...html.matchAll(/<script>([\s\S]*?)<\/script>/g)];
assert.equal(scripts.length, 1);

function element(){
 return {
  children: [], dataset: {},
  append(x){ this.children.push(x); },
  replaceChildren(){ this.children = []; },
  querySelectorAll(selector){ assert.equal(selector, 'button'); return this.children; },
  setAttribute(k, v){ this[k] = v; }
 };
}
const nodes = new Map([...html.matchAll(/\bid="([a-zA-Z]+)"/g)].map(m=>[m[1],element()]));
const get = id => nodes.get(id);
const presets = [...html.matchAll(/<button data-limit="(\d+)"/g)].map(m=>{
 const button = element(); button.dataset.limit = m[1]; get('presets').append(button); return button;
});
const ctx = vm.createContext({document: {getElementById:get, createElement:element}});
vm.runInContext(scripts[0][1],ctx);
assert.equal(get('city').textContent, '湖州 · 双人合计');
get('cap').focus=()=>{};
const data = [];
for(let cap=3600;cap<=4000;cap++){
 const slider = get('cap'); slider.value = String(cap); slider.oninput({target:slider});
 const r = vm.runInContext('current',ctx);
 assert.equal(get('amount').textContent,'¥'+cap.toLocaleString('zh-CN'));
 assert(get('markers').innerHTML.includes('<circle'));
 assert(!/NaN|undefined/.test(get('miss').innerHTML+get('context').textContent));
 data.push([cap,r.total,r.kept.length,r.gained.length,r.lost.length,r.projected,
            r.extra.length,r.missed.length,r.different.length]);
 for(const b of get('groups').children){
  assert.equal(b.disabled,!r[b.dataset.group].length);
  if(b.disabled)continue;
  b.onclick();
  const cities=get('names').children;
  assert.deepEqual(cities.map(x=>x.textContent),Array.from(r[b.dataset.group],x=>x.destination));
  cities.at(-1).onclick();
  assert.equal(get('city').textContent,cities.at(-1).textContent+' · 双人合计');
 }
}
get('cap').value=3689;
get('cap').oninput({target:get('cap')});
assert(get('next').textContent.includes('湖州、绍兴'));
let steps=0;
while(!get('next').hidden){
 const before=Number(get('cap').value);
 get('next').onclick();
 assert(Number(get('cap').value)>before);
 assert(get('context').textContent.includes('刚好用完'));
 assert(++steps<401);
}
assert.equal(Number(get('cap').value),4000);
assert.equal(presets.length,5);
for(const [index,name] of ['湖州','湖州','南京','厦门','南京'].entries()){
 const btn=presets[index];btn.onclick();
 assert.equal(btn['aria-pressed'],'true');
 assert.equal(get('city').textContent,name+' · 双人合计');
}
process.stdout.write(JSON.stringify(data));
