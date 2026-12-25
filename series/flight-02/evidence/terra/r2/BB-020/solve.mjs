import {readFileSync} from 'node:fs';
function reconcile(session){
 let chars=[],confirmedEdits=[],pending=[],redo=[],rev=0,buffer=new Map(),seen=new Set(),serial=0;
 for(const c of session.base)chars.push({id:serial++,c,owner:null});
 function visible(edits){
  const active=new Set(edits), hidden=new Set();for(const e of edits)for(const id of e.targets)hidden.add(id);
  return chars.filter(c=>(c.owner===null||active.has(c.owner))&&!hidden.has(c.id));
 }
 function make(event,view){
  let offset=0,first=0;while(first<view.length&&offset<event.at){offset+=view[first].c.length;first++;}
  let last=first, end=event.at+event.remove;while(last<view.length&&offset<end){offset+=view[last].c.length;last++;}
  let edit={id:event.id,targets:view.slice(first,last).map(c=>c.id)};
  let insert=[...event.text].map(c=>({id:serial++,c,owner:edit}));
  let pos=first===0?0:chars.indexOf(view[first-1])+1;chars.splice(pos,0,...insert);
  return edit;
 }
 function execute(e){
  if(e.type==='remote'){let edit=make(e,visible(confirmedEdits));confirmedEdits.push(edit);}
  else {let edit=pending.shift();confirmedEdits.push(edit);}
 }
 for(const e of session.events){
  if(e.type==='local'){pending.push(make(e,visible([...confirmedEdits,...pending])));redo=[];}
  else if(e.type==='undo'){if(pending.length)redo.push(pending.pop());}
  else if(e.type==='redo'){if(redo.length)pending.push(redo.pop());}
  else if(!seen.has(e.rev)){seen.add(e.rev);buffer.set(e.rev,e);while(buffer.has(rev+1)){let next=buffer.get(++rev);buffer.delete(rev);execute(next);}}
 }
 let active=[...confirmedEdits], before=visible(active), confirmed=before.map(c=>c.c).join(''), output=[];
 for(const edit of pending){
  active.push(edit);let after=visible(active), oldIds=new Set(before.map(c=>c.id)),newIds=new Set(after.map(c=>c.id));
  let i=0,j=0,offset=0,splices=[];
  while(i<before.length||j<after.length){
   let at=offset, removed=0, added='';
   while(i<before.length&&!newIds.has(before[i].id)){removed+=before[i].c.length;offset+=before[i].c.length;i++;}
   while(j<after.length&&!oldIds.has(after[j].id)){added+=after[j].c;j++;}
   if(removed||added)splices.push([at,removed,added]);
   if(i<before.length&&j<after.length){offset+=before[i].c.length;i++;j++;}
  }
  output.push({id:edit.id,splices});before=after;
 }
 return {rev,confirmed,text:before.map(c=>c.c).join(''),pending:output};
}
console.log(JSON.stringify(JSON.parse(readFileSync(0,'utf8')).map(reconcile)));
