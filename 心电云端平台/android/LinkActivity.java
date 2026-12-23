package com.xiongbot.ecgrecords;

import android.app.*;
import android.graphics.Color;
import android.net.Uri;
import android.os.*;
import android.view.*;
import android.webkit.*;
import android.widget.*;
import java.io.*;
import java.util.*;
import java.util.concurrent.*;
import org.json.JSONObject;

/** Only packaged files run in this view. The LAN endpoint supplies JSON, never scripts. */
public final class LinkActivity extends Activity {
    private static final String ORIGIN="https://workbench.invalid";
    private static final String PHONE="https://phone.invalid";
    private static final String LIFE="https://heartlife.invalid";
    private static boolean allowedPage(Uri uri) {
        if (!"https".equals(uri.getScheme())) return false;
        String path=uri.getPath();
        if(path==null)return false;
        if ("heartlife.invalid".equals(uri.getAuthority()))
            return path.matches("/[a-zA-Z0-9_/-]*");
        return "workbench.invalid".equals(uri.getAuthority()) && "/".equals(path);
    }
    private final ExecutorService pool=Executors.newFixedThreadPool(4);
    private final ProfileExport profileExport=new ProfileExport(this,pool);
    private LinearLayout root;
    private WebView web;
    private WebMessagePort channel;

    private int dp(int value) {return Math.round(value*getResources().getDisplayMetrics().density);}

    @Override public void onCreate(Bundle saved) {
        super.onCreate(saved);
        if(Build.VERSION.SDK_INT>=33)
            getOnBackInvokedDispatcher().registerOnBackInvokedCallback(
                android.window.OnBackInvokedDispatcher.PRIORITY_DEFAULT, this::navigateBack);
        root=new LinearLayout(this);
        root.setOrientation(LinearLayout.VERTICAL);
        root.setBackgroundColor(Color.WHITE);
        root.setPadding(dp(20),dp(24),dp(20),dp(12));
        ScrollView scroll=new ScrollView(this);
        // Keep system insets on the outer view so they cannot replace the page margins.
        scroll.setFitsSystemWindows(true);
        scroll.setFillViewport(true);
        scroll.addView(root);
        setContentView(scroll);
        TextView title=new TextView(this);
        title.setText("心电健康助手");
        title.setTextColor(Color.rgb(8,110,99));
        title.setTextSize(20);
        root.addView(title);
        TextView welcome=new TextView(this);
        welcome.setText("用同一云端账号查看心电和生活记录。手机单机可在「我的」开启双向同步，后台同步需单独授权。");
        welcome.setPadding(0,dp(12),0,dp(14));
        welcome.setTextSize(15);
        root.addView(welcome);
        try (InputStream ignored=getAssets().open("phone/index.json")) {
            Button phone=new Button(this);
            phone.setText("手机单机 · 无需电脑");
            phone.setOnClickListener(v -> open(null));
            root.addView(phone);
        } catch(IOException absent) {welcome.setText("连接电脑可同步测量与记录。");}
        Button cloud=new Button(this);
        cloud.setOnClickListener(v -> startActivity(new android.content.Intent(this,MainActivity.class)));
        cloud.setText("云端工作台 · 登录后跨设备同步");
        cloud.setTextColor(Color.WHITE);
        cloud.setBackgroundTintList(android.content.res.ColorStateList.valueOf(Color.rgb(8,110,99)));
        root.addView(cloud,2);
        TextView local=new TextView(this);
        local.setText("与电脑同步");
        local.setTextColor(Color.rgb(8,110,99));
        local.setPadding(0,dp(18),0,dp(6));
        local.setTextSize(16);
        root.addView(local);
        TextView instructions=new TextView(this);
        instructions.setText("电脑打开「心电健康助手」，点「手机联测」。两端连同一可信 Wi-Fi 或热点。");
        instructions.setTextSize(14);
        instructions.setPadding(0,0,0,dp(10));
        root.addView(instructions);
        Button scan=new Button(this);
        scan.setText("扫码连接电脑");
        scan.setTextColor(Color.WHITE);
        scan.setBackgroundTintList(android.content.res.ColorStateList.valueOf(Color.rgb(8,110,99)));
        scan.setOnClickListener(v->{
            if(checkSelfPermission(android.Manifest.permission.CAMERA)==android.content.pm.PackageManager.PERMISSION_GRANTED)
                scan();
            else requestPermissions(new String[]{android.Manifest.permission.CAMERA},42);
        });
        root.addView(scan);
        Button manual=new Button(this);
        manual.setText("手动配对");
        root.addView(manual);
        LinearLayout fields=new LinearLayout(this);
        fields.setOrientation(LinearLayout.VERTICAL);
        fields.setVisibility(View.GONE);
        root.addView(fields);
        manual.setOnClickListener(v->fields.setVisibility(fields.getVisibility()==View.GONE?View.VISIBLE:View.GONE));
        input=new EditText(this);
        input.setHint("粘贴 ECG1 开头的配对文本");
        input.setSaveEnabled(false);
        input.setImportantForAutofill(View.IMPORTANT_FOR_AUTOFILL_NO);
        input.setInputType(android.text.InputType.TYPE_CLASS_TEXT|android.text.InputType.TYPE_TEXT_VARIATION_PASSWORD);
        input.setFilters(new android.text.InputFilter[]{new android.text.InputFilter.LengthFilter(2048)});
        fields.addView(input);
        Button pair=new Button(this);
        pair.setText("连电脑");
        pair.setOnClickListener(v->confirmCode(input.getText().toString()));
        Button paste=new Button(this);
        paste.setText("从剪贴板粘贴并核对");
        paste.setOnClickListener(v -> {
            try {
                android.content.ClipboardManager clipboard=getSystemService(android.content.ClipboardManager.class);
                android.content.ClipData clip=clipboard.getPrimaryClip();
                CharSequence text=clip!=null&&clip.getItemCount()>0?clip.getItemAt(0).getText():null;
                if(text==null||text.length()>2048||!text.toString().trim().startsWith("ECG1")){
                    input.setError("请先复制电脑的配对文本");return;
                }
                input.setText(text.toString().trim());
                pair.performClick();
            } catch(Exception e){input.setError("请手动粘贴配对文本");}
        });
        fields.addView(paste);
        fields.addView(pair);
        getWindow().setSoftInputMode(WindowManager.LayoutParams.SOFT_INPUT_STATE_ALWAYS_HIDDEN
                | WindowManager.LayoutParams.SOFT_INPUT_ADJUST_RESIZE);

    }

    private EditText input;
    private PairCamera camera;
    private final Handler timer=new Handler(Looper.getMainLooper());
    private final ExecutorService checks=Executors.newSingleThreadExecutor();
    private TextView label;
    private LinkClient activeClient;
    private boolean foreground, checking, interrupted, needsPair;
    private int attempt;
    private final Runnable check=()->ping(false);

    private void scan(){ camera=new PairCamera(this,pool,this::confirmCode); }

    @Override public void onRequestPermissionsResult(int request,String[] names,int[] results){
        super.onRequestPermissionsResult(request,names,results);
        if(request!=42 || isDestroyed() || isFinishing() || web!=null)return;
        if(results.length>0 && results[0]==android.content.pm.PackageManager.PERMISSION_GRANTED)scan();
        else Toast.makeText(this,"未使用相机，可展开手动配对粘贴配对文本",Toast.LENGTH_LONG).show();
    }

    private void confirmCode(String code){
        try {
            LinkClient client=new LinkClient(code);
            new AlertDialog.Builder(this).setTitle("核对电脑信息")
                .setMessage("地址　"+client.address+"\n指纹　"+client.fingerprint+"\n\n请与电脑配对页核对，连接后用同一工作台账号登录。")
                .setNegativeButton("取消",null)
                .setPositiveButton("一致，连接",(dialog,which)->connect(client)).show();
        } catch(Exception ex){
            Toast.makeText(this,"配对码无效或已过期，请检查系统时间并重新扫码",Toast.LENGTH_LONG).show();
        }
    }

    private static final String UNREACHABLE="电脑未响应，请确认两端连接同一可信网络，电脑联测窗口仍在运行。若电脑已重启服务，请重新扫码。";
    private static final String EXPIRED="配对已失效或证书不匹配，请核对系统时间并重新扫码。";

    private static String probe(LinkClient client){
        try{
            int status=client.probe();
            return status==200?null:status==403?EXPIRED:UNREACHABLE;
        } catch(javax.net.ssl.SSLException error){return EXPIRED;}
        catch(Exception error){return UNREACHABLE;}
    }

    private void connect(LinkClient client){
        final int id=++attempt;
        AlertDialog wait=new AlertDialog.Builder(this).setTitle("正在连接电脑")
            .setMessage(client.address).setNegativeButton("取消",(d,w)->attempt++)
            .setOnCancelListener(d->attempt++).show();
        checks.execute(()->{
            String problem=probe(client);
            runOnUiThread(()->{
                if(isDestroyed() || isFinishing() || id!=attempt || web!=null)return;
                wait.dismiss();
                if(problem==null){input.setText("");open(client);return;}
                AlertDialog.Builder error=new AlertDialog.Builder(this).setTitle("未能连接电脑")
                    .setMessage(client.address+"\n\n"+problem)
                    .setNegativeButton("返回配对",null);
                if(!EXPIRED.equals(problem))error.setPositiveButton("重试",(d,w)->connect(client));
                error.show();
            });
        });
    }

    private int failedChecks;
    private void ping(boolean manual){
        if(!foreground || activeClient==null || checking)return;
        timer.removeCallbacks(check);
        checking=true;
        if(manual)label.setText("正在检查连接");
        checks.execute(()->{
            String problem=probe(activeClient);
            runOnUiThread(()->{
                if(isDestroyed() || isFinishing())return;
                checking=false;
                boolean recovered=problem==null && (manual || interrupted);
                interrupted=problem!=null || (!foreground && recovered);
                needsPair=EXPIRED.equals(problem);
                label.setText(needsPair?"需重新配对":interrupted?"正在重连…":"电脑已连接");
                label.setTextColor(interrupted?Color.rgb(149,76,14):Color.rgb(8,110,99));
                failedChecks=problem==null ? 0 : Math.min(4,failedChecks+1);
                if(foreground){
                    if(recovered)web.evaluateJavascript("window.ecgLinkRestored?.()",null);
                    if(manual || recovered)Toast.makeText(this,problem==null?"电脑已连接":problem,Toast.LENGTH_SHORT).show();
                    if(!needsPair)timer.postDelayed(check,interrupted?1000L*failedChecks:12000L);
                }
            });
        });
    }

    @Override protected void onResume(){
        super.onResume();
        if(web!=null)web.onResume();
        foreground=true;
        if(activeClient!=null)ping(false);
    }

    @Override protected void onPause(){
        if(web!=null)web.onPause();
        foreground=false;
        timer.removeCallbacks(check);
        if(camera!=null){camera.dismiss();camera=null;}
        super.onPause();
    }

    private void confirmDisconnect() {
        if(clientAddress==null){
            web.evaluateJavascript("window.phoneBusy && window.phoneBusy()", result -> {
                if ("true".equals(result)) {
                    Toast.makeText(this,"请先结束测量或等待保存",Toast.LENGTH_SHORT).show();return;
                }
                new AlertDialog.Builder(this).setTitle("离开手机单机？")
                    .setMessage("已保存的数据留在手机上，未保存的输入将丢失。")
                    .setNegativeButton("取消",null).setPositiveButton("返回选择",(d,w)->recreate()).show();
            });
            return;
        }
        new AlertDialog.Builder(this).setTitle("连接管理")
            .setMessage("电脑地址 "+clientAddress+" · "+label.getText()+"\n\n重新连接会保留当前页面。电脑服务重启后，请断开再扫码。断开前请保存输入。测量会在电脑上继续。")
            .setNegativeButton("继续联测",null)
            .setNeutralButton("重新连接",(d,w)->ping(true))
            .setPositiveButton("断开",(dialog,which)->recreate()).show();
    }

    private String clientAddress;
    private boolean navigating;
    private void navigateBack() {
        if(web==null){moveTaskToBack(true);return;}
        if(navigating)return;
        navigating=true;
        String start=web.getUrl();
        web.evaluateJavascript("window.ecgLinkedBack ? window.ecgLinkedBack() : false", result -> {
            navigating=false;
            if(isDestroyed() || isFinishing() || !Objects.equals(start,web.getUrl()))return;
            if("true".equals(result))return;
            if(JSONObject.quote("busy").equals(result)){
                Toast.makeText(this,"请先结束测量或回放，或等待加载完成",Toast.LENGTH_SHORT).show();
                return;
            }
            if(web.canGoBack())web.goBack();
            else moveTaskToBack(true);
        });
    }
    @Override public void onBackPressed(){navigateBack();}

    private void open(LinkClient client) {
        final boolean offline=client==null;
        activeClient=client;
        clientAddress=offline?null:client.address;
        ((ViewGroup)root.getParent()).removeView(root);
        root.removeAllViews();
        root.setPadding(0,0,0,0);
        root.setFitsSystemWindows(true);
        setContentView(root);
        LinearLayout bar=new LinearLayout(this);
        bar.setGravity(Gravity.CENTER_VERTICAL);
        Button back=new Button(this);
        back.setText("‹ 返回");
        back.setOnClickListener(v->navigateBack());
        bar.addView(back);
        TextView connected=new TextView(this);
        label=connected;
        connected.setText(offline?"手机单机":"电脑已连接");
        if(!offline && foreground)timer.postDelayed(check,12000);
        connected.setGravity(Gravity.CENTER);
        connected.setTextColor(Color.rgb(8,110,99));
        connected.setContentDescription(offline?"手机单机":"电脑联测 "+client.address);
        bar.addView(connected,new LinearLayout.LayoutParams(0,-2,1));
        Button close=new Button(this);
        close.setText(offline?"切换模式":"连接管理");
        close.setOnClickListener(v->confirmDisconnect());
        bar.addView(close);
        for (Button button : new Button[]{back, close}) {
            button.setAllCaps(false);
            button.setTextSize(13);
            button.setMinHeight(0);
            button.setMinimumHeight(0);
            button.setBackgroundColor(Color.TRANSPARENT);
            button.setTextColor(Color.rgb(8, 110, 99));
            button.setPadding(dp(12), 0, dp(12), 0);
        }
        connected.setTextSize(12);
        root.addView(bar, new LinearLayout.LayoutParams(-1, dp(42)));
        web=new WebView(this);
        WebSettings s=web.getSettings();
        s.setJavaScriptEnabled(true);
        s.setDomStorageEnabled(true);
        s.setAllowFileAccess(false);
        s.setAllowContentAccess(false);
        s.setMixedContentMode(WebSettings.MIXED_CONTENT_NEVER_ALLOW);
        s.setCacheMode(WebSettings.LOAD_NO_CACHE);
        web.setWebChromeClient(new WebChromeClient());
        web.setWebViewClient(new WebViewClient(){
            @Override public boolean shouldOverrideUrlLoading(WebView v,WebResourceRequest r){
                return !r.isForMainFrame() || (offline ? !(PHONE+"/").equals(r.getUrl().toString()) : !allowedPage(r.getUrl()));
            }
            @Override public WebResourceResponse shouldInterceptRequest(WebView v,WebResourceRequest req){
                Uri u=req.getUrl();
                String path=u.getPath();
                boolean life="heartlife.invalid".equals(u.getAuthority());
                if ("https".equals(u.getScheme()) && (offline ? "phone.invalid".equals(u.getAuthority()) : life || "workbench.invalid".equals(u.getAuthority()))
                        && path!=null && "GET".equals(req.getMethod())) {
                    String file=null;
                    if (offline && req.isForMainFrame() && "/".equals(path)) file="phone/phone.html";
                    else if (offline && path.matches("/phone/([a-z0-9_-]+[.]json|phone[.](css|js)|phone-store[.]mjs)")) file=path.substring(1);
                    else if (req.isForMainFrame() && allowedPage(u))
                        file=life ? "life/index.html" : "web/linked.html";
                    else if ("/assets/link.js".equals(path)) file="web/link.js";
                    else if (!life && ("/life-assets/app.js".equals(path) || "/life-assets/app.css".equals(path)))
                        file="life/"+path.substring(13);
                    else if (life && path.matches("/assets/[A-Za-z0-9_-]+[.](js|css|svg|png|woff2)"))
                        file="life/"+path.substring(8);
                    else if (!life && path.matches("/studio-assets/(studio[.]css|(personal|plots|screening|studio)[.]js)"))
                        file=path.substring(1);
                    else if (!life && path.startsWith("/assets/")) file=WebPolicy.asset(path);
                    if (file!=null && (req.isForMainFrame()||!file.endsWith(".html"))) {
                        String mime=file.endsWith(".css")?"text/css":file.endsWith(".json")?"application/json":(file.endsWith(".js")||file.endsWith(".mjs"))?"application/javascript":
                            file.endsWith(".png")?"image/png":"text/html";
                        try {
                            return new WebResourceResponse(mime,"UTF-8",200,"OK",
                                Collections.singletonMap("Cache-Control","no-store"),getAssets().open(file));
                        } catch(IOException ignored) {}
                    }
                }
                return new WebResourceResponse("text/plain","UTF-8",403,"Forbidden",
                    Collections.emptyMap(),new ByteArrayInputStream(new byte[0]));
            }
            @Override public void onPageStarted(WebView v,String url,android.graphics.Bitmap icon) {
                profileExport.close();
                if(channel!=null){channel.close();channel=null;}
            }
            @Override public void onPageFinished(WebView v,String url) {
                Uri current=Uri.parse(url);
                if (channel!=null || isDestroyed() || !url.equals(v.getUrl())) return;
                if (offline) {
                    if ((PHONE+"/").equals(url)) attachPhone(v);
                    return;
                }
                if (!allowedPage(current)) return;
                if ((ORIGIN+"/").equals(url) && url.equals(v.getUrl()))profileExport.attach(v,ORIGIN);
                boolean life="heartlife.invalid".equals(current.getAuthority());
                WebMessagePort[] pair=web.createWebMessageChannel();
                channel=pair[0];
                channel.setWebMessageCallback(new WebMessagePort.WebMessageCallback(){
                    @Override public void onMessage(WebMessagePort port,WebMessage message) {
                        if (!pool.isShutdown()) pool.execute(()->respond(client,port,message.getData(),life));
                    }
                });
                web.postWebMessage(new WebMessage("ecg-link",new WebMessagePort[]{pair[1]}),Uri.parse(life ? LIFE : ORIGIN));
            }
        });
        root.addView(web,new LinearLayout.LayoutParams(-1,0,1));
        web.loadUrl((offline?PHONE:ORIGIN)+"/");
    }

    private void attachPhone(WebView view) {
        PhoneCloud cloud=new PhoneCloud();
        WebMessagePort[] pair=view.createWebMessageChannel();
        channel=pair[0];
        channel.setWebMessageCallback(new WebMessagePort.WebMessageCallback(){
            @Override public void onMessage(WebMessagePort port,WebMessage message) {
                if(channel!=port || pool.isShutdown() || !(PHONE+"/").equals(view.getUrl()))return;
                try {
                    JSONObject input=new JSONObject(message.getData());
                    int id=input.getInt("id");
                    if("login".equals(input.optString("action"))){
                        startActivity(new android.content.Intent(LinkActivity.this,MainActivity.class));
                        return;
                    }
                    pool.execute(()->{
                        String response;
                        try {
                            org.json.JSONObject local=SyncJob.control(getApplicationContext(),input);
                            response=(local!=null?local:cloud.exchange(input)).put("id",id).toString();
                        }
                        catch(Exception e){response="{\"status\":503,\"id\":"+id+"}";}
                        String out=response;
                        runOnUiThread(()->{if(channel==port)port.postMessage(new WebMessage(out));});
                    });
                } catch(org.json.JSONException ignored) {}
            }
        });
        view.postWebMessage(new WebMessage("phone-sync",new WebMessagePort[]{pair[1]}),Uri.parse(PHONE));
    }

    private void respond(LinkClient client,WebMessagePort sender,String payload,boolean life) {
        try {
            JSONObject in=new JSONObject(payload);
            JSONObject out=new JSONObject().put("id",in.getInt("id"));
            try {
                String path=in.getString("path");
                // The bundled dashboard also hosts the private diary and plans.
                // A legacy standalone page still has no access to ECG endpoints.
                if((life && !path.startsWith("/api/v1/")) || path.contains("..") || path.contains("\\") || path.split("[?]",2)[0].contains("%"))throw new IllegalArgumentException();
                LinkClient.Reply reply=client.send(path,in.getString("method"),
                    in.getString("body"),in.getString("csrf"));
                out.put("status",reply.status).put("body",reply.body).put("user",reply.user);
            } catch(Exception e) {
                out.put("status",0);
                runOnUiThread(()->{
                    if(foreground && channel==sender && !needsPair && !interrupted){
                        interrupted=true;
                        label.setText("正在重连…");
                        ping(false);
                    }
                });
            }
            String response=out.toString();
            runOnUiThread(()->{if(channel==sender)channel.postMessage(new WebMessage(response));});
        } catch(org.json.JSONException ignored) {}
    }

    @Override protected void onActivityResult(int request,int result,android.content.Intent data){
        super.onActivityResult(request,result,data);
        profileExport.result(request,result,data);
    }

    @Override protected void onDestroy() {
        profileExport.close();
        timer.removeCallbacks(check);
        checks.shutdownNow();
        pool.shutdownNow();
        if(channel!=null){channel.close();channel=null;}
        if(web!=null){root.removeView(web);web.destroy();}
        super.onDestroy();
    }
}
