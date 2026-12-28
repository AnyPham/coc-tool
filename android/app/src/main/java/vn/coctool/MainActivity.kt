package vn.coctool

import android.app.Activity
import android.app.AlertDialog
import android.content.Intent
import android.content.res.ColorStateList
import android.graphics.Color
import android.os.Bundle
import android.text.InputType
import android.view.Gravity
import android.view.View
import android.view.inputmethod.EditorInfo
import android.view.inputmethod.InputMethodManager
import android.widget.EditText
import android.widget.FrameLayout
import android.widget.LinearLayout
import android.widget.ScrollView
import android.widget.Switch
import android.widget.TextView
import android.widget.Toast

/** Ba màn: danh sách tool, trang của một tool, trang bật quyền. */
class MainActivity : Activity() {
    private val saved by lazy { Saved(this) }
    private lateinit var room: FrameLayout
    private var tool: Tool? = null      // đang mở trang của tool nào
    private var asking = false          // đang mở trang bật quyền
    private var log: TextView? = null
    private var start: TextView? = null
    private val watch = Runnable { refresh() }
    private val FILM = 1

    override fun onCreate(state: Bundle?) {
        super.onCreate(state)
        room = FrameLayout(this).apply { setBackgroundColor(Look.BG); fitsSystemWindows = true }
        window.setDecorFitsSystemWindows(false)   // Android 15 trở lên luôn vẽ tràn mép, cho các máy cũ giống vậy; room tự chừa chỗ
        window.statusBarColor = Color.TRANSPARENT
        window.navigationBarColor = Color.TRANSPARENT
        setContentView(room)
        val name = state?.getString("tool") ?: Run.tool
        tool = Tools.all(this).find { it.name == name }
        asking = state?.getBoolean("asking") ?: false
        draw()
        Update.look(this) { if (!asking && tool == null) draw() }
        if (state == null) wish(intent)
    }

    override fun onSaveInstanceState(out: Bundle) {
        super.onSaveInstanceState(out)
        out.putString("tool", tool?.name); out.putBoolean("asking", asking)
    }

    override fun onResume() { super.onResume(); draw() }

    override fun onPause() { super.onPause(); room.removeCallbacks(watch) }

    @Deprecated("Android cũ gọi hàm này")
    override fun onBackPressed() = when {
        asking -> { asking = false; draw() }
        tool != null -> { tool = null; draw() }
        else -> finish()
    }

    private fun draw() {
        log = null; start = null
        val page = if (asking) permissions() else tool?.let(::page) ?: list()
        room.removeAllViews()
        room.addView(ScrollView(this).apply {
            isFillViewport = true
            addView(page.apply { setPadding(dp(18), dp(18), dp(18), dp(28)) })
        })
        refresh()
    }

    private fun title(text: String) = row(
        icon(R.drawable.ic_lui, 28, Look.TEXT).apply {
            contentDescription = "Quay lại"; setOnClickListener { @Suppress("DEPRECATION") onBackPressed() }
        }, words(text, 22f, Look.TEXT, true).at(left = 12)).at()

    // ---- danh sách tool ----
    private fun list(): View {
        val missing = Rights.missing(this)
        val views = mutableListOf<View>(
            words("COC Tool", 28f, Look.YELLOW, true),
            words("Chọn tool rồi bấm Bắt đầu, tool tự mở game và chơi.", 15f, Look.SOFT).at(top = 2))
        if (missing.isNotEmpty()) views += card(
            words("Bật quyền trước khi chạy", 17f, Look.YELLOW, true),
            words("Làm một lần, chừng một phút. App chỉ dẫn từng bước.", 14f, Look.SOFT).at(top = 4),
            button("Bật quyền", tall = 46) { asking = true; draw() }.at(top = 12), line = Look.YELLOW).at(top = 18)
        if (Update.ready) views += card(
            words("Có bản mới", 17f, Look.YELLOW, true),
            words("Tải về rồi mở lên cài đè, những gì tool đã học vẫn còn.", 14f, Look.SOFT).at(top = 4),
            button("Tải bản mới", tall = 46) { Update.open(this) }.at(top = 12), line = Look.YELLOW).at(top = 18)
        Tools.all(this).forEachIndexed { i, t ->
            views += row(
                FrameLayout(this).apply {
                    background = shape(Look.BG, dp(12).toFloat())
                    addView(icon(t.icon, 28), FrameLayout.LayoutParams(dp(28), dp(28), Gravity.CENTER))
                }.at(48, 48),
                column(words(t.name, 18f, Look.TEXT, true), words(if (Run.tool == t.name) "Đang chạy" else about(t), 13.5f,
                    if (Run.tool == t.name) Look.YELLOW else Look.SOFT).at(top = 2)).at(0, weight = 1f, left = 14, right = 8),
                icon(R.drawable.ic_vao, 22, Look.SOFT)).apply {
                setPadding(dp(14), dp(14), dp(12), dp(14))
                background = press(shape(Look.CARD, dp(14).toFloat(), Look.LINE, dp(1)), dp(14).toFloat())
                isClickable = true; isFocusable = true
                setOnClickListener { tool = t; draw() }
            }.at(top = if (i == 0) 18 else 10)
        }
        if (missing.isEmpty()) views += words("Xem lại các quyền", 14f, Look.SOFT).apply {
            gravity = Gravity.CENTER; minHeight = dp(48); setOnClickListener { asking = true; draw() }
        }.at(top = 10)
        views += words("Bản ${BuildConfig.VERSION_CODE}", 12.5f, Look.SOFT).apply { gravity = Gravity.CENTER }.at(top = 10)
        return column(*views.toTypedArray())
    }

    private fun about(t: Tool) = when (t.name) {
        "Tìm cổ vật" -> "Đi Phiêu Lưu Cổ Vật, giữ cổ vật kỷ lục"
        "Chạy ải" -> "Tự sắp đội theo hình mẫu rồi đánh"
        "Câu cá" -> "Câu tới khi hết cần"
        "Tổng tiến công" -> "Canh loa, tự vào xin tham gia"
        else -> t.hint.substringBefore(".")
    }

    // ---- trang của một tool ----
    private fun page(t: Tool): View {
        val box = card()
        t.numbers.forEach { n ->
            val field = EditText(this).apply {
                inputType = InputType.TYPE_CLASS_NUMBER; imeOptions = EditorInfo.IME_ACTION_DONE
                setText(saved.number(t, n).toString()); textSize = 16f; setTextColor(Look.TEXT); gravity = Gravity.CENTER
                background = shape(Look.BG, dp(10).toFloat(), Look.LINE, dp(1)); contentDescription = n.label
                setSelectAllOnFocus(true); setPadding(dp(6), 0, dp(6), 0)
                setOnFocusChangeListener { _, has ->
                    if (!has) { saved.set(t, n, text.toString().toIntOrNull() ?: n.start); setText(saved.number(t, n).toString()) }
                }
                setOnEditorActionListener { v, _, _ ->
                    clearFocus(); getSystemService(InputMethodManager::class.java).hideSoftInputFromWindow(v.windowToken, 0); true
                }
            }
            box.addView(row(words(n.label, 15f).at(0, weight = 1f, right = 12), field.at(76, 44)).at(top = if (box.childCount > 0) 10 else 0))
        }
        t.switches.forEach { s ->
            box.addView(Switch(this).apply {
                text = s.label; textSize = 15f; setTextColor(Look.TEXT); isChecked = saved.on(t, s); minHeight = dp(48); setSwitchPadding(dp(12))
                val states = arrayOf(intArrayOf(android.R.attr.state_checked), intArrayOf())
                thumbTintList = ColorStateList(states, intArrayOf(Look.YELLOW, Look.SOFT))
                trackTintList = ColorStateList(states, intArrayOf(Color.parseColor("#80F5BD2F"), Look.LINE))
                setOnCheckedChangeListener { _, on -> saved.set(t, s, on) }
            }.at(top = if (box.childCount > 0) 6 else 0))
        }
        val main = button("Bắt đầu", tall = 56) { press(t) }
        start = main
        val out = words("", 13.5f, Look.SOFT).apply { setTextIsSelectable(true) }
        log = out
        val views = mutableListOf<View>(title(t.name), words(t.hint, 15f, Look.SOFT).at(top = 10))
        if (box.childCount > 0) views += box.at(top = 16)
        views += main.at(top = 16)
        views += words("Nhật ký", 16f, Look.TEXT, true).at(top = 22)
        views += card(out).at(top = 8)
        return column(*views.toTypedArray()).apply { isFocusableInTouchMode = true }
    }

    private fun press(t: Tool) {
        currentFocus?.clearFocus()
        if (Run.tool != null) { Run.stop(); return refresh() }
        if (Rights.missing(this).isNotEmpty()) { asking = true; return draw() }
        if (saved.warned) return go(t)
        AlertDialog.Builder(this, android.R.style.Theme_DeviceDefault_Dialog_Alert).setTitle("Trước khi chạy")
            .setMessage("Game có thể khóa tài khoản dùng tool, không ai bảo đảm được là không.\n\n" +
                "Trong lúc tool chạy, bạn để điện thoại sáng màn và đừng dùng việc khác. Muốn dừng thì bấm nút đỏ ở góc trên.")
            .setPositiveButton("Tôi hiểu, chạy đi") { _, _ -> saved.warned = true; go(t) }
            .setNegativeButton("Thôi", null).show()
    }

    private fun go(t: Tool) {
        if (t.name == "Câu cá") @Suppress("DEPRECATION") startActivityForResult(Eye.ask(this), FILM) else Run.begin(this, t.name, saved.values(t))
        refresh()
    }

    @Deprecated("Android cũ gọi hàm này")
    override fun onActivityResult(what: Int, result: Int, data: Intent?) {
        val t = tool
        if (what != FILM || t == null) return
        if (result != RESULT_OK || data == null) return Toast.makeText(this, "Chưa cho quay màn hình thì tool không canh kịp cá.", Toast.LENGTH_LONG).show()
        Eye.open(this, data)
        Run.begin(this, t.name, saved.values(t))
    }

    override fun onNewIntent(intent: Intent) { super.onNewIntent(intent); wish(intent) }

    /** Mở từ thanh nổi trên game: vào thẳng trang của tool đó rồi chạy. */
    private fun wish(intent: Intent) {
        val t = Tools.all(this).find { it.name == intent.getStringExtra("run") } ?: return
        tool = t; asking = false
        draw()
        if (Run.tool == null) press(t)
    }

    /** Nhật ký và nút Bắt đầu/Dừng thay đổi theo tool đang chạy. */
    private fun refresh() {
        room.removeCallbacks(watch)
        val t = tool
        if (t != null && !asking) {
            val on = Run.tool != null
            val label = if (Run.tool == t.name) "Dừng" else if (on) "Dừng ${Run.tool}" else "Bắt đầu"
            if (start?.text != label) start?.apply {
                text = label
                setTextColor(if (on) Color.WHITE else Look.DARK)
                background = press(shape(if (on) Look.RED else Look.YELLOW, dp(12).toFloat()), dp(12).toFloat())
            }
            val lines = Run.lines(t.name).ifEmpty { "Chưa chạy lần nào." }
            if (log?.text?.toString() != lines) log?.text = lines
        }
        room.postDelayed(watch, 700)
    }

    // ---- bật quyền ----
    private fun permissions(): View {
        val views = mutableListOf<View>(title("Bật quyền"),
            words("Làm theo thứ tự từ trên xuống. Bật xong bước nào thì quay lại đây, app tự đánh dấu.", 15f, Look.SOFT).at(top = 10))
        Rights.all(this).forEachIndexed { i, r ->
            val done = r.done(this)
            val mark = if (done) icon(R.drawable.ic_xong, 26) else words("${i + 1}", 15f, Look.DARK, true).apply {
                gravity = Gravity.CENTER; background = shape(Look.YELLOW, dp(13).toFloat()); layoutParams = LinearLayout.LayoutParams(dp(26), dp(26))
            }
            val box = card(row(mark, words(r.name, 17f, Look.TEXT, true).at(0, weight = 1f, left = 12),
                words(if (done) "Đã bật" else if (r.must) "" else "Nên bật", 13f, if (done) Look.YELLOW else Look.SOFT).at(-2)),
                words(r.why, 14f, Look.SOFT).at(top = 8), line = if (done || !r.must) Look.LINE else Look.YELLOW)
            if (!done) r.steps.forEach { (how, label, act) ->
                box.addView(words(how, 14.5f).at(top = 12))
                box.addView(button(label, tall = 46) { act(this) }.at(top = 8))
            }
            views += box.at(top = if (i == 0) 16 else 12)
        }
        if (Rights.missing(this).isEmpty())
            views += button("Xong, chọn tool") { asking = false; draw() }.at(top = 18)
        return column(*views.toTypedArray())
    }
}
