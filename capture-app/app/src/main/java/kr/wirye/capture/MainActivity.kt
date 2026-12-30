package kr.wirye.capture

import android.Manifest
import android.annotation.SuppressLint
import android.content.Intent
import android.content.pm.PackageManager
import android.graphics.Color
import android.location.Location
import android.location.LocationListener
import android.location.LocationManager
import android.net.Uri
import android.os.Bundle
import android.os.Looper
import android.os.SystemClock
import android.provider.OpenableColumns
import android.view.OrientationEventListener
import android.view.Surface
import android.view.WindowManager
import android.webkit.JavascriptInterface
import android.webkit.RenderProcessGoneDetail
import android.webkit.WebResourceRequest
import android.webkit.WebView
import android.webkit.WebViewClient
import android.widget.FrameLayout
import androidx.activity.ComponentActivity
import androidx.activity.OnBackPressedCallback
import androidx.activity.enableEdgeToEdge
import androidx.activity.result.contract.ActivityResultContracts
import androidx.camera.view.PreviewView
import androidx.webkit.WebViewAssetLoader
import org.json.JSONObject
import java.util.concurrent.Executors

class MainActivity : ComponentActivity(), LocationListener {
    private lateinit var web: WebView
    private lateinit var preview: PreviewView
    private lateinit var store: Store
    private lateinit var camera: CameraController
    private lateinit var pose: PoseSensor
    private lateinit var tilt: OrientationEventListener
    private val worker = Executors.newSingleThreadExecutor()
    private var pageReady = false
    private var cameraWanted = false
    private var pendingPoint: String? = null
    private var exportTarget = ""
    private var exportText = ""

    private val askLocation = registerForActivityResult(ActivityResultContracts.RequestMultiplePermissions()) {
        if (granted(Manifest.permission.ACCESS_FINE_LOCATION)) startLocation()
        else toast("정확한 위치 권한이 있어야 포인트 도착을 알 수 있습니다")
    }
    private val askCamera = registerForActivityResult(ActivityResultContracts.RequestPermission()) { ok ->
        if (ok && cameraWanted) camera.start() else if (!ok) toast("카메라 권한을 허용해야 촬영할 수 있습니다")
    }
    private val askNotify = registerForActivityResult(ActivityResultContracts.RequestPermission()) { ok ->
        if (ok) startAlarm() else toast("알림 권한을 허용해야 도착을 알릴 수 있습니다")
    }
    private val pickModel = registerForActivityResult(ActivityResultContracts.OpenDocument()) { it?.let(::importModel) }
    private val pickPoints = registerForActivityResult(ActivityResultContracts.OpenDocument()) { it?.let(::importPoints) }
    private val savePoints = registerForActivityResult(ActivityResultContracts.CreateDocument("application/json")) { uri ->
        if (uri != null) background("포인트 목록을 저장했습니다", "포인트 목록을 저장하지 못했습니다") {
            contentResolver.openOutputStream(uri, "wt")!!.use { it.write(exportText.toByteArray()) }
        }
    }
    private val saveZip = registerForActivityResult(ActivityResultContracts.CreateDocument("application/zip")) { uri ->
        if (uri != null) {
            val target = exportTarget
            toast("사진을 압축하고 있습니다")
            worker.execute {
                val text = try {
                    val (saved, missing) = PhotoExport(this, store).write(target, uri)
                    if (missing == 0) "사진 ${saved}장을 내보냈습니다" else "사진 ${saved}장을 내보냈습니다. ${missing}장은 폰에서 찾지 못했습니다"
                } catch (e: Exception) { "내보내지 못했습니다. 저장 공간을 확인해 주세요" }
                toast(text)
            }
        }
    }

    @SuppressLint("SetJavaScriptEnabled")
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        enableEdgeToEdge()
        window.addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON)
        store = Store(this)
        exportTarget = savedInstanceState?.getString("exportTarget") ?: ""
        exportText = savedInstanceState?.getString("exportText") ?: ""

        preview = PreviewView(this).apply {
            implementationMode = PreviewView.ImplementationMode.COMPATIBLE
            scaleType = PreviewView.ScaleType.FIT_CENTER
            setBackgroundColor(Color.BLACK)
        }
        web = WebView(this)
        val root = FrameLayout(this).apply {
            setBackgroundColor(Color.BLACK)
            addView(preview, FrameLayout.LayoutParams(1, 1))
            addView(web, FrameLayout.LayoutParams(-1, -1))
        }
        setContentView(root)
        camera = CameraController(this, preview, store, ::send)
        pose = PoseSensor(this) { h, p, r, low ->
            send("pose", JSONObject().put("h", h).put("p", p).put("r", r).put("low", low))
        }
        tilt = object : OrientationEventListener(this) {
            @Suppress("DEPRECATION") // 안드로이드 10에는 Activity.getDisplay가 없습니다.
            override fun onOrientationChanged(degrees: Int) {
                if (degrees == ORIENTATION_UNKNOWN) return
                camera.rotation = when (degrees) {
                    in 45..134 -> Surface.ROTATION_270
                    in 135..224 -> Surface.ROTATION_180
                    in 225..314 -> Surface.ROTATION_90
                    else -> Surface.ROTATION_0
                }
                pose.displayRotation = windowManager.defaultDisplay.rotation
            }
        }

        val assets = WebViewAssetLoader.Builder()
            .addPathHandler("/assets/", WebViewAssetLoader.AssetsPathHandler(this))
            .addPathHandler("/model/", WebViewAssetLoader.InternalStoragePathHandler(this, store.modelDir))
            .build()
        web.setBackgroundColor(Color.TRANSPARENT)
        web.settings.apply {
            javaScriptEnabled = true
            allowFileAccess = false
            allowContentAccess = false
            // OpenStreetMap 타일 서버가 어떤 앱인지 알 수 있게 합니다.
            userAgentString = "$userAgentString WiryeCapture/${packageManager.getPackageInfo(packageName, 0).versionName}"
        }
        web.webViewClient = object : WebViewClient() {
            override fun shouldInterceptRequest(view: WebView, request: WebResourceRequest) =
                assets.shouldInterceptRequest(request.url)
            override fun shouldOverrideUrlLoading(view: WebView, request: WebResourceRequest) =
                request.url.host != HOST
            // 큰 뼈대로 메모리가 모자라면 화면 프로세스만 죽을 수 있습니다. 앱을 끄지 않고 다시 엽니다.
            override fun onRenderProcessGone(view: WebView, detail: RenderProcessGoneDetail): Boolean {
                pageReady = false
                camera.stop()
                val now = SystemClock.elapsedRealtime()
                val repeated = now - lastRendererLoss < 20_000
                lastRendererLoss = now
                if (repeated) finish() else recreate()
                return true
            }
        }
        web.addJavascriptInterface(Bridge(), "Native")
        ArrivalService.onStopped = { sendAlarm() }
        pendingPoint = intent.getStringExtra(POINT_ID)
        web.loadUrl("https://$HOST/assets/www/index.html")

        onBackPressedDispatcher.addCallback(this, object : OnBackPressedCallback(true) {
            override fun handleOnBackPressed() = send("back", JSONObject())
        })
    }

    override fun onNewIntent(intent: Intent) {
        super.onNewIntent(intent)
        pendingPoint = intent.getStringExtra(POINT_ID)
        openPending()
    }

    override fun onSaveInstanceState(outState: Bundle) {
        super.onSaveInstanceState(outState)
        outState.putString("exportTarget", exportTarget)
        if (exportText.length < 100_000) outState.putString("exportText", exportText)
    }

    override fun onStart() {
        super.onStart()
        pose.start()
        tilt.enable()
        if (granted(Manifest.permission.ACCESS_FINE_LOCATION)) startLocation()
        if (pageReady) sendAlarm()
    }

    override fun onStop() {
        pose.stop()
        tilt.disable()
        getSystemService(LocationManager::class.java).removeUpdates(this)
        super.onStop()
    }

    override fun onDestroy() {
        ArrivalService.onStopped = null
        worker.shutdown()
        web.destroy()
        super.onDestroy()
    }

    @SuppressLint("MissingPermission")
    private fun startLocation() {
        val manager = getSystemService(LocationManager::class.java)
        if (!manager.isLocationEnabled) toast("폰의 위치 기능을 켜 주세요")
        val provider = ArrivalService.bestProvider(manager)
        manager.removeUpdates(this)
        manager.requestLocationUpdates(provider, 1000L, 0f, this, Looper.getMainLooper())
    }

    override fun onLocationChanged(location: Location) {
        pose.setLocation(location)
        send("location", JSONObject().put("lat", location.latitude).put("lon", location.longitude)
            .put("acc", if (location.hasAccuracy()) location.accuracy.toDouble() else 999.0))
    }
    override fun onProviderDisabled(provider: String) = Unit
    override fun onProviderEnabled(provider: String) = Unit

    private fun startAlarm() {
        try {
            startForegroundService(Intent(this, ArrivalService::class.java))
        } catch (e: Exception) {
            toast("도착 알림을 켜지 못했습니다")
        }
        web.postDelayed({ sendAlarm() }, 500)
    }

    private fun setAlarm(on: Boolean) {
        when {
            !on -> { stopService(Intent(this, ArrivalService::class.java)); web.postDelayed({ sendAlarm() }, 200) }
            !granted(Manifest.permission.ACCESS_FINE_LOCATION) -> requestLocation()
            android.os.Build.VERSION.SDK_INT >= 33 && !granted(Manifest.permission.POST_NOTIFICATIONS) ->
                askNotify.launch(Manifest.permission.POST_NOTIFICATIONS)
            else -> startAlarm()
        }
    }

    private fun requestLocation() = askLocation.launch(
        arrayOf(Manifest.permission.ACCESS_FINE_LOCATION, Manifest.permission.ACCESS_COARSE_LOCATION))

    private fun sendAlarm() = send("alarm", JSONObject().put("on", ArrivalService.active))

    private fun openPending() {
        if (!pageReady) return
        pendingPoint?.let { send("openPoint", JSONObject().put("id", it)) }
        pendingPoint = null
    }

    private fun importModel(uri: Uri) = worker.execute {
        val part = java.io.File(store.modelDir, "model.part")
        try {
            contentResolver.openInputStream(uri)!!.use { input -> part.outputStream().use { input.copyTo(it) } }
            val magic = part.inputStream().use { s -> ByteArray(4).also { s.read(it) } }
            if (String(magic) != "glTF") {
                part.delete()
                toast(".glb 파일이 아닙니다")
                return@execute
            }
            check(part.renameTo(store.modelFile))
            send("modelImported", JSONObject().put("name", nameOf(uri)))
        } catch (e: Exception) {
            part.delete()
            toast("뼈대 파일을 가져오지 못했습니다")
        }
    }

    private fun importPoints(uri: Uri) = worker.execute {
        try {
            val text = contentResolver.openInputStream(uri)!!.use { String(it.readBytes()) }
            send("pointsImported", JSONObject().put("text", text))
        } catch (e: Exception) {
            toast("파일을 읽지 못했습니다")
        }
    }

    private fun nameOf(uri: Uri): String =
        contentResolver.query(uri, arrayOf(OpenableColumns.DISPLAY_NAME), null, null, null)?.use {
            if (it.moveToFirst()) it.getString(0) else null
        } ?: "뼈대.glb"

    private fun background(done: String, failed: String, work: () -> Unit) = worker.execute {
        toast(try { work(); done } catch (e: Exception) { failed })
    }

    private fun granted(permission: String) = checkSelfPermission(permission) == PackageManager.PERMISSION_GRANTED
    private fun toast(text: String) = send("toast", JSONObject().put("text", text))

    private fun send(type: String, payload: JSONObject) {
        // JSON에는 허용되지만 스크립트에서 줄바꿈으로 읽히는 문자를 바꿉니다.
        val json = payload.toString().replace("\u2028", "\\u2028").replace("\u2029", "\\u2029")
        runOnUiThread { if (!isDestroyed && pageReady) web.evaluateJavascript("onNative('$type',$json)", null) }
    }

    @Suppress("unused")
    private inner class Bridge {
        @JavascriptInterface fun loadData() = store.loadData()
        @JavascriptInterface fun saveData(json: String) = store.saveData(json)
        @JavascriptInterface fun loadShots() = store.loadShots().toString()
        @JavascriptInterface fun modelUrl() = "https://$HOST/model/model.glb"
        @JavascriptInterface fun ready() = ui {
            pageReady = true
            if (!granted(Manifest.permission.ACCESS_FINE_LOCATION)) requestLocation()
            sendAlarm()
            openPending()
        }
        @JavascriptInterface fun setCameraRect(x: Double, y: Double, w: Double, h: Double) = ui {
            val d = resources.displayMetrics.density
            preview.layoutParams = FrameLayout.LayoutParams((w * d).toInt(), (h * d).toInt()).apply {
                leftMargin = (x * d).toInt()
                topMargin = (y * d).toInt()
            }
        }
        @JavascriptInterface fun startCamera() = ui {
            cameraWanted = true
            if (granted(Manifest.permission.CAMERA)) camera.start() else askCamera.launch(Manifest.permission.CAMERA)
        }
        @JavascriptInterface fun stopCamera() = ui { cameraWanted = false; camera.stop() }
        @JavascriptInterface fun capture(meta: String) = ui { camera.capture(JSONObject(meta)) }
        @JavascriptInterface fun deleteShot(uri: String) = worker.execute {
            try {
                if ((0 until store.loadShots().length()).any { store.loadShots().getJSONObject(it).getString("uri") == uri }) {
                    contentResolver.delete(Uri.parse(uri), null, null)
                    store.removeShot(uri)?.let { send("deleted", it) }
                }
            } catch (e: Exception) {
                toast("사진을 삭제하지 못했습니다")
            }
        }
        @JavascriptInterface fun setAlarm(on: Boolean) = ui { this@MainActivity.setAlarm(on) }
        @JavascriptInterface fun importModel() = ui { pickModel.launch(arrayOf("*/*")) }
        @JavascriptInterface fun importPoints() = ui { pickPoints.launch(arrayOf("*/*")) }
        @JavascriptInterface fun exportPoints(json: String) = ui { exportText = json; savePoints.launch("촬영포인트.json") }
        @JavascriptInterface fun exportPhotos(target: String) = ui {
            exportTarget = target
            saveZip.launch("${Names.clean(target)}_사진.zip")
        }
        @JavascriptInterface fun leave() = ui { moveTaskToBack(true) }

        private fun ui(work: () -> Unit) = runOnUiThread { if (!isDestroyed) work() }
    }

    companion object {
        const val POINT_ID = "pointId"
        private var lastRendererLoss = -60_000L
        const val HOST = "appassets.androidplatform.net"
    }
}
