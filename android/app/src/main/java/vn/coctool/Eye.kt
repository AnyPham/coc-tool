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
import android.view.WindowManager

/** Quay màn hình khi câu cá: canh con trượt cần mấy chục hình một giây, mà chụp kiểu Trợ năng chỉ được ba hình. */
class Eye : Service() {
    companion object {
        private var camera: ImageReader? = null
        private var last: Shot? = null

        /** Câu hỏi "cho phép quay màn hình" của Android. */
        fun ask(c: Context): Intent = c.getSystemService(MediaProjectionManager::class.java).run {
            if (Build.VERSION.SDK_INT >= 34) createScreenCaptureIntent(MediaProjectionConfig.createConfigForDefaultDisplay()) else createScreenCaptureIntent()
        }

        fun open(c: Context, yes: Intent) { c.startForegroundService(Intent(c, Eye::class.java).putExtra("yes", yes)) }

        fun close(c: Context) { c.stopService(Intent(c, Eye::class.java)) }

        /** Hình mới nhất, màn hình đứng yên thì vẫn là hình cũ. null nếu không quay. */
        @Synchronized fun frame(): Shot? {
            val camera = camera ?: return null
            camera.acquireLatestImage()?.use { image ->
                val p = image.planes[0]
                val data = ByteArray(p.rowStride * image.height)
                p.buffer.get(data, 0, p.buffer.remaining())
                last = Shot(data, image.width, image.height, p.rowStride)
            }
            return last
        }

        @Synchronized private fun set(c: ImageReader?) { camera?.close(); camera = c; last = null }
    }

    private var film: MediaProjection? = null

    override fun onBind(intent: Intent?) = null

    override fun onStartCommand(intent: Intent?, flags: Int, id: Int): Int {
        getSystemService(NotificationManager::class.java)
            .createNotificationChannel(NotificationChannel("cau", "Câu cá", NotificationManager.IMPORTANCE_LOW))
        val note = Notification.Builder(this, "cau").setSmallIcon(R.drawable.ic_ca).setContentTitle("COC Tool đang câu cá").build()
        startForeground(1, note, ServiceInfo.FOREGROUND_SERVICE_TYPE_MEDIA_PROJECTION)
        @Suppress("DEPRECATION") val yes = intent?.getParcelableExtra<Intent>("yes")
        if (yes == null) { stopSelf(); return START_NOT_STICKY }
        val size = getSystemService(WindowManager::class.java).maximumWindowMetrics.bounds
        val reader = ImageReader.newInstance(size.width(), size.height(), PixelFormat.RGBA_8888, 3)
        film = getSystemService(MediaProjectionManager::class.java).getMediaProjection(Activity.RESULT_OK, yes).apply {
            registerCallback(object : MediaProjection.Callback() { override fun onStop() = stopSelf() }, Handler(Looper.getMainLooper()))
            createVirtualDisplay("coc-tool", size.width(), size.height(), resources.displayMetrics.densityDpi,
                DisplayManager.VIRTUAL_DISPLAY_FLAG_AUTO_MIRROR, reader.surface, null, null)
        }
        set(reader)
        return START_NOT_STICKY
    }

    override fun onDestroy() { set(null); film?.stop(); film = null; super.onDestroy() }
}
