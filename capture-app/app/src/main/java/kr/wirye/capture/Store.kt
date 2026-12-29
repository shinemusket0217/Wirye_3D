package kr.wirye.capture

import android.content.Context
import android.util.AtomicFile
import org.json.JSONArray
import org.json.JSONObject
import java.io.File

/** 포인트와 사진 기록을 앱 안에 저장합니다. */
class Store(context: Context) {
    private val data = AtomicFile(File(context.filesDir, "data.json"))
    private val shots = AtomicFile(File(context.filesDir, "shots.json"))
    val modelDir = File(context.filesDir, "model").apply { mkdirs() }
    val modelFile = File(modelDir, "model.glb")

    fun loadData(): String = synchronized(lock) { read(data, "{}") }
    fun saveData(json: String) = synchronized(lock) { write(data, json) }
    fun loadShots(): JSONArray = synchronized(lock) { JSONArray(read(shots, "[]")) }

    fun addShot(shot: JSONObject) = synchronized(lock) { write(shots, loadShots().put(shot).toString()) }

    fun removeShot(uri: String): JSONObject? = synchronized(lock) {
        val all = loadShots()
        val i = (0 until all.length()).firstOrNull { all.getJSONObject(it).getString("uri") == uri } ?: return null
        val removed = all.remove(i) as JSONObject
        write(shots, all.toString())
        removed
    }

    /** 아직 다 찍지 않은 포인트 */
    fun openPoints(): List<CapturePoint> {
        val json = JSONObject(loadData())
        val done = json.optJSONArray("doneIds") ?: JSONArray()
        val doneIds = (0 until done.length()).mapTo(HashSet()) { done.getString(it) }
        val points = json.optJSONArray("points") ?: return emptyList()
        return (0 until points.length()).map { points.getJSONObject(it) }
            .filter { it.getString("id") !in doneIds }
            .map {
                CapturePoint(it.getString("id"), it.getString("target"), it.getString("code"),
                    it.getDouble("lat"), it.getDouble("lon"), it.getDouble("radius"))
            }
    }

    private fun read(file: AtomicFile, fallback: String) =
        if (file.baseFile.exists()) String(file.readFully()) else fallback

    private fun write(file: AtomicFile, text: String) {
        val out = file.startWrite()
        try {
            out.write(text.toByteArray())
            file.finishWrite(out)
        } catch (e: Exception) {
            file.failWrite(out)
            throw e
        }
    }

    private companion object { val lock = Any() }
}
