package kr.wirye.capture

import android.content.ContentValues
import android.hardware.camera2.CameraCharacteristics
import android.location.Location
import android.net.Uri
import android.provider.MediaStore
import android.view.Surface
import androidx.activity.ComponentActivity
import androidx.annotation.OptIn
import androidx.camera.camera2.interop.Camera2CameraInfo
import androidx.camera.camera2.interop.ExperimentalCamera2Interop
import androidx.camera.core.AspectRatio
import androidx.camera.core.CameraInfo
import androidx.camera.core.CameraSelector
import androidx.camera.core.ImageCapture
import androidx.camera.core.ImageCaptureException
import androidx.camera.core.Preview
import androidx.camera.core.resolutionselector.AspectRatioStrategy
import androidx.camera.core.resolutionselector.ResolutionSelector
import androidx.camera.lifecycle.ProcessCameraProvider
import androidx.camera.view.PreviewView
import androidx.core.content.ContextCompat
import androidx.exifinterface.media.ExifInterface
import org.json.JSONObject
import java.time.OffsetDateTime
import java.time.temporal.ChronoUnit
import java.util.concurrent.Executors
import kotlin.math.atan
import kotlin.math.max
import kotlin.math.min

class CameraController(
    private val activity: ComponentActivity,
    private val view: PreviewView,
    private val store: Store,
    private val send: (String, JSONObject) -> Unit,
) {
    private var capture: ImageCapture? = null
    private var provider: ProcessCameraProvider? = null
    private var wanted = false
    private val io = Executors.newSingleThreadExecutor()

    var rotation = Surface.ROTATION_0
        set(value) { field = value; capture?.targetRotation = value }

    fun start() {
        wanted = true
        val future = ProcessCameraProvider.getInstance(activity)
        future.addListener({
            if (!wanted || activity.isDestroyed) return@addListener
            try {
                val p = future.get().also { provider = it }
                val ratio = ResolutionSelector.Builder()
                    .setAspectRatioStrategy(AspectRatioStrategy(AspectRatio.RATIO_4_3, AspectRatioStrategy.FALLBACK_RULE_AUTO))
                    .build()
                val preview = Preview.Builder().setResolutionSelector(ratio).build()
                    .apply { surfaceProvider = view.surfaceProvider }
                val image = ImageCapture.Builder().setResolutionSelector(ratio)
                    .setCaptureMode(ImageCapture.CAPTURE_MODE_MAXIMIZE_QUALITY)
                    .setJpegQuality(97).setTargetRotation(rotation).build()
                p.unbindAll()
                val camera = p.bindToLifecycle(activity, CameraSelector.DEFAULT_BACK_CAMERA, preview, image)
                capture = image
                sendFov(camera.cameraInfo)
                send("cameraReady", JSONObject())
            } catch (e: Exception) {
                send("cameraError", JSONObject())
            }
        }, ContextCompat.getMainExecutor(activity))
    }

    fun stop() {
        wanted = false
        capture = null
        provider?.unbindAll()
    }

    @OptIn(ExperimentalCamera2Interop::class)
    private fun sendFov(info: CameraInfo) {
        val c = Camera2CameraInfo.from(info)
        val size = c.getCameraCharacteristic(CameraCharacteristics.SENSOR_INFO_PHYSICAL_SIZE) ?: return
        val focal = c.getCameraCharacteristic(CameraCharacteristics.LENS_INFO_AVAILABLE_FOCAL_LENGTHS)?.firstOrNull() ?: return
        fun angle(mm: Float) = Math.toDegrees(2.0 * atan(mm / (2.0 * focal)))
        // 4:3으로 찍으므로 센서 비율이 다르면 잘린 범위를 씁니다.
        val long = min(max(size.width, size.height), min(size.width, size.height) * 4 / 3)
        send("fov", JSONObject().put("long", angle(long)).put("short", angle(long * 3 / 4)))
    }

    fun capture(meta: JSONObject) {
        val image = capture ?: return send("captureError", JSONObject())
        val target = meta.getString("target")
        val shots = store.loadShots()
        val used = (0 until shots.length()).mapTo(HashSet()) { shots.getJSONObject(it).getString("file") }
        val name = Names.photo(target, meta.getString("code"), meta.getString("label"), used)
        val values = ContentValues().apply {
            put(MediaStore.MediaColumns.DISPLAY_NAME, name)
            put(MediaStore.MediaColumns.MIME_TYPE, "image/jpeg")
            put(MediaStore.MediaColumns.RELATIVE_PATH, "Pictures/위례촬영/${Names.clean(target)}")
        }
        val options = ImageCapture.OutputFileOptions.Builder(activity.contentResolver,
            MediaStore.Images.Media.EXTERNAL_CONTENT_URI, values)
        if (!meta.isNull("lat")) {
            options.setMetadata(ImageCapture.Metadata().apply {
                location = Location("app").apply {
                    latitude = meta.getDouble("lat")
                    longitude = meta.getDouble("lon")
                    time = System.currentTimeMillis()
                }
            })
        }
        image.takePicture(options.build(), io, object : ImageCapture.OnImageSavedCallback {
            override fun onImageSaved(result: ImageCapture.OutputFileResults) {
                try {
                    val uri = checkNotNull(result.savedUri)
                    meta.put("uri", uri.toString())
                    meta.put("file", actualName(uri) ?: name)
                    meta.put("time", OffsetDateTime.now().truncatedTo(ChronoUnit.SECONDS).toString())
                    try { writeExif(uri, meta) } catch (_: Exception) { } // 방향은 기록 파일에도 남습니다.
                    store.addShot(meta)
                    send("captured", meta)
                } catch (e: Exception) {
                    send("captureError", JSONObject())
                }
            }
            override fun onError(e: ImageCaptureException) = send("captureError", JSONObject())
        })
    }

    private fun actualName(uri: Uri): String? =
        activity.contentResolver.query(uri, arrayOf(MediaStore.MediaColumns.DISPLAY_NAME), null, null, null)
            ?.use { if (it.moveToFirst()) it.getString(0) else null }

    private fun writeExif(uri: Uri, meta: JSONObject) {
        activity.contentResolver.openFileDescriptor(uri, "rw")!!.use { fd ->
            ExifInterface(fd.fileDescriptor).apply {
                if (!meta.isNull("heading")) {
                    setAttribute(ExifInterface.TAG_GPS_IMG_DIRECTION, "${Math.round(meta.getDouble("heading") * 100)}/100")
                    setAttribute(ExifInterface.TAG_GPS_IMG_DIRECTION_REF, "T")
                }
                setAttribute(ExifInterface.TAG_IMAGE_DESCRIPTION, "${meta.getString("code")} ${meta.getInt("dir")}deg")
                saveAttributes()
            }
        }
    }
}
