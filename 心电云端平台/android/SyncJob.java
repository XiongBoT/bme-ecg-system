package com.xiongbot.ecgrecords;

import android.app.job.*;
import android.content.ComponentName;
import android.content.Context;
import android.os.PersistableBundle;
import android.security.keystore.KeyGenParameterSpec;
import android.security.keystore.KeyProperties;
import android.util.AtomicFile;
import java.io.*;
import java.nio.charset.StandardCharsets;
import java.security.KeyStore;
import java.util.*;
import java.util.concurrent.ConcurrentHashMap;
import javax.crypto.*;
import javax.crypto.spec.GCMParameterSpec;
import org.json.*;

/** A per-profile outbox and pull cache. The worker cannot unlock the phone archive. */
public final class SyncJob extends JobService {
    private static final String STORE="AndroidKeyStore", AES="AES/GCM/NoPadding";
    private static final Map<Integer,JobParameters> running=new ConcurrentHashMap<>();
    private static String alias(String slot){return "ecg-replica-"+slot;}
    private static AtomicFile file(Context context,String slot){
        return new AtomicFile(new File(context.getNoBackupFilesDir(),alias(slot)));
    }
    private static KeyStore store() throws Exception {
        KeyStore keys=KeyStore.getInstance(STORE);
        keys.load(null);
        return keys;
    }
    private static void create(String slot) throws Exception {
        KeyGenerator generator=KeyGenerator.getInstance(KeyProperties.KEY_ALGORITHM_AES,STORE);
        generator.init(new KeyGenParameterSpec.Builder(alias(slot),
                KeyProperties.PURPOSE_ENCRYPT|KeyProperties.PURPOSE_DECRYPT)
                .setBlockModes(KeyProperties.BLOCK_MODE_GCM)
                .setEncryptionPaddings(KeyProperties.ENCRYPTION_PADDING_NONE).setKeySize(256).build());
        generator.generateKey();
    }
    private static void seal(Context ctx,String slot,JSONObject data) throws Exception {
        Cipher c=Cipher.getInstance(AES);
        c.init(Cipher.ENCRYPT_MODE,store().getKey(alias(slot),null));
        c.updateAAD(slot.getBytes(StandardCharsets.UTF_8));
        byte[] bytes=c.doFinal(data.toString().getBytes(StandardCharsets.UTF_8));
        if(c.getIV().length!=12)throw new IOException();
        AtomicFile f=file(ctx,slot);
        FileOutputStream out=f.startWrite();
        try{
            out.write(c.getIV()); out.write(bytes);
            f.finishWrite(out);
        }catch(Exception e){ f.failWrite(out); throw e; }
    }
    private static JSONObject open(Context ctx,String slot) throws Exception {
        byte[] data=file(ctx,slot).readFully();
        Cipher c=Cipher.getInstance(AES);
        c.init(Cipher.DECRYPT_MODE,store().getKey(alias(slot),null),new GCMParameterSpec(128,data,0,12));
        c.updateAAD(slot.getBytes(StandardCharsets.UTF_8));
        return new JSONObject(new String(c.doFinal(data,12,data.length-12),StandardCharsets.UTF_8));
    }
    private static int jobId(String slot,boolean periodic){
        return (slot.hashCode()&0x3fffffff)|(periodic?0x40000000:0);
    }
    private static void schedule(Context ctx,String slot,boolean periodic) throws IOException {
        JobScheduler scheduler=ctx.getSystemService(JobScheduler.class);
        int id=jobId(slot,periodic);
        JobInfo existing=scheduler.getPendingJob(id);
        if(existing!=null){
            if(!slot.equals(existing.getExtras().getString("slot")))throw new IOException();
            if(periodic)return;
        }
        PersistableBundle extras=new PersistableBundle();
        extras.putString("slot",slot);
        JobInfo.Builder job=new JobInfo.Builder(id,new ComponentName(ctx,SyncJob.class))
                .setExtras(extras).setPersisted(true).setRequiredNetworkType(JobInfo.NETWORK_TYPE_ANY);
        if(periodic)job.setPeriodic(15*60*1000L);
        else job.setMinimumLatency(5000);
        if(scheduler.schedule(job.build())!=JobScheduler.RESULT_SUCCESS)throw new IOException();
    }
    private static void cancel(Context ctx,String slot) throws Exception {
        JobScheduler scheduler=ctx.getSystemService(JobScheduler.class);
        for(boolean periodic:new boolean[]{false,true}){
            int id=jobId(slot,periodic);
            JobInfo job=scheduler.getPendingJob(id);
            if(job!=null&&slot.equals(job.getExtras().getString("slot")))scheduler.cancel(id);
        }
        file(ctx,slot).delete();
        store().deleteEntry(alias(slot));
    }
    private static boolean same(JSONObject a,JSONObject b) throws JSONException {
        return a.getString("owner").equals(b.getString("owner"))&&
               a.getString("profile").equals(b.getString("profile"));
    }
    static synchronized JSONObject control(Context ctx,JSONObject in) throws Exception {
        String action=in.optString("action");
        if(!Arrays.asList("background","stage","inbox","cancel").contains(action))return null;
        String slot=in.getString("slot");
        if(!UUID.fromString(slot).toString().equals(slot))throw new IOException();
        if("cancel".equals(action)){cancel(ctx,slot);return new JSONObject();}
        boolean enabling="background".equals(action);
        boolean exists=store().containsAlias(alias(slot));
        if(!exists&&!enabling)return new JSONObject().put("status",410);
        JSONObject old=exists?open(ctx,slot):null;
        if(old!=null&&!same(old,in))return new JSONObject().put("status",403);
        if("inbox".equals(action))return new JSONObject().put("cache",old.optJSONObject("cache"));
        if(old!=null&&old.getLong("generation")>in.getLong("generation"))
            return new JSONObject().put("status",409);
        JSONObject data=new JSONObject();
        for(String key:new String[]{"slot","owner","profile","known","changes","generation"})data.put(key,in.get(key));
        data.put("token",UUID.randomUUID().toString());
        try{
            if(!exists)create(slot);
            seal(ctx,slot,data);
            schedule(ctx,slot,true);
            if(enabling||data.getJSONArray("changes").length()>0)schedule(ctx,slot,false);
        }catch(Exception e){
            if(!exists)cancel(ctx,slot);
            throw e;
        }
        return new JSONObject();
    }

    @Override public boolean onStartJob(JobParameters job){
        running.put(job.getJobId(),job);
        new Thread(()->{
            boolean retry=true;
            try{ retry=runJob(job); }catch(Exception ignored){}
            if(running.remove(job.getJobId(),job))jobFinished(job,retry);
        },"ecg-sync").start();
        return true;
    }
    @Override public boolean onStopJob(JobParameters job){
        running.remove(job.getJobId(),job);
        return true;
    }
    // Network calls never hold the storage lock. Re-check after each call and
    // before publishing so cancel or a new local edit invalidates stale jobs.
    private boolean valid(JobParameters job,String slot,JSONObject data) throws Exception {
        synchronized(SyncJob.class){
            return running.get(job.getJobId())==job&&file(this,slot).getBaseFile().exists()&&
                data.getString("token").equals(open(this,slot).getString("token"));
        }
    }
    private JSONObject exchange(PhoneCloud cloud,JSONObject data,JSONObject cmd) throws Exception {
        return cloud.exchange(cmd.put("action","replica").put("owner",data.getString("owner"))
                .put("profile",data.getString("profile")));
    }
    private boolean runJob(JobParameters job) throws Exception {
        String slot=job.getExtras().getString("slot");
        JSONObject data;
        synchronized(SyncJob.class){
            if(!file(this,slot).getBaseFile().exists())return false;
            data=open(this,slot);
        }
        PhoneCloud cloud=new PhoneCloud();
        JSONArray commands=data.getJSONArray("changes");
        // A subsequent periodic pull may already contain somebody else's edit.
        // Retain this device's accepted base until the archive consumes this generation.
        JSONObject previous=data.optJSONObject("cache");
        JSONArray confirmed=previous==null?new JSONArray():previous.getJSONArray("confirmed");
        for(int i=0;i<commands.length();i++){
            if(!valid(job,slot,data))return false;
            JSONObject result=exchange(cloud,data,commands.getJSONObject(i));
            int status=result.optInt("status");
            if(status==401||status==403)return false;
            if(status!=0&&status!=409&&status!=422)return true;
            if(status==0)confirmed.put(new JSONObject().put("revision",result.getString("revision"))
                    .put("item",commands.getJSONObject(i).getJSONObject("item")));
        }
        JSONArray rows=new JSONArray();
        JSONObject cache=new JSONObject().put("rows",rows).put("confirmed",confirmed);
        for(String key:new String[]{"slot","owner","profile","generation"})cache.put(key,data.get(key));
        for(String channel:new String[]{"life","ecg"}){
            boolean life="life".equals(channel);
            String after="",field=life?"profile":"owner";
            Set<String> seen=new HashSet<>();
            do{
                if(!valid(job,slot,data)||!seen.add(after))return false;
                JSONObject cmd=new JSONObject().put("channel",channel).put("after",after);
                if(life&&after.isEmpty())cmd.put("known",data.getJSONArray("known"));
                JSONObject page=exchange(cloud,data,cmd);
                int status=page.optInt("status");
                if(status!=0)return status!=401&&status!=403;
                if(!data.getString(field).equals(page.getString(field)))return false;
                if(page.has("aliases")&&after.isEmpty())cache.put("aliases",page.getJSONObject("aliases"));
                JSONArray items=page.getJSONArray("items");
                for(int i=0;i<items.length();i++)rows.put(items.getJSONObject(i));
                after=page.isNull("next")?"":page.getString("next");
            }while(!after.isEmpty());
        }
        synchronized(SyncJob.class){
            if(valid(job,slot,data))seal(this,slot,data.put("cache",cache).put("changes",new JSONArray())
                    .put("token",UUID.randomUUID().toString()));
        }
        return false;
    }
}
