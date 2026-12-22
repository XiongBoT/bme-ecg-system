package com.xiongbot.ecgrecords;

import java.io.*;
import java.util.UUID;
import java.util.regex.*;

public final class LinkClientTest {
    static void require(boolean ok) { if(!ok) throw new AssertionError(); }
    public static void main(String[] args) throws Exception {
        for (String invalid : new String[]{"", "ECG1|example.com:88|token|key", "ECG1|127.0.0.1:1|x|y"}) {
            try { new LinkClient(invalid); throw new AssertionError(); }
            catch (IllegalArgumentException expected) {}
        }
        if (args.length==0) return;
        String code=new BufferedReader(new InputStreamReader(System.in,"UTF-8")).readLine();
        try {new LinkClient(code);throw new AssertionError("loopback");}
        catch(IllegalArgumentException expected){}
        LinkClient phone=new LinkClient(code,true);
        require(phone.send("/api/auth/config","GET","","").body.contains("studio"));
        require(phone.probe()==200);
        String[] parts=code.split("[|]");
        parts[2]=(parts[2].startsWith("Z")?"A":"Z")+parts[2].substring(1);
        LinkClient stranger=new LinkClient(String.join("|",parts),true);
        require(stranger.send("/api/auth/config","GET","","").status==403);
        require(stranger.probe()==403);
        String details="{\"username\":\"courseQA\",\"password\":\""+UUID.randomUUID()+"\"}";
        require(phone.send("/api/auth/register","POST",details,"").status==201);
        LinkClient.Reply login=phone.send("/api/auth/login","POST",details,"");
        require(login.status==200);
        Matcher match=Pattern.compile("\"csrf_token\"\\s*:\\s*\"([^\"]+)").matcher(login.body);
        require(match.find());
        require(phone.send("/api/studio/bind/new","POST","","").status==403);
        require(phone.send("/api/studio/bind/new","POST","",match.group(1)).body.contains("SIM-"));
        require(phone.send("/api/studio/personal","GET","","").body.contains("SIM-"));
        if ("companion".equals(args[0])) {
            require(stranger.send("/api/v1/me","GET","","").status==403);
            require(phone.send("/api/v1/me","GET","","").status==401);
            String life="{\"account\":\"lifeQA\",\"password\":\""+UUID.randomUUID()+"\"";
            require(phone.send("/api/v1/auth/register","POST",life+",\"nickname\":\"QA\"}","").status==201);
            LinkClient.Reply lifeLogin=phone.send("/api/v1/auth/login","POST",life+"}","");
            require(lifeLogin.status==200);
            Matcher token=Pattern.compile("\"csrf_token\"\\s*:\\s*\"([^\"]+)").matcher(lifeLogin.body);
            require(token.find());
            require(phone.send("/api/v1/me","GET","","").status==200);
            require(phone.send("/api/v1/auth/logout","POST","",token.group(1)).status<300);
            require(phone.send("/api/v1/me","GET","","").status==401);
            require(phone.send("/api/studio/personal","GET","","").body.contains("SIM-"));
            LinkClient.Reply entry=phone.send("/api/heartlife/open","POST","{\"login_only\":true}",match.group(1));
            require(entry.status==200);
            require(phone.send("/api/v1/auth/workbench","POST",entry.body,"").status==200);
            require(phone.send("/api/v1/me","GET","","").body.contains("@workbench-"));
            require(phone.send("/api/heartlife/link","GET","","").body.contains("\"linked\":false"));
            LinkClient.Reply week=phone.send("/api/studio/my-week?week_start=2026-01-05&timezone=Asia%2FShanghai","GET","","");
            require(week.status==200 && week.body.contains("\"total_records\":0"));
            LinkClient.Reply ticket=phone.send("/api/heartlife/open","POST","{}",match.group(1));
            require(ticket.status==200);
            require(phone.send("/api/v1/auth/workbench","POST",ticket.body,"").status==200);
            require(phone.send("/api/v1/me","GET","","").body.contains("@workbench-"));
            require(phone.send("/api/v1/auth/workbench","POST",ticket.body,"").status==401);
            System.out.println("Companion TLS session isolation and one-time login passed");
        }
        require(phone.send("/api/auth/logout","POST","",match.group(1)).status==200);
        require(phone.send("/api/studio/personal","GET","","").status==401);
        if ("companion".equals(args[0])) require(phone.send(
            "/api/studio/my-week?week_start=2026-01-05&timezone=Asia%2FShanghai","GET","","").status==401);
        if ("companion".equals(args[0])) require(phone.send("/api/v1/me","GET","","").status==401);
        System.out.println("TLS + pairing + isolated account + CSRF + device + logout passed");
    }
}
