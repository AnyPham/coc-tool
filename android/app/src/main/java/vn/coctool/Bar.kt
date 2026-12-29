package vn.coctool

import android.content.Intent
import android.graphics.Color
import android.graphics.PixelFormat
import android.graphics.Rect
import android.os.Handler
import android.os.Looper
import android.text.TextUtils
import android.view.Gravity
import android.view.View
import android.view.WindowManager
import android.view.WindowManager.LayoutParams
import android.widget.LinearLayout

/** Thanh nhỏ nổi trên game: nút chạy/dừng và lời báo mới nhất, nằm ngang hàng tai thỏ, chỗ game chừa trống. Tool dừng thì hiện thêm bảng kết quả giữa game. */
class Bar(private val home: Hands) {
    private val main = Handler(Looper.getMainLooper())
    private val windows = home.getSystemService(WindowManager::class.java)
    private val cutout = home.cutout
    private val wide = minOf(home.resources.displayMetrics.widthPixels, home.resources.displayMetrics.heightPixels)
    private val tall = (cutout?.safeInsetTop ?: 0).coerceIn(home.dp(26), home.dp(38))
    @Volatile var place = Rect(); private set   // đang che chỗ nào của màn hình
    private var shown = false
    private var end: View? = null   // bảng kết quả đang hiện

    private val button = home.words("", 13f, Color.WHITE, true).apply {
        gravity = Gravity.CENTER; setPadding(0, 0, 0, 0)
        setOnClickListener { if (Run.tool != null) Run.stop() else Run.again(home) }
    }
    private val text = home.words("", 8.5f).apply {
        maxLines = 2; ellipsize = TextUtils.TruncateAt.END; setPadding(home.dp(6), 0, home.dp(8), 0); setLineSpacing(0f, 1f)
        setOnClickListener { home.startActivity(app()) }
    }
    private val view = home.row(button, text).apply {
        background = shape(Color.parseColor("#CC12291F"), tall / 2f)
        addOnLayoutChangeListener { v, _, _, _, _, _, _, _, _ ->
            val (x, y) = IntArray(2).also(v::getLocationOnScreen)
            place = if (shown) Rect(x, y, x + v.width, y + v.height) else Rect()
        }
    }
    private val at = LayoutParams(LayoutParams.WRAP_CONTENT, tall, LayoutParams.TYPE_ACCESSIBILITY_OVERLAY,
        LayoutParams.FLAG_NOT_FOCUSABLE or LayoutParams.FLAG_LAYOUT_IN_SCREEN or LayoutParams.FLAG_LAYOUT_NO_LIMITS, PixelFormat.TRANSLUCENT).apply {
        gravity = Gravity.TOP or Gravity.START
        layoutInDisplayCutoutMode = LayoutParams.LAYOUT_IN_DISPLAY_CUTOUT_MODE_ALWAYS
        fitInsetsTypes = 0
        // Lỗ camera nằm bên trái thì dịch qua phải nó.
        x = maxOf(home.dp(10), cutout?.boundingRects?.filter { it.top < tall && it.left < wide / 3 }?.maxOfOrNull { it.right + home.dp(4) } ?: 0)
        y = (((cutout?.safeInsetTop ?: 0) - tall) / 2).coerceAtLeast(0)
    }

    init {
        button.layoutParams = LinearLayout.LayoutParams(tall, tall)
        // Máy không có tai thỏ thì chỉ hiện nút cho khỏi che game.
        text.maxWidth = if ((cutout?.safeInsetTop ?: 0) < home.dp(20)) 0 else wide / 3 - tall - home.dp(12)
        if (text.maxWidth <= 0) text.visibility = View.GONE
    }

    fun refresh() = main.post {
        val run = Run.tool
        val on = Hands.now != null && (run != null || home.seen == GAME)
        button.text = if (run != null) "■" else "▶"
        button.contentDescription = if (run != null) "Dừng tool" else "Chạy tool"
        button.setTextColor(if (run != null) Color.WHITE else Look.DARK)
        button.background = shape(if (run != null) Look.RED else Look.YELLOW, tall / 2f)
        text.text = if (run != null) Run.last else Run.result.ifEmpty { Run.wish(home) }
        val awake = if (run != null) at.flags or LayoutParams.FLAG_KEEP_SCREEN_ON else at.flags and LayoutParams.FLAG_KEEP_SCREEN_ON.inv()
        if (on && !shown) { at.flags = awake; shown = show(view, at) }
        else if (!on && shown) { shown = false; place = Rect(); windows.removeView(view) }
        else if (on && awake != at.flags) { at.flags = awake; windows.updateViewLayout(view, at) }
        val told = on && run == null && Run.unread
        if (told && end == null) end = result().takeIf { show(it, middle) }
        else if (!told) end = end?.let { windows.removeView(it); null }
    }.let { }

    /** Android vừa ngắt rồi nối lại dịch vụ thì có lúc nó không cho hiện gì: lần sau thử lại, đừng để sập cả app. */
    private fun show(v: View, how: LayoutParams) = runCatching { windows.addView(v, how) }.isSuccess

    /** Tool vừa dừng: chốt kết quả ngay trên game, để đó tới khi người dùng xem. */
    private fun result() = home.card(
        home.words("${Run.wish(home)} đã dừng", 16f, Look.YELLOW, true),
        home.words(Run.result, 15f).at(top = 6),
        home.row(home.button("Xem nhật ký", Look.LINE, Look.TEXT, 44) { read(); Run.log?.let { home.startActivity(app().putExtra("xem", it.path)) } }.at(0, weight = 1f, right = 5),
            home.button("Đóng", tall = 44) { read() }.at(0, weight = 1f, left = 5)).at(top = 12), line = Look.YELLOW)

    private fun read() { Run.unread = false; refresh() }
    private fun app() = Intent(home, MainActivity::class.java).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)
    private val middle = LayoutParams((wide * 0.86f).toInt(), LayoutParams.WRAP_CONTENT, LayoutParams.TYPE_ACCESSIBILITY_OVERLAY,
        LayoutParams.FLAG_NOT_FOCUSABLE, PixelFormat.TRANSLUCENT)

    fun remove() = main.post {
        if (shown) { shown = false; place = Rect(); windows.removeView(view) }
        end = end?.let { windows.removeView(it); null }
    }.let { }
}
