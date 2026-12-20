/* Keep edits local until the learner explicitly saves a shared template. */
const cards=(()=>{
  let preset,original,draft,changed=false;
  function dirty(){return changed}
  function discard(){return !changed||confirm('Discard unsaved card layout changes?')}
  function edit(){
    const fields=[...$('placements').querySelectorAll('select')];
    for(const [side,bit] of [['front',1],['back',2]])
      draft[side]=fields.filter(b=>Number(b.value)&bit).map(b=>b.dataset.field);
    draft.highlight=$('highlight').checked;
    changed=true;
    $('dirty').textContent='Unsaved changes';
    preview();sync();
  }
  function update(reset=false,defaults=false){
    if(changed&&!reset)return;
    preset=$('preset').value;
    original=page.templates[preset];
    if(!original)return;
    draft=structuredClone(defaults?page.defaults[preset]:original);changed=defaults;
    $('placements').replaceChildren();$('dirty').textContent=changed?'Unsaved changes':'';
    for(const [key,title] of Object.entries(page.fields)){
      const label=element($('placements'),'label',title);
      const select=element(label,'select','');
      select.dataset.field=key;select.setAttribute('aria-label',title);
      for(const [value,name] of [[1,'Front'],[2,'Back'],[3,'Both'],[0,'Off']])
        element(select,'option',name).value=value;
      select.value=Number(draft.front.includes(key))+2*Number(draft.back.includes(key));
      select.onchange=edit;
    }
    $('highlight').checked=draft.highlight;
  }
  function change(){
    if(!discard()){$('preset').value=preset;return}
    update(true);preview();sync();
  }
  $('resetLayout').onclick=()=>{update(true);preview();sync()};
  $('defaultLayout').onclick=()=>{update(true,true);preview();sync()};
  $('highlight').onchange=edit;
  $('saveLayout').onclick=async()=>{
    if(!page||busy)return;
    busy=true;sync();
    try{
      const deck=$('deck').value.trim();
      const result=await call('template',{layout:draft,original,preset,deck});
      page.templates[preset]=result.layout;page.preset=preset;page.deck=deck;
      update(true);preview();message(result.message);
    }catch(e){message(e.message)}
    finally{busy=false;sync()}
  };
  window.addEventListener('beforeunload',e=>{if(changed){e.preventDefault();e.returnValue=true}});
  return {dirty,discard,update,change,layout:()=>draft};
})();

function section(id){
  for(const name of ['saved','rules','cards'])
    $(name+'Tab').setAttribute('aria-pressed',String(id===name));
  $('workspace').hidden=id==='rules';
  $('rules').hidden=id!=='rules';
  $('detail').hidden=id==='cards';
  $('custom').hidden=id!=='cards';
  if(id!=='saved')player.stop();
  message('');
  if(id==='rules')rules.open();
  else if(id==='saved')rules.inline(active);
  if(id==='saved'&&cards.dirty())message('Save or revert the layout in Anki before exporting.');
}
for(const id of ['saved','rules','cards'])$(id+'Tab').onclick=()=>section(id);
sync();load();
