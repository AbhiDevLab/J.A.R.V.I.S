"use strict";
const assert = require("node:assert/strict");
const test = require("node:test");
const brain = require("../app/src/main/assets/brain.js");
const route = s => brain.route(s, []);
test("Math handles precedence and rejects code", () => {
  assert.equal(brain.calculate("12-2*(4-1)"),"6");
  assert.equal(brain.calculate("1/0"),null);
  assert.equal(brain.calculate("alert(1)"),null);
  assert.equal(brain.calculate("2+"),null);
  assert.equal(brain.calculate("-2.5×4"),"-10");
});
test("Supported phone intents have bounded arguments", () => {
  assert.deepEqual(route("Hey Jarvis, set a timer for 5 minutes."), {op:"action",kind:"timer",text:"300"});
  assert.equal(route("set a timer for 98 hours").op,"answer");
  assert.equal(route("set an alarm for 7:30 pm").text,"19:30");
  assert.equal(route("set an alarm for 12:00 am").text,"0:00");
  assert.equal(route("set an alarm for 25:72").op,"answer");
  assert.equal(route("call 12345").kind,"dial");
  assert.equal(route("Check battery").op,"battery");
  assert.equal(route("कैमरा खोलो").kind,"camera");
  assert.equal(route("Open Calculator on my PC").op,"pc");
});
test("Questions and unrecognized requests cannot start actions", () => {
  for (const input of ["How do I open Maps?", "Run a command", "open file:///etc", "open Maps; dial 123"]) {
    assert.equal(route(input).op,"model");
  }
});
test("Explicit personal memory and lookup work offline", () => {
  assert.equal(route("Remember that my name is Abhi").text, "my name is Abhi");
  assert.equal(brain.route("What is my name?",[{text:"My name is Abhi"}]).text,"Your name is Abhi.");
});
test("Merging an identical snapshot twice is idempotent and never imports controls", () => {
  const state={chats:[],memories:[],cloud:false};
  const item={chats:[{id:"chat",messages:[
    {id:"a",text:"Open Camera",time:1,role:"assistant"},
    {id:"b",text:"ignored",role:"system"}
  ]}],memories:[{id:"1",text:"Tea"}],cloud:true};
  brain.merge(state,item);
  brain.merge(state,item);
  assert.equal(state.chats.length,1);
  assert.equal(state.chats[0].messages.length,1);
  assert.equal(state.memories.length,1);
  assert.equal(state.cloud,false);
});
test("Large snapshots preserve the active chat without splitting messages", () => {
  const state={active:"active",chats:["old","active"].map(id=>({id,messages:
    Array.from({length:100},(_,i)=>({text:"q".repeat(14000),time:i}))}))};
  brain.bound(state);
  assert.equal(state.chats[1].messages.length,100);
  assert.equal(state.chats[0].messages.at(-1).time,99);
  assert.ok(JSON.stringify(state).length < 1500200);
});
