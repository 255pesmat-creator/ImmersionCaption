/* Shared masks come from WordStore. Each click touches only its own preference. */
const rules=(()=>{
  let seq=0,number=0,timer;
  const list=$('rulesList'),language=$('language');
  function render(parent,lang,key,mask,pack){
    const row=element(parent,'div','');row.className='rule';
    const term=element(row,'button',key);term.className='term';term.lang=lang;
    const controls=[];
    function paint(value){
      for(const [flag,input] of controls)input.checked=!!(flag&value);
    }
    async function change(flag,checked){
      const request=seq;
      row.inert=true;
      try{
        const result=await call('preference',{language:lang,word:key,flag,checked});
        for(const item of page?.rows||[]){
          if(page.masks&&item.language===lang&&(item.lemma||item.word)===key)page.masks[item.id]=result.mask;
        }
        if(parent===$('inlineRules')){
          inline(active);
          if(!$('rules').hidden)load(number);
        }else if(request!==seq)return;
        mask=result.mask;paint(mask);
        message(key+(mask?' · Preferences saved':' · Default assistance restored'));
        if(parent===list)await load(number);
      }catch(e){paint(mask);message(e.message)}
      finally{row.inert=false}
    }
    for(const [flag,label] of [[4,pack.prefer&&'Translate more often'],[1,'Hide translation'],[2,pack.reading&&'Hide '+pack.reading.toLowerCase()]]){
      if(!label)continue;
      const wrap=element(row,'label',label);
      const input=document.createElement('input');input.type='checkbox';wrap.prepend(input);
      controls.push([flag,input]);input.onchange=()=>change(flag,input.checked);
    }
    paint(mask);
    const reset=element(row,'button','Reset');reset.disabled=!mask;reset.onclick=()=>change(0,false);
    const detail=element(row,'div','');detail.className='definition';detail.hidden=true;
    let delay,loaded=false,working=false,locked=false;
    async function lookup(){
      if(!row.isConnected)return;
      detail.hidden=false;
      if(loaded||working)return;
      working=true;detail.textContent='Looking up…';
      try{
        const result=await call('lookup',{language:lang,word:key});
        detail.textContent=[result.readings.join(' · '),result.meanings.join(' · ')].filter(Boolean).join('\n')||'No definition available.';
        loaded=true;
      }catch(e){detail.textContent=e.message}
      finally{working=false}
    }
    function close(){clearTimeout(delay);if(!locked)detail.hidden=true}
    term.onmouseenter=()=>{clearTimeout(delay);delay=setTimeout(lookup,240)};
    term.onfocus=lookup;term.onblur=close;row.onmouseleave=close;
    term.onclick=()=>{locked=!locked;if(locked)lookup();else close()};
  }
  async function load(pageNo=number){
    clearTimeout(timer);
    const id=++seq;
    const code=language.value;
    try{
      const result=await call('preferences',{page:pageNo,language:code,
        query:$('ruleSearch').value,filter:$('ruleFilter').value});
      if(id!==seq)return;
      language.replaceChildren();
      for(const [lang,pack] of Object.entries(result.packs))element(language,'option',pack.name).value=lang;
      if(!language.options.length)throw Error('Install a language pack to use word preferences.');
      if(!code){return load(0)}
      if(!result.packs[code]){throw Error('This language pack is unavailable.')}
      language.value=code;number=result.page;
      const pack=result.packs[code];
      $('ruleFilter').lastElementChild.textContent='Hide '+(pack.reading||'readings').toLowerCase();
      list.replaceChildren();
      for(const [lang,word,mask] of result.rows)render(list,lang,word,mask,pack);
      if(!result.rows.length)element(list,'p','No matching preferences. Change a word from Saved or the caption dictionary.').className='hint';
      $('ruleCount').textContent=result.total+' words';
      $('rulePage').textContent='Page '+(number+1)+' of '+Math.max(1,Math.ceil(result.total/40));
      $('rulesPrev').disabled=!number;$('rulesNext').disabled=(number+1)*40>=result.total;
    }catch(e){if(id===seq)message(e.message)}
  }
  function inline(item){
    const box=$('inlineRules');
    box.replaceChildren();
    const pack=item?.word&&page?.packs?.[item.language];
    box.hidden=!pack;
    if(!pack)return;
    if(!page.masks){box.textContent='Preferences unavailable. Refresh to retry.';return}
    render(box,item.language,item.lemma||item.word,page.masks[item.id]||0,pack);
  }
  function open(){
    $('ruleSearch').value='';$('ruleFilter').value=0;load(0);
  }
  $('rulesPrev').onclick=()=>load(number-1);
  $('rulesNext').onclick=()=>load(number+1);
  language.onchange=$('ruleFilter').onchange=()=>{load(0)};
  $('ruleSearch').oninput=()=>{seq++;clearTimeout(timer);timer=setTimeout(()=>load(0),220)};
  return {load,open,inline};
})();
