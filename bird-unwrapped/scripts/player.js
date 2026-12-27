"use strict";
const by = id => document.getElementById(id), book = JSON.parse(by("book").textContent);
const {birds, clips, mixes, photos} = book;
const sorted = [...birds].sort((a,b)=> b.count-a.count || a.name.localeCompare(b.name));
const bird = new Map(birds.map(b=>[b.name,b])), image = new Map(photos.map(p=>[p.bird,p]));
const first = new Map(), takes = new Map(), direct = new Set(), leads = [];
clips.forEach((c,i)=>{
    if (!first.has(c.bird)) first.set(c.bird,i);
    if (!takes.has(c.bird)) takes.set(c.bird,[]);
    takes.get(c.bird).push(i);
    if (c.source) leads.push(i);
    else direct.add(c.bird);
});
const sum = xs => xs.reduce((a,b)=>a+b,0), total = sum(birds.map(b=>b.count));
const fmt = n=>n.toLocaleString("en-US"), month = n=>new Date(2000,n-1,1).toLocaleString("en-US",{month:"long"});
const period = ["Before 6 am","Morning","Afternoon","Evening"];
const when = c=>month(c.month)+" · "+period[c.period];
const timing = n => Math.floor(n/60)+":"+String(Math.floor(n%60)).padStart(2,"0");
const plural = (n,unit)=>fmt(n)+" "+unit+(n===1?"":"s");
const set = (id,s)=>by(id).textContent=s;
function el(root,tag,text="",className=""){
    const element=document.createElement(tag);
    if (className) element.className=className;
    if (text) element.textContent=text;
    root.append(element);
    return element;
}
function button(root,text,action,cls=""){
    const b=el(root,"button",text,cls);
    b.type="button";
    b.onclick=action;
    return b;
}
const shapes={
    play:'<path fill="currentColor" stroke="none" d="M6 3l15 9-15 9z"/>',
    pause:'<path fill="currentColor" stroke="none" d="M5 4h5v16H5zM14 4h5v16h-5z"/>',
    back:'<path d="M5 5v14M19 5 8 12l11 7z"/>',
    next:'<path d="M19 5v14M5 5l11 7-11 7z"/>',
    stop:'<path d="m6 6 12 12M6 18 18 6"/>',
    list:'<path d="M8 6h13M8 12h13M8 18h13M3 6h.2M3 12h.2M3 18h.2"/>',
    loop:'<path d="m16 2 4 4-4 4M20 6H7a4 4 0 0 0-4 4v2M8 22l-4-4 4-4M4 18h13a4 4 0 0 0 4-4v-2"/>',
    zoom:'<path d="M3 9V3h6M21 9V3h-6M3 15v6h6M21 15v6h-6"/>',
    night:'<path d="M15 2a9 9 0 1 0 7 13A10 10 0 0 1 15 2Z"/><path d="M20 2v5m-2.5-2.5h5"/>',
    dawn:'<path d="M2 17h20M5 21h14M6 17a6 6 0 0 1 12 0M12 4v3M4 8l2 2M20 8l-2 2"/>',
    field:'<path d="M2 12h2m3-6v12m5-15v18m5-15v12m3-6h2"/>'
};
function icon(node,key,label="",name=""){
    node.innerHTML='<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">'+shapes[key]+'</svg>';
    if (label) node.append(document.createTextNode(label));
    if (name) node.setAttribute("aria-label",name);
}
const mix=by("mix"), clip=by("clip"), seek=by("seek");
const dialog=by("lightbox"), guide=by("guide");
let current=-1, currentMix=0, queue=null, origin=null, lastCue="", heroBird="", heroSample, mixStarted=false, showingClip=null;
const controls = new Set();
function describe(root,c){
    const d=el(root,"details");
    el(d,"summary","Sound description");
    el(d,"p",c.text);
}
function sampleButton(node,index){
    if (index===undefined) {
        controls.delete(node);
        delete node.dataset.index;
        node.onclick=null;
        node.removeAttribute("aria-label");
        node.textContent="No local clip";
        node.disabled=true;
        return;
    }
    node.disabled=false;
    node.dataset.index=index;
    node.onclick=()=>playClip(index,node);
    controls.add(node);
    updateButton(node);
}
function listen(root,name){
    const i=first.get(name);
    if(i===undefined) return el(root,"span","No local clip","hint");
    const b=el(root,"button");
    sampleButton(b,i);
    return b;
}
function updateButton(node){
    const i=Number(node.dataset.index), c=clips[i], active=current===i && !clip.paused;
    const label=(active?"Pause":"Play")+(c.source?" · Unconfirmed":node.id==="sample"?" sample":"");
    const group=takes.get(c.bird), take=group.length>1?" · Take "+(group.indexOf(i)+1):"";
    icon(node,active?"pause":"play",label,label+" "+c.bird+take+" · "+when(c));
}
function syncClips(){
    for (const node of controls) {
        if(node.isConnected) updateButton(node);
        else controls.delete(node);
    }
    icon(by("toggle"),clip.paused?"play":"pause","",clip.paused?"Resume excerpt":"Pause excerpt");
    by("playAll").textContent=queue===null?"Play all":clip.paused?"Resume sequence":"Pause sequence";
    if(current!==-1) {
        const c=clips[current];
        set("clipName",(c.source?"Unconfirmed · ":"")+c.bird);
        set("clipMeta",when(c)+(c.source?" · Filed under "+c.source:""));
    }
    if(dialog.open && showingClip!==null && showingClip===current) updateButton(by("playPhoto"));
}
function stopClip(restore=false){
    const focus=origin;
    queue=null;
    current=-1;
    clip.pause();
    clip.removeAttribute("src");
    clip.load();
    by("dock").hidden=true;
    syncClips();
    if(restore) (focus?.isConnected && focus.offsetWidth?focus:by("query")).focus();
}
function reportError(){
    set("error","Audio could not play. Keep the media folder next to this page and try again.");
}
function resume(a){
    set("error","");
    a.play().catch(e=>{if(e.name!=="AbortError") reportError()});
}
function playClip(i,node,line=false){
    mix.pause();
    if (!line) queue=null;
    if(i===current && !line) {
        if (!clip.paused) clip.pause();
        else resume(clip);
        return;
    }
    origin=node;
    current=i;
    clip.src=clips[i].audio;
    by("dock").hidden=dialog.open;
    syncClips();
    resume(clip);
}
function playSequence(){
    if(queue!==null && !clip.paused){
        clip.pause();
        return;
    }
    if(queue!==null && current!==-1 && clip.paused){resume(clip);return}
    queue=[...mixes[currentMix].features];
    playClip(queue.shift(),by("playAll"),true);
}
by("playAll").onclick=playSequence;
clip.onplay=clip.onpause=syncClips;
clip.onended=()=>{
    if(queue?.length) playClip(queue.shift(),origin,true);
    else stopClip(by("dock").contains(document.activeElement));
};
clip.ontimeupdate=()=>{
    if(current<0)return;
    const seconds=Number.isFinite(clip.duration)?clip.duration:0;
    by("clipSeek").value=seconds?1000*clip.currentTime/seconds:0;
    by("clipSeek").setAttribute("aria-valuetext",timing(clip.currentTime)+" of "+timing(seconds));
    set("clipTime",timing(clip.currentTime)+" / "+timing(seconds));
};
by("clipSeek").oninput=e=>{if(Number.isFinite(clip.duration))clip.currentTime=clip.duration*e.target.value/1000};
by("toggle").onclick=()=>clip.paused?resume(clip):clip.pause();
icon(by("stop"),"stop");
by("stop").onclick=()=>stopClip(true);

function cueSample(cue){
    if(cue.clip!==undefined) return cue.clip;
    // A species can sing more than once. Use the excerpt described by this cue.
    return takes.get(cue.bird)?.find(i=>{
        const clip=clips[i];
        if (clip.source || clip.month!==cue.month || clip.period!==cue.period) return false;
        // The call guide shows duration separately. Earlier excerpt captions include it.
        return clip.text===cue.text || clip.text.replace(/^\d+(?:\.\d+)? seconds?\.\s+/, "")===cue.text;
    });
}
function showCover(name,state,date,sample=first.get(name)){
    const b=bird.get(name), picture=image.get(name);
    heroBird=name;
    heroSample=sample;
    set("caller",name);
    set("state",state);
    set("date",date);
    set("sci",b.sci);
    by("portraitImg").hidden=!picture;
    by("zoom").hidden=!picture;
    by("placeholder").hidden=!!picture;
    if(picture){
        by("portraitImg").src=picture.image;
        by("portraitImg").alt="Reference portrait of "+name;
        by("zoom").setAttribute("aria-label","Open "+name+" portrait and credit");
    }else set("placeholder",name.split(" ").map(x=>x[0]).slice(0,2).join(""));
    by("sample").hidden=!first.has(name);
    sampleButton(by("sample"),sample);
    if(by("say").checked)set("changes",state+". "+name+". "+date);
}
function progress(){
    const selected=mixes[currentMix], t=mix.currentTime;
    if (!selected) return;
    seek.value=t;
    seek.setAttribute("aria-valuetext",timing(t)+" of "+timing(selected.seconds));
    set("clock",timing(t));
    const count=selected.cues.length;
    let i=selected.cues.findIndex(c=>t>=c.start && t<c.end);
    const active=i>=0;
    if (!active) i=selected.cues.findIndex(c=>c.start>t);
    const end=i<0;
    if(end) i=by("loop").getAttribute("aria-pressed")==="true"?0:count-1;
    const c=selected.cues[i];
    const key=[currentMix,i,active,mix.paused,end,mixStarted].join();
    if(key===lastCue)return;
    lastCue=key;
    const status=active?(mix.paused?"Paused":"Now calling"):(end && !mix.loop?"Last call":"Up next");
    if(!mixStarted) {
        const cover=book.theme==="dawn" && image.has(sorted[0].name) && currentMix===0?sorted[0].name:c.bird;
        showCover(cover,"On the cover",plural(bird.get(cover).days,"day")+" detected");
    }else showCover(c.bird,status+" · "+(i+1)+" of "+count,when(c),cueSample(c));
    [...by("guideRows").children].forEach((b,n)=>b.setAttribute("aria-current",String(n===i && active)));
}
function jump(t,play=true){
    mixStarted=true;
    mix.currentTime=t;
    if(play){stopClip();resume(mix)}
    progress();
}
function adjacent(dir){
    const cues=mixes[currentMix].cues;
    const row=dir===1?cues.find(c=>c.start>mix.currentTime+.12)||cues[0]:
        cues.findLast(c=>c.start<mix.currentTime-.6)||cues.at(-1);
    jump(row.start);
}
function mixPlay(){
    if(mix.paused){
        stopClip();
        mixStarted=true;
        resume(mix);
    } else mix.pause();
}
function mixStatus(){
    icon(by("start"),mix.paused?"play":"pause","",mix.paused?"Play mix":"Pause mix");
    progress();
}
mix.onplay=mix.onpause=mix.onended=mixStatus;
mix.onseeked=mix.ontimeupdate=progress;
seek.oninput=()=>jump(Number(seek.value),false);
by("start").onclick=mixPlay;
by("next").onclick=()=>adjacent(1);
by("back").onclick=()=>adjacent(-1);
icon(by("back"),"back");
icon(by("next"),"next");
icon(by("zoom"),"zoom");
icon(by("guideOpen"),"list","Call guide");
by("guideOpen").onclick=()=>guide.showModal();
by("loop").onclick=()=>{
    mix.loop=!mix.loop;
    by("loop").setAttribute("aria-pressed",String(mix.loop));
    icon(by("loop"),"loop",mix.loop?"Loop on":"Loop off",mix.loop?"Loop on":"Loop off");
    lastCue="";progress();
};
icon(by("loop"),"loop","Loop on","Loop on");
const mixNames={dawn:"Morning chorus",night:"Lake at night",highlights:"Highlights",field:"Field mix"};
function selectMix(n){
    if(n===currentMix && mix.getAttribute("src")) return;
    mix.pause();
    stopClip();
    const m=mixes[n];
    currentMix=n;
    lastCue="";
    mixStarted=false;
    mix.src=m.audio;
    mix.load();
    seek.max=m.seconds;
    set("duration",timing(m.seconds));
    const chart=by("wave");
    chart.replaceChildren();
    const peaks=m.wave;
    const svg=document.createElementNS("http://www.w3.org/2000/svg","path");
    svg.setAttribute("stroke","var(--border)");
    svg.setAttribute("stroke-width","3.5");
    svg.setAttribute("stroke-linecap","round");
    svg.setAttribute("d",peaks.map((height,k)=>"M"+(k*5+2)+" "+(40-height)+"v"+(height*2)).join(" "));
    chart.append(svg);
    const title=mixNames[m.kind];
    const highlight=m.kind==="highlights";
    const words=highlight?["Year in","highlights"]:intro;
    heading.replaceChildren(words[0]+" ");
    el(heading,"em",words[1]);
    set("story",highlight
        ?"A shorter listen across the year. Follow the portraits as each call begins, or use the listening guide to jump to a favorite."
        :book.description||"Listen to the field recordings and follow each call through the year.");
    set("scene",title+" · "+plural(m.cues.length,"recording")+" · "+plural(new Set(m.cues.map(c=>c.bird)).size,"species label"));
    [...by("editions").children].forEach((b,k)=>b.setAttribute("aria-pressed",String(k===n)));
    set("guideNote",title+" · Select a moment to hear it in the mix. The notes describe the whole recording, including other sounds. The clock shows elapsed playback time.");
    by("guideRows").replaceChildren();
    m.cues.forEach(c=>{
        const b=button(by("guideRows"),"",()=>{guide.close();jump(c.start)});
        el(b,"span",timing(c.start),"number");
        const info=el(b,"span",c.bird+" · "+when(c));
        el(info,"i",(c.end-c.start).toFixed(1)+" seconds. "+c.text);
    });
    const picks=by("featured");
    picks.replaceChildren();
    by("picks").hidden=!m.features.length;
    const same=m.features.length>1&&new Set(m.features.map(k=>clips[k].bird)).size===1;
    set("pickTitle",same?"One species, different calls":m.features.length===1?"A call to keep":"Calls to keep");
    m.features.forEach((k,j)=>{
        const c=clips[k], root=el(picks,"article","","pick");
        if(!same && image.has(c.bird)){
            const img=el(root,"img");img.src=image.get(c.bird).image;img.alt="";
        }
        const info=el(root,"div","","info");
        if(same)el(info,"small","Take 0"+(j+1));
        el(info,"h3",c.bird);
        if(c.note)el(info,"div",c.note,"note");
        el(info,"p",when(c));
        sampleButton(el(info,"button"),k);
        describe(root,c);
    });
    mixStatus();
}
icon(by("emblem"),book.theme);
set("mode","Field recordings · "+book.year);
const intro={
    dawn:["The morning","chorus"],
    night:["Night on","the lake"],
    field:["A year","of birds"]
}[book.theme];
const heading=by("title");
heading.replaceChildren();
if (mixes.length) {
    mixes.forEach((m,i)=>button(by("editions"),mixNames[m.kind],()=>selectMix(i)));
    by("editions").hidden=mixes.length===1;
    by("player").hidden=false;
    selectMix(0);
}else {
    heading.append("A year ");
    el(heading,"em","of birds");
    set("story",plural(birds.length,"species label")+" across "+plural(book.days,"day")+" with records. Explore which birds turned up most often.");
    const b=sorted[0];
    showCover(b.name,"Most often heard",plural(b.days,"day")+" detected");
    by("a11y").hidden=true;
    set("mode","Field notes · "+book.year);
}
function stat(n,s){
    const node=el(by("totals"),"div","","stat");
    el(node,"strong",fmt(n));el(node,"span",s);
}
stat(birds.length,"Species labels");
stat(total,book.unit==="detections"?"Detections":"Grouped events");
stat(book.days,"Days with records");
set("rankNote","Ranked by "+book.unit+" during months with records.");
set("method",book.unit==="grouped events"?"An event groups records of the same label within a minute. Monthly bars show raw detections before grouping. A single bird can account for many events.":"One detection is a single model result. An individual bird can trigger many detections.");
function ranked(root,rows){
    rows.forEach((b,i)=>{
        const item=el(root,"li","","listRow");
        el(item,"span","0"+(i+1),"number");
        const info=el(item,"div");
        el(info,"strong",b.name);
        el(info,"span",fmt(b.count)+" "+(b.count===1?book.unit.slice(0,-1):book.unit)+" · "+plural(b.days,"day"),"rowSub");
        listen(item,b.name);
    });
}
ranked(by("leaders"),sorted.slice(0,5));
const rare=(a,b)=>a.days-b.days||a.count-b.count||a.name.localeCompare(b.name);
const scarce=birds.filter(b=>b.score>=90).sort(rare).slice(0,4);
by("scarce").hidden=!scarce.length;
ranked(by("scarce").querySelector("ol"),scarce);
by("leads").hidden=!leads.length;
for(const i of leads){
    const c=clips[i], root=el(by("leadList"),"article","","lead");
    el(root,"small","Unconfirmed");
    el(root,"strong",c.bird);
    el(root,"p","Filed under "+c.source+" · "+when(c));
    listen(root,c.bird);
    describe(root,c);
}
function chart(k){
    const bars=by("bars"), counts=k?book.periods:book.months, max=Math.max(...counts);
    const labels=k?["12–6 am","6 am–noon","Noon–6 pm","6 pm–12 am"]:counts.map((n,i)=>month(i+1).slice(0,3));
    [...by("graphMode").children].forEach((b,i)=>b.setAttribute("aria-pressed",String(i===k)));
    bars.replaceChildren();
    bars.className=k?"period":"";
    counts.forEach((n,i)=>{
        const row=el(bars,"div","","bar");
        el(row,"span",labels[i]);
        const track=el(row,"span","","track");
        el(track,"span","","fill").style.width=(max?100*n/max:0)+"%";
        el(row,"span",fmt(n));
    });
    const info=k?fmt(sum(counts))+" of "+fmt(total)+" "+book.unit+" have a time band. All times are local.":
        fmt(sum(counts))+" raw detections. "+month(counts.indexOf(max)+1)+" had the most.";
    set("graphText",info);
}
[...by("graphMode").children].forEach((b,i)=>b.onclick=()=>chart(i));
chart(0);
set("coverage",fmt(direct.size)+" of "+birds.length+" labels have reviewed clips. "+leads.length+" unconfirmed background "+(leads.length===1?"match":"matches")+". "+plural(birds.length-first.size,"label")+" without a local clip.");
const filters={
    all:()=>true, direct:b=>direct.has(b.name), lead:b=>first.has(b.name)&&!direct.has(b.name),
    none:b=>!first.has(b.name), scarce:b=>b.days===1, seasonal:b=>b.seasonal
};
const order={
    alpha:(a,b)=>a.name.localeCompare(b.name),count:(a,b)=>b.count-a.count||a.name.localeCompare(b.name),
    rare,score:(a,b)=>b.score-a.score||b.count-a.count
};
const matches=(b,q)=>(b.name+" "+b.sci).toLowerCase().includes(q.trim().toLowerCase());
let rows=[], visible=0;
function drawMore(){
    const start=visible;
    for (const b of rows.slice(start,start+12)) {
        const row=el(by("results"),"article","","birdRow");
        const head=el(row,"div","","birdHead");
        const info=el(head,"div");
        el(info,"strong",b.name);
        el(info,"i",b.sci);
        listen(head,b.name);
        const d=el(row,"details");
        const group=takes.get(b.name)||[];
        el(d,"summary",fmt(b.count)+" "+(b.count===1?book.unit.slice(0,-1):book.unit)+" · "+plural(b.days,"day")+(group.length>1?" · "+plural(group.length,"take"):""));
        el(d,"p","Highest model score "+b.score+"%."+(b.seasonal?" Seasonal flag. Check this identification.":""));
        group.forEach((index,j)=>{
            const c=clips[index];
            const line=el(d,"div","","take");
            if(j)sampleButton(el(line,"button"),index);
            const note=el(line,"div");
            el(note,"strong",(c.source?"Unconfirmed · Filed under "+c.source+" · ":"")+(group.length>1?"Take "+(j+1)+" · ":"")+when(c));
            el(note,"p",c.text);
        });
        visible++;
    }
    by("more").hidden=visible===rows.length;
    set("found",rows.length?"Showing "+visible+" of "+plural(rows.length,"label"):"No matches. Try a different name or filter.");
    if(start) by("results").children[start]?.querySelector("button,summary")?.focus();
}
function search(){
    const choice=by("filter").value;
    by("flagHelp").hidden=choice!=="seasonal";
    rows=birds.filter(b=>matches(b,by("query").value)&&filters[choice](b)).sort(order[by("order").value]);
    visible=0;
    by("results").replaceChildren();
    drawMore();
}
by("query").oninput=by("filter").onchange=by("order").onchange=search;
by("more").onclick=drawMore;
by("clear").onclick=()=>{
    by("query").value="";by("filter").value="all";by("order").value="count";
    search();by("query").focus();
};
search();
let collection=[],slide=0;
function showPhoto(index,sample){
    if(current!==-1) stopClip();
    mix.pause();
    slide=(index+collection.length)%collection.length;
    const p=collection[slide];
    set("photoName",p.bird);
    by("full").src=p.image;by("full").alt=p.bird;
    const caption=by("credit");
    caption.textContent=bird.get(p.bird).sci+" · "+p.credit+" · ";
    const source=el(caption,"a","iNaturalist");
    source.href="https://www.inaturalist.org/photos/"+p.id;
    caption.append(" · ");
    const license=el(caption,"a",p.license==="cc0"?"CC0":"CC BY");
    license.href="https://creativecommons.org/"+(p.license==="cc0"?"publicdomain/zero/1.0/":"licenses/by/4.0/");
    caption.append(" · Metadata removed. Previews cropped.");
    showingClip=sample??first.get(p.bird);
    sampleButton(by("playPhoto"),showingClip);
    by("prevPhoto").disabled=by("nextPhoto").disabled=collection.length===1;
    if(!dialog.open)dialog.showModal();
    dialog.scrollTop=0;
}
function gallery(){
    const results=photos.filter(p=>matches(bird.get(p.bird),by("imageQuery").value)).sort((a,b)=>a.bird.localeCompare(b.bird));
    set("photoCount",results.length?plural(results.length,"portrait"):"No portraits match that name.");
    by("tiles").replaceChildren();
    results.forEach((p,j)=>{
        const b=button(by("tiles"),"",()=>{collection=results;showPhoto(j)},"tile");
        const img=el(b,"img");
        img.alt="";
        img.loading="lazy";img.src=p.image;
        el(b,"strong",p.bird);
        el(b,"i",bird.get(p.bird).sci);
    });
}
by("zoom").onclick=()=>{
    collection=photos;
    showPhoto(photos.findIndex(p=>p.bird===heroBird),heroSample);
};
by("gallery").hidden=!photos.length;
document.querySelector('a[href="#gallery"]').hidden=!photos.length;
by("imageQuery").oninput=gallery;
by("prevPhoto").onclick=()=>showPhoto(slide-1);
by("nextPhoto").onclick=()=>showPhoto(slide+1);
dialog.onkeydown=e=>{
    if(e.key==="ArrowRight"||e.key==="ArrowLeft"){
        e.preventDefault();showPhoto(slide+(e.key==="ArrowRight"?1:-1));
    }
};
dialog.onclose=()=>{showingClip=null;stopClip()};
guide.onclose=()=>{if(!mix.paused)by("start").focus()};
document.querySelectorAll(".close").forEach(b=>b.onclick=()=>b.closest("dialog").close());
document.addEventListener("keydown",e=>{
    if(e.key==="Escape" && !dialog.open && !guide.open && current!==-1 && e.target.type!=="search") stopClip(true);
});
document.addEventListener("focusin",e=>{
    if(!by("dock").hidden && !by("dock").contains(e.target) && !guide.open && !dialog.open){
        if(e.target.getBoundingClientRect().bottom>by("dock").getBoundingClientRect().top)
            e.target.scrollIntoView({block:"center"});
    }
});
by("photoName").setAttribute("aria-live","polite");
gallery();

function showSunrise({mornings, rows}){
    by("sunrise").hidden=false;
    by("sunriseLink").hidden=false;
    set("dawnTotal","First light · "+plural(mornings,"morning"));
    if(!mornings){
        set("storyLine","No detections fell in the sunrise window. Birds may still have been calling.");
        by("dawnTabs").hidden=true;
        by("sunrise").querySelector(".aside").hidden=true;
        by("sunrise").querySelector(".dawnChart").hidden=true;
        return;
    }
    const metrics=[
        ["first","First detection of the morning","morning"],
        ["days","Mornings with a detection","morning"],
        ["events","Grouped events around sunrise","event"]
    ];
    const buttons=[...by("dawnTabs").children];
    function rank(which){
        const [field,label,unit]=metrics[which];
        const order=rows.filter(r=>r[field]>0).sort((a,b)=>b[field]-a[field]||a.bird.localeCompare(b.bird));
        const leader=order[0], ties=order.filter(r=>r[field]===leader[field]).length;
        const lead=ties>1?plural(ties,"label")+" tied for first":leader.bird+" led";
        const value=plural(leader[field],unit);
        const phrase=field==="first"?" as the first detection on ":" with ";
        set("storyLine",lead+phrase+value+". "+(field==="events"?"A single bird can trigger several events.":
            field==="first"?"Others may have called before the recorder picked them up.":"Each morning counts once per bird label."));
        set("measure",label);
        buttons.forEach((b,i)=>b.setAttribute("aria-pressed",String(i===which)));
        const host=by("morningLeaders");
        for(const b of host.querySelectorAll("button")) controls.delete(b);
        host.replaceChildren();
        for(const row of order.slice(0,5)){
            const li=el(host,"li","","morningRow");
            const info=el(li,"div","","morningName");
            el(info,"strong",row.bird);
            const rail=el(info,"span","","morningRail");
            rail.setAttribute("aria-hidden","true");
            el(rail,"span","","morningBar").style.width=(100*row[field]/leader[field])+"%";
            const count=el(li,"span",fmt(row[field]),"morningValue");
            el(count,"span"," "+unit+(row[field]===1?"":"s"),"sr");
            if(row.clip===undefined) el(li,"span","No dawn clip","hint");
            else sampleButton(el(li,"button"),row.clip);
        }
    }
    buttons.forEach((b,i)=>b.onclick=()=>rank(i));
    rank(0);
}
if(book.dawn) showSunrise(book.dawn);
