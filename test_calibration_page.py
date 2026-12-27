"""离线报告的内容检查和可选的 Node.js 回归。不会操作浏览器或读取实际账单。"""
import json
import re
import shutil
import sqlite3
import subprocess
import unittest
from contextlib import closing

from calibration import ITEMS, ROOT, dashboard, prepare, records, reveal


class ReportTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with closing(sqlite3.connect(':memory:')) as db:
            prepare(db)
            cls.blind = records(db, 'SELECT * FROM bill_bounds ORDER BY trip')
            reveal(db)
            cls.html = dashboard(db, cls.blind)
            cls.scripts = dict(re.findall(r'<script id="(\w+)"[^>]*>(.*?)</script>', cls.html, re.S))
            cls.bills = json.loads(cls.scripts['ledger'])
            cls.key = json.loads(cls.scripts['answers'])
            cls.expected = {f'{t}-{ITEMS.index(k)}': v for t,k,v in db.execute('SELECT * FROM hidden')}

    def test_standalone_report(self):
        self.assertEqual(self.html, (ROOT/'reports/calibration.html').read_text(encoding='utf-8'))
        self.assertEqual(set(self.scripts), {'ledger','answers','model','app'})
        self.assertNotRegex(self.html, r'(?i)\b(?:href|src)\s*=|@import|url\(|https?://|localStorage|fetch\(')
        self.assertNotRegex(self.html, r'__[A-Z]+__')
        self.assertEqual(self.key, self.expected)
        self.assertEqual(len(self.key), 7)
        self.assertEqual(len(self.bills), 12)
        fallback = self.html.split('<noscript>')[1].split('</noscript>')[0]
        self.assertEqual(fallback.count('<tr><td>'), 12)
        self.assertIn('<td>S07</td><td>3000.00</td><td>1</td><td>待核</td>', fallback)
        self.assertIn('<td>S04</td><td>3000.00</td><td>0</td><td>预算内</td>', fallback)
        for visible, bill in zip(self.blind,self.bills):
            self.assertEqual(bill['id'], visible['trip'])
            self.assertEqual(sum(bill['estimate']), visible['estimated'])
            self.assertEqual(sum(x for x in bill['reported'] if x is not None), visible['known'])
            self.assertEqual(bill['reported'].count(None), visible['missing'])
            for i,value in enumerate(bill['reported']):
                self.assertEqual(value is None, f"{bill['id']}-{i}" in self.key)

    @unittest.skipUnless(shutil.which('node'), '可选的浏览器脚本复核需要本机 Node.js')
    def test_all_reveals_and_actions(self):
        result = subprocess.run(['node','-e',RUN_JS],input=json.dumps(self.scripts),
                                text=True,encoding='utf-8',capture_output=True,timeout=20)
        self.assertEqual(result.returncode,0,result.stderr)
        views = json.loads(result.stdout)
        self.assertEqual(len(views), 128*3)
        for mask, mode, actual, ranks in views:
            opened = {k for i,k in enumerate(self.key) if mask & (1 << i)}
            expected, errors = [], [[] for _ in ITEMS]
            for b in self.bills:
                amounts = []
                for i,v in enumerate(b['reported']):
                    k = f"{b['id']}-{i}"
                    if k in opened:
                        v = self.key[k]
                    if v is None and mode!='bounds':
                        v = 0 if mode=='fill_zero' else b['estimate'][i]
                    if v is not None:
                        amounts.append(v)
                        errors[i].append(v-b['estimate'][i])
                total = sum(amounts)
                verdict = 'over' if total>400000 else 'within' if len(amounts)==4 else 'pending'
                reserve = 'used' if total>360000 else 'kept' if len(amounts)==4 else 'uncertain'
                expected.append([total,verdict,reserve])
            self.assertEqual(actual,expected)
            order = sorted(range(4),key=lambda i:-sum(map(abs,errors[i]))/len(errors[i]))
            self.assertEqual(ranks,[[i,len(errors[i]),sum(errors[i]),sum(map(abs,errors[i]))] for i in order])


RUN_JS = r"""
const vm=require('node:vm'),assert=require('node:assert/strict');
const scripts=JSON.parse(require('node:fs').readFileSync(0,'utf8'));
const elements=new Map();
function node(id){
 if(!elements.has(id))elements.set(id,{id,textContent:scripts[id]||'',style:{},focus(){},
  addEventListener(k,fn){this[k]=fn},setAttribute(k,v){this[k]=v}});
 return elements.get(id);
}
const ctx=vm.createContext({window:{innerWidth:390},document:{getElementById:node,querySelectorAll:()=>[]}});
vm.runInContext(scripts.model+'\n'+scripts.app,ctx);
const click=(dataset={},id='')=>node('viewer').click({target:{closest:()=>({id,dataset})}});
const label=id=>String(node(id).textContent);
assert.equal(node('viewer').hidden,false);
assert.equal(label('verdict'),'待核');
assert.equal(label('total'),'至少 3,000 元');
assert(!node('items').innerHTML.includes('1,100'));
assert(!node('next').innerHTML.includes('漏判超支'));
click({token:'S07-3'},'show-S07-3');
assert.equal(label('verdict'),'超支');
assert.equal(label('total'),'合计 4,100 元');
click({token:'S07-3'},'show-S07-3');
assert.equal(label('verdict'),'待核');
click({pick:'S08'});
click({mode:'fill_plan'});
assert.equal(label('total'),'试算 4,130 元');
click({mode:'bounds'});
click({jump:'S11'});
click({token:'S11-3'},'show-S11-3');
assert.equal(label('verdict'),'超支');
assert(node('items').innerHTML.includes('已确认'));
click({pick:'S12'});
click({token:'S12-0'},'show-S12-0');
assert.equal(label('total'),'至少 2,900 元');
click({},'all');
assert.equal(label('total'),'合计 3,100 元');
assert.equal(label('over'),'5');
assert(node('next').innerHTML.includes('漏判超支'));
const answer=vm.runInContext('Object.values(start).map(v=>audit(v,review(ledger,key,openItems,rule)))',ctx);
assert.deepEqual(Array.from(answer,x=>[x.pending,x.falseWithin.length,x.falseOver.length]),[[5,0,0],[0,3,0],[0,3,1]]);
click({},'reset');
assert.equal(label('total'),'至少 3,000 元');
assert.equal(label('progress'),'已揭晓 0 / 7 项');
const {review,audit,ledger,key}=vm.runInContext('({review,audit,ledger,key})',ctx);
const out=[];
for(let mask=0;mask<128;mask++)for(const rule of ['bounds','fill_zero','fill_plan']){
 const opened=new Set(Object.keys(key).filter((k,i)=>mask&(1<<i)));
 const guard=new Proxy(key,{get(t,k){assert(opened.has(k),'未揭晓就读取答案');return t[k]}});
 const v=review(ledger,guard,opened,rule);
 if(mask!==127)assert.equal(audit(v,v),null);
 out.push([mask,rule,v.rows.map(r=>[r.amount,r.decision,r.reserveState]),
  v.categories.map(c=>[c.i,c.n,c.bias,c.absolute])]);
}
process.stdout.write(JSON.stringify(out));
"""

if __name__ == '__main__':
    unittest.main()
