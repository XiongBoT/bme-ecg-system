package com.xiongbot.ecgrecords;

import java.io.*;
import java.util.Arrays;

/** Decode the module grid rendered by the desktop, including a rotated preview. */
public final class PairQrTest {
    public static void main(String[] args) throws Exception {
        BufferedReader input=new BufferedReader(new InputStreamReader(System.in,"UTF-8"));
        String expected=input.readLine();
        int size=Integer.parseInt(input.readLine()), width=size*5;
        byte[] image=new byte[width*width];
        Arrays.fill(image,(byte)242);
        if(PairQr.decode(image,width,width)!=null) throw new AssertionError("empty");
        for(int y=0;y<size;y++){
            String row=input.readLine();
            for(int x=0;x<size;x++) if(row.charAt(x)=='1')
                for(int i=0;i<5;i++) for(int j=0;j<5;j++)
                    image[(x*5+i)*width+(width-1-y*5-j)]=12;
        }
        if(!expected.equals(PairQr.decode(image,width,width))) throw new AssertionError("round trip");
        System.out.println("Desktop QR decoded in rotated Android preview");
    }
}