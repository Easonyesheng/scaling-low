const {test}=require('node:test');
const assert=require('node:assert/strict');
const fs=require('node:fs');
const path=require('node:path');
const vm=require('node:vm');
const root=path.join(__dirname,'..');
const file=k=>fs.readFileSync(path.join(root,k),'utf8');
const data=JSON.parse(file('bubble.json'));
const forecast=JSON.parse(file('atlas-data/forecast-2027q3.json'));
const html=file('index.html'), app=file('script.js');
const fallback=html.match(/id="checkpoint" datetime="([^"]+)"/)[1];

test('fallback, published forecast and review clock identify the same target',()=>{
 assert.equal(fallback,data.target);
 assert.equal(data.target.slice(0,10),forecast.reviewOn);
 assert.equal(data.forecastId,forecast.id);
 assert.equal(data.period,forecast.target);
 assert.equal(new Date(data.target).toISOString(),'2027-12-31T13:00:00.000Z');
 assert.equal(data.criteria.length,forecast.targets.length);
});
test('the prior weighted target stays in revision history',()=>{
 const old=data.history.at(-1);
 const mean=Object.values(old.tracks).reduce((n,t)=>n+Date.parse(t.target)*t.weight/100,0);
 assert.equal(new Date(mean).toISOString(),'2027-04-17T01:00:00.000Z');
 assert.equal(old.changedAt,'2026-11-26T08:29:36Z');
});
function simulate(payload, language='zh'){
 const nodes={};
 const init=id=>nodes[id]??={children:[],hidden:id!=='bubble-fallback',textContent:'',
  replaceChildren(){this.children=[];},get childElementCount(){return this.children.length;}};
 const body=app.slice(app.indexOf("    const trackKeys ="),app.indexOf("    function applyLanguage()"));
 const context={
  initialDeadline:Date.parse(fallback),language,Intl,URL,document:{getElementById:init},
  fetch:async()=>({ok:payload!==null,json:async()=>payload}),
  node:(parent,tag,textContent='')=>{const n={tag,textContent,children:[]};parent.children.push(n);return n;},
  bilingual:v=>v&&typeof v.en==='string'&&typeof v.zh==='string',
  goodLink:v=>v&&v.url?.startsWith('https://'),
  tick:()=>{},
 };
 const run=vm.runInNewContext('let deadline=initialDeadline;\n'+body+'\n(async()=>{renderBubble(); await loadBubble(); return deadline;})()',context);
 return {run,nodes};
}
test('clock reads the new data, labels the test, and shows the old history',async()=>{
 const {run,nodes}=simulate(data);
 assert.equal(await run,Date.parse(data.target));
 assert.equal(nodes.checkpoint.dateTime,'2027-12-31T13:00:00.000Z');
 assert.equal(nodes['bubble-details'].hidden,false);
 assert.equal(nodes['bubble-fallback'].hidden,true);
 assert.equal(nodes['bubble-tracks'].childElementCount,2);
 assert.equal(nodes['bubble-history-list'].childElementCount,5);
});
test('missing or old data keeps the embedded review date and explanation',async()=>{
 for(const payload of [null,{...data,schemaVersion:1},{...data,target:'invalid'}]){
   const {run,nodes}=simulate(payload,'en');
   assert.equal(await run,Date.parse(fallback));
   assert.notEqual(nodes['bubble-fallback']?.hidden,true);
 }
});
