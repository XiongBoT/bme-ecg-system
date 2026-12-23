package com.xiongbot.ecgrecords;

import android.webkit.CookieManager;
import java.io.*;
import java.net.URL;
import java.nio.charset.StandardCharsets;
import javax.net.ssl.HttpsURLConnection;
import org.json.JSONObject;

/** Only fixed endpoints. Never return cookies, credentials or tickets to the phone page. */
final class PhoneCloud {
    private static final class Failure extends IOException {
        final int status;
        Failure(int status) { this.status=status; }
    }
    private String login, lifeCookie, lifeCsrf, lifeProfile;

    private static String cookie() throws Failure {
        String value=CookieManager.getInstance().getCookie(WebPolicy.ORIGIN);
        if(value==null||value.isEmpty())throw new Failure(401);
        return value;
    }

    private JSONObject request(String path, String csrf, JSONObject body) throws Exception {
        if(!login.equals(cookie()))throw new Failure(401);
        HttpsURLConnection c=(HttpsURLConnection)new URL(WebPolicy.ORIGIN+path).openConnection();
        try {
            c.setInstanceFollowRedirects(false);
            c.setConnectTimeout(8000);
            c.setReadTimeout(20000);
            c.setUseCaches(false);
            boolean life=path.equals("/api/life-ui/me/offline")||path.equals("/api/life-ui/me/replica");
            c.setRequestProperty("Cookie",life?login+"; "+lifeCookie:login);
            if(life)c.setRequestProperty("X-Life-CSRF",lifeCsrf);
            if(body!=null){
                c.setRequestProperty("X-CSRF-Token",csrf);
                c.setRequestProperty("Content-Type","application/json");
                c.setRequestMethod("POST");
                c.setDoOutput(true);
                try(OutputStream stream=c.getOutputStream()){
                    stream.write(body.toString().getBytes(StandardCharsets.UTF_8));
                }
            }
            int status=c.getResponseCode();
            if(status!=200)throw new Failure(status);
            if(!login.equals(cookie()))throw new Failure(401);
            if(path.equals("/api/life-ui/auth/workbench")){
                String header=c.getHeaderField("Set-Cookie");
                if(header==null||!header.split(";",2)[0].matches("hl_local_[0-9a-f]{24}=[A-Za-z0-9_-]{16,160}"))
                    throw new Failure(401);
                lifeCookie=header.split(";",2)[0];
            }
            try(InputStream in=c.getInputStream()){
                ByteArrayOutputStream bytes=new ByteArrayOutputStream();
                byte[] block=new byte[2048];
                int n;
                while((n=in.read(block))!=-1){
                    if(bytes.size()+n>(path.endsWith("/replica")?4194304:32768))throw new IOException();
                    bytes.write(block,0,n);
                }
                return new JSONObject(bytes.toString("UTF-8"));
            }
        } finally { c.disconnect(); }
    }

    synchronized JSONObject exchange(JSONObject input) throws Exception {
        try {
            String current=cookie();
            if(!current.equals(login)){login=current;lifeProfile=null;}
            JSONObject auth=request("/api/auth/me",null,null);
            String csrf=auth.getString("csrf_token");
            JSONObject user=auth.getJSONObject("user");
            String owner=user.getString("id");
            boolean checking="account".equals(input.optString("action"));
            if(!checking&&!owner.equals(input.getString("owner")))throw new Failure(403);
            if(checking||lifeProfile==null){
                lifeProfile=null;
                JSONObject ticket=request("/api/heartlife/open",csrf,new JSONObject().put("login_only",true));
                JSONObject access=request("/api/life-ui/auth/workbench",csrf,
                        new JSONObject().put("ticket",ticket.getString("ticket")));
                lifeCsrf=access.getString("csrf_token");
                lifeProfile=access.getJSONObject("user").getString("id");
            }
            if(checking){
                // Persist the existing WebView login before the process can be
                // reclaimed. The queue never contains any session credentials.
                CookieManager.getInstance().flush();
                if(!login.equals(cookie()))throw new Failure(401);
                return new JSONObject().put("owner",owner).put("profile",lifeProfile)
                        .put("username",user.getString("username"));
            }
            if(!lifeProfile.equals(input.getString("profile")))throw new Failure(403);
            if("replica".equals(input.optString("action"))){
                String channel=input.getString("channel");
                boolean life="life".equals(channel);
                if(!life&&!"ecg".equals(channel))throw new Failure(400);
                JSONObject body=new JSONObject().put(life?"profile":"owner",life?lifeProfile:owner);
                if(input.has("item")){
                    body.put("item",input.getJSONObject("item")).put("base",input.get("base"));
                }else{
                    body.put("after",input.optString("after",""));
                    if(life&&input.has("known"))body.put("known",input.getJSONArray("known"));
                }
                return request(life?"/api/life-ui/me/replica":"/api/studio/replica",csrf,body);
            }
            JSONObject item=input.getJSONObject("item");
            JSONObject result;
            if("ecg".equals(item.getString("type"))){
                item.remove("type");
                result=request("/api/studio/phone",csrf,item.put("owner",owner));
            }else{
                result=request("/api/life-ui/me/offline",csrf,new JSONObject().put("profile",lifeProfile)
                        .put("base",input.opt("base")).put("item",item));
            }
            return new JSONObject().put("revision",result.getString("revision"));
        } catch(Failure e){
            if(e.status==401||e.status==403)lifeProfile=null;
            return new JSONObject().put("status",e.status);
        }
    }
}
