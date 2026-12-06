package com.latula.mobile;

import android.app.Activity;
import android.content.pm.ActivityInfo;
import com.getcapacitor.Plugin;
import com.getcapacitor.PluginCall;
import com.getcapacitor.PluginMethod;
import com.getcapacitor.annotation.CapacitorPlugin;

@CapacitorPlugin(name = "LatulaCanvasOrientation")
public class LatulaCanvasOrientationPlugin extends Plugin {
    private Integer originalOrientation;

    @PluginMethod
    public void enter(PluginCall call) {
        Activity activity = getActivity();
        activity.runOnUiThread(() -> {
            if (originalOrientation == null) {
                originalOrientation = activity.getRequestedOrientation();
            }
            activity.setRequestedOrientation(ActivityInfo.SCREEN_ORIENTATION_SENSOR_LANDSCAPE);
            call.resolve();
        });
    }

    @PluginMethod
    public void leave(PluginCall call) {
        Activity activity = getActivity();
        activity.runOnUiThread(() -> {
            if (originalOrientation != null) {
                activity.setRequestedOrientation(originalOrientation);
                originalOrientation = null;
            }
            call.resolve();
        });
    }
}
