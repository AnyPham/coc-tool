package vn.coctool

import android.app.Activity
import android.app.AlertDialog
import android.content.ClipData
import android.content.ClipboardManager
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
import org.json.JSONArray
import java.io.File

/** Các màn: danh sách tool, trang của một tool, trang bật quyền, lịch sử các lần chạy, nhật ký một lần chạy, các bản đã ra. */
class MainActivity : Activity() {
    private val saved by lazy { Saved(this) }
    private lateinit var room: FrameLayout
    private var tool: Tool? = null      // đang mở trang của tool nào
    private var asking = false          // đang mở trang bật quyền
    private var side: String? = null    // đang mở trang phụ: LOGS, NEWS hay đường dẫn nhật ký của một lần chạy
    private var log: TextView? = null
    private var shown = ""              // nhật ký đang hiện: tệp nào, dài bao nhiêu
    private var latest: File? = null    // nhật ký lần chạy gần nhất của tool đang mở trang
    private var result: TextView? = null
    private var start: TextView? = null
    private val watch = Runnable { refresh() }
    private val FILM = 1
    private val LOGS = "lich-su"
    private val NEWS = "cac-ban"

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
        side = state?.getString("side")
        draw()
        if (state == null) wish(intent)
    }

    override fun onSaveInstanceState(out: Bundle) {
        super.onSaveInstanceState(out)
        out.putString("tool", tool?.name); out.putBoolean("asking", asking); out.putString("side", side)
    }

    override fun onResume() {
        super.onResume()
        draw()
        Patch.look(this) { if (it == null) runOnUiThread { if (!asking && side == null) draw(); offer() } }
        offer()
    }

    override fun onPause() { super.onPause(); room.removeCallbacks(watch) }

    @Deprecated("Android cũ gọi hàm này")
    override fun onBackPressed() = when {
        asking -> { asking = false; draw() }
        side != null -> { side = if (side == LOGS || side == NEWS) null else LOGS; draw() }
        tool != null -> { tool = null; draw() }
        else -> finish()
    }

    private fun draw() {
        log = null; start = null; result = null; shown = ""
        val page = if (asking) permissions() else when (side) { null -> tool?.let(::page) ?: list(); LOGS -> logs(); NEWS -> news(); else -> one(Past(File(side!!))) }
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
        newer()?.let { views += it.at(top = 18) }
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
        views += link("Lịch sử các lần chạy") { side = LOGS; draw() }.at(top = 10)
        if (missing.isEmpty()) views += link("Xem lại các quyền") { asking = true; draw() }
        views += link("Đang dùng bản ${Brain.version(this)}. Xem các bản đã ra") { side = NEWS; draw() }
        return column(*views.toTypedArray())
    }

    private fun link(text: String, act: () -> Unit) = words(text, 14f, Look.SOFT).apply {
        gravity = Gravity.CENTER; minHeight = dp(46); isClickable = true; isFocusable = true; setOnClickListener { act() }
    }

    // ---- bản mới ----
    private fun points(items: List<String>) = items.joinToString("\n") { "• $it" }

    private fun news(new: Patch.New) = "Bản ${new.number}, ngày ${new.date}\n\n${points(new.items)}\n\n" +
        if (new.big) "Bản này phải tải app mới rồi mở lên cài đè. Những gì tool đã học vẫn còn."
        else "Bấm Cập nhật là app tự vá ngay, không phải tải hay cài lại. Những gì tool đã học vẫn còn."

    /** Thẻ báo có bản mới, null là đang dùng bản mới nhất. */
    private fun newer() = Patch.new?.let { new ->
        card(words("Đã có bản mới của COC Tool", 17f, Look.YELLOW, true), words(news(new), 14f, Look.SOFT).at(top = 4),
            button(if (new.big) "Tải app mới" else "Cập nhật", tall = 46) { update() }.at(top = 12), line = Look.YELLOW)
    }

    private fun dialog(title: String, text: String) =
        AlertDialog.Builder(this, android.R.style.Theme_DeviceDefault_Dialog_Alert).setTitle(title).setMessage(text)

    /** Bảng báo có bản mới, mỗi bản tự hiện một lần. Bấm Để sau thì ở danh sách tool vẫn còn thẻ cập nhật. */
    private fun offer() {
        val new = Patch.new ?: return
        if (Patch.doing != null || saved.offered >= new.number || isFinishing || isDestroyed) return
        saved.offered = new.number
        dialog("Đã có bản mới của COC Tool", news(new)).setPositiveButton(if (new.big) "Tải app mới" else "Cập nhật") { _, _ -> update() }
            .setNegativeButton("Để sau", null).show()
    }

    private fun update() {
        val new = Patch.new ?: return
        if (new.big) return Patch.open(this)
        if (Patch.doing != null) return
        val ran = Run.tool   // đang chạy tool thì dừng lại, vá xong mời chạy tiếp
        if (ran != null) Run.stop()
        val wait = dialog("Đang cập nhật lên bản ${new.number}", "Đang chuẩn bị…").setCancelable(false).show()
        Patch.install(this) { why ->
            runOnUiThread {
                if (isDestroyed) return@runOnUiThread
                wait.dismiss()
                val all = Tools.all(this)
                tool = tool?.let { old -> all.find { it.name == old.name } }
                draw()
                val more = all.find { it.name == ran }
                dialog(if (why == null) "Đã cập nhật lên bản ${new.number}" else "Chưa cập nhật được", why ?: points(new.items)).apply {
                    if (more == null) setPositiveButton("Xong", null)
                    else setPositiveButton("Chạy tiếp $ran") { _, _ -> tool = more; asking = false; side = null; draw(); press(more) }.setNegativeButton("Để sau", null)
                }.show()
            }
        }
        room.post(object : Runnable {
            override fun run() { Patch.doing?.let { wait.setMessage(it); room.postDelayed(this, 150) } }
        })
    }

    private fun news(): View {
        val views = mutableListOf<View>(title("Các bản đã ra"), button("Xem có bản mới không", tall = 46) {
            Patch.look(this, quick = true) { why -> runOnUiThread {
                if (why == null) { saved.offered = 0; offer() } else Toast.makeText(this, why, Toast.LENGTH_LONG).show()
            } }
        }.at(top = 16))
        val now = Brain.version(this)
        Version.all(JSONArray(Brain.text(this, "cac-ban.json"))).forEachIndexed { i, v ->
            views += card(words("Bản ${v.number}" + if (v.number == now) " (đang dùng)" else "", 16f, if (v.number == now) Look.YELLOW else Look.TEXT, true),
                words(v.date, 13f, Look.SOFT).at(top = 2), words(points(v.items), 14f).at(top = 8)).at(top = if (i == 0) 16 else 10)
        }
        return column(*views.toTypedArray())
    }

    // ---- lịch sử ----
    private fun logs(): View {
        val views = mutableListOf<View>(title("Lịch sử các lần chạy"),
            words("Lần mới nhất nằm trên cùng. Bấm vào để xem lại cả nhật ký.", 15f, Look.SOFT).at(top = 10))
        val all = Run.past(this)
        if (all.isEmpty()) views += words("Chưa chạy lần nào.", 15f).at(top = 18)
        all.forEachIndexed { i, p ->
            val on = p.file == Run.log && Run.tool != null
            views += row(column(words("${p.title}  ${p.tool}", 16f, Look.TEXT, true),
                words(if (on) "Đang chạy" else "Chạy ${p.long}. " + (p.result ?: "Máy tắt app giữa chừng nên không có kết quả."), 13.5f, if (on) Look.YELLOW else Look.SOFT).at(top = 2))
                .at(0, weight = 1f, right = 8), icon(R.drawable.ic_vao, 22, Look.SOFT)).apply {
                setPadding(dp(14), dp(12), dp(12), dp(12))
                background = press(shape(Look.CARD, dp(14).toFloat(), Look.LINE, dp(1)), dp(14).toFloat())
                isClickable = true; isFocusable = true
                setOnClickListener { side = p.file.path; draw() }
            }.at(top = if (i == 0) 16 else 8)
        }
        return column(*views.toTypedArray())
    }

    private fun one(p: Past): View {
        if (p.file == Run.log) Run.unread = false
        val text = "${p.tool} ${p.title}\n" + p.lines.joinToString("\n") + (p.result?.let { "\nKết quả: $it" } ?: "")
        return column(title("${p.title}  ${p.tool}"),
            card(words("Kết quả, chạy ${p.long}", 13.5f, Look.SOFT), words(p.result ?: "Máy tắt app giữa chừng, hoặc tool còn đang chạy.", 16f).at(top = 4)).at(top = 16),
            row(button("Chép", tall = 46) {
                getSystemService(ClipboardManager::class.java).setPrimaryClip(ClipData.newPlainText("COC Tool", text))
                Toast.makeText(this, "Đã chép nhật ký.", Toast.LENGTH_SHORT).show()
            }.at(0, weight = 1f, right = 5), button("Gửi", tall = 46) {
                startActivity(Intent.createChooser(Intent(Intent.ACTION_SEND).setType("text/plain").putExtra(Intent.EXTRA_TEXT, text.takeLast(90_000)), "Gửi nhật ký"))
            }.at(0, weight = 1f, left = 5)).at(top = 12),
            card(words(newest(p, 1500), 13.5f, Look.SOFT).apply { setTextIsSelectable(true) }).at(top = 12))
    }

    /** Các dòng nhật ký, mới nhất nằm trên. */
    private fun newest(p: Past, most: Int) = p.lines.let { all ->
        all.takeLast(most).asReversed().joinToString("\n") + if (all.size > most) "\n… còn ${all.size - most} dòng cũ hơn" else ""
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
        latest = Run.past(this).find { it.tool == t.name }?.file
        val end = card(words("Kết quả lần chạy gần nhất", 13.5f, Look.SOFT), words("", 16f).also { result = it }.at(top = 4))
        val views = mutableListOf<View>(title(t.name), words(t.hint, 15f, Look.SOFT).at(top = 10))
        if (box.childCount > 0) views += box.at(top = 16)
        views += main.at(top = 16)
        views += words("Máy hỏi quay màn hình thì bấm Bắt đầu ngay, tool mới chạy nhanh. Hình chỉ để tool nhìn, không gửi đi đâu.", 13.5f, Look.SOFT).at(top = 8)
        views += end.at(top = 14)
        newer()?.let { views += it.at(top = 14) }
        views += row(words("Nhật ký", 16f, Look.TEXT, true).at(0, weight = 1f), link("Các lần trước") { side = LOGS; draw() }.at(-2)).at(top = 10)
        views += card(out).at(top = 2)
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

    /** Hỏi quyền quay màn hình rồi mới chạy: có quay thì tool nhìn nhanh như trên máy tính. */
    private fun go(@Suppress("UNUSED_PARAMETER") t: Tool) = @Suppress("DEPRECATION") startActivityForResult(Eye.ask(this), FILM)

    @Deprecated("Android cũ gọi hàm này")
    override fun onActivityResult(what: Int, result: Int, data: Intent?) {
        val t = tool
        if (what != FILM || t == null) return
        if (result == RESULT_OK && data != null) { if (Run.begin(this, t.name, saved.values(t))) Eye.open(this, data); return refresh() }
        val fish = t.name == "Câu cá"
        dialog("Chưa cho quay màn hình", if (fish) "Không quay thì tool không canh kịp cá." else "Không quay thì tool nhìn màn hình rất chậm, vào tổng tiến công dễ trễ.")
            .setPositiveButton("Cho quay") { _, _ -> go(t) }.setNegativeButton("Thôi", null)
            .apply { if (!fish) setNeutralButton("Cứ chạy chậm") { _, _ -> Run.begin(this@MainActivity, t.name, saved.values(t)); refresh() } }.show()
    }

    override fun onNewIntent(intent: Intent) { super.onNewIntent(intent); wish(intent) }

    /** Mở từ thanh nổi trên game: vào thẳng trang của tool đó rồi chạy, hay vào nhật ký của lần vừa xong. */
    private fun wish(intent: Intent) {
        Run.opened = true
        intent.getStringExtra("xem")?.let { side = it; asking = false; return draw() }
        val t = Tools.all(this).find { it.name == intent.getStringExtra("run") } ?: return
        tool = t; asking = false; side = null
        draw()
        if (Run.tool == null) press(t)
    }

    /** Nhật ký và nút Bắt đầu/Dừng thay đổi theo tool đang chạy. */
    private fun refresh() {
        room.removeCallbacks(watch)
        val t = tool
        if (t != null && !asking && side == null) {
            val on = Run.tool != null
            val label = if (Run.tool == t.name) "Dừng" else if (on) "Dừng ${Run.tool}" else "Bắt đầu"
            if (start?.text != label) start?.apply {
                text = label
                setTextColor(if (on) Color.WHITE else Look.DARK)
                background = press(shape(if (on) Look.RED else Look.YELLOW, dp(12).toFloat()), dp(12).toFloat())
            }
            val mine = Run.tool == t.name
            val file = if (mine) Run.log else latest
            if (mine) latest = file else if (Run.log == latest) Run.unread = false   // đang xem kết quả ở đây rồi
            val state = "$file ${file?.length()} $mine"
            if (state != shown) {   // nhật ký có thêm dòng mới vẽ lại
                shown = state
                val past = file?.let(::Past)
                log?.text = past?.let { newest(it, 300) } ?: "Chưa chạy lần nào."
                val end = if (mine) null else past?.let { it.result ?: "Máy tắt app giữa chừng nên không có kết quả." }
                result?.text = end
                (result?.parent as? View)?.visibility = if (end == null) View.GONE else View.VISIBLE
            }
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
