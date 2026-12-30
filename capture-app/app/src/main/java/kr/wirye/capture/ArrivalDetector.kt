package kr.wirye.capture

import kotlin.math.cos
import kotlin.math.hypot

data class CapturePoint(
    val id: String, val target: String, val code: String,
    val lat: Double, val lon: Double, val radius: Double,
)

/** 포인트에 새로 들어왔을 때 한 번만 알려 줍니다. 충분히 멀어졌다 돌아오면 다시 알립니다. */
class ArrivalDetector {
    private val inside = HashSet<String>()

    fun update(points: List<CapturePoint>, lat: Double, lon: Double, accuracy: Double): List<CapturePoint> {
        if (accuracy > MAX_ACCURACY) return emptyList()
        inside.retainAll(points.mapTo(HashSet()) { it.id })
        return points.filter { p ->
            val d = distance(lat, lon, p.lat, p.lon)
            when {
                d <= p.radius -> inside.add(p.id)
                d > p.radius * 1.5 + 10 -> { inside.remove(p.id); false }
                else -> false
            }
        }
    }

    companion object {
        const val MAX_ACCURACY = 50.0

        fun distance(lat1: Double, lon1: Double, lat2: Double, lon2: Double): Double {
            val x = Math.toRadians(lon2 - lon1) * cos(Math.toRadians((lat1 + lat2) / 2))
            return hypot(x, Math.toRadians(lat2 - lat1)) * 6371008.8
        }
    }
}
