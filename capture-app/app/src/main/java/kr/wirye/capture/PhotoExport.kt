package kr.wirye.capture

import android.content.Context
import android.net.Uri
import org.json.JSONArray
import org.json.JSONObject
import java.io.FileNotFoundException
import java.util.zip.Deflater
import java.util.zip.ZipEntry
import java.util.zip.ZipOutputStream

/** 대상 하나의 사진과 촬영 기록(JSON, CSV)을 zip 하나로 묶습니다. */
class PhotoExport(private val context: Context, private val store: Store) {
    /** (담은 장수, 폰에서 찾지 못한 장수) */
    fun write(target: String, output: Uri): Pair<Int, Int> {
        val all = store.loadShots()
        val shots = (0 until all.length()).map { all.getJSONObject(it) }.filter { it.getString("target") == target }
        val folder = Names.clean(target)
        val saved = mutableListOf<JSONObject>()
        ZipOutputStream(context.contentResolver.openOutputStream(output, "w")!!.buffered()).use { zip ->
            zip.setLevel(Deflater.NO_COMPRESSION) // JPEG는 더 줄지 않습니다.
            for (shot in shots) {
                val input = try {
                    context.contentResolver.openInputStream(Uri.parse(shot.getString("uri")))
                } catch (e: FileNotFoundException) { null } catch (e: SecurityException) { null } ?: continue
                zip.putNextEntry(ZipEntry("$folder/${shot.getString("file")}"))
                input.use { it.copyTo(zip) }
                zip.closeEntry()
                saved += JSONObject(shot.toString()).apply { remove("uri") }
            }
            zip.putNextEntry(ZipEntry("$folder/촬영기록.json"))
            zip.write(JSONArray(saved).toString(1).toByteArray())
            zip.closeEntry()
            zip.putNextEntry(ZipEntry("$folder/촬영기록.csv"))
            val rows = listOf(COLUMNS.joinToString(",")) +
                saved.map { s -> COLUMNS.joinToString(",") { Names.csv(if (s.isNull(it)) null else s.get(it)) } }
            zip.write(("\uFEFF" + rows.joinToString("\r\n")).toByteArray()) // 엑셀에서 한글이 깨지지 않게 합니다.
            zip.closeEntry()
        }
        return saved.size to shots.size - saved.size
    }

    private companion object {
        val COLUMNS = listOf("file", "target", "code", "label", "dir", "heading", "pitch", "roll", "lat", "lon", "acc",
            "pointLat", "pointLon", "time")
    }
}
