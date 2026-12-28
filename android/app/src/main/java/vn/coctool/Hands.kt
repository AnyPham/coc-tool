package vn.coctool

import android.accessibilityservice.AccessibilityService
import android.accessibilityservice.GestureDescription
import android.content.Intent
import android.graphics.Bitmap
import android.graphics.Path
import android.graphics.Rect
import android.hardware.display.DisplayManager
import android.media.AudioManager
import android.os.Build
import android.os.SystemClock
import android.util.Log
import android.view.Display
import android.view.accessibility.AccessibilityEvent
import java.nio.ByteBuffer
import java.util.concurrent.CountDownLatch
import java.util.concurrent.Executors
import java.util.concurrent.TimeUnit

const val GAME = BuildConfig.GAME

/** Một ảnh màn hình RGBA, mỗi hàng dài stride byte. */
class Shot(@JvmField val data: ByteArray, @JvmField val wide: Int, @JvmField val tall: Int, @JvmField val stride: Int) {
    fun black(r: Rect) {
        for (y in r.top.coerceAtLeast(0) until r.bottom.coerceAtMost(tall))
            data.fill(0, y * stride + 4 * r.left.coerceIn(0, wide), y * stride + 4 * r.right.coerceIn(0, wide))
    }
}

/** Mấy nét đang vẽ lên màn hình. */
class Touch {
    private val done = CountDownLatch(1)
    @Volatile private var good = false
    fun end(ok: Boolean) { good = ok; done.countDown() }
    fun over() = done.count == 0L
    fun rest(ms: Long) = done.await(ms, TimeUnit.MILLISECONDS) && good
}

/** Mấy app của máy chỉ hiện ra để hỏi quyền, hỏi đăng nhập: có khi bảng hỏi chiếm cả màn hình nên phải nhận bằng tên. */
private val ASKING = setOf("com.google.android.gms", "com.android.permissioncontroller", "com.google.android.permissioncontroller", "com.lbe.security.miui")

/** Dịch vụ Trợ năng: mắt và tay của tool. Phần chơi nằm ở coc/phone.py, nó gọi các hàm dưới đây. */
class Hands : AccessibilityService() {
    companion object { @Volatile var now: Hands? = null }

    private lateinit var bar: Bar
    @Volatile var seen: String? = null; private set   // app ở trước màn hình lần xem gần nhất
    private val watcher = Executors.newSingleThreadScheduledExecutor()
    private var last = 0L                 // lần chụp gần nhất
    private var shut = false              // vừa tắt game, lần mở tới phải mở lại từ đầu

    override fun onServiceConnected() { bar = Bar(this); now = this; bar.refresh() }

    override fun onUnbind(intent: Intent?): Boolean {
        now = null
        Run.stop()
        watcher.shutdownNow()
        bar.remove()
        return super.onUnbind(intent)
    }

    override fun onInterrupt() {}

    /** Vừa đổi cửa sổ. Hỏi app nào ở trước có khi phải chờ app đó trả lời, nên hỏi ở luồng riêng. */
    override fun onAccessibilityEvent(event: AccessibilityEvent) {
        for (wait in listOf(0L, 700L)) watcher.schedule({ runCatching { front(); bar.refresh() } }, wait, TimeUnit.MILLISECONDS)
    }

    // ---- mắt ----
    /** live: lấy từ luồng quay màn hình cho nhanh, có khi câu cá. Không chụp được thì trả về null. */
    fun shot(live: Boolean): Shot? {
        val s = (if (live) Eye.frame() else null) ?: capture() ?: return null
        s.black(bar.place)   // thanh nổi của app không phải hình trong game
        return s
    }

    private fun capture(): Shot? {
        val gap = if (Build.VERSION.SDK_INT > 30) 340 else 1010   // Android chỉ cho chụp cách nhau chừng này
        repeat(5) {
            val early = last + gap - SystemClock.uptimeMillis()
            if (early > 0) Thread.sleep(early)
            last = SystemClock.uptimeMillis()
            val got = arrayOfNulls<Shot>(1)
            val done = CountDownLatch(1)
            takeScreenshot(Display.DEFAULT_DISPLAY, { it.run() }, object : TakeScreenshotCallback {
                override fun onSuccess(result: ScreenshotResult) {
                    runCatching {   // hết bộ nhớ thì chụp lại, đừng để sập cả app
                        result.hardwareBuffer.use { buffer ->
                            val b = Bitmap.wrapHardwareBuffer(buffer, result.colorSpace)?.copy(Bitmap.Config.ARGB_8888, false) ?: return@use
                            val data = ByteArray(b.byteCount)
                            b.copyPixelsToBuffer(ByteBuffer.wrap(data))
                            got[0] = Shot(data, b.width, b.height, b.rowBytes)
                            b.recycle()
                        }
                    }
                    done.countDown()
                }

                override fun onFailure(code: Int) { Log.i("coc-tool", "chụp hỏng, mã $code"); done.countDown() }
            })
            if (!done.await(4, TimeUnit.SECONDS)) Log.i("coc-tool", "chụp mà Android không trả lời")
            val shot = got[0]
            got[0] = null   // Android giữ lời gọi lại này rất lâu: để ảnh nằm trong đó thì vài chục ảnh là hết bộ nhớ
            if (shot != null) return shot
        }
        return null
    }

    /** Phần mép trên màn hình bị tai thỏ hay lỗ camera chiếm. */
    fun notch() = cutout?.safeInsetTop ?: 0
    val cutout get() = getSystemService(DisplayManager::class.java).getDisplay(Display.DEFAULT_DISPLAY).cutout

    // ---- tay ----
    /** Các nét, viết liền nhau: số nét, rồi mỗi nét là lúc bắt đầu, dài bao lâu, mấy điểm, x, y, x, y... */
    fun touch(flat: IntArray): Touch {
        val all = GestureDescription.Builder()
        var i = 1
        repeat(flat[0]) {
            val path = Path().apply { moveTo(flat[i + 3].toFloat(), flat[i + 4].toFloat()) }
            for (n in 1 until flat[i + 2]) path.lineTo(flat[i + 3 + 2 * n].toFloat(), flat[i + 4 + 2 * n].toFloat())
            all.addStroke(GestureDescription.StrokeDescription(path, flat[i].toLong(), flat[i + 1].toLong()))
            i += 3 + 2 * flat[i + 2]
        }
        val touch = Touch()
        val sent = dispatchGesture(all.build(), object : GestureResultCallback() {
            override fun onCompleted(g: GestureDescription?) = touch.end(true)
            override fun onCancelled(g: GestureDescription?) { Log.i("coc-tool", "nét vẽ bị hủy"); touch.end(false) }
        }, null)
        if (!sent) touch.end(false)
        return touch
    }

    // ---- app ----
    /** App đang ở trước màn hình. Kéo thanh thông báo xuống hay khóa màn hình thì là com.android.systemui. */
    fun front(): String? {
        windows.firstOrNull { it.isFocused }?.root?.packageName?.let { seen = it.toString() }
        return seen
    }

    /** Màn hình chính của máy. */
    private val home by lazy {
        packageManager.resolveActivity(Intent(Intent.ACTION_MAIN).addCategory(Intent.CATEGORY_HOME), 0)?.activityInfo?.packageName
    }

    /** Cửa sổ đang mở chỉ là một bảng nhỏ, không phải cả một app. */
    private fun small(): Boolean {
        val r = Rect().also { box -> (windows.firstOrNull { it.isFocused } ?: return false).getBoundsInScreen(box) }
        return resources.displayMetrics.let { r.height() < 0.8 * it.heightPixels || r.width() < 0.8 * it.widthPixels }
    }

    /** null là đang ở game, "home" là màn hình chính của máy, "bang" là có bảng hay bong bóng chat đè lên game, "app" là app khác hay màn hình khóa. */
    fun elsewhere(): String? {
        fun place(name: String?) = when {
            name == null || name == GAME || name == "android" -> null
            name == home || "launcher" in name -> "home"
            name in ASKING || small() -> "bang"
            else -> "app"
        }
        return place(seen)?.let { place(front()) }   // seen có sẵn, khỏi hỏi Android mỗi lần chụp
    }

    fun open(name: String) {
        val go = packageManager.getLaunchIntentForPackage(name) ?: return say("Máy này chưa cài game.")
        if (Build.VERSION.SDK_INT > 30) performGlobalAction(GLOBAL_ACTION_DISMISS_NOTIFICATION_SHADE)
        startActivity(go.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK or if (shut) Intent.FLAG_ACTIVITY_CLEAR_TASK else 0))
        shut = false
    }

    /** Android không cho app này tắt app khác: về màn hình chính, lần mở tới thì bắt game chạy lại từ đầu. */
    fun close(@Suppress("UNUSED_PARAMETER") name: String) { performGlobalAction(GLOBAL_ACTION_HOME); shut = true }

    fun calling() = getSystemService(AudioManager::class.java).mode in
        listOf(AudioManager.MODE_RINGTONE, AudioManager.MODE_IN_CALL, AudioManager.MODE_IN_COMMUNICATION)

    fun say(line: String) { Run.say(line); refresh() }
    fun refresh() = bar.refresh()

    // ---- đọc chữ ----
    fun think(name: String, data: ByteArray, shape: LongArray) = Brain.think(this, name, data, shape)
    fun letters() = Brain.letters(this)
}
