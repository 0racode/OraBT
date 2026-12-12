package com.pastq.cbt.data

import android.content.Context
import com.pastq.cbt.BuildConfig
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext
import kotlinx.serialization.Serializable

/** One row of the public pastq_topics table: a subject's topic and its place in the syllabus order. */
@Serializable
data class TopicName(val subject: String = "", val topic: String = "", val sort: Int = 0)

/** A question id with its topic, as sent by the cloud library. */
@Serializable
data class IdTopic(val id: String = "", val topic: String = "")

/** How far a student is in one topic. For practice [right]/[tried] are last answers; for theory [right] is "answers looked at". */
data class TopicStat(val name: String, val n: Int, val tried: Int, val right: Int)

/** What the student still wants from a topic, used by the "Show" chips. */
enum class TopicShow(val label: String) { All("All"), New("Not tried yet"), Missed("Got it wrong") }

/** Questions of this topic that pass the "Show" filter (for theory there is no wrong answer, so Missed shows nothing extra). */
fun TopicStat.matching(show: TopicShow): Int = when (show) {
    TopicShow.All -> n
    TopicShow.New -> n - tried
    TopicShow.Missed -> tried - right
}

/** Puts topics in syllabus order (unknown ones alphabetically, "Other" last). */
fun <T> orderTopics(items: List<T>, nameOf: (T) -> String, order: List<String>): List<T> =
    items.sortedWith(
        compareBy<T>(
            { nameOf(it) == "Other" },
            { order.indexOf(nameOf(it)).let { i -> if (i < 0) Int.MAX_VALUE else i } },
            { nameOf(it) },
        )
    )

/** The next topic after [current] in [names] (already in syllabus order), or "" when [current] is the last one or not chosen. */
fun nextTopicAfter(names: List<String>, current: String): String {
    if (current.isEmpty()) return ""
    val i = names.indexOf(current)
    return if (i >= 0 && i < names.lastIndex) names[i + 1] else ""
}

/** Saved copy of each subject's topic order (from pastq_topics), refreshed at most once a day, so the topic list keeps its order offline. */
object TopicOrder {
    private const val DAY = 24L * 60 * 60 * 1000
    private fun prefs(context: Context) = context.getSharedPreferences("topics", Context.MODE_PRIVATE)

    fun get(context: Context, subject: String): List<String> =
        prefs(context).getString("order_$subject", "").orEmpty().split('\n').filter { it.isNotBlank() }

    /** Downloads the topic order of [subject] unless it was fetched today. Returns quietly when offline. */
    suspend fun refresh(context: Context, subject: String) = withContext(Dispatchers.IO) {
        val p = prefs(context)
        val now = System.currentTimeMillis()
        if (now - p.getLong("order_ts_$subject", 0L) < DAY && p.contains("order_$subject")) return@withContext
        runCatching {
            val key = BuildConfig.SUPABASE_KEY
            val rows = CloudApi.service.topicNames(key, "Bearer $key", subject = "eq.$subject")
            if (rows.isNotEmpty()) {
                p.edit().putString("order_$subject", rows.sortedBy { it.sort }.joinToString("\n") { it.topic })
                    .putLong("order_ts_$subject", now).apply()
            }
        }
    }
}

/** Answers given in practice: question id -> true when the LAST answer was right. Kept on the phone only. */
class PracticeProgress(context: Context) {
    private val prefs = context.getSharedPreferences("practice_progress", Context.MODE_PRIVATE)

    fun all(): Map<String, Boolean> {
        val out = HashMap<String, Boolean>()
        for ((k, v) in prefs.all) if (v is Boolean) out[k] = v
        return out
    }

    fun record(id: String, right: Boolean) {
        prefs.edit().putBoolean(id, right).apply()
    }
}

/** Questions the student saved for revision (the star button). Kept on the phone only. */
class Bookmarks(context: Context) {
    private val prefs = context.getSharedPreferences("bookmarks", Context.MODE_PRIVATE)
    fun ids(): Set<String> = prefs.all.filterValues { it == true }.keys.toSet()
    fun toggle(id: String): Boolean {
        val now = !(prefs.getBoolean(id, false))
        if (now) prefs.edit().putBoolean(id, true).apply() else prefs.edit().remove(id).apply()
        return now
    }
}

/** Theory and practical questions whose answer the student has looked at ("reviewed"). Kept on the phone only. */
class TheoryProgress(context: Context) {
    private val prefs = context.getSharedPreferences("theory_reviewed", Context.MODE_PRIVATE)

    fun reviewed(): Set<String> = prefs.all.filterValues { it == true }.keys.toSet()

    fun markReviewed(id: String) {
        prefs.edit().putBoolean(id, true).apply()
    }
}
