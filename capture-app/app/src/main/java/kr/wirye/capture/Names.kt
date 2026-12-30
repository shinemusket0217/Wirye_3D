package kr.wirye.capture

object Names {
    private val forbidden = Regex("[\\\\/:*?\"<>|\\p{Cntrl}]")

    fun clean(text: String): String =
        text.replace(forbidden, "_").trim().trim('.').ifEmpty { "이름없음" }

    /** 중앙타워_P03_북동.jpg. 같은 방향을 다시 찍으면 _2, _3이 붙습니다. */
    fun photo(target: String, code: String, label: String, used: Set<String>): String {
        val base = "${clean(target)}_${clean(code)}_${clean(label)}"
        if ("$base.jpg" !in used) return "$base.jpg"
        var n = 2
        while ("${base}_$n.jpg" in used) n++
        return "${base}_$n.jpg"
    }

    fun csv(value: Any?): String {
        val s = value?.toString() ?: ""
        return if (s.any { it in ",\"\n\r" }) "\"" + s.replace("\"", "\"\"") + "\"" else s
    }
}
