package vn.coctool

import android.content.Context
import org.json.JSONArray
import org.json.JSONObject

class Count(val key: String, val label: String, val start: Int, val low: Int, val high: Int)
class Toggle(val key: String, val label: String, val start: Boolean)
class Tool(val name: String, val hint: String, val numbers: List<Count>, val switches: List<Toggle>) {
    val icon get() = when (name) {
        "Tìm cổ vật" -> R.drawable.ic_co_vat
        "Chạy ải" -> R.drawable.ic_kiem
        "Câu cá" -> R.drawable.ic_ca
        else -> R.drawable.ic_loa
    }
}

/** Danh sách tool gom từ coc/tools.py lúc dựng app hay lúc làm bản vá, nên thêm tool ở đó là app có theo. */
object Tools {
    @Volatile private var list: List<Tool>? = null
    fun forget() { list = null }

    fun all(context: Context) = list ?: JSONArray(Brain.text(context, "tools.json")).let { a ->
        fun <T> JSONArray.each(make: (JSONArray) -> T) = (0 until length()).map { make(getJSONArray(it)) }
        (0 until a.length()).map { a.getJSONObject(it) }.map { t ->
            Tool(t.getString("name"), t.getString("hint"),
                t.getJSONArray("numbers").each { Count(it.getString(0), it.getString(1), it.getInt(2), it.getInt(3), it.getInt(4)) },
                t.getJSONArray("switches").each { Toggle(it.getString(0), it.getString(1), it.getBoolean(2)) })
        }.also { list = it }
    }
}

/** Các ô cài đặt của từng tool, nhớ cho lần sau. */
class Saved(context: Context) {
    private val p = context.getSharedPreferences("cai-dat", Context.MODE_PRIVATE)
    fun number(t: Tool, n: Count) = p.getInt("${t.name}/${n.key}", n.start)
    fun set(t: Tool, n: Count, v: Int) = p.edit().putInt("${t.name}/${n.key}", v.coerceIn(n.low, n.high)).apply()
    fun on(t: Tool, s: Toggle) = p.getBoolean("${t.name}/${s.key}", s.start)
    fun set(t: Tool, s: Toggle, v: Boolean) = p.edit().putBoolean("${t.name}/${s.key}", v).apply()
    var recent get() = p.getString("gan-day", "")!!; set(v) = p.edit().putString("gan-day", v).apply()
    var offered get() = p.getInt("da-moi", 0); set(v) = p.edit().putInt("da-moi", v).apply()   // đã hiện bảng báo tới bản số mấy
    var warned get() = p.getBoolean("da-dan", false); set(v) = p.edit().putBoolean("da-dan", v).apply()

    fun values(t: Tool) = JSONObject().apply {
        t.numbers.forEach { put(it.key, number(t, it)) }
        t.switches.forEach { put(it.key, on(t, it)) }
    }.toString()
}
