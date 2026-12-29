package kr.wirye.capture

import android.content.Context
import android.hardware.GeomagneticField
import android.hardware.Sensor
import android.hardware.SensorEvent
import android.hardware.SensorEventListener
import android.hardware.SensorManager
import android.location.Location
import android.os.SystemClock
import android.view.Surface
import kotlin.math.asin
import kotlin.math.atan2

/** 뒷면 카메라가 보는 방향(진북 기준), 위아래 각도, 기울기를 알려 줍니다. */
class PoseSensor(context: Context, private val onPose: (h: Double, p: Double, r: Double, low: Boolean) -> Unit) : SensorEventListener {
    private val manager = context.getSystemService(SensorManager::class.java)
    private val sensor = manager.getDefaultSensor(Sensor.TYPE_ROTATION_VECTOR)
    private val matrix = FloatArray(9)
    private var declination = -8.7 // 서울 부근. 위치를 알면 정확한 값으로 바꿉니다.
    private var low = false
    private var last = 0L
    var displayRotation = Surface.ROTATION_0

    fun start() { sensor?.let { manager.registerListener(this, it, SensorManager.SENSOR_DELAY_UI) } }
    fun stop() = manager.unregisterListener(this)

    fun setLocation(l: Location) {
        declination = GeomagneticField(l.latitude.toFloat(), l.longitude.toFloat(), l.altitude.toFloat(),
            System.currentTimeMillis()).declination.toDouble()
    }

    override fun onAccuracyChanged(sensor: Sensor?, accuracy: Int) {
        low = accuracy <= SensorManager.SENSOR_STATUS_ACCURACY_LOW
    }

    override fun onSensorChanged(event: SensorEvent) {
        val now = SystemClock.elapsedRealtime()
        if (now - last < 60) return
        last = now
        SensorManager.getRotationMatrixFromVector(matrix, event.values)
        val (h, p, r) = pose(matrix, displayRotation * 90)
        onPose((h + declination + 360) % 360, p, r, low)
    }

    companion object {
        /** 회전 행렬(기기 → 동·북·위)에서 카메라 방향을 구합니다. */
        fun pose(m: FloatArray, screenDegrees: Int): Triple<Double, Double, Double> {
            val east = -m[2].toDouble()
            val north = -m[5].toDouble()
            val up = -m[8].toDouble()
            // 세계의 위쪽이 기기 화면에서 어느 쪽인지로 기울기를 구합니다.
            val roll = Math.toDegrees(atan2(m[6].toDouble(), m[7].toDouble()))
            val adjusted = (((-roll + screenDegrees + 180) % 360) + 360) % 360 - 180
            return Triple(Math.toDegrees(atan2(east, north)), Math.toDegrees(asin(up.coerceIn(-1.0, 1.0))), adjusted)
        }
    }
}
