package com.xiongbot.ecgrecords;

import android.app.Activity;
import android.app.AlertDialog;
import android.graphics.ImageFormat;
import android.graphics.SurfaceTexture;
import android.hardware.Camera;
import android.view.TextureView;
import android.view.ViewGroup;
import android.widget.Toast;
import java.util.List;
import java.util.concurrent.ExecutorService;
import java.util.function.Consumer;

/** One foreground dialog, one frame in flight. Frames never leave this process. */
@SuppressWarnings("deprecation")
final class PairCamera implements TextureView.SurfaceTextureListener {
    private final Activity activity;
    private final ExecutorService workers;
    private final Consumer<String> accept;
    private final TextureView preview;
    private final AlertDialog dialog;
    private Camera camera;

    PairCamera(Activity activity, ExecutorService workers, Consumer<String> accept) {
        this.activity=activity;
        this.workers=workers;
        this.accept=accept;
        preview=new TextureView(activity);
        preview.setSurfaceTextureListener(this);
        dialog=new AlertDialog.Builder(activity).setTitle("扫码连接电脑")
            .setMessage("将电脑上的配对码完整放入画面，保持清晰。图像只在手机上识别。")
            .setView(preview).setNegativeButton("取消",null).create();
        dialog.setOnDismissListener(d->release());
        dialog.show();
        ViewGroup.LayoutParams params=preview.getLayoutParams();
        params.height=(int)(activity.getResources().getDisplayMetrics().heightPixels*0.51);
        preview.setLayoutParams(params);
    }

    void dismiss(){ dialog.dismiss(); release(); }

    private void release(){
        Camera current=camera;
        camera=null;
        if(current!=null) current.release();
    }

    private void unavailable(){
        dismiss();
        Toast.makeText(activity,"相机不可用，请选择手动配对",Toast.LENGTH_LONG).show();
    }

    @Override public void onSurfaceTextureAvailable(SurfaceTexture surface,int width,int height){
        if(!dialog.isShowing())return;
        try {
            Camera.CameraInfo info=new Camera.CameraInfo();
            int id=0;
            for(;id<Camera.getNumberOfCameras();id++){
                Camera.getCameraInfo(id,info);
                if(info.facing==Camera.CameraInfo.CAMERA_FACING_BACK)break;
            }
            if(id==Camera.getNumberOfCameras()){unavailable();return;}
            camera=Camera.open(id);
            Camera.Parameters params=camera.getParameters();
            Camera.Size best=params.getPreviewSize();
            for(Camera.Size size:params.getSupportedPreviewSizes()){
                if(Math.abs(size.width-1280)<Math.abs(best.width-1280) ||
                        (size.width==best.width && size.height>best.height))best=size;
            }
            params.setPreviewSize(best.width,best.height);
            params.setPreviewFormat(ImageFormat.NV21);
            List<String> modes=params.getSupportedFocusModes();
            if(modes!=null && modes.contains(Camera.Parameters.FOCUS_MODE_CONTINUOUS_PICTURE))
                params.setFocusMode(Camera.Parameters.FOCUS_MODE_CONTINUOUS_PICTURE);
            camera.setParameters(params);
            int rotation=(info.orientation-90*activity.getWindowManager().getDefaultDisplay().getRotation()+360)%360;
            camera.setDisplayOrientation(rotation);
            float ratio=rotation%180==0?(float)best.width/best.height:(float)best.height/best.width;
            float correction=ratio*Math.max(1,height)/Math.max(1,width);
            preview.setScaleX(Math.min(correction,1f));
            preview.setScaleY(Math.min(1f/correction,1f));
            camera.setPreviewTexture(surface);
            camera.setErrorCallback((error,device)->{if(camera==device)unavailable();});
            camera.startPreview();
            next(camera,best.width,best.height);
        } catch(Exception failure){unavailable();}
    }

    private void next(Camera expected,int w,int h){
        if(camera!=expected || !dialog.isShowing())return;
        try {
            expected.setOneShotPreviewCallback((frame,device)->{
                if(camera!=device || workers.isShutdown())return;
                workers.execute(()->{
                    String code=PairQr.decode(frame,w,h);
                    activity.runOnUiThread(()->{
                        if(camera!=device || !dialog.isShowing())return;
                        if(code!=null){dismiss();accept.accept(code);}
                        else preview.postDelayed(()->next(device,w,h),130);
                    });
                });
            });
        }catch(RuntimeException failure){unavailable();}
    }
    @Override public boolean onSurfaceTextureDestroyed(SurfaceTexture surface){release();return true;}
    @Override public void onSurfaceTextureUpdated(SurfaceTexture surface){}
    @Override public void onSurfaceTextureSizeChanged(SurfaceTexture surface,int w,int h){}
}