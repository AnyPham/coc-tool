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
    private val OWN = listOf("da-hoc.json", "nho-the.json", "kinh-nghiem.json")   // tool tự học ở máy này, cập nhật app thì phải giữ
    private val env by lazy { OrtEnvironment.getEnvironment() }
    private val models = HashMap<String, OrtSession>()
    private var phone: PyObject? = null

    private fun model(c: Context, name: String) = models.getOrPut(name) {
        env.createSession(c.assets.open("$name.onnx").use { it.readBytes() }, OrtSession.SessionOptions().apply {
            setIntraOpNumThreads(4)
            // Ảnh đưa vào mỗi lần một cỡ: để nó tự giữ bộ nhớ lại thì phình mãi, điện thoại thiếu RAM sẽ tắt app.
            setCPUArenaAllocator(false)
            setMemoryPatternOptimization(false)
        })
    }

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

    /** Tệp coc/phone.py. Lần đầu, và sau mỗi lần cập nhật app, thì chép tool ra bộ nhớ của app trước. */
    @Synchronized fun phone(c: Context): PyObject = phone ?: run {
        val home = File(c.filesDir, "tool")
        val number = c.assets.open("tool.txt").reader().use { it.readText() }
        val mark = File(home, "ban.txt")
        if (!mark.exists() || mark.readText() != number) {
            ZipInputStream(c.assets.open("tool.zip")).use { zip ->
                generateSequence { zip.nextEntry }.filter { !it.isDirectory }.forEach {
                    val file = File(home, it.name)
                    if (file.name in OWN && file.exists()) return@forEach
                    file.parentFile!!.mkdirs()
                    file.outputStream().use(zip::copyTo)
                }
            }
            mark.writeText(number)
        }
        if (!Python.isStarted()) Python.start(AndroidPlatform(c.applicationContext))
        val py = Python.getInstance()
        py.getModule("sys")["path"]!!.callAttr("insert", 0, home.path)
        py.getModule("coc.phone").also { phone = it }
    }
}
