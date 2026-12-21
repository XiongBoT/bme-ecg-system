// Dedicated WebMessagePort for the packaged page. No API access from navigated pages.
(() => {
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
        if (!msg.status) return reject(Error('电脑未连接，请检查网络或重新配对'));
        const headers = {'Content-Type':'application/json'};
        if (msg.user) headers['X-ECG-User'] = msg.user;
        const life=location.hostname==='heartlife.invalid';
        if(msg.status===200 && ['/api/auth/config','/api/heartlife/link','/api/v1/public-config','/api/v1/me/ecg/link'].includes(url.pathname)){
          const cfg=JSON.parse(msg.body);
          if(life){
            if(cfg.ecg_url)cfg.ecg_url='https://workbench.invalid/';
            if(cfg.ecg_external_url)cfg.ecg_external_url='https://workbench.invalid/';
          }else if(cfg.heartlife_url){
            cfg.heartlife_url=(document.querySelector('meta[name="paired-life"]')||location.pathname==='/heartlife-connect')?'https://heartlife.invalid':null;
          }
          msg.body=JSON.stringify(cfg);
        }
        resolve(new Response(msg.status===204 ? null : msg.body, {status:msg.status,headers}));
      });
      port.postMessage(message);
    });
  };
})();
