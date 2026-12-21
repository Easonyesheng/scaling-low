const {test}=require('node:test');
const assert=require('node:assert/strict');
const {stats,month,date}=require('../signals.js');
const snapshot=require('../signals.json');
const fixtures=(start,n,step,compute)=>Array.from({length:n},(_,i)=>[date(month(start)+i*step),compute(i)]);
test('constant monthly levels produce coincident paths and zero errors',()=>{
 const a=stats(fixtures('2014-01',144,1,()=>3.75),'hiring');
 assert.equal(a.prediction,3.75);
 assert.ok(a.backtest.n>0);
 assert.equal(a.backtest.trend,0);
 assert.equal(a.backtest.flat,0);
});
test('linear hiring trend is additive and rolling backtest reduces error',()=>{
 const a=stats(fixtures('2014-01',144,1,i=>3+i*.02),'hiring');
 assert.ok(Math.abs(a.prediction-(a.last[1]+.24))<1e-9);
 assert.ok(a.backtest.trend<1e-9);
 assert.ok(a.backtest.flat>.23);
});
test('quarterly growth uses year-over-year relative change',()=>{
 const a=stats(fixtures('2014-01',48,3,i=>100*1.01**i),'productivity');
 assert.ok(Math.abs(a.prediction/a.last[1]-1.01**4)<1e-9);
 assert.ok(a.backtest.trend<1e-8);
});
test('reject invalid or repeated readings, allow a reporting gap',()=>{
 const a=fixtures('2014-01',144,1,()=>4);
 assert.equal(stats(a.filter((_,i)=>i!==120),'hiring').last[1],4);
 const b=[...a];b[3]=b[2];
 assert.throws(()=>stats(b,'hiring'));
 assert.throws(()=>stats(a.map(([d])=>[d,NaN]),'hiring'));
});
test('all published snapshots project, and have comparable backtests',()=>{
 for(const [k,v] of Object.entries(snapshot.series)){
   const a=stats(v,k);
   assert.ok(a.backtest.n>12&&Number.isFinite(a.prediction));
   assert.ok(a.backtest.trend>=0&&a.backtest.flat>=0);
 }
});
