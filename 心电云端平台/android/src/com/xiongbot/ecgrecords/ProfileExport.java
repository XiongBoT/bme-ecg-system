package com.xiongbot.ecgrecords;

import android.app.Activity;
import android.content.Intent;
import android.net.Uri;
import android.webkit.WebMessage;
import android.webkit.WebMessagePort;
import android.webkit.WebView;
import java.io.OutputStream;
import java.nio.charset.StandardCharsets;
import java.time.LocalDate;
import java.util.concurrent.Executor;
import org.json.JSONObject;

/** One user-selected JSON document. The packaged page never sees a file path. */
final class ProfileExport {
    private static final int REQUEST = 37;
    private static final int LIMIT = 8 * 1024 * 1024;
    private final Activity activity;
    private final Executor worker;
    private WebMessagePort channel;
    private String pending;

    ProfileExport(Activity activity, Executor worker) {
        this.activity = activity;
        this.worker = worker;
    }

    void attach(WebView view, String origin) {
        if (channel != null || activity.isDestroyed()) return;
        WebMessagePort[] ports = view.createWebMessageChannel();
        channel = ports[0];
        channel.setWebMessageCallback(new WebMessagePort.WebMessageCallback() {
            @Override public void onMessage(WebMessagePort sender, WebMessage message) {
                if (sender != channel || pending != null) return;
                String text = message.getData();
                if (text == null || text.length() > LIMIT || !text.startsWith("{")) {
                    reply(sender, "failed");
                    return;
                }
                pending = text;
                Intent intent = new Intent(Intent.ACTION_CREATE_DOCUMENT)
                    .addCategory(Intent.CATEGORY_OPENABLE)
                    .setType("application/json")
                    .putExtra(Intent.EXTRA_TITLE, "heartlife-export-" + LocalDate.now() + ".json");
                try {
                    activity.startActivityForResult(intent, REQUEST);
                } catch (RuntimeException e) {
                    pending = null;
                    reply(sender, "failed");
                }
            }
        });
        view.postWebMessage(new WebMessage("ecg-save-profile", new WebMessagePort[]{ports[1]}),
            Uri.parse(origin));
    }

    void result(int request, int result, Intent data) {
        if (request != REQUEST || pending == null) return;
        WebMessagePort sender = channel;
        String text = pending;
        pending = null;
        Uri uri = data == null ? null : data.getData();
        if (result != Activity.RESULT_OK || uri == null || !"content".equals(uri.getScheme())) {
            reply(sender, result == Activity.RESULT_CANCELED ? "cancelled" : "failed");
            return;
        }
        worker.execute(() -> {
            String status = "failed";
            try {
                byte[] bytes = text.getBytes(StandardCharsets.UTF_8);
                if (bytes.length > LIMIT) throw new IllegalArgumentException();
                JSONObject profile = new JSONObject(text);
                profile.getJSONObject("profile");
                profile.getJSONArray("journals");
                profile.getJSONArray("plans");
                try (OutputStream out = activity.getContentResolver().openOutputStream(uri, "wt")) {
                    if (out == null) throw new java.io.IOException();
                    out.write(bytes);
                }
                status = "saved";
            } catch (Exception ignored) {
                // A failed write or close must never be reported as a successful export.
            }
            String outcome = status;
            activity.runOnUiThread(() -> reply(sender, outcome));
        });
    }

    private void reply(WebMessagePort sender, String status) {
        if (sender == channel && channel != null) channel.postMessage(new WebMessage(status));
    }

    void close() {
        pending = null;
        if (channel != null) channel.close();
        channel = null;
    }
}
