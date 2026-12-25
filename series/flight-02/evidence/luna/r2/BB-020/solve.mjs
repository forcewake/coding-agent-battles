import { readFileSync } from 'node:fs';
const sessions=JSON.parse(readFileSync(0,'utf8'));
function reconcile({base,events}){
 const ROOT=-1,nodes=new Map(),children=new Map();let next=0,serial=0;
 function put(anchor,unit,owner){const id=next++;nodes.set(id,{unit,parent:anchor,order:serial++,owner});if(!children.has(anchor))children.set(anchor,[]);children.get(anchor).push(id);return id;}
 let prev=ROOT;for(let i=0;i<base.length;i++)prev=put(prev,base.charCodeAt(i),null);
 const confirmed=[];let pending=[],redo=[],rev=0;const buffered=new Map(),seen=new Set();
 function render(edits){const enabled=new Set(edits),hidden=new Set();for(const e of edits)for(const id of e.targets)hidden.add(id);const out=[];function walk(id){const node=nodes.get(id);if(id!==ROOT&&!hidden.has(id)&&(!node.owner||enabled.has(node.owner)))out.push(id);const kids=children.get(id)||[];kids.sort((a,b)=>nodes.get(b).order-nodes.get(a).order);for(const k of kids)walk(k);}const roots=children.get(ROOT)||[];roots.sort((a,b)=>nodes.get(b).order-nodes.get(a).order);for(const k of roots)walk(k);return out;}
 function make(ev,view){const at=ev.at,anchor=at===0?ROOT:view[at-1],e={id:ev.id,targets:view.slice(at,at+ev.remove),inserted:[]};for(let i=0;i<ev.text.length;i++)e.inserted.push(put(i?e.inserted[i-1]:anchor,ev.text.charCodeAt(i),e));return e;}
 function execute(ev){if(ev.type==='remote')confirmed.push(make(ev,render(confirmed)));else if(ev.type==='ack'){const e=pending.shift();if(e)confirmed.push(e);}}
 function receive(ev){if(seen.has(ev.rev))return;seen.add(ev.rev);buffered.set(ev.rev,ev);while(buffered.has(rev+1)){const e=buffered.get(rev+1);buffered.delete(rev+1);rev++;execute(e);}}
 function str(ids){let s='';for(const id of ids)s+=String.fromCharCode(nodes.get(id).unit);return s;}
 for(const ev of events){if(ev.type==='local'){const view=render([...confirmed,...pending]);pending.push(make(ev,view));redo=[];}else if(ev.type==='undo'){if(pending.length)redo.push(pending.pop());}else if(ev.type==='redo'){if(redo.length)pending.push(redo.pop());}else if(ev.type==='remote'||ev.type==='ack')receive(ev);}
 const confirmedText=str(render(confirmed)),text=str(render([...confirmed,...pending])),out=[];
 for(let pi=0;pi<pending.length;pi++){const before=render([...confirmed,...pending.slice(0,pi)]),after=render([...confirmed,...pending.slice(0,pi+1)]),aset=new Set(after),common=new Set(before.filter(id=>aset.has(id)));let bi=0,ai=0,offset=0,splices=[];
  while(bi<before.length||ai<after.length){while(bi<before.length&&common.has(before[bi])){bi++;ai++;offset++;}
   const at=offset;let remove=0,ins=[];while(bi<before.length&&!common.has(before[bi])){bi++;remove++;offset++;}while(ai<after.length&&!common.has(after[ai]))ins.push(after[ai++]);if(remove||ins.length)splices.push([at,remove,str(ins)]);if(bi<before.length&&ai<after.length){bi++;ai++;offset++;}}
  out.push({id:pending[pi].id,splices});}
 return {rev,confirmed:confirmedText,text,pending:out};
}
console.log(JSON.stringify(sessions.map(reconcile)));
