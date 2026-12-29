package vn.coctool

import android.app.Activity
import android.content.Context
import android.content.Intent
import android.content.pm.PackageManager
import android.net.Uri
import android.os.SystemClock
import android.util.Base64
import android.util.Log
import org.json.JSONArray
import org.json.JSONObject
import java.io.File
import java.net.HttpURLConnection
import java.net.URL
import java.security.MessageDigest
import java.security.Signature
import java.security.cert.CertificateFactory
import kotlin.concurrent.thread

/** Một bản của tool: số, ngày, cần app từ bản nào trở lên, có gì mới. Danh sách nằm ở coc/cac-ban.json, bản mới nhất đứng đầu. */
class Version(val number: Int, val date: String, val app: Int, val items: List<String>) {
    companion object {
        fun all(list: JSONArray) = (0 until list.length()).map { list.getJSONObject(it) }.map { v ->
            Version(v.getInt("so"), v.getString("ngay"), v.getInt("app"), v.getJSONArray("moi").let { m -> (0 until m.length()).map(m::getString) })
        }
    }
}

/**
 * Bản vá: tool có bản mới thì chỉ tải những tệp vừa đổi của phần Python về, khỏi tải và cài lại app.
 * android/va.py ghi va.json lên nhánh va của GitHub: dòng đầu là chữ ký bằng khóa của app, sau đó là số bản, có gì mới, mã SHA-256 của từng tệp.
 */
object Patch {
    /** Bản mới hơn bản đang dùng. items gom mọi điều mới kể từ bản đang dùng. */
    class New(val number: Int, val date: String, val items: List<String>, val big: Boolean, val plan: JSONObject)

    @Volatile var new: New? = null; private set
    @Volatile var doing: String? = null; private set   // đang tải tới đâu
    private var looked = 0L

    /**
     * Lấy một tệp trên GitHub: at là nhánh hay lần ghi nào. Có nhà mạng chặn tên miền raw thì lấy qua cổng API, cổng đó mỗi giờ chỉ cho 60 lượt.
     * Vừa đưa bản mới lên thì raw còn trả tệp cũ chừng 5 phút, cổng API thì 1 phút: đang cần ngay thì hỏi cổng API trước.
     */
    private fun get(at: String, name: String, quick: Boolean = false): ByteArray {
        val ways = listOf("${BuildConfig.VA}$at/$name", "https://api.github.com/repos/AnyPham/coc-tool/contents/$name?ref=$at")
        val (first, second) = if (BuildConfig.VA.startsWith("http:")) listOf(ways[0], ways[0]) else if (quick) ways.reversed() else ways
        return runCatching { fetch(first) }.getOrElse { fetch(second) }
    }

    private fun fetch(url: String): ByteArray = (URL(url).openConnection() as HttpURLConnection).run {
        connectTimeout = 10_000; readTimeout = 20_000; useCaches = false
        setRequestProperty("Accept", "application/vnd.github.raw+json")
        try {
            check(responseCode == 200) { "máy chủ trả lời $responseCode" }
            inputStream.use { it.readBytes() }
        } finally { disconnect() }
    }

    private fun hash(data: ByteArray) = MessageDigest.getInstance("SHA-256").digest(data).joinToString("") { "%02x".format(it) }

    /** Tệp này do chính người làm app ký: đúng khóa đã ký app đang cài. */
    private fun signed(c: Context, body: ByteArray, sign: ByteArray): Boolean {
        val mine = c.packageManager.getPackageInfo(c.packageName, PackageManager.GET_SIGNING_CERTIFICATES).signingInfo!!.apkContentsSigners[0]
        val key = CertificateFactory.getInstance("X.509").generateCertificate(mine.toByteArray().inputStream()).publicKey
        return Signature.getInstance("SHA256withRSA").run { initVerify(key); update(body); verify(sign) }
    }

    /** Hỏi xem có bản mới không, một phút hỏi nhiều nhất một lần, trừ khi người dùng bấm nút hỏi (quick). then nhận null là có bản mới, không thì nhận lời báo. */
    fun look(c: Context, quick: Boolean = false, then: (String?) -> Unit) {
        val now = SystemClock.elapsedRealtime()
        if (doing != null || !quick && looked > 0 && now - looked < 60_000) return
        looked = now
        thread {
            runCatching {
                val text = get("va", "va.json", quick)
                val cut = text.indexOf('\n'.code.toByte())
                val body = text.copyOfRange(cut + 1, text.size)
                check(signed(c, body, Base64.decode(text.copyOf(cut), Base64.DEFAULT))) { "sai chữ ký" }
                val plan = JSONObject(String(body))
                val here = Brain.version(c)
                val all = Version.all(plan.getJSONArray("cac-ban")).filter { it.number > here }
                new = all.firstOrNull()?.let { New(it.number, it.date, all.flatMap(Version::items), it.app > BuildConfig.VERSION_CODE, plan) }
                then(if (new != null) null else "Bạn đang dùng bản mới nhất.")
            }.onFailure {
                Log.i("coc-tool", "chưa xem được có bản mới không: $it")
                then("Không hỏi được, xem lại mạng rồi thử lại.")
            }
        }
    }

    /** Tải rồi thay luôn. then nhận lý do nếu hỏng, null là xong. */
    fun install(c: Context, then: (String?) -> Unit) {
        val new = new ?: return
        if (doing != null) return
        doing = "Đang chuẩn bị…"
        thread {
            val why = runCatching {
                repeat(150) { if (Run.tool != null) Thread.sleep(200) }
                check(Run.tool == null) { "tool còn đang chạy, bấm Dừng rồi thử lại" }
                load(c, new)
            }.exceptionOrNull()
            Log.i("coc-tool", "bản vá ${new.number}: ${why ?: "xong"}")
            doing = null
            if (why == null) this.new = null
            then(why?.let { if (it is java.io.IOException) "Không tải được, xem lại mạng rồi bấm Cập nhật lần nữa." else "Lý do: ${it.message}. Lát nữa bạn thử lại." })
        }
    }

    private fun load(c: Context, new: New) {
        val home = Brain.unpack(c)
        val box = File(c.filesDir, "va").apply { deleteRecursively(); mkdirs() }
        val files = new.plan.getJSONObject("tep")
        val need = files.keys().asSequence().filter { name ->
            val file = File(home, name)
            check(!name.startsWith("/") && ".." !in name) { "tên tệp lạ $name" }
            !file.exists() || file.name !in Brain.OWN && hash(file.readBytes()) != files.getString(name)
        }.toList()
        need.forEachIndexed { i, name ->
            doing = "Đang tải ${i + 1}/${need.size}…"
            val data = get(new.plan.getString("ma"), name)
            check(hash(data) == files.getString(name)) { "tệp $name tải về bị hỏng" }
            File(box, name).apply { parentFile!!.mkdirs() }.writeBytes(data)
        }
        File(box, "tools.json").writeText(new.plan.getJSONArray("tool").toString())
        File(box, "cac-ban.json").writeText(new.plan.getJSONArray("cac-ban").toString())
        File(box, "bo.txt").writeText(File(home, "coc").listFiles().orEmpty().filter { it.name.endsWith(".py") && !files.has("coc/${it.name}") }.joinToString("\n") { it.name })
        File(box, "ban.txt").writeText("${new.number} ${new.plan.getString("ma")}")   // ghi sau cùng: có tệp này là đã tải đủ
        doing = "Đang thay…"
        finish(c)
        Brain.forget()
        Tools.forget()
    }

    /** Đưa bản vá đã tải đủ vào chỗ của tool. Bị tắt giữa chừng thì lần mở app sau làm nốt. */
    fun finish(c: Context) {
        val home = Brain.folder(c)
        val box = File(c.filesDir, "va")
        val mark = Brain.mark(box)
        if (Brain.number(mark) > Brain.number(Brain.mark(home))) {
            File(box, "bo.txt").let { if (it.exists()) it.readLines().filter(String::isNotEmpty).forEach { name -> File(home, "coc/$name").delete() } }
            box.walk().filter { it.isFile && it.name !in listOf("ban.txt", "bo.txt") }.forEach { it.copyTo(File(home, it.relativeTo(box).path), overwrite = true) }
            File(home, "ban.txt").writeText(mark)
        }
        box.deleteRecursively()
    }

    fun open(a: Activity) =
        a.startActivity(Intent(Intent.ACTION_VIEW, Uri.parse("https://github.com/AnyPham/coc-tool/releases/latest/download/coc-tool.apk")))
}
