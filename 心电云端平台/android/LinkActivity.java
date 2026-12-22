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
        return "workbench.invalid".equals(uri.getAuthority()) && ("/".equals(path)||"/heartlife-connect".equals(path));
    }
    private final ExecutorService pool=Executors.newFixedThreadPool(4);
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
        root.setFitsSystemWindows(true);
        root.setPadding(dp(20),dp(24),dp(20),dp(12));
        ScrollView scroll=new ScrollView(this);
        scroll.setFillViewport(true);
        scroll.addView(root);
        setContentView(scroll);
        TextView title=new TextView(this);
        title.setText("心电健康助手");
        title.setTextColor(Color.rgb(8,110,99));
        title.setTextSize(20);
        root.addView(title);
        TextView welcome=new TextView(this);
        welcome.setText("连接电脑可同步测量与记录。手机单机使用独立的本机档案。");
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
        cloud.setText("云端工作台 · 使用原项目账号");
        cloud.setOnClickListener(v -> startActivity(new android.content.Intent(this,MainActivity.class)));
        TextView local=new TextView(this);
        local.setText("连接电脑");
        local.setTextColor(Color.rgb(8,110,99));
        local.setPadding(0,dp(24),0,0);
        local.setTextSize(16);
        root.addView(local);
        TextView instructions=new TextView(this);
        instructions.setText("\n电脑启动「启动手机联测」，连接同一可信网络。复制本次配对文本，粘贴后核对指纹。请勿使用他人的配对码。\n");
        instructions.setTextSize(14);
        root.addView(instructions);
        EditText input=new EditText(this);
        input.setHint("粘贴 ECG1 开头的配对文本");
        input.setMaxLines(3);
        input.setSaveEnabled(false);
        input.setImportantForAutofill(View.IMPORTANT_FOR_AUTOFILL_NO);
        input.setInputType(android.text.InputType.TYPE_CLASS_TEXT|android.text.InputType.TYPE_TEXT_FLAG_NO_SUGGESTIONS);
        root.addView(input);
        Button pair=new Button(this);
        pair.setText("连电脑");
        pair.setOnClickListener(v -> {
            try {
                LinkClient client=new LinkClient(input.getText().toString());
                new AlertDialog.Builder(this).setTitle("请与电脑屏幕逐项核对")
                    .setMessage("地址　"+client.address+"\n指纹　"+client.fingerprint+"\n\n确认后，手机与电脑共用电脑工作台。云端归档需另行授权。请登录电脑工作台账号。")
                    .setNegativeButton("取消",null)
                    .setPositiveButton("一致，连接",(dialog,which)->{input.setText("");open(client);}).show();
            } catch(Exception ex) {input.setError("配对文本无效或已过期，请重新扫码并检查系统时间");}
        });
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
        root.addView(paste);
        root.addView(pair);
        TextView remote=new TextView(this);
        remote.setText("公网服务 · 与电脑工作台分别保存数据");
        remote.setPadding(0,dp(24),0,dp(10));
        remote.setTextColor(Color.rgb(65,92,92));
        root.addView(remote);
        root.addView(cloud);
        getWindow().setSoftInputMode(WindowManager.LayoutParams.SOFT_INPUT_STATE_ALWAYS_HIDDEN
                | WindowManager.LayoutParams.SOFT_INPUT_ADJUST_RESIZE);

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
            .setMessage("电脑地址 "+clientAddress+"\n重新连接会刷新页面。断开后需重新配对。正在进行的测量会在电脑上继续。")
            .setNegativeButton("继续联测",null)
            .setNeutralButton("重新连接",(d,w)->web.reload())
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
        clientAddress=offline?null:client.address;
        ((ViewGroup)root.getParent()).removeView(root);
        root.removeAllViews();
        setContentView(root);
        root.setPadding(0,0,0,0);
        LinearLayout bar=new LinearLayout(this);
        bar.setGravity(Gravity.CENTER_VERTICAL);
        Button back=new Button(this);
        back.setText("‹ 返回");
        back.setOnClickListener(v->navigateBack());
        bar.addView(back);
        TextView connected=new TextView(this);
        connected.setText(offline?"手机单机":"电脑联测");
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
                        file=life ? "life/index.html" : "/".equals(path) ? "web/linked.html" : "web/linked-connect.html";
                    else if ("/assets/link.js".equals(path)) file="web/link.js";
                    else if (!life && ("/life-assets/app.js".equals(path) || "/life-assets/app.css".equals(path)))
                        file="life/"+path.substring(13);
                    else if (life && path.matches("/assets/[A-Za-z0-9_-]+[.](js|css|svg|png|woff2)"))
                        file="life/"+path.substring(8);
                    else if (!life && path.matches("/studio-assets/(studio[.]css|(personal|plots|studio)[.]js)"))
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
                if(channel!=null){channel.close();channel=null;}
            }
            @Override public void onPageFinished(WebView v,String url) {
                Uri current=Uri.parse(url);
                if (offline || !allowedPage(current) || channel!=null || isDestroyed()) return;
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
            } catch(Exception e) {out.put("status",0);}
            String response=out.toString();
            runOnUiThread(()->{if(channel==sender)channel.postMessage(new WebMessage(response));});
        } catch(org.json.JSONException ignored) {}
    }

    @Override protected void onDestroy() {
        pool.shutdownNow();
        if(channel!=null){channel.close();channel=null;}
        if(web!=null){root.removeView(web);web.destroy();}
        super.onDestroy();
    }
}
