package vn.coctool

import android.app.Activity
import android.app.Notification
import android.app.NotificationChannel
import android.app.NotificationManager
import android.app.Service
import android.content.Context
import android.content.Intent
import android.content.pm.ServiceInfo
import android.graphics.PixelFormat
import android.hardware.display.DisplayManager
import android.media.ImageReader
import android.media.projection.MediaProjection
import android.media.projection.MediaProjectionConfig
import android.media.projection.MediaProjectionManager
import android.os.Build
import android.os.Handler
import android.os.Looper
import android.os.SystemClock
import android.view.WindowManager

/** Quay màn hình để tool nhìn nhanh như trên máy tính. Chụp kiểu Trợ năng thì Android chỉ cho ba hình một giây. */
class Eye : Service() {
    companion object {
        private const val WIDE = 900   // tool nhìn ảnh rộng 900 điểm: để Android thu nhỏ sẵn cho nhanh
        private const val OLD = 3000   // chừng này mili giây không có hình mới thì có khi luồng quay đã đứng, chụp thẳng cho chắc
        private var camera: ImageReader? = null
        private var last: Shot? = null
        private var came = 0L          // hình cuối tới lúc nào
        private var screen = WIDE      // bề ngang thật của màn hình
        @Volatile var cut = false      // đang quay mà bị máy ngắt

        /** Câu hỏi "cho phép quay màn hình" của Android. */
        fun ask(c: Context): Intent = c.getSystemService(MediaProjectionManager::class.java).run {
            if (Build.VERSION.SDK_INT >= 34) createScreenCaptureIntent(MediaProjectionConfig.createConfigForDefaultDisplay()) else createScreenCaptureIntent()
        }

        fun open(c: Context, yes: Intent) { c.startForegroundService(Intent(c, Eye::class.java).putExtra("yes", yes)) }

        fun close(c: Context) { c.stopService(Intent(c, Eye::class.java)) }

        /** Hình mới nhất, màn hình đứng yên thì vẫn là hình cũ. null nếu không quay hay lâu quá không có hình mới. */
        @Synchronized fun frame(): Shot? {
            val camera = camera ?: return null
            camera.acquireLatestImage()?.use { image ->
                val p = image.planes[0]
                val data = ByteArray(p.rowStride * image.height)
                p.buffer.get(data, 0, p.buffer.remaining())
                last = Shot(data, image.width, image.height, p.rowStride, screen)
                came = SystemClock.uptimeMillis()
            }
            return last?.takeIf { SystemClock.uptimeMillis() - came < OLD }
        }

        @Synchronized private fun set(c: ImageReader?, wide: Int = WIDE) { camera?.close(); camera = c; last = null; screen = wide }
    }

    private var film: MediaProjection? = null

    override fun onBind(intent: Intent?) = null

    override fun onStartCommand(intent: Intent?, flags: Int, id: Int): Int {
        getSystemService(NotificationManager::class.java)
            .createNotificationChannel(NotificationChannel("nhin", "Lúc tool đang chạy", NotificationManager.IMPORTANCE_LOW))
        val tool = Tools.all(this).find { it.name == Run.tool }
        val note = Notification.Builder(this, "nhin").setSmallIcon(tool?.icon ?: R.drawable.ic_kiem).setContentTitle("COC Tool đang nhìn màn hình để chơi").build()
        startForeground(1, note, ServiceInfo.FOREGROUND_SERVICE_TYPE_MEDIA_PROJECTION)
        @Suppress("DEPRECATION") val yes = intent?.getParcelableExtra<Intent>("yes")
        if (yes == null || Run.tool == null) { stopSelf(); return START_NOT_STICKY }   // tool đã dừng trước khi kịp quay
        val size = getSystemService(WindowManager::class.java).maximumWindowMetrics.bounds
        val wide = minOf(size.width(), WIDE)
        val tall = Math.round(size.height() * wide / size.width().toFloat())
        val reader = ImageReader.newInstance(wide, tall, PixelFormat.RGBA_8888, 3)
        film = getSystemService(MediaProjectionManager::class.java).getMediaProjection(Activity.RESULT_OK, yes).apply {
            registerCallback(object : MediaProjection.Callback() { override fun onStop() { cut = camera != null; stopSelf() } }, Handler(Looper.getMainLooper()))
            createVirtualDisplay("coc-tool", wide, tall, resources.displayMetrics.densityDpi,
                DisplayManager.VIRTUAL_DISPLAY_FLAG_AUTO_MIRROR, reader.surface, null, null)
        }
        set(reader, size.width())
        cut = false
        return START_NOT_STICKY
    }

    override fun onDestroy() { set(null); film?.stop(); film = null; super.onDestroy() }
}
