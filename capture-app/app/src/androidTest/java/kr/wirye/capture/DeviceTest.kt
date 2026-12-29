package kr.wirye.capture

import android.app.NotificationManager
import android.content.Intent
import android.net.Uri
import androidx.camera.view.PreviewView
import androidx.exifinterface.media.ExifInterface
import androidx.test.core.app.ActivityScenario
import androidx.test.ext.junit.runners.AndroidJUnit4
import androidx.test.platform.app.InstrumentationRegistry
import androidx.test.rule.GrantPermissionRule
import org.json.JSONArray
import org.json.JSONObject
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNotNull
import org.junit.Assert.assertTrue
import org.junit.Rule
import org.junit.Test
import org.junit.runner.RunWith
import java.io.File
import java.util.concurrent.LinkedBlockingQueue
import java.util.concurrent.TimeUnit
import java.util.zip.ZipFile

/** 앱 데이터를 덮어쓰므로 실제 촬영에 쓰는 폰에서는 돌리지 마세요. */
@RunWith(AndroidJUnit4::class)
class DeviceTest {
    @get:Rule val permissions: GrantPermissionRule = GrantPermissionRule.grant(
        android.Manifest.permission.CAMERA, android.Manifest.permission.ACCESS_FINE_LOCATION)
    private val context = InstrumentationRegistry.getInstrumentation().targetContext

    @Test fun capturesNamesTagsAndExports() {
        val events = LinkedBlockingQueue<Pair<String, JSONObject>>()
        fun await(type: String): JSONObject {
            while (true) {
                val e = events.poll(120, TimeUnit.SECONDS) ?: error("$type 신호가 오지 않음")
                if (e.first.endsWith("Error")) error(e.first)
                if (e.first == type) return e.second
            }
        }
        val store = Store(context)
        ActivityScenario.launch(TestActivity::class.java).use { scenario ->
            lateinit var camera: CameraController
            scenario.onActivity { a ->
                val view = PreviewView(a)
                a.setContentView(view)
                camera = CameraController(a, view, store) { type, x -> events.add(type to x) }
                camera.start()
            }
            await("cameraReady")
            val target = "시험${System.currentTimeMillis()}"
            val meta = JSONObject().put("pointId", "x").put("target", target).put("code", "P01").put("dir", 45)
                .put("label", "북동").put("lat", 37.4785).put("lon", 127.142).put("acc", 8.0).put("heading", 43.5)
            scenario.onActivity { camera.capture(meta) }
            val shot = await("captured")
            assertEquals("${target}_P01_북동.jpg", shot.getString("file"))

            val uri = Uri.parse(shot.getString("uri"))
            context.contentResolver.openInputStream(uri)!!.use {
                val exif = ExifInterface(it)
                assertEquals(43.5, exif.getAttributeDouble(ExifInterface.TAG_GPS_IMG_DIRECTION, -1.0), 0.01)
                assertEquals(37.4785, exif.latLong!![0], 0.0001)
            }
            val zip = File(context.cacheDir, "out.zip")
            assertEquals(1 to 0, PhotoExport(context, store).write(target, Uri.fromFile(zip)))
            ZipFile(zip).use { z ->
                assertNotNull(z.getEntry("$target/${target}_P01_북동.jpg"))
                val log = JSONArray(z.getInputStream(z.getEntry("$target/촬영기록.json")).reader().readText())
                assertEquals(43.5, log.getJSONObject(0).getDouble("heading"), 0.01)
                assertNotNull(z.getEntry("$target/촬영기록.csv"))
            }
            context.contentResolver.delete(uri, null, null)
            store.removeShot(uri.toString())
        }
    }

    @Test fun notifiesOnArrival() {
        val point = JSONObject().put("id", "arrive").put("target", "중앙타워").put("code", "P01")
            .put("lat", 37.4785).put("lon", 127.142).put("radius", 20)
        Store(context).saveData(JSONObject().put("points", JSONArray().put(point)).toString())
        val manager = context.getSystemService(NotificationManager::class.java)
        ActivityScenario.launch(TestActivity::class.java).use { scenario ->
            scenario.onActivity { it.startForegroundService(Intent(it, ArrivalService::class.java)) }
            val until = System.currentTimeMillis() + 60_000
            while (!ArrivalService.active && System.currentTimeMillis() < until) Thread.sleep(200)
            assertTrue(ArrivalService.active)
            // 에뮬레이터는 미리 이 포인트에 놓아 둡니다: adb emu geo fix 127.142 37.4785
            while (manager.activeNotifications.none { it.tag == "arrive" } && System.currentTimeMillis() < until) Thread.sleep(200)
            assertTrue(manager.activeNotifications.any { it.tag == "arrive" })
            context.stopService(Intent(context, ArrivalService::class.java))
        }
        manager.cancelAll()
        Store(context).saveData("{}")
    }
}
