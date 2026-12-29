package vn.coctool

import ai.onnxruntime.OnnxTensor
import ai.onnxruntime.OrtEnvironment
import ai.onnxruntime.OrtSession
import android.content.Context
import com.chaquo.python.PyObject
import com.chaquo.python.Python
import com.chaquo.python.android.AndroidPlatform
import java.io.File
import java.nio.ByteBuffer
import java.nio.ByteOrder
import java.util.zip.ZipInputStream

class Heat(@JvmField val data: ByteArray, @JvmField val shape: LongArray)

/** Phần chơi viết bằng Python, dùng chung với bản máy tính, và hai mô hình đọc chữ của nó. */
object Brain {
    val OWN = listOf("da-hoc.json", "nho-the.json", "kinh-nghiem.json")   // tool tự học ở máy này, cập nhật thì phải giữ
    private val env by lazy { OrtEnvironment.getEnvironment() }
    private val models = HashMap<String, OrtSession>()
    private var phone: PyObject? = null
    private var threads = 4   // đọc chữ bằng mấy luồng, coc/phone.py đo thử rồi chọn
    private var ready = false

    private fun model(c: Context, name: String) = models.getOrPut(name) {
        env.createSession(c.assets.open("$name.onnx").use { it.readBytes() }, OrtSession.SessionOptions().apply {
            setIntraOpNumThreads(threads)
            // Ảnh đưa vào mỗi lần một cỡ: để nó tự giữ bộ nhớ lại thì phình mãi, điện thoại thiếu RAM sẽ tắt app.
            setCPUArenaAllocator(false)
            setMemoryPatternOptimization(false)
        })
    }

    /** Đổi số luồng: các mô hình nạp lại ở lần đọc tới. */
    fun threads(count: Int) { if (count != threads) { threads = count; models.values.forEach(OrtSession::close); models.clear() } }

    fun letters(c: Context) = model(c, "rec").metadata.customMetadata.getValue("character")

    fun think(c: Context, name: String, data: ByteArray, shape: LongArray): Heat {
        val model = model(c, name)
        val input = ByteBuffer.allocateDirect(data.size).order(ByteOrder.nativeOrder()).put(data).apply { flip() }
        OnnxTensor.createTensor(env, input.asFloatBuffer(), shape).use { tensor ->
            model.run(mapOf(model.inputNames.first() to tensor)).use { out ->
                val heat = out[0] as OnnxTensor
                val bytes = heat.byteBuffer
                return Heat(ByteArray(bytes.remaining()).also { bytes.get(it) }, heat.info.shape)
            }
        }
    }

    // ---- bản số mấy ----
    // Tệp ban.txt nằm cạnh phần Python ghi "số bản, dấu cách, mã". Bản đi kèm app thì là tool.txt.
    fun number(mark: String) = mark.substringBefore(" ").toIntOrNull() ?: 0
    private fun asset(c: Context, name: String) = c.assets.open(name).reader().use { it.readText() }
    fun mark(folder: File) = File(folder, "ban.txt").let { if (it.exists()) it.readText() else "" }
    fun folder(c: Context) = File(c.filesDir, "tool")

    fun version(c: Context) = maxOf(number(asset(c, "tool.txt")), number(mark(folder(c))))

    /** tools.json hay cac-ban.json của bản đang dùng: đã vá thì lấy tệp của bản vá, không thì lấy trong app. */
    fun text(c: Context, name: String) =
        if (number(mark(folder(c))) > number(asset(c, "tool.txt"))) File(folder(c), name).readText() else asset(c, name)

    /** Chép phần Python ra bộ nhớ của app nếu bản đi kèm app mới hơn bản đang có. */
    @Synchronized fun unpack(c: Context) = folder(c).also { home ->
        if (ready) return@also
        val mine = asset(c, "tool.txt")
        val old = mark(home)
        if (number(mine) > number(old) || number(mine) == number(old) && mine != old) {
            ZipInputStream(c.assets.open("tool.zip")).use { zip ->
                generateSequence { zip.nextEntry }.filter { !it.isDirectory }.forEach {
                    val file = File(home, it.name)
                    if (file.name in OWN && file.exists()) return@forEach
                    file.parentFile!!.mkdirs()
                    file.outputStream().use(zip::copyTo)
                }
            }
            File(home, "ban.txt").writeText(mine)
        }
        Patch.finish(c)   // lần trước tải bản vá xong mà app bị tắt trước khi kịp thay
        ready = true
    }

    /** Tệp coc/phone.py. */
    @Synchronized fun phone(c: Context): PyObject = phone ?: run {
        val home = unpack(c)
        if (!Python.isStarted()) Python.start(AndroidPlatform(c.applicationContext))
        val path = Python.getInstance().getModule("sys")["path"]!!
        if (path.asList().none { it.toString() == home.path }) path.callAttr("insert", 0, home.path)
        Python.getInstance().getModule("coc.phone").also { phone = it }
    }

    /** Vừa thay phần Python: bỏ phần đang nằm trong bộ nhớ, lần chạy tới sẽ nạp phần mới. */
    @Synchronized fun forget() {
        phone = null
        if (Python.isStarted()) Python.getInstance().builtins.callAttr("exec",
            "import sys, importlib\nfor n in [n for n in sys.modules if n.split('.')[0] == 'coc']: del sys.modules[n]\nimportlib.invalidate_caches()",
            Python.getInstance().builtins.callAttr("dict"))
    }
}
