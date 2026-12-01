package com.pastq.cbt.ui

import android.graphics.Bitmap
import android.graphics.Canvas
import androidx.compose.foundation.Image
import androidx.compose.material3.LocalContentColor
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.remember
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.asImageBitmap
import androidx.compose.ui.graphics.toArgb
import androidx.compose.ui.layout.ContentScale
import androidx.compose.ui.platform.LocalConfiguration
import androidx.compose.ui.platform.LocalDensity
import androidx.compose.ui.text.AnnotatedString
import androidx.compose.ui.text.Placeholder
import androidx.compose.ui.text.PlaceholderVerticalAlign
import androidx.compose.ui.text.TextStyle
import androidx.compose.ui.text.buildAnnotatedString
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.foundation.text.InlineTextContent
import androidx.compose.foundation.text.appendInlineContent
import androidx.compose.ui.unit.isSpecified
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import ru.noties.jlatexmath.JLatexMathDrawable

/**
 * Maths in the question bank is written as \( ... \) (inline) or \[ ... \] (display). It is typeset on the phone with
 * JLatexMath and placed inside the text line, so it works offline and follows the text colour (dark mode too).
 * If a formula cannot be typeset, its plain source is shown instead, so nothing is ever lost.
 */
object MathSyntax {
    private val delimited = Regex("""\\\(([\s\S]+?)\\\)|\\\[([\s\S]+?)\\\]""")

    fun has(text: String) = text.contains("\\(") || text.contains("\\[")

    /** Pieces of the text in order: plain text pieces (math = false) and formula source pieces (math = true). */
    fun split(text: String): List<Pair<Boolean, String>> {
        val out = ArrayList<Pair<Boolean, String>>()
        var pos = 0
        for (m in delimited.findAll(text)) {
            if (m.range.first > pos) out += false to text.substring(pos, m.range.first)
            out += true to (m.groups[1]?.value ?: m.groups[2]?.value ?: "")
            pos = m.range.last + 1
        }
        if (pos < text.length) out += false to text.substring(pos)
        return out
    }

    fun clean(tex: String): String {
        val t = tex.replace(' ', ' ').replace("&nbsp;", " ").trim()
        // A lone subscript or superscript such as F\(_1\) has no base, which the typesetter rejects.
        return if (t.startsWith("_") || t.startsWith("^")) "{}$t" else t
    }

    /** The formula as a bitmap, or null when it cannot be typeset. [maxWidth] shrinks very wide formulas to fit the screen. */
    fun render(tex: String, textSizePx: Float, color: Int, maxWidth: Int): Bitmap? = try {
        val d = JLatexMathDrawable.builder(clean(tex)).textSize(textSizePx).color(color).background(0).padding(2).build()
        val w = d.intrinsicWidth.coerceAtLeast(1)
        val h = d.intrinsicHeight.coerceAtLeast(1)
        val bmp = Bitmap.createBitmap(w, h, Bitmap.Config.ARGB_8888)
        d.setBounds(0, 0, w, h)
        d.draw(Canvas(bmp))
        if (w > maxWidth) Bitmap.createScaledBitmap(bmp, maxWidth, (h * maxWidth.toFloat() / w).toInt().coerceAtLeast(1), true) else bmp
    } catch (e: Throwable) {
        null
    }
}

/** Text that may contain formulas. Used by [HtmlText] when the text has \( ... \) or \[ ... \]. */
@Composable
fun MathText(
    text: String,
    modifier: Modifier,
    style: TextStyle,
    color: Color,
    fontWeight: FontWeight?,
    prefix: String,
    suffix: String,
) {
    val density = LocalDensity.current
    val screenPx = with(density) { LocalConfiguration.current.screenWidthDp.dp.toPx() }
    val fontSize = if (style.fontSize.isSpecified) style.fontSize else 16.sp
    val sizePx = with(density) { fontSize.toPx() } * 1.05f
    val resolved = when {
        color != Color.Unspecified -> color
        style.color != Color.Unspecified -> style.color
        else -> LocalContentColor.current
    }
    val argb = resolved.toArgb()

    val built = remember(text, prefix, suffix, sizePx, argb) {
        val inline = HashMap<String, InlineTextContent>()
        val pieces = MathSyntax.split(Html.decodeEntities(text.trim()))
        val annotated = buildAnnotatedString {
            append(prefix)
            var n = 0
            for ((isMath, piece) in pieces) {
                if (!isMath) { append(Html.toAnnotated(piece)); continue }
                val bmp = MathSyntax.render(piece, sizePx, argb, (screenPx * 0.8f).toInt())
                if (bmp == null) { append(MathSyntax.clean(piece)); continue }
                val id = "m${n++}"
                inline[id] = InlineTextContent(
                    Placeholder(
                        width = (bmp.width / density.fontScale / density.density).sp,
                        height = (bmp.height / density.fontScale / density.density).sp,
                        placeholderVerticalAlign = PlaceholderVerticalAlign.Center,
                    ),
                ) { Image(bmp.asImageBitmap(), contentDescription = piece.trim(), contentScale = ContentScale.Fit) }
                appendInlineContent(id, "[formula]")
            }
            append(suffix)
        }
        annotated to inline
    }
    Text(built.first, modifier = modifier, style = style, color = color, fontWeight = fontWeight, inlineContent = built.second)
}
