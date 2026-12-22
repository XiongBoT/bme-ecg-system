package com.xiongbot.ecgrecords;

import java.io.*;
import java.net.*;
import java.nio.charset.StandardCharsets;
import java.security.*;
import java.security.cert.CertificateFactory;
import java.security.cert.X509Certificate;
import java.util.*;
import javax.net.ssl.*;

/** Per-activity TLS trust and login. No changes to the system or public WebView. */
final class LinkClient {
    final String address, fingerprint;
    private final String pairing;
    private final SSLSocketFactory sockets;
    private volatile String cookie;
    private volatile String companionCookie;

    LinkClient(String code) throws Exception { this(code,false); }

    // Loopback is permitted only in the standalone JVM integration test.
    LinkClient(String code, boolean testing) throws Exception {
        String[] fields = code.trim().split("[|]",-1);
        if (code.length()>2048 || fields.length!=4 || !"ECG1".equals(fields[0])
                || !fields[1].matches("[0-9]{1,3}([.][0-9]{1,3}){3}:[1-9][0-9]{0,4}")
                || !fields[2].matches("[a-zA-Z0-9_-]{43}")) throw new IllegalArgumentException();
        address=fields[1];
        pairing=fields[2];
        URI uri=new URI("https://"+address);
        if (uri.getHost()==null || uri.getPort()>65535) throw new IllegalArgumentException();
        InetAddress ip=InetAddress.getByName(uri.getHost());
        if (!(ip instanceof Inet4Address) || !ip.getHostAddress().equals(uri.getHost())
                || !(ip.isSiteLocalAddress() || (testing && ip.isLoopbackAddress())))
            throw new IllegalArgumentException();
        byte[] der=Base64.getUrlDecoder().decode(fields[3]);
        X509Certificate cert=(X509Certificate)CertificateFactory.getInstance("X.509")
            .generateCertificate(new ByteArrayInputStream(der));
        cert.checkValidity();
        cert.verify(cert.getPublicKey());
        if (cert.getBasicConstraints()!=-1) throw new IllegalArgumentException();
        StringBuilder hex=new StringBuilder();
        for(byte b: MessageDigest.getInstance("SHA-256").digest(cert.getEncoded()))
            hex.append(String.format(Locale.ROOT,"%02X",b & 255));
        fingerprint=hex.substring(0,12);
        KeyStore trust=KeyStore.getInstance(KeyStore.getDefaultType());
        trust.load(null,null);
        trust.setCertificateEntry("workbench",cert);
        TrustManagerFactory tm=TrustManagerFactory.getInstance(TrustManagerFactory.getDefaultAlgorithm());
        tm.init(trust);
        SSLContext context=SSLContext.getInstance("TLS");
        context.init(null,tm.getTrustManagers(),null);
        sockets=context.getSocketFactory();
    }

    static final class Reply {
        final int status;
        final String body, user;
        Reply(int status,String body,String user) {this.status=status;this.body=body;this.user=user;}
    }

    int probe() throws Exception {
        return send("/health","GET","","").status;
    }

    Reply send(String path,String method,String body,String csrf) throws Exception {
        URI uri=new URI(path);
        if (uri.isAbsolute() || uri.getRawAuthority()!=null || uri.getFragment()!=null
                || !(path.startsWith("/api/") || path.equals("/health"))
                || !method.matches("GET|POST|PUT|PATCH|DELETE") || body.length()>2097152
                || !csrf.matches("[A-Za-z0-9._=-]{0,256}")) throw new IllegalArgumentException();
        HttpsURLConnection conn=(HttpsURLConnection)new URL("https://"+address+path).openConnection(Proxy.NO_PROXY);
        try {
            conn.setSSLSocketFactory(sockets);
            boolean checking=path.equals("/health");
            conn.setConnectTimeout(checking?3000:5000);
            conn.setReadTimeout(checking?4000:60000);
            conn.setUseCaches(false);
            conn.setInstanceFollowRedirects(false);
            conn.setRequestMethod(method);
            conn.setRequestProperty("X-ECG-Pair",pairing);
            if (!csrf.isEmpty()) conn.setRequestProperty("X-CSRF-Token",csrf);
            if (path.equals("/api/auth/register")) conn.setRequestProperty("X-ECG-Register","local");
            String session=path.startsWith("/api/v1/") ? companionCookie : cookie;
            if (session!=null) conn.setRequestProperty("Cookie",session);
            if (!body.isEmpty()) {
                if ("GET".equals(method)) throw new IllegalArgumentException();
                conn.setRequestProperty("Content-Type","application/json");
                conn.setDoOutput(true);
                byte[] bytes=body.getBytes(StandardCharsets.UTF_8);
                conn.setFixedLengthStreamingMode(bytes.length);
                try(OutputStream out=conn.getOutputStream()){out.write(bytes);}
            }
            int status=conn.getResponseCode();
            if (status<200 || (status>=300 && status<400)) throw new IOException();
            String value=conn.getHeaderField("Set-Cookie");
            if (path.equals("/api/auth/login") && status==200 && value!=null) cookie=value.split(";",2)[0];
            if (path.equals("/api/auth/logout")) cookie=null;
            if ((path.equals("/api/v1/auth/login") || path.equals("/api/v1/auth/workbench")) && status==200 && value!=null && value.startsWith("hl_session="))
                companionCookie=value.split(";",2)[0];
            if (path.equals("/api/v1/auth/logout")) companionCookie=null;
            ByteArrayOutputStream data=new ByteArrayOutputStream();
            try(InputStream in=status>=400 ? conn.getErrorStream() : conn.getInputStream()) {
                byte[] buf=new byte[16384];
                int n;
                while(in!=null && (n=in.read(buf))!=-1) {
                    if (data.size()+n>16*1024*1024) throw new IOException();
                    data.write(buf,0,n);
                }
            }
            return new Reply(status,data.toString("UTF-8"),conn.getHeaderField("X-ECG-User"));
        } finally {conn.disconnect();}
    }
}
