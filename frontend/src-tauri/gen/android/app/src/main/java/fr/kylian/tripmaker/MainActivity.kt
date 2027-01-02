package fr.kylian.tripmaker

import android.annotation.SuppressLint
import android.graphics.Color
import android.os.Bundle
import android.view.View
import android.webkit.WebView
import androidx.activity.SystemBarStyle
import androidx.activity.enableEdgeToEdge

class MainActivity : TauriActivity() {
    private var bridge: TripMakerBridge? = null

    override fun onCreate(savedInstanceState: Bundle?) {
        enableEdgeToEdge(
            statusBarStyle = SystemBarStyle.light(Color.TRANSPARENT, Color.TRANSPARENT),
            navigationBarStyle = SystemBarStyle.light(Color.TRANSPARENT, Color.TRANSPARENT),
        )
        super.onCreate(savedInstanceState)
    }

    @SuppressLint("SetJavaScriptEnabled")
    override fun onWebViewCreate(webView: WebView) {
        super.onWebViewCreate(webView)
        webView.overScrollMode = View.OVER_SCROLL_NEVER
        val newBridge = TripMakerBridge(this, webView)
        bridge = newBridge
        webView.settings.javaScriptEnabled = true
        webView.addJavascriptInterface(newBridge, "TripMakerAndroid")
    }

    override fun onDestroy() {
        bridge?.shutdown()
        bridge = null
        super.onDestroy()
    }
}
