'use strict';
const $=id=>document.getElementById(id);
let page,active,anchor,version=0,searchTimer,busy=false,editing;
const selected=new Map();
function element(parent,tag,text=''){
  const el=document.createElement(tag);el.textContent=text;parent.append(el);return el;
}
function message(text){$('message').textContent=text}
async function call(library,fields={}){
  const result=await chrome.runtime.sendNativeMessage('org.immersioncaption.overlay',{library,...fields,clientVersion:library==='list'?chrome.runtime.getManifest().version:undefined});
  if(result.error)throw Object.assign(Error(result.error),{stale:result.stale});
  return result;
}
function highlight(el,row){
  const {word,sentence,word_start}=row;
  const index=word_start!==null&&Array.from(sentence).slice(word_start).join('').startsWith(word)?
    Array.from(sentence).slice(0,word_start).join('').length:sentence.indexOf(word);
  if(!word||index<0){el.textContent=sentence;return}
  el.textContent=sentence.slice(0,index);element(el,'mark',word);el.append(sentence.slice(index+word.length));
}
function preview(){
  for(const side of ['front','back']){
    const box=$(side);box.replaceChildren();
    if(!active)continue;
    const template=cards.layout();
    for(const field of template[side]){
      const text=field==='audio'?(active.size?'♫ Sentence audio':''):
        field==='word_audio'?(active.word_size?'♫ Word audio':''):active[field];
      if(!text)continue;
      const p=element(box,'p',text);
      if(field==='sentence'&&template.highlight)highlight(p,active);
    }
    if(!box.childElementCount)box.textContent='Empty side · choose another template';
  }
}
function show(row){
  player.bind(row);
  active=row;
  rules.inline(row);
  $('word').textContent=row?(row.word||'Sentence'):'No examples found';
  for(const k of ['translation','notes','meanings','readings'])$(k).textContent=row?.[k]||'';
  if(row)highlight($('sentence'),row);else $('sentence').textContent='';
  $('edit').disabled=!row||busy;
  preview();sync();
}
function sync(){
  const items=page?.rows||[];
  let checked=0;
  [...$('entries').children].forEach((el,i)=>{
    const row=items[i];
    el.classList.toggle('focus',row.id===active?.id);
    const chosen=selected.has(row.id);
    el.firstChild.checked=chosen;
    if(chosen)checked++;
  });
  $('page').checked=!!checked&&checked===items.length;
  $('page').indeterminate=checked>0&&checked<items.length;
  $('selected').textContent=selected.size+' selected';
  for(const name of ['send','package','clear'])$(name).disabled=busy||!selected.size||(name!=='clear'&&cards.dirty());
  $('all').disabled=busy||!page?.total;
  $('custom').inert=busy||!page;
  for(const name of ['load','refresh','find','page','deck','preset'])$(name).disabled=busy;
  $('entries').inert=busy;
  $('prev').disabled=busy||!page?.page;
  $('next').disabled=busy||!page?.more;
  $('edit').disabled=busy||!active;
  $('removeEntry').disabled=busy||!active;
  $('trimWord').disabled=busy||!active?.word||!active?.size;
  $('trimWord').title=active?.word&&active?.size?'Choose word timing from this sentence':'Requires a saved word and sentence recording';
  $('inlineRules').inert=busy;
}
function choose(row,checked){
  if(checked)selected.set(row.id,row.ref);else selected.delete(row.id);
}
function draw(){
  $('entries').replaceChildren();
  page.rows.forEach((row,i)=>{
    const el=element($('entries'),'div');el.className='entry';
    const check=element(el,'input');check.type='checkbox';check.setAttribute('aria-label','Select '+(row.word||'sentence'));
    const button=element(el,'button');
    element(button,'strong',row.word||row.sentence);
    element(button,'span',row.word?row.sentence:row.translation);
    el.onclick=e=>{
      if(e.shiftKey&&anchor!==undefined){
        for(const item of page.rows.slice(Math.min(i,anchor),Math.max(i,anchor)+1))choose(item,true);
      }else{
        const multi=e.target===check||e.ctrlKey||e.metaKey;
        if(!multi)selected.clear();
        choose(row,!multi||!selected.has(row.id));anchor=i;
      }
      show(row);
    };
  });
  $('count').textContent=page.total+' examples';
  $('num').textContent='Page '+(page.page+1);
  $('entries').scrollTop=0;
}
async function load(number=0,focus=null,autoSelect=true,reset=false){
  const request=++version;
  try{
    const result=await call('list',{page:number,query:$('find').value});
    if(request!==version)return;
    if(!page||reset){
      $('preset').replaceChildren();
      $('deck').value=result.deck;
      for(const name of Object.keys(result.templates))element($('preset'),'option',name);
      $('preset').value=result.preset;
    }
    page=result;anchor=undefined;
    cards.update(reset);
    for(const item of page.rows){
      if(selected.has(item.id)&&selected.get(item.id)!==item.ref){
        selected.delete(item.id);
        autoSelect=false;
        message('A selected entry changed. Review and reselect it before exporting.');
      }
    }
    $('package').title='Save in '+page.folder;
    draw();
    const row=page.rows.find(r=>r.id===focus)||page.rows[0];
    if(autoSelect&&row&&!selected.size&&(number===0||focus===row.id))choose(row,true);
    if(row&&selected.has(row.id))anchor=page.rows.indexOf(row);
    show(row);
  }catch(e){message(e.message)}
}
$('page').onchange=()=>{for(const row of page.rows)choose(row,$('page').checked);sync()};
$('clear').onclick=()=>{selected.clear();anchor=undefined;sync()};
$('find').oninput=()=>{
  clearTimeout(searchTimer);version++;selected.clear();sync();
  searchTimer=setTimeout(()=>load(),200);
};
$('refresh').onclick=()=>{
  if(!$('rules').hidden)return rules.load();
  if(!cards.discard())return;
  clearTimeout(searchTimer);selected.clear();message('');load(0,null,true,true);
};
$('all').onclick=async()=>{
  const seq=++version;
  clearTimeout(searchTimer);
  try{
    const result=await call('select',{query:$('find').value});
    if(seq!==version)return;
    selected.clear();
    for(const [id,ref] of result.refs)selected.set(id,ref);
    await load(0);
  }catch(e){message(e.message)}
};
$('prev').onclick=()=>load(page.page-1);
$('next').onclick=()=>load(page.page+1);
$('preset').onchange=()=>cards.change();
$('edit').onclick=()=>{
  editing=active;
  $('defs').value=active.meanings;$('trans').value=active.translation;$('memo').value=active.notes;
  $('editError').textContent='';$('editor').showModal();
};
$('cancel').onclick=()=>$('editor').close();
$('editor').querySelector('form').onsubmit=async e=>{
  e.preventDefault();
  try{
    const result=await call('edit',{refs:[[editing.id,editing.ref]],meanings:$('defs').value,translation:$('trans').value,notes:$('memo').value});
    $('editor').close();selected.delete(editing.id);
    await load(page.page,editing.id);message(result.message);
  }catch(err){$('editError').textContent=err.message}
};
async function exportAction(action){
  if(busy)return;
  if(action!=='decks'&&(!selected.size||!$('deck').value.trim())){message('Select examples and enter a deck name.');return}
  const refs=[...selected],deck=$('deck').value.trim(),preset=$('preset').value;
  if(action==='send'&&!confirm('Send '+refs.length+' selected examples to “'+deck+'” using '+preset+'?'))return;
  busy=true;sync();message(action==='decks'?'Loading decks…':'Preparing cards…');
  try{
    const result=await call(action,{refs,deck,preset,layout:page.templates[preset]});
    if(action==='decks'){
      $('decks').replaceChildren();
      for(const name of result.decks)element($('decks'),'option').value=name;
      if(!result.decks.includes(deck))$('deck').value=result.decks[0]||'';
      message(result.decks.length+' decks found. Choose one in the Deck field.');
    }else message(result.message);
  }catch(err){
    if(err.stale){
      for(const id of err.stale)selected.delete(id);
      await load(page.page,active?.id,false);
    }
    message(err.message);
  }
  finally{busy=false;sync()}
}
$('load').onclick=()=>exportAction('decks');
$('send').onclick=()=>exportAction('send');
$('package').onclick=()=>exportAction('package');
window.addEventListener('focus',()=>{
  if(!$('rules').hidden)return rules.load();
  if(page&&!busy&&!document.querySelector('dialog[open]'))load(page.page,active?.id);
});
