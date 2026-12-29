'use strict';
const fs=require('node:fs'),path=require('node:path'),vm=require('node:vm'),assert=require('node:assert/strict');
const read=file=>fs.readFileSync(path.join(__dirname,file),'utf8').replace(/^\uFEFF/,'');
const split=file=>read(file).trim().split(/\r?\n/).slice(1).map(line=>line.split(','));
const html=read('reports/balance.html');
const rows=split('reports/balance_grid.csv'),orders=split('reports/balance_orders.csv');
const data=Object.fromEntries(split('data/routes.csv').map(row=>[row[0],[Number(row[10]),Number(row[4])*60]]));
const pairs=split('data/editorial_pairs.csv');
const nodes=new Map();
function node(id){
 if(!nodes.has(id))nodes.set(id,{value:'',focus(){},querySelector:()=>node('chosen-cell'),setAttribute(k,v){this[k]=v}});
 return nodes.get(id);
}
const ctx=vm.createContext({document:{getElementById:node}});
const evaluate=script=>vm.runInContext(script,ctx);
evaluate(html.match(/<script>([\s\S]+?)<\/script>/)[1]);
assert.equal(evaluate('code'),'ABBABBBB');
assert.match(node('scene').textContent,/仅甲 2 期， 仅乙 1 期/);
assert.match(node('pairs').innerHTML,/上海 · 差 40 元，超 15 分/);
assert.equal(rows.length,560);
assert.equal(orders.length,128);
for(const [rank,code,worst,loss,pooled,swaps,a,b] of orders){
 const r=evaluate('tally("'+code+'")');
 assert.deepEqual([r.worst,r.loss,Math.abs(r.onlyA-r.onlyB),r.onlyA,r.onlyB],[worst,loss,pooled,a,b].map(Number));
}
for(const key of ['initial','even','best']){
 node(key).onclick();
 const code=evaluate('code');
 const cells=Array.from(node('matrix').innerHTML.matchAll(/data-p="(\d+)" data-m="(\d+)"[^>]+>([^<]+)<\/button>/g));
 assert.equal(cells.length,70);
 for(const [,p,m,mark] of cells){
  const check=pairs.map(([i,x,y])=>{
   const ok=name=>data[name][0]<=4000-40*p&&data[name][1]<=Number(m);
   return (Number(ok(x))-Number(ok(y)))*(code[i-1]==='B'?-1:1);
  });
  const diff=check.reduce((a,b)=>a+b,0);
  assert.equal(mark,diff>0?'甲'+diff:diff<0?'乙'+(-diff):'平');
  node('matrix').onclick({target:{closest:()=>({dataset:{p,m}})}});
  assert.equal(node('cap').value,m);
  assert.equal(node('pct').value,p);
  assert(node('scene').textContent.includes('相差 '+Math.abs(diff)+' 期'));
  assert.equal((node('pairs').innerHTML.match(/<tr>/g)||[]).length,8);
 }
}
for(const [k,pattern] of [['initial',/仅甲 5 期， 仅乙 0 期/],['best',/仅甲 2 期， 仅乙 3 期/]]){
 node(k).onclick();
 evaluate('selectCell(10,120)');
 assert.match(node('scene').textContent,pattern);
}
const best=evaluate('code');
for(let i=1;i<=7;i++){
 node('pairs').onclick({target:{closest:()=>({dataset:{i}})}});
 assert.notEqual(evaluate('code'),best);
 evaluate('flip('+i+')');
 assert.equal(evaluate('code'),best);
}
evaluate('flip(8);flip(0);selectCell(50,55)');
assert.equal(evaluate('code'),best);
console.log('128 种排法与 SQL 一致，3 × 70 个交互格子已按原始模拟估价复算。');
