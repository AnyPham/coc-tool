package vn.coctool

import android.app.Activity
import android.app.AppOpsManager
import android.content.ActivityNotFoundException
import android.content.ComponentName
import android.content.Context
import android.content.Intent
import android.net.Uri
import android.os.Build
import android.os.PowerManager
import android.os.Process
import android.provider.Settings

/** Một quyền phải bật: tên, để làm gì, đã bật chưa, và các bước (hướng dẫn, chữ trên nút, việc nút làm). */
class Right(val name: String, val why: String, val must: Boolean, val done: (Context) -> Boolean, val steps: List<Triple<String, String, (Activity) -> Unit>>)

object Rights {
    private val xiaomi = Build.MANUFACTURER.lowercase() in listOf("xiaomi", "redmi", "poco")

    fun missing(c: Context) = all(c).filter { it.must && !it.done(c) }

    fun all(c: Context): List<Right> = buildList {
        val open = "Mở Trợ năng"
        val where = if (xiaomi) "Vào mục Ứng dụng đã tải xuống, chọn COC Tool rồi gạt cho bật."
        else "Tìm COC Tool trong danh sách (có máy để trong mục Ứng dụng đã tải xuống, Ứng dụng đã cài đặt) rồi gạt cho bật."
        add(Right("Trợ năng", "Để tool nhìn màn hình game và bấm thay bạn. App không gửi gì trên màn hình đi đâu.", true, ::reachable, buildList {
            add(Triple(where, open) { a: Activity -> a.go(Intent(Settings.ACTION_ACCESSIBILITY_SETTINGS)) })
            if (Build.VERSION.SDK_INT >= 33) add(Triple(
                "Máy báo \"Chế độ cài đặt bị hạn chế\" hay nút gạt bị mờ? Mở thông tin ứng dụng, bấm dấu ba chấm ở góc trên, chọn Cho phép chế độ cài đặt bị hạn chế, rồi làm lại bước trên.",
                "Mở thông tin ứng dụng") { a: Activity -> a.go(details(a)) })
        }))
        add(Right("Không hạn chế pin", "Để máy không tắt tool giữa chừng.", false,
            { it.getSystemService(PowerManager::class.java).isIgnoringBatteryOptimizations(it.packageName) },
            listOf(Triple("Chọn Cho phép trong bảng hiện ra.", "Cho chạy không hạn chế") { a: Activity ->
                a.go(Intent(Settings.ACTION_REQUEST_IGNORE_BATTERY_OPTIMIZATIONS, Uri.parse("package:${a.packageName}")), details(a))
            })))
        if (xiaomi) add(Right("Mở cửa sổ khi chạy nền", "Để tool tự mở lại game khi game bị văng.", false, { miui(it, 10021) },
            listOf(Triple("Tìm dòng Hiện cửa sổ bật lên khi chạy trong nền, chọn Luôn cho phép.", "Mở quyền khác") { a: Activity ->
                a.go(Intent("miui.intent.action.APP_PERM_EDITOR").setClassName("com.miui.securitycenter",
                    "com.miui.permcenter.permissions.PermissionsEditorActivity").putExtra("extra_pkgname", a.packageName), details(a))
            })))
    }

    private fun details(c: Context) = Intent(Settings.ACTION_APPLICATION_DETAILS_SETTINGS, Uri.parse("package:${c.packageName}"))

    private fun reachable(c: Context) = Settings.Secure.getString(c.contentResolver, Settings.Secure.ENABLED_ACCESSIBILITY_SERVICES).orEmpty()
        .split(':').any { ComponentName.unflattenFromString(it)?.packageName == c.packageName }

    /** Quyền riêng của Xiaomi, Android không có tên cho nó nên phải hỏi bằng số. Hỏi không được thì coi như đã bật. */
    private fun miui(c: Context, op: Int) = runCatching {
        AppOpsManager::class.java.getMethod("checkOpNoThrow", Int::class.java, Int::class.java, String::class.java)
            .invoke(c.getSystemService(AppOpsManager::class.java), op, Process.myUid(), c.packageName) == AppOpsManager.MODE_ALLOWED
    }.getOrDefault(true)

    private fun Activity.go(vararg ways: Intent) {
        for (i in ways) try { return startActivity(i) } catch (_: ActivityNotFoundException) { } catch (_: SecurityException) { }
    }
}
