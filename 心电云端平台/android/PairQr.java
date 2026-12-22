package com.xiongbot.ecgrecords;

import com.google.zxing.BinaryBitmap;
import com.google.zxing.PlanarYUVLuminanceSource;
import com.google.zxing.ReaderException;
import com.google.zxing.common.HybridBinarizer;
import com.google.zxing.qrcode.QRCodeReader;

/** Inspect only the luminance plane. Never launch arbitrary QR links. */
final class PairQr {
    static String decode(byte[] data,int w,int h) {
        if(data==null || data.length<w*h)return null;
        try {
            PlanarYUVLuminanceSource source=new PlanarYUVLuminanceSource(data,w,h,0,0,w,h,false);
            String code=new QRCodeReader().decode(new BinaryBitmap(new HybridBinarizer(source))).getText();
            return code.length()<=2048 && code.startsWith("ECG1|") ? code : null;
        } catch(ReaderException | RuntimeException ignored) {
            return null;
        }
    }
}