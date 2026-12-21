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
    private final ExecutorService pool=Executors.newFixedThreadPool(4);
    private LinearLayout root;
    private WebView web;
    private WebMessagePort channel;

    private int dp(int value) {return Math.round(value*getResources().getDisplayMetrics().density);}

    @Override public void onCreate(Bundle saved) {
        super.onCreate(saved);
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
        title.setTextSize(22);
        root.addView(title);
        TextView welcome=new TextView(this);
        welcome.setText("选择记录所在的工作台。手机与电脑连接同一服务，登录同一账号即可查看相同的记录。");
        welcome.setPadding(0,dp(12),0,dp(14));
        welcome.setTextSize(15);
        root.addView(welcome);
        Button cloud=new Button(this);
        cloud.setText("云端工作台 · 使用原项目账号");
        cloud.setOnClickListener(v -> startActivity(new android.content.Intent(this,MainActivity.class)));
        root.addView(cloud);
        TextView local=new TextView(this);
        local.setText("电脑工作台 · 同网联测");
        local.setTextColor(Color.rgb(8,110,99));
        local.setPadding(0,dp(24),0,0);
        local.setTextSize(18);
        root.addView(local);
        TextView instructions=new TextView(this);
        instructions.setText("\n电脑解压后启动「启动手机联测」。手机和电脑连接同一可信网络。\n\n用手机本地扫码工具复制电脑上的配对文本，粘贴到下方。每次重启电脑服务都要重新配对。请勿使用他人提供的配对码。\n");
        instructions.setTextSize(16);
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
                    .setMessage("地址　"+client.address+"\n指纹　"+client.fingerprint+"\n\n确认后，手机与电脑共用电脑工作台。云端归档需另行授权。请用演示账号登录。")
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

    }

    private void open(LinkClient client) {
        ((ViewGroup)root.getParent()).removeView(root);
        root.removeAllViews();
        setContentView(root);
        root.setPadding(0,0,0,0);
        Button close=new Button(this);
        close.setText("电脑联测 · "+client.address+"　断开");
        close.setOnClickListener(v->recreate());
        root.addView(close);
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
            @Override public boolean shouldOverrideUrlLoading(WebView v,WebResourceRequest r){return true;}
            @Override public WebResourceResponse shouldInterceptRequest(WebView v,WebResourceRequest req){
                Uri u=req.getUrl();
                String path=u.getPath();
                if ("https".equals(u.getScheme()) && "workbench.invalid".equals(u.getAuthority())
                        && path!=null && "GET".equals(req.getMethod())) {
                    String file="/".equals(path) ? "web/linked.html" : WebPolicy.asset(path);
                    if (path.matches("/studio-assets/(studio[.]css|(personal|plots|studio)[.]js)"))
                        file=path.substring(1);
                    if (file!=null && ("/".equals(path)||!file.endsWith(".html"))) {
                        String mime=file.endsWith(".css")?"text/css":file.endsWith(".js")?"application/javascript":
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
                if (!(ORIGIN+"/").equals(url) || channel!=null || isDestroyed()) return;
                WebMessagePort[] pair=web.createWebMessageChannel();
                channel=pair[0];
                channel.setWebMessageCallback(new WebMessagePort.WebMessageCallback(){
                    @Override public void onMessage(WebMessagePort port,WebMessage message) {
                        if (!pool.isShutdown()) pool.execute(()->respond(client,port,message.getData()));
                    }
                });
                web.postWebMessage(new WebMessage("ecg-link",new WebMessagePort[]{pair[1]}),Uri.parse(ORIGIN));
            }
        });
        root.addView(web,new LinearLayout.LayoutParams(-1,0,1));
        web.loadUrl(ORIGIN+"/");
    }

    private void respond(LinkClient client,WebMessagePort sender,String payload) {
        try {
            JSONObject in=new JSONObject(payload);
            JSONObject out=new JSONObject().put("id",in.getInt("id"));
            try {
                LinkClient.Reply reply=client.send(in.getString("path"),in.getString("method"),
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
