// Dedicated WebMessagePort for the packaged page. No API access from navigated pages.
(() => {
  // Android's gesture, hardware key and toolbar use the same hierarchy.
  window.ecgLinkedBack=()=>{
    const byId=id=>document.getElementById(id);
    const dialog=document.querySelector('dialog[open]');
    if(dialog){
      if(dialog.requestClose)dialog.requestClose();else dialog.close();
      return true;
    }
    // HeartLife uses both native dialogs and a portalled confirmation dialog.
    if(location.hostname==='heartlife.invalid'){
      const close=document.querySelector('.hl-dialog-content .hl-dialog-close');
      if(close){close.click();return true}
      return false;
    }
    if(location.hostname!=='workbench.invalid')return false;
    if (byId('studio-root')?.hidden && window.UnifiedHealth?.back()) return true;
    const menu=document.querySelector('.more-tools[open]');
    if(menu){menu.open=false;return true}
    const host=byId('studio-root');
    if(host&&!host.hidden&&host.shadowRoot){
      const el=id=>host.shadowRoot.getElementById(id);
      const consent=el('ai-confirm');
      if(consent?.open){consent.close('cancel');return true}
      const study=el('study'),back=el('back'),close=el('closeStudio');
      if(study&&!study.hidden){
        if(study.classList.contains('technical')){el('summary-mode').click();return true}
        const fold=study.querySelector('details[open]');
        if(fold){fold.open=false;return true}
      }
      if(study&&!study.hidden&&back&&!back.hidden){back.click();return true}
      if(close?.disabled)return 'busy';
      if(close){close.click();return true}
    }
    const shell=byId('workspace-shell');
    if(shell&&!shell.hidden){
      const page=shell.dataset.mobileView;
      if(page==='results'&&byId('back-records')){byId('back-records').click();return true}
      if(page&&page!=='records'&&byId('nav-records')){byId('nav-records').click();return true}
      const filters=byId('filter-panel');
      if(filters?.open&&window.matchMedia('(max-width: 720px)').matches){filters.open=false;return true}
      const reset=byId('health-clear');
      if(reset&&!reset.hidden){reset.click();return true}
    }
    return false;
  };
  const pending = new Map();
  let next = 0;
  const ready = new Promise(resolve => {
    function receive(e) {
      if (e.data !== 'ecg-link' || e.ports.length !== 1) return;
      window.removeEventListener('message',receive);
      const port = e.ports[0];
      port.onmessage = event => {
        const msg = JSON.parse(event.data);
        const handler = pending.get(msg.id);
        if (handler) handler(msg);
      };
      resolve(port);
    }
    window.addEventListener('message', receive);
  });
  document.addEventListener('click',event=>{
    const anchor=event.target.closest?.('a');
    if(anchor && anchor.target==='_blank' && ['workbench.invalid','heartlife.invalid'].includes(anchor.hostname)){
      anchor.target='_self';
    }
  },true);
  window.fetch = async function(path, options={}) {
    const url = new URL(path, location.href);
    if (url.origin !== location.origin || !(url.pathname.startsWith('/api/') || url.pathname === '/health'))
      throw Error('联测只连接已配对的工作台');
    const port = await ready;
    const {signal} = options;
    const messageMethod=(options.method||'GET').toUpperCase();
    const id = ++next;
    const message = JSON.stringify({id, path:url.pathname+url.search, method:options.method||'GET',
      csrf:new Headers(options.headers).get('X-CSRF-Token')||'', body:options.body||''});
    return new Promise((resolve,reject) => {
      const abort = () => {pending.delete(id); reject(signal.reason || Error('连接超时'))};
      if (signal?.aborted) return abort();
      signal?.addEventListener('abort',abort,{once:true});
      pending.set(id, msg => {
        pending.delete(id);
        signal?.removeEventListener('abort',abort);
        if (!msg.status) {
          // Retry one failed read after a short Wi-Fi interruption. Never replay writes.
          if(!options.retried && messageMethod==='GET' && !signal?.aborted){
            setTimeout(()=>resolve(window.fetch(path,{...options,retried:true})),700);
            return;
          }
          return reject(Error('电脑未连接，请检查网络或在连接管理中重新连接'));
        }
        const headers = {'Content-Type':'application/json'};
        if (msg.user) headers['X-ECG-User'] = msg.user;
        const life=location.hostname==='heartlife.invalid';
        if(msg.status===200 && ['/api/auth/config','/api/heartlife/link','/api/v1/public-config','/api/v1/me/ecg/link'].includes(url.pathname)){
          const cfg=JSON.parse(msg.body);
          if(life){
            if(cfg.ecg_url)cfg.ecg_url='https://workbench.invalid/';
            if(cfg.ecg_external_url)cfg.ecg_external_url='https://workbench.invalid/';
          }else if(cfg.heartlife_url){
            cfg.heartlife_url=(document.querySelector('meta[name="paired-life"]'))?'https://heartlife.invalid':null;
          }
          msg.body=JSON.stringify(cfg);
        }
        resolve(new Response(msg.status===204 ? null : msg.body, {status:msg.status,headers}));
      });
      port.postMessage(message);
    });
  };
})();
