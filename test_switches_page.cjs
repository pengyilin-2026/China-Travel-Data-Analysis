// 逐元手算，用与 SQL 分段无关的判断逐一核对页面交互。
const fs=require('node:fs'),vm=require('node:vm'),path=require('node:path'),assert=require('node:assert/strict');
const html=fs.readFileSync(path.join(__dirname,'reports','switches.html'),'utf8');
const nodes=new Map(),ids=[...html.matchAll(/ id="([^"]+)"/g)].map(m=>m[1]);
assert.equal(new Set(ids).size,ids.length);
function get(id){
 assert(ids.includes(id),id);
 if(!nodes.has(id))nodes.set(id,{
  value:html.match(new RegExp('<input id="'+id+'"[^>]*value="(\\d+)"'))?.[1]||
   html.match(new RegExp('<select id="'+id+'">.*?<option value="(\\d+)" selected'))?.[1],
  addEventListener(key,fn){this[key]=fn},setAttribute(key,value){this[key]=String(value)}
 });
 return nodes.get(id);
}
vm.runInNewContext(html.match(/<script>([\s\S]*?)<\/script>/)[1],{document:{getElementById:get}});
assert(get('counts').textContent.includes('自动换线 2 个，先预留 3 个'));
assert(get('lesson').textContent.includes('110 元首次全留')&&get('lesson').textContent.includes('150 元'));
get('left').onclick();assert(get('counts').textContent.includes('自动换线 3 个'));
get('edge').onclick();assert(get('counts').textContent.includes('自动换线 2 个'));
get('right').onclick();assert.equal(get('amount').textContent,'¥150');
let total=0;
for(const price of [88,100])for(const pct of [0,10,20,25,30]){
 get('price').value=String(price);get('price').input();
 get('reserve').value=String(pct);get('reserve').input();
 let first=Infinity,lastLoss=0;
 for(let budget=100;budget<=180;budget++){
  const paid=budget*(100-pct);
  const count=a=>[a,price,72].filter(p=>p*100<=paid).length;
  const flexible=count(budget<120?80:120),fixed=count(80);
  if(flexible===3)first=Math.min(first,budget);else lastLoss=budget;
  get('budget').value=String(budget);get('budget').input();
  assert.equal(get('amount').textContent,'¥'+budget);
  assert.equal(get('counts').textContent,'自动换线 '+flexible+' 个，先预留 '+fixed+' 个');
  assert(get('plot').innerHTML.includes('固定线路　'+fixed+' 个'));
  assert(get('signal').textContent.includes(budget<120?'普通线':'快线'));
  const active=get('rows').innerHTML.split('<tr class="active" aria-current="true">');
  assert.equal(active.length,2);
  const line=active[1].split('</tr>')[0];
  assert(line.includes('<td>'+fixed+'</td><td>'+flexible+'</td><td>'+fixed+'</td>'));
  assert(!/NaN|undefined|Infinity/.test(line+get('lesson').textContent+get('reason').textContent));
  total++;
 }
 const answer=get('lesson').textContent,steady=Math.max(100,lastLoss+1);
 assert(answer.includes(first+' 元首次全留'));
 assert.equal(answer.includes('中间仍有缺口'),first!==steady);
 if(first!==steady)assert(answer.includes('从 '+steady+' 元到 180 元'));
 if(price===100&&pct===20)assert(answer.includes('低估了 25 元'));
}
console.log('Verified',total,'candidate counts, routes, thresholds and chart controls');
