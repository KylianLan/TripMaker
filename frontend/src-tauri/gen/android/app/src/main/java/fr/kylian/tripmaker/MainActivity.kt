package fr.kylian.tripmaker

import android.annotation.SuppressLint
import android.os.Bundle
import android.webkit.WebView
import androidx.activity.enableEdgeToEdge

class MainActivity : TauriActivity() {
    private var bridge: TripMakerBridge? = null

    override fun onCreate(savedInstanceState: Bundle?) {
        enableEdgeToEdge()
        super.onCreate(savedInstanceState)
    }

    @SuppressLint("SetJavaScriptEnabled")
    override fun onWebViewCreate(webView: WebView) {
        super.onWebViewCreate(webView)
        val newBridge = TripMakerBridge(this)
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
