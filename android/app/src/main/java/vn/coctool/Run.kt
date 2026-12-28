package vn.coctool

import android.app.Activity
import android.content.Context
import android.content.Intent
import android.util.Log
import android.widget.Toast
import java.text.SimpleDateFormat
import java.util.Date
import java.util.Locale
import kotlin.concurrent.thread

/** Tool đang chạy và nhật ký của từng tool. */
object Run {
    @Volatile var tool: String? = null; private set
    @Volatile var last = ""; private set      // lời báo mới nhất
    @Volatile private var stopping = false
    @Volatile private var turn = 0            // lần chạy thứ mấy
    private val logs = HashMap<String, StringBuilder>()

    @Synchronized fun lines(name: String) = logs[name]?.toString()?.trimEnd().orEmpty()

    @Synchronized fun say(line: String) {
        val all = logs.getOrPut(tool ?: return) { StringBuilder() }
        last = line.trim()
        Log.i("coc-tool", line)
        all.insert(0, SimpleDateFormat("HH:mm ", Locale.US).format(Date()) + line + "\n")
        if (all.length > 20000) all.setLength(20000)
    }

    /** Tool mà nút trên thanh nổi sẽ chạy: tool chạy gần đây nhất. */
    fun wish(c: Context) = Saved(c).recent.ifEmpty { "Chọn tool" }

    /** Bấm nút trên thanh nổi. Câu cá phải hỏi quyền quay màn hình nên phải qua app. */
    fun again(c: Context) {
        val t = Tools.all(c).find { it.name == wish(c) }
        if (t == null || t.name == "Câu cá")
            return c.startActivity(Intent(c, MainActivity::class.java).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK).putExtra("run", t?.name))
        begin(c, t.name, Saved(c).values(t))
    }

    fun begin(c: Context, name: String, values: String) {
        val hands = Hands.now
        if (tool != null) return
        if (hands == null) return Toast.makeText(c, "Máy chưa bật được dịch vụ. Vào Trợ năng tắt COC Tool rồi bật lại.", Toast.LENGTH_LONG).show()
        if (c.packageManager.getLaunchIntentForPackage(GAME) == null)
            return Toast.makeText(c, "Máy này chưa cài game Chiến Thú Hỗn Chiến.", Toast.LENGTH_LONG).show()
        Saved(c).recent = name
        turn++
        tool = name
        synchronized(this) { logs.remove(name) }
        hands.say("Đang mở game…")
        if (c is Activity) hands.open(GAME)   // bấm từ trang của app: đưa game lên trước ngay, kẻo tool tưởng bạn đang dùng app khác
        thread(name = "tool") {
            try {
                Brain.phone(hands).callAttr("run", hands, name, values)
            } catch (e: Throwable) {
                hands.say("Lỗi: ${e.message}")
            }
            tool = null
            Eye.close(hands)
            hands.refresh()
        }
    }

    /** Nhắc tới khi tool dừng hẳn, vì có khi nó còn đang nạp nên chưa nghe được. */
    fun stop() {
        val hands = Hands.now ?: return
        if (tool == null || stopping) return
        val mine = turn   // chạy lại ngay thì đừng dừng nhầm lần chạy mới
        stopping = true
        last = "Đang dừng…"
        hands.refresh()
        thread {
            while (tool != null && turn == mine) { Brain.phone(hands).callAttr("stop"); Thread.sleep(300) }
            stopping = false
        }
    }
}
