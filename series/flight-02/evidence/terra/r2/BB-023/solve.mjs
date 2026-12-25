import {readFileSync} from 'node:fs';
function run(events){
 let base=new Map(), view=new Map(), pending=[], dropped=[], sent=[], epoch=0, online=false;
 const visible=(map,id)=>{let seen=new Set(); while(id!==null){if(seen.has(id))return false; seen.add(id); let r=map.get(id); if(!r||r.deleted)return false; id=r.parent;} return true;};
 const apply=(map,o,validate=true)=>{
  let r=map.get(o.id);
  if(o.kind==='create'){
   if(validate&&((r&&!r.deleted)||(o.parent!==null&&!visible(map,o.parent))))return false;
   map.set(o.id,{version:r?.version??0,parent:o.parent,fields:{...o.fields}});
  }else if(o.kind==='patch'){
   if(validate&&!visible(map,o.id))return false;
   let fields={...(r?.fields??{})}; for(const [k,v] of Object.entries(o.fields)){if(v===null)delete fields[k];else Object.defineProperty(fields,k,{value:v,writable:true,enumerable:true,configurable:true});}
   map.set(o.id,{...r,fields});
  }else{
   if(validate&&!visible(map,o.id))return false;
   map.set(o.id,{version:r?.version??0,deleted:true});
  }
  return true;
 };
 const rebase=()=>{view=new Map(base); let keep=[]; for(const o of pending){if(apply(view,o))keep.push(o);else dropped.push(o.op);} pending=keep;};
 for(const e of events){
  if(e.type==='local'){if(apply(view,e))pending.push({...e,sent:false});}
  else if(e.type==='connect'){if(e.epoch>epoch){epoch=e.epoch;online=true;for(const o of pending)o.sent=false;}}
  else if(e.type==='disconnect'){online=false;for(const o of pending)o.sent=false;}
  else if(e.type==='flush'&&online){let count=pending.filter(o=>o.sent).length, batch=[];for(const o of pending){if(count>=e.max)break;if(!o.sent){o.sent=true;batch.push(o.op);count++;}}if(batch.length)sent.push({epoch,ops:batch});}
  else if(e.type==='remote'){if(e.version>(base.get(e.id)?.version??0)){base.set(e.id,e.deleted?{version:e.version,deleted:true}:{version:e.version,parent:e.parent,fields:{...e.fields}});rebase();}}
  else if(e.type==='ack'||e.type==='reject'){
   let o=pending[0];if(!o||!o.sent||e.epoch!==epoch||e.op!==o.op)continue;
   pending.shift();if(e.type==='reject')dropped.push(o.op);else if(e.version>(base.get(o.id)?.version??0)){apply(base,o,false);base.get(o.id).version=e.version;}rebase();
  }
 }
 const cmp=(a,b)=>a.id<b.id?-1:a.id>b.id?1:0;
 let records=[]; for(const [id,r] of view)if(!r.deleted&&visible(view,id))records.push({id,parent:r.parent,fields:r.fields,version:base.get(id)?.version??0});
 let tombstones=[];for(const [id,r] of base)if(r.deleted)tombstones.push({id,version:r.version});
 return {records:records.sort(cmp),tombstones:tombstones.sort(cmp),pending:pending.map(({op,sent})=>({op,sent})),dropped,sent};
}
console.log(JSON.stringify(JSON.parse(readFileSync(0,'utf8')).map(run)));
