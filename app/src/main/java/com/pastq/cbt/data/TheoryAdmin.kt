package com.pastq.cbt.data

import com.pastq.cbt.BuildConfig
import kotlinx.serialization.Serializable
import kotlinx.serialization.json.Json
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.JsonObjectBuilder
import kotlinx.serialization.json.buildJsonObject
import kotlinx.serialization.json.decodeFromJsonElement
import kotlinx.serialization.json.put

/** Counts shown above the review list. */
@Serializable
data class TheoryStatus(
    val total: Int = 0,
    val no_answer: Int = 0,
    val ai_draft: Int = 0,
    val confirmed: Int = 0,
    val skipped_with_picture: Int = 0,
)

@Serializable
private data class TheoryDraftsReply(val drafts: List<TheoryRow> = emptyList())

/**
 * Main-admin tools for the AI-drafted model answers of theory and practical questions (the pastq-theory function).
 * Uses the same admin sign-in token as the live-test admin; the server only accepts the main admin.
 */
object TheoryAdmin {
    private val json = Json { ignoreUnknownKeys = true; coerceInputValues = true; isLenient = true }

    private suspend fun call(build: JsonObjectBuilder.() -> Unit): JsonObject {
        val key = BuildConfig.SUPABASE_KEY
        val body = buildJsonObject(build)
        try {
            return CloudApi.service.theoryCall(key, "Bearer $key", LiveManager.admin.value, body)
        } catch (e: retrofit2.HttpException) {
            if (e.code() == 401) LiveManager.signOutAdmin()
            throw e
        }
    }

    suspend fun status(): TheoryStatus = json.decodeFromJsonElement<TheoryStatus>(call { put("action", "status") })

    /** AI drafts waiting for review, 20 per page, the ones the AI was unsure about first. */
    suspend fun drafts(offset: Int): List<TheoryRow> =
        json.decodeFromJsonElement<TheoryDraftsReply>(call { put("action", "drafts"); put("offset", offset) }).drafts

    /** Confirms a draft. Pass [answer] only when the text was edited. */
    suspend fun confirm(id: String, answer: String?) {
        call { put("action", "confirm"); put("id", id); if (answer != null) put("answer", answer) }
    }

    /** Removes a draft so the question can be drafted again. */
    suspend fun discard(id: String) {
        call { put("action", "discard"); put("id", id) }
    }
}
