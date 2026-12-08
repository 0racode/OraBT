package com.pastq.cbt.data

import android.content.Context
import com.pastq.cbt.BuildConfig
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext
import kotlinx.serialization.Serializable
import kotlinx.serialization.builtins.ListSerializer
import kotlinx.serialization.json.Json
import kotlinx.serialization.json.JsonArray
import kotlinx.serialization.json.JsonElement
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.JsonPrimitive
import kotlinx.serialization.json.contentOrNull
import java.io.File

/** One part of a theory or practical question, e.g. "(a)" with its own marks and answer. */
data class TheoryPart(val label: String, val text: String, val marks: String, val answer: String)

/** A row of the public, read-only pastq_theory table. Theory and practical questions are practice only. */
@Serializable
data class TheoryRow(
    val id: String = "",
    val subject: String = "",
    val exam_type: String = "",
    val year: String = "",
    val kind: String = "theory",
    val number: String = "",
    val question: String = "",
    val parts: JsonElement? = null,
    val answer: String = "",
    val answer_status: String = "",
    /** Set on AI drafts the AI was unsure about ("unsure"); only sent to the main admin's review list. */
    val review_status: String = "",
    val image: String = "",
    /** The specimens the school sets out for a practical paper ("Specimen A – ..."), shown above the question. */
    val specimens: String = "",
    /** Figures of the marking scheme; shown only after "Show answer". */
    val answer_image: String = "",
    val source: String = "",
    val source_url: String = "",
    /** Syllabus topic (e.g. "Heredity And Genetics"); empty until the subject has a topic list and this question is sorted into it. */
    val topic: String = "",
) {
    fun partList(): List<TheoryPart> {
        val arr = parts as? JsonArray ?: return emptyList()
        return arr.mapNotNull { el ->
            when (el) {
                is JsonPrimitive -> el.contentOrNull?.takeIf { it.isNotBlank() }?.let { TheoryPart("", it, "", "") }
                is JsonObject -> {
                    fun f(k: String) = (el[k] as? JsonPrimitive)?.contentOrNull.orEmpty()
                    val text = f("text")
                    if (text.isBlank()) null else TheoryPart(f("label"), text, f("marks"), f("answer"))
                }
                else -> null
            }
        }
    }

    fun hasAnswer() = answer.isNotBlank() || partList().any { it.answer.isNotBlank() }
    val isAiDraft get() = answer_status == "ai_draft"
    val numberValue get() = number.trim().toIntOrNull() ?: Int.MAX_VALUE
}

fun examTypeLabel(t: String): String = when (t.lowercase()) {
    "utme" -> "UTME"
    "wassce" -> "WASSCE"
    "neco" -> "NECO"
    "post-utme" -> "Post-UTME"
    else -> t.uppercase()
}

/**
 * Loads theory and practical questions from Supabase and keeps a copy on the phone, so a question list that was
 * opened once still works offline. Read-only: the app never writes to this table (answers are reviewed on the web admin screen).
 */
/** Reply of the pastq-theory "answer" action: the stored answer, or one drafted just now; [pending] when none could be made yet. */
@Serializable
data class TheoryAsk(val answer: String = "", val answer_status: String = "", val pending: Boolean = false, val reason: String = "")

object TheoryApi {
    private val askJson = kotlinx.serialization.json.Json { ignoreUnknownKeys = true; coerceInputValues = true; isLenient = true }

    /** Asks the server for the answer of a question that has none in the list. It drafts one (AI, marked as a draft) and saves it
     *  for everybody; null when the server could not be reached. */
    suspend fun ask(id: String): TheoryAsk? = withContext(Dispatchers.IO) {
        runCatching {
            val key = com.pastq.cbt.BuildConfig.SUPABASE_KEY
            val body = kotlinx.serialization.json.buildJsonObject {
                put("action", kotlinx.serialization.json.JsonPrimitive("answer"))
                put("id", kotlinx.serialization.json.JsonPrimitive(id))
            }
            askJson.decodeFromJsonElement(TheoryAsk.serializer(), CloudApi.service.theoryCall(key, "Bearer $key", null, body))
        }.getOrNull()
    }

    private val json = Json { ignoreUnknownKeys = true; coerceInputValues = true; isLenient = true }
    private val listSerializer = ListSerializer(TheoryRow.serializer())
    private const val PAGE = 1000
    private const val INDEX_SELECT = "id,subject,exam_type,year,kind,topic"

    private suspend fun fetchAll(select: String, subject: String?): List<TheoryRow> = withContext(Dispatchers.IO) {
        val key = BuildConfig.SUPABASE_KEY
        val out = ArrayList<TheoryRow>()
        var offset = 0
        while (true) {
            val text = CloudApi.service.theory(
                key = key, auth = "Bearer $key", select = select,
                subject = subject?.let { "eq.$it" }, limit = PAGE, offset = offset,
            ).string()
            val rows = json.decodeFromString(listSerializer, text)
            out += rows
            if (rows.size < PAGE) break
            offset += PAGE
        }
        out
    }

    private fun cacheFile(context: Context, name: String) =
        File(context.filesDir, "theory-" + name.replace(Regex("[^A-Za-z0-9]"), "_") + ".json")

    /** Returns the rows and whether they came from the saved copy because the network failed. */
    private suspend fun cached(context: Context, name: String, load: suspend () -> List<TheoryRow>): Pair<List<TheoryRow>, Boolean> {
        val file = cacheFile(context, name)
        return try {
            val rows = load()
            withContext(Dispatchers.IO) { runCatching { file.writeText(json.encodeToString(listSerializer, rows)) } }
            rows to false
        } catch (e: Exception) {
            val saved = withContext(Dispatchers.IO) {
                runCatching { json.decodeFromString(listSerializer, file.readText()) }.getOrNull()
            }
            if (saved != null) saved to true else throw e
        }
    }

    /** Light list of every question (no text), used to build the subject, paper, exam type and year filters. */
    suspend fun index(context: Context) = cached(context, "index") { fetchAll(INDEX_SELECT, null) }

    /** Full rows for one subject, newest year first, then by question number. */
    suspend fun subject(context: Context, subject: String): List<TheoryRow> {
        val (rows, _) = cached(context, "subject-$subject") { fetchAll("*", subject) }
        return rows.sortedWith(
            compareByDescending<TheoryRow> { it.year }.thenBy { it.numberValue }.thenBy { it.id },
        )
    }
}
