"use strict";
const el = id => document.getElementById(id);
const synth = window.speechSynthesis;
const Recognition = window.SpeechRecognition || window.webkitSpeechRecognition;
let call = null, busy = false, muted = false, speaker = Boolean(synth);
let recognition = null, utterance = null, endedAt = null;
let pendingSpeech = "";
const live = () => Boolean(call && call.stage !== "end_call");
const notice = message => { el("notice").textContent = message; };

function controls() {
  const active = live(), transferring = active && ["operator_connected","human_handoff"].includes(call.stage);
  const mode = busy ? "thinking" : recognition ? "listening" : utterance ? "speaking" : "waiting";
  el("phone").dataset.mode = mode;
  el("mode").textContent = mode === "waiting" ? (active ? "Waiting for reply" : "Standby") : mode[0].toUpperCase()+mode.slice(1);
  el("status").textContent = transferring ? "Operator transfer" : active ? "Connected" : call ? "Call ended" : "Ready";
  el("start").disabled = busy || active || !el("visit").value;
  el("visit").disabled = busy || active;
  el("lang").disabled = busy;
  el("end").disabled = !active || busy;
  el("mute").textContent = muted ? "Mic muted" : "Mic on";
  el("speaker").textContent = speaker ? "Speaker on" : "Speaker off";
  el("speaker").disabled = !synth;
  el("mic").disabled = !active || busy || muted || transferring || !Recognition;
  el("mic").textContent = recognition ? "Cancel dictation" : "Dictate reply";
  el("form").querySelector("button").disabled = !active || busy;
  for (const button of [...el("keys").children,el("miss")]) button.disabled = !active || busy || transferring;
}
async function visits() {
  const response = await fetch("/visits");
  if (!response.ok) throw Error("Could not load tomorrow’s visits.");
  const rows = await response.json();
  el("visit").replaceChildren(...rows.map(v=>new Option('#'+v.id+' · '+v.appliance+' · '+v.slot,v.id)));
  if (!rows.length) notice("No eligible visits for tomorrow in this demo.");
  controls();
}
function stopVoice() {
  pendingSpeech = "";
  if (recognition) { recognition.onresult = null; recognition.abort(); }
  utterance = null;
  synth?.cancel();
}
function speak(text) {
  if (!speaker || !text) return;
  // abort() ends recognition asynchronously. Wait for onend instead of losing a fast reply.
  if (recognition) { pendingSpeech = text; return; }
  const u = new SpeechSynthesisUtterance(text);
  u.lang = call?.language === "en" ? "en-IN" : "hi-IN";
  const voices = synth.getVoices();
  const voice = voices.find(v=>v.lang.toLowerCase()===u.lang.toLowerCase())
    || voices.find(v=>v.lang.split("-")[0]===u.lang.split("-")[0]);
  if (voice) u.voice = voice;
  if (!voice && u.lang === "hi-IN") {
    notice("Hindi voice unavailable. Playback uses the browser default; the full reply is in the transcript.");
  }
  utterance = u;
  u.onend = u.onerror = event => {
    if (utterance !== u) return;
    utterance = null;
    if (event.type==="error") notice("Playback unavailable. The full reply is in the transcript.");
    controls();
  };
  synth.speak(u);
  controls();
}
function render(d) {
  call=d;
  el("lang").value=d.language;
  el("visitLabel").textContent = "Mock visit #"+d.visit;
  el("chat").replaceChildren(...d.transcript.map(t=>{
    const p=document.createElement("div"), label=document.createElement("small");
    p.className="bubble "+(t.role==="customer"?"customer":"agent");
    label.textContent=t.role==="customer"?"Customer":"Shramii";
    p.append(label,document.createTextNode(t.content));return p;
  }));
  el("chat").scrollTop=el("chat").scrollHeight;
  el("audit").textContent=JSON.stringify({events:d.events,extraction:d.extraction,faq_source:d.faq_source,decision:d.reason},null,2);
  el("transfer").hidden=!["human_handoff","operator_connected"].includes(d.stage);
  el("invite").hidden=d.stage!=="human_handoff";
  el("connected").hidden=d.stage!=="operator_connected";
  el("summary").textContent=[/urgent|hazard/i.test(d.handoff_reason)?"Urgent":"Standard priority",d.handoff_reason,
    d.transcript.filter(t=>t.role==="customer").at(-1)?.content,...Object.values(d.summary)].filter(Boolean).join(" · ");
  endedAt=live()?null:Date.now();
}
async function send(action,message="",keypad=false) {
  if (busy) return;
  busy=true;stopVoice();controls();notice("");
  try {
    const r=await fetch("/phone",{method:"POST",headers:{"Content-Type":"application/json",
      "X-Call-Token":call?.token || sessionStorage.callToken || "",
      "X-Operator":["accept","decline","operator_reply"].includes(action)?el("operatorKey").value:""},
      body:JSON.stringify({action,message,keypad,language:action==="status"?null:el("lang").value,visit:Number(el("visit").value),revision:call?.revision||0})});
    if (!r.ok) {
      if (r.status===404) {delete sessionStorage.callToken;call=null;}
      if (action==="start") await visits();
      throw Error((await r.json()).detail || "Call service unavailable.");
    }
    const d=await r.json(), previous=call?.revision;
    sessionStorage.callToken=d.token;render(d);
    if (action==="reply" && !keypad && el("msg").value===message) el("msg").value="";
    if (action==="operator_reply") el("answer").value="";
    if (!live()) {delete sessionStorage.callToken;await visits();}
    const last=d.transcript.at(-1);
    if (last?.role==="agent" && (action!=="status" || previous!=null && previous!==d.revision)) speak(last.content);
  } catch(error) {notice(error.message);}
  finally {busy=false;controls();}
}
el("mic").onclick=()=>{
  if (recognition) {recognition.abort();return;}
  stopVoice();
  const rec=new Recognition();recognition=rec;rec.lang=el("lang").value==="en"?"en-IN":"hi-IN";
  rec.onresult=e=>{if (!muted && live() && !busy) {el("msg").value=e.results[0][0].transcript;notice("Review your words, then press Send.");}};
  rec.onerror=e=>notice(e.error==="not-allowed"?"Microphone permission denied. Type your reply.":e.error==="no-speech"?"No speech heard. Try again or type.":"Dictation stopped. Text input is available.");
  const silenceTimer = setTimeout(() => {
    if (recognition === rec) { rec.abort(); notice("Dictation timed out. Try again or type a reply."); }
  }, 15000);
  rec.onend=()=>{clearTimeout(silenceTimer);if(recognition===rec) recognition=null;
    const next = pendingSpeech; pendingSpeech = ""; if(next) speak(next);
    controls();};
  try {rec.start();notice("Listening…");} catch {clearTimeout(silenceTimer);recognition=null;notice("Microphone unavailable. Type your reply.");}
  controls();
};
el("mute").onclick=()=>{muted=!muted;if(muted)recognition?.abort();controls();};
el("speaker").onclick=()=>{speaker=!speaker;if(!speaker){utterance=null;synth.cancel();}controls();};
el("start").onclick=()=>send("start");
el("end").onclick=()=>send("hangup");
el("miss").onclick=()=>send("reply");
el("form").onsubmit=e=>{e.preventDefault();if(live() && el("msg").value.trim())send("reply",el("msg").value);};
for(const n of ["1","2","3","7"]) {
  const b=document.createElement("button");b.textContent=n;b.onclick=()=>send("reply",n,true);el("keys").append(b);
}
for(const action of ["accept","decline"])el(action).onclick=()=>send(action);
el("respond").onclick=()=>{if(el("answer").value.trim())send("operator_reply",el("answer").value);};
el("cancel").onclick=()=>send("reply","cancel transfer");
setInterval(()=>{
  const sec=call?.started?Math.max(0,Math.floor(((endedAt||Date.now())/1000)-call.started)):0;
  el("clock").textContent=[Math.floor(sec/60),sec%60].map(v=>String(v).padStart(2,"0")).join(":");
  const left=Math.max(0,Math.ceil((call?.deadline||0)-Date.now()/1000));
  el("timer").textContent=call?.deadline?left+"s to connect":"";
  if(call?.deadline && !left && !busy)send("status");
},500);
controls();
visits().then(()=>{if(sessionStorage.callToken)send("status");else if(!Recognition)notice("Voice input unavailable in this browser. Use text replies.");}).catch(e=>notice(e.message));
