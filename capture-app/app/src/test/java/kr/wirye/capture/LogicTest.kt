package kr.wirye.capture

import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Test

class LogicTest {
    private val point = CapturePoint("a", "중앙타워", "P01", 37.4785, 127.142, 20.0)
    private fun north(m: Double) = point.lat + m / 111195

    @Test fun arrivesOnceUntilFarAway() {
        val d = ArrivalDetector()
        fun at(m: Double, acc: Double = 8.0) = d.update(listOf(point), north(m), point.lon, acc).size
        assertEquals(0, at(100.0))
        assertEquals(1, at(15.0))
        assertEquals(0, at(25.0)) // 경계에서 흔들려도 다시 울리지 않음
        assertEquals(0, at(15.0))
        assertEquals(0, at(60.0))
        assertEquals(1, at(10.0))
    }

    @Test fun ignoresPoorAccuracy() {
        assertTrue(ArrivalDetector().update(listOf(point), point.lat, point.lon, 80.0).isEmpty())
    }

    @Test fun photoNames() {
        assertEquals("중앙타워_P03_북동.jpg", Names.photo("중앙타워", "P03", "북동", emptySet()))
        assertEquals("중앙타워_P03_북동_3.jpg", Names.photo("중앙타워", "P03", "북동",
            setOf("중앙타워_P03_북동.jpg", "중앙타워_P03_북동_2.jpg")))
        assertEquals("A_B_P01_북.jpg", Names.photo("A/B", "P01", "북", emptySet()))
        assertEquals("\"a,b\"", Names.csv("a,b"))
    }

    // 행렬의 열은 기기의 x, y, z축을 동·북·위로 나타낸 것
    @Test fun poseOfUprightPhone() {
        // 세로로 들고 북쪽을 봄: x=동, y=위, z=남
        val north = floatArrayOf(1f, 0f, 0f, 0f, 0f, -1f, 0f, 1f, 0f)
        val (h, p, r) = PoseSensor.pose(north, 0)
        assertEquals(0.0, h, 0.01); assertEquals(0.0, p, 0.01); assertEquals(0.0, r, 0.01)
        // 동쪽을 봄: x=남, y=위, z=서
        val east = floatArrayOf(0f, 0f, -1f, -1f, 0f, 0f, 0f, 1f, 0f)
        assertEquals(90.0, PoseSensor.pose(east, 0).first, 0.01)
    }

    @Test fun poseOfLandscapePhone() {
        // 반시계로 90도 돌려 북쪽을 봄: x=위, y=서, z=남. 화면 회전은 ROTATION_90
        val m = floatArrayOf(0f, -1f, 0f, 0f, 0f, -1f, 1f, 0f, 0f)
        val (h, _, r) = PoseSensor.pose(m, 90)
        assertEquals(0.0, h, 0.01)
        assertEquals(0.0, r, 0.01)
    }
}
