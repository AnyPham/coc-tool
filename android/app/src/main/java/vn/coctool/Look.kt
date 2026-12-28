package vn.coctool

import android.content.Context
import android.content.res.ColorStateList
import android.graphics.Color
import android.graphics.Typeface
import android.graphics.drawable.Drawable
import android.graphics.drawable.GradientDrawable
import android.graphics.drawable.RippleDrawable
import android.view.Gravity
import android.view.View
import android.view.ViewGroup
import android.widget.ImageView
import android.widget.LinearLayout
import android.widget.TextView

/** Màu và các mảnh giao diện dùng chung, cùng màu với bản máy tính. */
object Look {
    val BG = Color.parseColor("#12291F")
    val CARD = Color.parseColor("#1B382D")
    val LINE = Color.parseColor("#3D6B57")
    val YELLOW = Color.parseColor("#F5BD2F")
    val RED = Color.parseColor("#D9534F")
    val DARK = Color.parseColor("#2B2100")   // chữ trên nền vàng
    val TEXT = Color.parseColor("#F1F5F2")
    val SOFT = Color.parseColor("#A9C2B6")
}

fun Context.dp(v: Number) = (v.toFloat() * resources.displayMetrics.density + 0.5f).toInt()

fun shape(color: Int, radius: Float, line: Int? = null, width: Int = 0) = GradientDrawable().apply {
    setColor(color); cornerRadius = radius; if (line != null) setStroke(width, line)
}

fun press(back: Drawable, radius: Float): Drawable =
    RippleDrawable(ColorStateList.valueOf(Color.parseColor("#33FFFFFF")), back, shape(Color.WHITE, radius))

fun Context.words(text: CharSequence, size: Float = 15f, color: Int = Look.TEXT, bold: Boolean = false) = TextView(this).apply {
    this.text = text; textSize = size; setTextColor(color); setLineSpacing(0f, 1.12f)
    if (bold) typeface = Typeface.create("sans-serif-medium", Typeface.NORMAL)
}

fun Context.column(vararg views: View) = LinearLayout(this).apply { orientation = LinearLayout.VERTICAL; views.forEach { addView(it) } }

fun Context.row(vararg views: View) = LinearLayout(this).apply { gravity = Gravity.CENTER_VERTICAL; views.forEach { addView(it) } }

fun Context.card(vararg views: View, line: Int = Look.LINE) = column(*views).apply {
    background = shape(Look.CARD, dp(14).toFloat(), line, dp(1)); setPadding(dp(16), dp(14), dp(16), dp(14))
}

fun Context.button(text: String, color: Int = Look.YELLOW, ink: Int = Look.DARK, tall: Int = 52, act: () -> Unit) =
    words(text, 17f, ink, true).apply {
        gravity = Gravity.CENTER; minHeight = dp(tall); setPadding(dp(18), dp(6), dp(18), dp(6))
        background = press(shape(color, dp(12).toFloat()), dp(12).toFloat())
        isClickable = true; isFocusable = true; setOnClickListener { act() }
    }

fun Context.icon(id: Int, size: Int = 24, color: Int? = null) = ImageView(this).apply {
    setImageResource(id); if (color != null) setColorFilter(color); layoutParams = LinearLayout.LayoutParams(dp(size), dp(size))
}

/** Xếp vào hàng hay cột: rộng, cao tính bằng dp; -1 là hết chỗ, -2 là vừa đủ. */
fun <V : View> V.at(w: Int = -1, h: Int = -2, weight: Float = 0f, top: Int = 0, left: Int = 0, right: Int = 0): V = apply {
    fun size(v: Int) = if (v < 0) v else context.dp(v)
    layoutParams = LinearLayout.LayoutParams(size(w), size(h), weight).apply { setMargins(context.dp(left), context.dp(top), context.dp(right), 0) }
}

fun ViewGroup.fill(views: List<View>) { removeAllViews(); views.forEach { addView(it) } }
