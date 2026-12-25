import { readFileSync } from 'node:fs';
const lists=JSON.parse(readFileSync(0,'utf8'));
function run(events){
 const base=new Map();let pending=[];const dropped=[],sent=[];let online=false,epoch=0,maxEpoch=-1;
 function viewFor(queue, dropInvalid=false){const view=new Map();for(const [id,r] of base)view.set(id,r.deleted?{version:r.version,deleted:true}:{version:r.version,parent:r.parent,fields:{...r.fields}});
  const kept=[];for(const op of queue){if(apply(view,op))kept.push(op);else if(dropInvalid)dropped.push(op.op);}if(dropInvalid)pending=kept;return view;}
 function visible(view,id,vis=new Map(),stack=new Set()){if(vis.has(id))return vis.get(id);const r=view.get(id);if(!r||r.deleted)return false;if(r.parent===null){vis.set(id,true);return true;}if(stack.has(id)){vis.set(id,false);return false;}stack.add(id);const ok=visible(view,r.parent,vis,stack);stack.delete(id);vis.set(id,ok);return ok;}
 function isLive(view,id){const r=view.get(id);return !!r&&!r.deleted;}
 function apply(view,op){if(op.kind==='create'){if(isLive(view,op.id)||(op.parent!==null&&!visible(view,op.parent)))return false;view.set(op.id,{version:0,parent:op.parent,fields:{...op.fields}});return true;}
  if(!visible(view,op.id))return false;const r=view.get(op.id);if(op.kind==='delete')view.set(op.id,{version:r.version,deleted:true});else{const fields={...r.fields};for(const [k,v] of Object.entries(op.fields||{})){if(v===null)delete fields[k];else fields[k]=v;}view.set(op.id,{version:r.version,parent:r.parent,fields});}return true;}
 function rebase(){return viewFor(pending,true);}
 for(const ev of events){if(ev.type==='local'){const op={...ev,sent:false};const v=viewFor(pending,false);if(apply(v,op))pending.push(op);}
  else if(ev.type==='connect'){if(ev.epoch>maxEpoch){maxEpoch=epoch=ev.epoch;online=true;for(const p of pending)p.sent=false;}}
  else if(ev.type==='disconnect'){online=false;for(const p of pending)p.sent=false;}
  else if(ev.type==='flush'){if(online){let count=pending.filter(p=>p.sent).length,batch=[];for(const p of pending){if(count>=ev.max)break;if(!p.sent){p.sent=true;batch.push(p.op);count++;}}if(batch.length)sent.push({epoch,ops:batch});}}
  else if(ev.type==='remote'){const old=base.get(ev.id);if(ev.version>(old?.version||0)){base.set(ev.id,ev.deleted?{version:ev.version,deleted:true}:{version:ev.version,parent:ev.parent,fields:{...ev.fields}});rebase();}}
  else if(ev.type==='ack'||ev.type==='reject'){if(ev.epoch!==epoch||!pending.length||pending[0].op!==ev.op||!pending[0].sent)continue;const op=pending.shift();if(ev.type==='reject')dropped.push(op.op);else{const old=base.get(op.id);if(ev.version>(old?.version||0)){const temp=new Map(base);if(apply(temp,op)){const r=temp.get(op.id);base.set(op.id,{...r,version:ev.version});}}}rebase();}
 }
 const view=viewFor(pending,false);const records=[];for(const [id,r] of view){if(visible(view,id)){const b=base.get(id);records.push({id,parent:r.parent,fields:r.fields,version:b?.version||0});}}
 records.sort((a,b)=>a.id<b.id?-1:a.id>b.id?1:0);const tombstones=[];for(const [id,r] of base)if(r.deleted)tombstones.push({id,version:r.version});tombstones.sort((a,b)=>a.id<b.id?-1:a.id>b.id?1:0);
 return {records,tombstones,pending:pending.map(p=>({op:p.op,sent:p.sent})),dropped,sent};
}
console.log(JSON.stringify(lists.map(run)));
