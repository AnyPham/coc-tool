package vn.coctool

import android.app.Activity
import android.content.Context
import android.content.Intent
import android.os.Build
import android.os.Handler
import android.os.Looper
import android.os.Process
import android.util.Log
import android.widget.Toast
import java.io.File
import java.text.SimpleDateFormat
import java.util.Date
import java.util.Locale
import kotlin.concurrent.thread

/** Nhật ký của một lần chạy, tên tệp là lúc bắt đầu. Dòng đầu là tên tool, mỗi dòng sau là giờ và lời báo, dòng mở đầu bằng "= " là kết quả. */
class Past(val file: File) {
    private val all by lazy { runCatching { file.readLines() }.getOrDefault(listOf()) }
    val tool get() = all.firstOrNull().orEmpty()
    val result get() = all.lastOrNull { it.startsWith("= ") }?.drop(2)
    val lines get() = all.drop(1).filter { !it.startsWith("= ") }
    val begin: Date get() = runCatching { FORM.parse(file.nameWithoutExtension) }.getOrNull() ?: Date(file.lastModified())
    val title get() = SimpleDateFormat("HH:mm dd/MM", Locale.US).format(begin)

    /** Chạy trong bao lâu, tính tới dòng cuối cùng. */
    val long get() = ((file.lastModified() - begin.time) / 60_000).let { if (it < 1) "chưa tới 1 phút" else if (it < 60) "$it phút" else "${it / 60} giờ ${it % 60} phút" }

    companion object { val FORM get() = SimpleDateFormat("yyyyMMdd-HHmmss", Locale.US) }
}

/** Tool đang chạy, và nhật ký của từng lần chạy: giữ lại các lần gần nhất để xem lỗi xảy ra lúc nào. */
object Run {
    @Volatile var tool: String? = null; private set
    @Volatile var last = ""; private set      // lời báo mới nhất
    @Volatile var result = ""; private set    // kết quả của lần vừa xong
    @Volatile var unread = false              // kết quả đó người dùng chưa xem
    @Volatile var log: File? = null; private set   // nhật ký của lần này
    @Volatile private var stopping = false
    @Volatile private var turn = 0            // lần chạy thứ mấy
    private const val KEEP = 60

    private fun folder(c: Context) = File(c.filesDir, "lich-su").apply { mkdirs() }

    /** Các lần đã chạy, mới nhất đứng đầu. */
    fun past(c: Context) = folder(c).listFiles().orEmpty().sortedByDescending { it.name }.map(::Past)

    private fun write(line: String) = synchronized(this) {
        runCatching { log?.appendText(line.replace('\n', ' ') + "\n") }.onFailure { Log.i("coc-tool", "không ghi được nhật ký: $it") }   // hết chỗ trống thì vẫn chạy tiếp
    }

    fun say(line: String) {
        if (tool == null) return
        last = line.trim()
        Log.i("coc-tool", line)
        write(SimpleDateFormat("HH:mm ", Locale.US).format(Date()) + line)
    }

    /** Chốt kết quả của cả lần chạy. */
    fun done(text: String) {
        result = text
        unread = true
        write("= $text")
    }

    /** Tool mà nút trên thanh nổi sẽ chạy: tool chạy gần đây nhất. */
    fun wish(c: Context) = Saved(c).recent.ifEmpty { "Chọn tool" }

    /** Ghi giờ lên tệp nhật ký, nửa phút một lần: máy có tắt app thì còn biết tắt lúc nào. */
    fun beat() {
        val now = System.currentTimeMillis()
        if (tool != null && now - beaten > 30_000) { beaten = now; log?.setLastModified(now) }
    }
    private var beaten = 0L

    /**
     * Lần chạy vừa bị máy tắt giữa chừng: thiếu RAM là Android tắt app, rồi tự bật lại dịch vụ Trợ năng. Có thì tool tự chạy tiếp.
     * Chạy chưa được 2 phút đã bị tắt thì thôi, kẻo cứ chạy lại rồi lại bị tắt mãi. Câu cá thì phải có quyền quay màn hình, mà không có ai để hỏi.
     */
    fun broken(c: Context) = past(c).firstOrNull()?.takeIf {
        tool == null && it.result == null && it.tool != "Câu cá" && it.file.lastModified() - it.begin.time > 120_000 && fresh(it)
    }
    private fun fresh(p: Past) = System.currentTimeMillis() - p.file.lastModified() < 600_000

    fun again(hands: Hands, p: Past) {
        val t = Tools.all(hands).find { it.name == p.tool } ?: return
        if (tool == null && fresh(p)) begin(hands, t.name, Saved(hands).values(t), "Máy vừa tắt app giữa chừng, tool tự chạy tiếp nhưng nhìn chậm hơn. Muốn nhanh như cũ thì bấm Dừng rồi Bắt đầu.")
    }

    /** Bấm nút trên thanh nổi: qua app để hỏi quyền quay màn hình. Máy không cho mở app từ đây (Xiaomi chưa bật quyền) thì cứ chạy, nhìn chậm hơn. */
    fun again(c: Context) {
        val t = Tools.all(c).find { it.name == wish(c) }
        opened = false
        c.startActivity(Intent(c, MainActivity::class.java).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK).putExtra("run", t?.name))
        if (t != null && t.name != "Câu cá") Handler(Looper.getMainLooper()).postDelayed({
            if (!opened) begin(c, t.name, Saved(c).values(t), "Máy không cho mở COC Tool từ nút này nên tool nhìn chậm. Muốn nhanh thì mở COC Tool rồi bấm Bắt đầu.")
        }, 2000)
    }
    @Volatile var opened = false   // app vừa mở lên được

    /** Chạy tool, trả về true nếu chạy được. */
    fun begin(c: Context, name: String, values: String, why: String? = null): Boolean {
        val hands = Hands.now
        if (tool != null) return false
        val no = if (Patch.doing != null) "Đang cập nhật, chờ vài giây rồi bấm lại."
            else if (hands == null) "Máy chưa bật được dịch vụ. Vào Trợ năng tắt COC Tool rồi bật lại."
            else if (c.packageManager.getLaunchIntentForPackage(GAME) == null) "Máy này chưa cài game Chiến Thú Hỗn Chiến." else null
        if (no != null || hands == null) { Toast.makeText(c, no, Toast.LENGTH_LONG).show(); return false }
        Saved(c).recent = name
        turn++
        past(c).drop(KEEP - 1).forEach { it.file.delete() }
        log = File(folder(c), "${Past.FORM.format(Date())}.txt").apply { writeText("$name\n") }
        result = ""
        unread = false
        tool = name
        why?.let(hands::say)
        hands.say("Bản ${Brain.version(c)}, ${Build.MANUFACTURER} ${Build.MODEL}, Android ${Build.VERSION.RELEASE}. Đang mở game…")
        if (c is Activity) hands.open(GAME)   // bấm từ trang của app: đưa game lên trước ngay, kẻo tool tưởng bạn đang dùng app khác
        Patch.look(c) { if (it == null) hands.say("Có bản ${Patch.new?.number} mới hơn. Mở COC Tool, bấm Cập nhật.") }
        thread(name = "tool") {
            Process.setThreadPriority(Process.THREAD_PRIORITY_DISPLAY)   // game đang chiếm hết máy thì tool vẫn đọc kịp
            try {
                Brain.phone(hands).callAttr("run", hands, name, values)
            } catch (e: Throwable) {
                hands.say("Lỗi: ${e.message}")
            }
            if (result.isEmpty()) done(if (last.startsWith("Lỗi")) last else "Đã dừng.")
            tool = null
            Eye.close(hands)
            hands.refresh()
        }
        return true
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
