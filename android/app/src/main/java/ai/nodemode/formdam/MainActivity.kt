package ai.nodemode.formdam

import android.annotation.SuppressLint
import android.content.ActivityNotFoundException
import android.content.ContentResolver
import android.content.Intent
import android.content.res.Configuration
import android.graphics.Color
import android.hardware.input.InputManager
import android.net.Uri
import android.os.Build
import android.os.Bundle
import android.view.InputDevice
import android.view.View
import android.view.ViewGroup
import android.webkit.CookieManager
import android.webkit.JavascriptInterface
import android.webkit.RenderProcessGoneDetail
import android.webkit.URLUtil
import android.webkit.ValueCallback
import android.webkit.WebChromeClient
import android.webkit.WebResourceRequest
import android.webkit.WebView
import android.webkit.WebViewClient
import android.widget.FrameLayout
import android.widget.TextView
import android.widget.Toast
import androidx.activity.OnBackPressedCallback
import androidx.activity.result.contract.ActivityResultContracts
import androidx.appcompat.app.AppCompatActivity
import androidx.core.view.ViewCompat
import androidx.core.view.WindowInsetsCompat
import androidx.webkit.ScriptHandler
import androidx.webkit.WebViewCompat
import androidx.webkit.WebViewFeature
import org.json.JSONArray
import org.json.JSONObject
import java.io.File
import java.util.concurrent.Executors

class MainActivity : AppCompatActivity() {
    private lateinit var root: FrameLayout
    private var web: WebView? = null
    private var origin: String? = null
    private var shown = false
    private var loaded = false
    private val incoming = mutableListOf<String>()
    private val io = Executors.newSingleThreadExecutor()
    private var choosing: ValueCallback<Array<Uri>>? = null
    private var saving: File? = null
    private var form = ""
    private var platform: ScriptHandler? = null
    private var asking: String? = null

    private val allow = registerForActivityResult(ActivityResultContracts.RequestPermission()) { granted ->
        asking?.let { done(it, if (granted) "yes" else "") }
        asking = null
    }

    private val devices = object : InputManager.InputDeviceListener {
        override fun onInputDeviceAdded(deviceId: Int) = reform()
        override fun onInputDeviceRemoved(deviceId: Int) = reform()
        override fun onInputDeviceChanged(deviceId: Int) = reform()
    }

    private val chooser = registerForActivityResult(ActivityResultContracts.StartActivityForResult()) { result ->
        val callback = choosing ?: return@registerForActivityResult
        choosing = null
        val data = result.data
        val clips = data?.clipData
        val picked = when {
            result.resultCode != RESULT_OK -> null
            clips != null -> Array(clips.itemCount) { clips.getItemAt(it).uri }
            data?.data != null -> arrayOf(data.data!!)
            else -> null
        }
        callback.onReceiveValue(picked)
    }

    private val saver = registerForActivityResult(ActivityResultContracts.StartActivityForResult()) { result ->
        val file = saving ?: return@registerForActivityResult
        saving = null
        val uri = result.data?.data
        if (result.resultCode != RESULT_OK || uri == null) {
            file.delete()
            return@registerForActivityResult
        }
        io.execute {
            val ok = Files.copyOut(this, file, uri)
            file.delete()
            runOnUiThread {
                Toast.makeText(this, if (ok) getString(R.string.saved, Files.displayName(this, uri) ?: file.name) else getString(R.string.save_failed), Toast.LENGTH_LONG).show()
            }
        }
    }

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        root = FrameLayout(this).apply { setBackgroundColor(Color.rgb(10, 8, 6)) }
        setContentView(root)
        ViewCompat.setOnApplyWindowInsetsListener(root) { view, insets ->
            val bars = insets.getInsets(WindowInsetsCompat.Type.systemBars() or WindowInsetsCompat.Type.displayCutout() or WindowInsetsCompat.Type.ime())
            view.setPadding(bars.left, bars.top, bars.right, bars.bottom)
            WindowInsetsCompat.CONSUMED
        }
        onBackPressedDispatcher.addCallback(this, object : OnBackPressedCallback(true) {
            override fun handleOnBackPressed() {
                val view = web
                if (view != null && view.canGoBack()) view.goBack() else moveTaskToBack(true)
            }
        })
        take(intent)
        if (!WebViewFeature.isFeatureSupported(WebViewFeature.DOCUMENT_START_SCRIPT)) {
            say(getString(R.string.webview_old))
            return
        }
        (application as FormdamApp).engine.whenReady { result ->
            result.onSuccess { open(it) }.onFailure {
                if (it is SecretKeyError) say(it.message.orEmpty())
                else say(getString(R.string.engine_failed, it.message ?: it.javaClass.simpleName))
            }
        }
    }

    override fun onNewIntent(intent: Intent) {
        super.onNewIntent(intent)
        take(intent)
    }

    override fun onConfigurationChanged(newConfig: Configuration) {
        super.onConfigurationChanged(newConfig)
        reform()
    }

    override fun onStart() {
        super.onStart()
        (getSystemService(INPUT_SERVICE) as InputManager).registerInputDeviceListener(devices, null)
        reform()
    }

    override fun onStop() {
        (getSystemService(INPUT_SERVICE) as InputManager).unregisterInputDeviceListener(devices)
        super.onStop()
    }

    private fun pointer(): Boolean = InputDevice.getDeviceIds().any { id ->
        InputDevice.getDevice(id)?.let { !it.isVirtual && (it.supportsSource(InputDevice.SOURCE_MOUSE) || it.supportsSource(InputDevice.SOURCE_TOUCHPAD)) } == true
    }

    private fun formFactor(): String {
        val wide = resources.configuration.screenWidthDp
        return when {
            wide >= 1024 && pointer() -> "desktop"
            wide >= 600 -> "tablet"
            else -> "phone"
        }
    }

    private fun keyboard(): Boolean = resources.configuration.keyboard == Configuration.KEYBOARD_QWERTY &&
        resources.configuration.hardKeyboardHidden != Configuration.HARDKEYBOARDHIDDEN_YES

    private fun platformScript(): String =
        "window.__FORM_PLATFORM__ = Object.freeze({os: \"android\", form: \"$form\", keyboard: ${keyboard()}});"

    private fun reform() {
        val now = formFactor()
        if (now == form) return
        form = now
        val view = web ?: return
        val here = origin ?: return
        platform?.remove()
        platform = WebViewCompat.addDocumentStartJavaScript(view, platformScript(), setOf(here))
        view.evaluateJavascript("${platformScript()}window.dispatchEvent(new CustomEvent('form-platform'));", null)
    }

    override fun onDestroy() {
        web?.let {
            root.removeView(it)
            it.destroy()
        }
        web = null
        super.onDestroy()
    }

    private fun say(text: String) {
        root.removeAllViews()
        root.addView(TextView(this).apply {
            setTextColor(Color.rgb(236, 235, 232))
            textSize = 16f
            setPadding(48, 48, 48, 48)
            this.text = text
        })
    }

    private fun shared(intent: Intent): List<Uri> = when (intent.action) {
        Intent.ACTION_VIEW -> listOfNotNull(intent.data)
        Intent.ACTION_SEND -> listOfNotNull(
            if (Build.VERSION.SDK_INT >= 33) intent.getParcelableExtra(Intent.EXTRA_STREAM, Uri::class.java)
            else @Suppress("DEPRECATION") intent.getParcelableExtra(Intent.EXTRA_STREAM)
        )
        Intent.ACTION_SEND_MULTIPLE -> (
            if (Build.VERSION.SDK_INT >= 33) intent.getParcelableArrayListExtra(Intent.EXTRA_STREAM, Uri::class.java)
            else @Suppress("DEPRECATION") intent.getParcelableArrayListExtra(Intent.EXTRA_STREAM)
        ).orEmpty()
        else -> emptyList()
    }

    private fun take(intent: Intent?) {
        if (intent == null) return
        val uris = shared(intent)
        if (uris.isEmpty()) return
        intent.action = Intent.ACTION_MAIN
        val accepted = uris.filter { it.scheme == ContentResolver.SCHEME_CONTENT }
        if (accepted.size != uris.size) Toast.makeText(this, R.string.open_failed, Toast.LENGTH_LONG).show()
        if (accepted.isEmpty()) return
        io.execute {
            val files = mutableListOf<String>()
            var refused = 0
            var large = 0
            for (uri in accepted) {
                try {
                    val file = Files.bringIn(this, uri)
                    if (file == null) refused++ else files.add(file.absolutePath)
                } catch (e: Files.TooLarge) {
                    large++
                }
            }
            runOnUiThread {
                if (refused > 0) Toast.makeText(this, R.string.open_failed, Toast.LENGTH_LONG).show()
                if (large > 0) Toast.makeText(this, R.string.too_large, Toast.LENGTH_LONG).show()
                if (files.isEmpty()) return@runOnUiThread
                if (loaded) hand(files) else incoming.addAll(files)
            }
        }
    }

    private fun hand(paths: List<String>) {
        val list = JSONArray(paths).toString()
        web?.evaluateJavascript("(function f(n){if(window.__formdamOpen)window.__formdamOpen($list);else if(n<120)setTimeout(function(){f(n+1)},250)})(0)", null)
    }

    private fun download(url: String, disposition: String?, mime: String?) {
        if (!ours(Uri.parse(url))) return
        val name = URLUtil.guessFileName(url, disposition, mime)
        val cookie = CookieManager.getInstance().getCookie(url)
        io.execute {
            val file = Files.fetch(this, url, name, cookie)
            runOnUiThread {
                if (file == null) {
                    Toast.makeText(this, R.string.save_failed, Toast.LENGTH_LONG).show()
                    return@runOnUiThread
                }
                saving?.delete()
                saving = file
                val ask = Intent(Intent.ACTION_CREATE_DOCUMENT).addCategory(Intent.CATEGORY_OPENABLE)
                    .setType(mime?.takeIf { it.isNotBlank() } ?: "application/octet-stream")
                    .putExtra(Intent.EXTRA_TITLE, file.name)
                try {
                    saver.launch(ask)
                } catch (_: ActivityNotFoundException) {
                    saving = null
                    file.delete()
                    Toast.makeText(this, R.string.save_failed, Toast.LENGTH_LONG).show()
                }
            }
        }
    }

    @SuppressLint("SetJavaScriptEnabled")
    private fun open(address: Engine.Address) {
        origin = address.origin
        val view = WebView(this)
        web = view
        view.setBackgroundColor(Color.rgb(10, 8, 6))
        view.visibility = View.INVISIBLE
        view.settings.apply {
            javaScriptEnabled = true
            domStorageEnabled = true
            allowFileAccess = false
            allowContentAccess = true
            setSupportMultipleWindows(false)
            setSupportZoom(false)
            builtInZoomControls = false
            displayZoomControls = false
            textZoom = 100
            mediaPlaybackRequiresUserGesture = true
            userAgentString = "$userAgentString formDAM-Android/${BuildConfig.VERSION_NAME}"
        }
        form = formFactor()
        platform = WebViewCompat.addDocumentStartJavaScript(view, platformScript(), setOf(address.origin))
        view.addJavascriptInterface(Bridge(), "FormdamAndroid")
        view.setDownloadListener { url, _, disposition, mime, _ -> download(url, disposition, mime) }
        view.webViewClient = object : WebViewClient() {
            override fun shouldOverrideUrlLoading(view: WebView, request: WebResourceRequest): Boolean {
                if (ours(request.url)) return false
                runCatching { startActivity(Intent(Intent.ACTION_VIEW, request.url).addCategory(Intent.CATEGORY_BROWSABLE)) }
                return true
            }

            override fun onPageFinished(view: WebView, url: String?) {
                if (!ours(Uri.parse(url ?: ""))) return
                loaded = true
                if (!shown) {
                    shown = true
                    view.visibility = View.VISIBLE
                }
                if (incoming.isNotEmpty()) {
                    hand(incoming.toList())
                    incoming.clear()
                }
            }

            override fun onRenderProcessGone(view: WebView, detail: RenderProcessGoneDetail): Boolean {
                root.removeView(view)
                view.destroy()
                web = null
                loaded = false
                shown = false
                recreate()
                return true
            }
        }
        view.webChromeClient = object : WebChromeClient() {
            override fun onShowFileChooser(view: WebView, callback: ValueCallback<Array<Uri>>, params: FileChooserParams): Boolean {
                choosing?.onReceiveValue(null)
                choosing = callback
                val pick = Intent(Intent.ACTION_OPEN_DOCUMENT).addCategory(Intent.CATEGORY_OPENABLE).apply {
                    type = "*/*"
                    putExtra(Intent.EXTRA_ALLOW_MULTIPLE, params.mode == FileChooserParams.MODE_OPEN_MULTIPLE)
                }
                return try {
                    chooser.launch(pick)
                    true
                } catch (_: ActivityNotFoundException) {
                    choosing = null
                    false
                }
            }
        }
        root.addView(view, FrameLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.MATCH_PARENT))
        view.loadUrl(Uri.parse(address.origin).buildUpon().path("/").encodedFragment("dam-key=${address.key}").build().toString())
    }

    private fun ours(uri: Uri): Boolean {
        val here = origin?.let { Uri.parse(it) } ?: return false
        return uri.scheme == "http" && uri.host == here.host && uri.port == here.port
    }

    private fun done(token: String, text: String) {
        web?.evaluateJavascript("window.__formdamAndroidDone && window.__formdamAndroidDone(${JSONObject.quote(token)}, ${JSONObject.quote(text)})", null)
    }

    private fun onOurs(token: String, action: () -> Unit) {
        runOnUiThread {
            val view = web
            if (view == null || !ours(Uri.parse(view.url ?: ""))) {
                done(token, "")
                return@runOnUiThread
            }
            action()
        }
    }

    inner class Bridge {
        /** The agent dock on Android (contract C3, the shared Termux bridge): Termux's state and the agents on its PATH, as JSON. */
        @JavascriptInterface
        fun termuxProbe(token: String) = onOurs(token) {
            Termux.probe(this@MainActivity) { state -> done(token, state.json()) }
        }

        /** Asks Android for Termux's Run commands permission; answers "yes" when it was granted. */
        @JavascriptInterface
        fun termuxAllow(token: String) = onOurs(token) {
            asking?.let { done(it, "") }
            asking = token
            allow.launch(Termux.PERMISSION)
        }

        /** Starts agent `id` (claude-code, codex, opencode or grok-build) in a Termux session; answers "ok" when Termux took it. */
        @JavascriptInterface
        fun termuxStart(token: String, id: String) = onOurs(token) {
            done(token, if (Termux.start(this@MainActivity, id)) "ok" else "")
        }
    }
}
