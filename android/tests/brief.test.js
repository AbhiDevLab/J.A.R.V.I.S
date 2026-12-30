"use strict";
const test = require("node:test");
const assert = require("node:assert/strict");
const Brief = require("../app/src/main/assets/brief.js");
const input = (s,board) => Brief.interpret(s,board,true);
const site = "https://en.wikipedia.org/wiki/";
const main = {title:"Batman",url:site+"Batman",slot:0,
  extract:"Batman is a superhero in American comic books. Batman is the alias of Bruce Wayne. The comic made its debut in 1939."};

test("Presence checks and dismissal stay conversational",()=>{
  for (const s of ["Hey Jarvis, you up?","Jarvis you there my man?","Are you awake?"])
    assert.equal(Brief.interpret(s,null,false).kind,"greet");
  for (const s of ["That’ll be all, thanks Jarvis.","That will be all. Thank you, Jarvis!","That's all for now.","Stand down"])
    assert.equal(input(s).kind,"dismiss");
});
test("A named alias leads the overview and spoken options have context",()=>{
  const req=input("What do we know about Bruce Wayne?");
  assert.deepEqual(req,{kind:"topic",topic:"Bruce Wayne"});
  const b=Brief.build(req,{pages:[main]});
  assert.match(b.cards[0].body,/Bruce Wayne/);
  assert.equal(b.cards[2].label,"Timeline");
  assert.deepEqual(b.choices.map(c=>c.label),["Films","Villains"]);
  assert.equal(input("Go deeper into the movies",b).topic,"Batman in film");
  assert.equal(input("The second one",b).topic,"List of Batman enemies");
  assert.equal(input("Show me images of him",b).kind,"images");
  assert.equal(b.sources.length,1);
  assert.equal(b.sources[0].url,main.url);
});
test("A short subject preserves image mode, an explicit topic replaces it",()=>{
  const req=input("Pull up images of Donkey from Shrek.");
  assert.deepEqual(req,{kind:"images",topic:"Donkey from Shrek"});
  const b=Brief.build(req,{pages:[{...main,title:"Donkey (Shrek)"},{title:"No picture"}]});
  assert.equal(b.cards.length,1);
  assert.deepEqual(input("Thanks Jarvis. Now Shrek.",b),{kind:"images",topic:"Shrek"});
  const econ=input("That’s great. Now tell me about the current economic state of Beijing.",b);
  assert.deepEqual(econ,{kind:"news",topic:"Beijing economy"});
  const update=Brief.build(econ,{pages:[],news:[]});
  assert.equal(input("What about property?",update).topic,"Beijing property market");
  assert.deepEqual(input("Now AI firms",update),{kind:"news",topic:"Beijing artificial intelligence companies"});
});
test("No invented current data or images when live sources are missing",()=>{
  const req=input("How is Beijing’s economy doing?");
  assert.deepEqual(req,{kind:"news",topic:"Beijing economy"});
  const b=Brief.build(req,{pages:[{title:"Economy",extract:"Services accounted for 84.5% of the total in 2021."}]});
  assert.match(b.cards[0].body,/couldn’t verify/);
  assert.equal(b.cards[1].label,"Background");
  assert.equal(Brief.figure(b.cards[1].body),"84.5%");
  assert.equal(Brief.figure(main.extract),"1939");
  assert.equal(Brief.figure("The court opened."),"");
  assert.throws(()=>Brief.build({kind:"images",topic:"a"},{pages:[{title:"a"}]}),/No image/);
  assert.throws(()=>Brief.build({kind:"topic",topic:"a"},{}),/No matching/);
});
test("Dates, publisher and link stay attached to each headline",()=>{
  const url="https://news.google.com/rss/articles/example";
  const b=Brief.build(input("Latest news on Delhi"),{pages:[],news:[
    {title:"City announces a pilot",date:"2026-12-28",source:"Example News",url}
  ]});
  assert.match(b.cards[0].say,/28 Dec 2026, Example News/);
  assert.equal(b.sources[0].url,url);
});
test("Continue uses unread content from the active result",()=>{
  const extract=Array.from({length:9},(_,i)=>"This is sentence "+(i+1)+".").join(" ");
  const b=Brief.build(input("Brief me on London"),{pages:[{title:"London",extract}]});
  assert.equal(b.cards.length,6);
  assert.equal(input("Tell me more",b).kind,"continue");
  assert.equal(Brief.more(b).cards[0].body,"This is sentence 7.");
  assert.equal(Brief.more(b).rest.length,0);
});
test("Private phrases and phone actions stay out of the public topic path",()=>{
  for (const s of ["Show images of my family","Tell me about my notes","Explain my password",
    "Who is test@example.org?","Show images of /storage/private","Brief me on 9848463221",
    "Now open camera","Go to sleep in January","What is the battery level?","Call 555",
    "What do we know about our meetings?","Tell me about the API key"])
    assert.equal(input(s),null,s);
  assert.equal(Brief.interpret("Explain gravity",null,false),null);
  assert.equal(input("Explain gravity").topic,"gravity");
});
test("Names and decimal point stay intact when splitting cards",()=>{
  assert.deepEqual(Brief.sentences("Dr. Rao reported a 3.5% gain. The increase was temporary. An unfinished…"),
    ["Dr. Rao reported a 3.5% gain.","The increase was temporary."]);
});
