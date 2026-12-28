package vn.coctool

import android.app.Activity
import android.content.Intent
import android.net.Uri
import java.net.URL
import kotlin.concurrent.thread

/** Mỗi lần mở app thì ngó xem trên trang tải có bản mới hơn không. Tệp ban.txt do android/dua-len.sh ghi. */
object Update {
    @Volatile var ready = false; private set
    private var looked = false

    fun look(a: Activity, then: () -> Unit) {
        if (looked) return
        looked = true
        thread {
            runCatching { ready = URL("https://raw.githubusercontent.com/AnyPham/coc-tool/apk/ban.txt").readText().trim().toInt() > BuildConfig.VERSION_CODE }
                .onFailure { looked = false }   // không có mạng thì lần mở sau xem lại
            if (ready) a.runOnUiThread(then)
        }
    }

    fun open(a: Activity) =
        a.startActivity(Intent(Intent.ACTION_VIEW, Uri.parse("https://github.com/AnyPham/coc-tool/releases/latest/download/coc-tool.apk")))
}
