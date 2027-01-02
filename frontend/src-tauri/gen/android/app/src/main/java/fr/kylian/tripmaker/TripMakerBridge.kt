package fr.kylian.tripmaker

import android.app.Activity
import android.content.ActivityNotFoundException
import android.content.BroadcastReceiver
import android.content.ContentValues
import android.content.Context
import android.content.Intent
import android.content.IntentFilter
import android.net.Uri
import android.os.Build
import android.os.Environment
import android.os.PowerManager
import android.provider.MediaStore
import android.speech.tts.TextToSpeech
import android.util.Base64
import android.view.WindowManager
import android.webkit.JavascriptInterface
import android.webkit.WebView
import androidx.core.content.ContextCompat
import androidx.core.content.FileProvider
import androidx.core.view.WindowCompat
import java.io.File
import java.io.FileOutputStream
import java.util.Locale

class TripMakerBridge(
    private val activity: Activity,
    private val webView: WebView,
) : TextToSpeech.OnInitListener {
    private var tts: TextToSpeech? = null
    @Volatile
    private var ttsReady: Boolean = false
    private var powerSaveReceiver: BroadcastReceiver? = null

    init {
        activity.runOnUiThread {
            try {
                tts = TextToSpeech(activity.applicationContext, this)
            } catch (_: Exception) {
                ttsReady = false
            }
        }
        try {
            val receiver = object : BroadcastReceiver() {
                override fun onReceive(context: Context?, intent: Intent?) {
                    if (intent?.action == PowerManager.ACTION_POWER_SAVE_MODE_CHANGED) {
                        val enabled = isPowerSaveMode()
                        activity.runOnUiThread {
                            webView.evaluateJavascript(
                                "window.dispatchEvent(new CustomEvent('tripmaker:powersave', { detail: { enabled: $enabled } }))",
                                null,
                            )
                        }
                    }
                }
            }
            ContextCompat.registerReceiver(
                activity.applicationContext,
                receiver,
                IntentFilter(PowerManager.ACTION_POWER_SAVE_MODE_CHANGED),
                ContextCompat.RECEIVER_NOT_EXPORTED,
            )
            powerSaveReceiver = receiver
        } catch (_: Exception) {
            powerSaveReceiver = null
        }
    }

    override fun onInit(status: Int) {
        if (status == TextToSpeech.SUCCESS) {
            val res = tts?.setLanguage(Locale.FRENCH)
            ttsReady = res != TextToSpeech.LANG_MISSING_DATA && res != TextToSpeech.LANG_NOT_SUPPORTED
            if (!ttsReady) {
                // Still mark ready with default locale if French voice pack is absent
                ttsReady = true
            }
        } else {
            ttsReady = false
        }
    }

    fun shutdown() {
        powerSaveReceiver?.let { receiver ->
            try {
                activity.applicationContext.unregisterReceiver(receiver)
            } catch (_: Exception) {
                // ignore
            }
        }
        powerSaveReceiver = null
        try {
            tts?.stop()
            tts?.shutdown()
        } catch (_: Exception) {
            // ignore
        }
        ttsReady = false
    }

    @JavascriptInterface
    fun isPowerSaveMode(): Boolean {
        return try {
            val pm = activity.getSystemService(Context.POWER_SERVICE) as? PowerManager
            pm?.isPowerSaveMode == true
        } catch (_: Exception) {
            false
        }
    }

    @JavascriptInterface
    fun isTtsReady(): Boolean = ttsReady

    @JavascriptInterface
    fun speak(text: String, lang: String) {
        if (text.isBlank()) return
        activity.runOnUiThread {
            try {
                val engine = tts ?: return@runOnUiThread
                val locale = try {
                    Locale.forLanguageTag(lang.ifBlank { "fr-FR" })
                } catch (_: Exception) {
                    Locale.FRENCH
                }
                engine.language = locale
                engine.speak(text, TextToSpeech.QUEUE_FLUSH, null, "tm_${System.currentTimeMillis()}")
            } catch (_: Exception) {
                // ignore
            }
        }
    }

    @JavascriptInterface
    fun stopSpeaking() {
        activity.runOnUiThread {
            try {
                tts?.stop()
            } catch (_: Exception) {
                // ignore
            }
        }
    }

    @JavascriptInterface
    fun setKeepScreenOn(keepOn: Boolean) {
        activity.runOnUiThread {
            if (keepOn) {
                activity.window.addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON)
            } else {
                activity.window.clearFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON)
            }
        }
    }

    @JavascriptInterface
    fun setSystemBarsDark(dark: Boolean) {
        activity.runOnUiThread {
            WindowCompat.getInsetsController(activity.window, activity.window.decorView).apply {
                isAppearanceLightStatusBars = !dark
                isAppearanceLightNavigationBars = !dark
            }
        }
    }

    @JavascriptInterface
    fun openUri(uriString: String): Boolean {
        return try {
            val uri = Uri.parse(uriString)
            val intent = Intent(Intent.ACTION_VIEW, uri).apply {
                addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)
            }
            activity.startActivity(intent)
            true
        } catch (_: ActivityNotFoundException) {
            false
        } catch (_: Exception) {
            false
        }
    }

    @JavascriptInterface
    fun shareFile(filename: String, base64Content: String, mimeType: String): Boolean {
        return try {
            val safeName = filename.replace(Regex("[^a-zA-Z0-9._-]"), "_")
            val bytes = Base64.decode(base64Content, Base64.DEFAULT)
            val exportsDir = File(activity.cacheDir, "exports")
            if (!exportsDir.exists()) exportsDir.mkdirs()
            val outFile = File(exportsDir, safeName)
            FileOutputStream(outFile).use { it.write(bytes) }

            val authority = "${activity.packageName}.fileprovider"
            val contentUri = FileProvider.getUriForFile(activity, authority, outFile)
            val shareIntent = Intent(Intent.ACTION_SEND).apply {
                type = mimeType.ifBlank { "application/gpx+xml" }
                putExtra(Intent.EXTRA_STREAM, contentUri)
                addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION)
            }
            val chooser = Intent.createChooser(shareIntent, "Partager $safeName").apply {
                addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)
            }
            activity.startActivity(chooser)
            true
        } catch (_: Exception) {
            false
        }
    }

    @JavascriptInterface
    fun saveToDownloads(filename: String, base64Content: String, mimeType: String): Boolean {
        return try {
            val safeName = filename.replace(Regex("[^a-zA-Z0-9._-]"), "_")
            val bytes = Base64.decode(base64Content, Base64.DEFAULT)
            val resolvedMime = mimeType.ifBlank { "application/gpx+xml" }

            if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.Q) {
                val values = ContentValues().apply {
                    put(MediaStore.Downloads.DISPLAY_NAME, safeName)
                    put(MediaStore.Downloads.MIME_TYPE, resolvedMime)
                    put(MediaStore.Downloads.RELATIVE_PATH, Environment.DIRECTORY_DOWNLOADS)
                    put(MediaStore.Downloads.IS_PENDING, 1)
                }
                val resolver = activity.contentResolver
                val uri = resolver.insert(MediaStore.Downloads.EXTERNAL_CONTENT_URI, values) ?: return false
                resolver.openOutputStream(uri)?.use { it.write(bytes) } ?: return false
                values.clear()
                values.put(MediaStore.Downloads.IS_PENDING, 0)
                resolver.update(uri, values, null, null)
                true
            } else {
                val dir = Environment.getExternalStoragePublicDirectory(Environment.DIRECTORY_DOWNLOADS)
                if (!dir.exists()) dir.mkdirs()
                val outFile = File(dir, safeName)
                FileOutputStream(outFile).use { it.write(bytes) }
                true
            }
        } catch (_: Exception) {
            false
        }
    }
}
