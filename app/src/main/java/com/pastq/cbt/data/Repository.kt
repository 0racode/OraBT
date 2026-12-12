package com.pastq.cbt.data

import android.content.Context
import androidx.room.withTransaction
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.delay
import kotlinx.coroutines.flow.Flow
import kotlinx.coroutines.withContext
import kotlinx.serialization.json.Json

class Repository(private val context: Context, private val db: AppDatabase) {
    private val qDao = db.questions()
    private val rDao = db.results()
    private val progress = PracticeProgress(context)
    private val bookmarks = Bookmarks(context)

    val subjectCounts: Flow<List<SubjectCount>> = qDao.subjectCounts()
    val results: Flow<List<ExamResultEntity>> = rDao.all()

    /**
     * Imports the bundled questions on first launch. After an app update that ships a bigger bundle, the questions this
     * phone does not have yet (new subjects, pictures, maths) are added without touching the ones already stored.
     */
    suspend fun ensureSeeded() = withContext(Dispatchers.IO) {
        val prefs = context.getSharedPreferences("bank", Context.MODE_PRIVATE)
        val first = qDao.count() == 0
        val needQuestions = first || prefs.getInt("bundle", 0) < BUNDLE_VERSION
        val needTopics = !first && prefs.getInt("bundle_topics", 0) < BUNDLE_TOPICS_VERSION
        if (!needQuestions && !needTopics) return@withContext
        val text = context.assets.open("questions.json").bufferedReader().use { it.readText() }
        val items = Json { ignoreUnknownKeys = true }.decodeFromString<List<QuestionEntity>>(text)
        if (needQuestions) {
            items.chunked(500).forEach { if (first) qDao.insertAll(it) else qDao.insertMissing(it) }
            if (!first) applyBundleUpdates()
        }
        // Phones that already had these questions get their topics here (new phones got them with the questions).
        if (needTopics) applyBundleTopics(items)
        prefs.edit().putInt("bundle", BUNDLE_VERSION).putInt("bundle_topics", BUNDLE_TOPICS_VERSION).apply()
    }

    /**
     * question_updates.json holds the bundled questions that were corrected or completed in the cloud library since the previous
     * bundle (wrong answer keys fixed, sections and pictures added). A phone that already has those questions gets the new content
     * here, without touching their review status. Only these questions are changed; everything else on the phone stays as it is.
     */
    private suspend fun applyBundleUpdates() {
        val text = context.assets.open("question_updates.json").bufferedReader().use { it.readText() }
        val items = Json { ignoreUnknownKeys = true }.decodeFromString<List<QuestionEntity>>(text)
        db.withTransaction {
            items.forEach { qDao.updateContent(it.id, it.question, it.a, it.b, it.c, it.d, it.e, it.answer, it.section, it.solution, it.image) }
        }
    }

    /** Gives the questions this phone already had the topic the new bundle carries (questions added by the bundle already have it). */
    private suspend fun applyBundleTopics(items: List<QuestionEntity>) {
        val withTopic = items.filter { it.topic.isNotEmpty() }
        if (withTopic.isEmpty()) return
        db.withTransaction { withTopic.forEach { qDao.updateTopic(it.id, it.topic) } }
    }

    // ---- topic-by-topic practice ----

    /** Last answer of every practice question answered on this phone (id -> right). */
    suspend fun progressMap(): Map<String, Boolean> = withContext(Dispatchers.IO) { progress.all() }

    fun recordAnswer(id: String, right: Boolean) = progress.record(id, right)

    fun bookmarkIds(): Set<String> = bookmarks.ids()
    fun toggleBookmark(id: String): Boolean = bookmarks.toggle(id)

    /** Revision lists. "wrong" = last practice answer was wrong, "saved" = starred by the student. */
    suspend fun revisionIds(kind: String): List<String> = withContext(Dispatchers.IO) {
        if (kind == "saved") bookmarks.ids().toList() else progress.all().filterValues { !it }.keys.toList()
    }

    suspend fun questionsByIds(ids: List<String>): List<QuestionEntity> = withContext(Dispatchers.IO) {
        ids.chunked(500).flatMap { qDao.byIds(it) }
    }

    suspend fun hasTopics(subject: String): Boolean = qDao.topicCount(subject) > 0

    /**
     * Brings the topic list and the topic of each [subject] question up to date from the cloud library (ids and topics only, a few
     * hundred KB at most), at most once a day per subject. Quiet when offline: the topics the phone already has stay.
     */
    suspend fun refreshTopics(subject: String) = withContext(Dispatchers.IO) {
        TopicOrder.refresh(context, subject)
        val prefs = context.getSharedPreferences("topics", Context.MODE_PRIVATE)
        val now = System.currentTimeMillis()
        if (now - prefs.getLong("ids_ts_$subject", 0L) < 24L * 60 * 60 * 1000) return@withContext
        runCatching {
            val key = com.pastq.cbt.BuildConfig.SUPABASE_KEY
            val got = ArrayList<IdTopic>()
            var offset = 0
            while (true) {
                val page = CloudApi.service.topicIds(key, "Bearer $key", subject = "eq.$subject", limit = 1000, offset = offset)
                got += page
                if (page.size < 1000) break
                offset += 1000
            }
            db.withTransaction { got.forEach { if (it.topic.isNotEmpty()) qDao.updateTopic(it.id, it.topic) } }
            prefs.edit().putLong("ids_ts_$subject", now).apply()
        }
    }

    /** The topics of [subject] with how many questions each has under the current filters and how far the student is, in syllabus order. */
    suspend fun topicStats(subject: String, type: String, year: String): List<TopicStat> = withContext(Dispatchers.IO) {
        val prog = progress.all()
        val stats = qDao.topicIds(subject, type, year).groupBy { it.topic }.map { (name, list) ->
            TopicStat(name, list.size, list.count { prog.containsKey(it.id) }, list.count { prog[it.id] == true })
        }
        orderTopics(stats, { it.name }, TopicOrder.get(context, subject))
    }

    suspend fun nextTopic(subject: String, type: String, year: String, current: String): String =
        nextTopicAfter(topicStats(subject, type, year).map { it.name }, current)

    suspend fun types(subject: String) = qDao.types(subject)
    suspend fun years(subject: String) = qDao.years(subject)
    suspend fun practice(subject: String, type: String, year: String, topic: String = "") = qDao.practice(subject, type, year, topic)
    suspend fun random(subject: String, type: String, limit: Int) = qDao.random(subject, type, limit)
    suspend fun saveResult(result: ExamResultEntity) = rDao.insert(result)

    private suspend fun fetchBatch(key: String, subjectName: String) {
        val resp = AlocApi.service.many(com.pastq.cbt.BuildConfig.ALOC_TOKEN, key)
        val items = resp.data.mapNotNull { q ->
            val ans = q.answer.trim().lowercase().take(1)
            if (q.question.isBlank() || ans !in listOf("a", "b", "c", "d")) return@mapNotNull null
            if (q.image.isNotBlank()) return@mapNotNull null
            QuestionEntity(
                id = "$key-${q.id}", subject = subjectName,
                question = q.question.trim(),
                a = q.option.a.trim(), b = q.option.b.trim(), c = q.option.c.trim(), d = q.option.d.trim(),
                answer = ans, section = q.section.trim(), solution = q.solution.trim(),
                type = q.examtype.trim().lowercase(), year = q.examyear.trim(),
            )
        }
        qDao.insertAll(items)
    }

    /**
     * Copies the whole shared question library from the cloud (Supabase) onto this device.
     * Uses no ALOC API calls. Returns the number of questions that were new to this device.
     */
    suspend fun syncFromCloud(onProgress: (Int) -> Unit = {}): Int = withContext(Dispatchers.IO) {
        val before = qDao.count()
        val key = com.pastq.cbt.BuildConfig.SUPABASE_KEY
        var offset = 0
        val pageSize = 1000
        while (true) {
            val page = CloudApi.service.page(key, "Bearer $key", limit = pageSize, offset = offset)
            if (page.isEmpty()) break
            qDao.insertAll(page)
            offset += page.size
            onProgress(offset)
            if (page.size < pageSize) break
        }
        qDao.count() - before
    }

    /**
     * Asks the cloud function to fetch more questions from ALOC for [subjectName] and save them
     * to the shared library (the ALOC token stays on the server). Max 5 ALOC calls per request.
     * Throws with a readable message on failure or when the daily limit is hit.
     */
    suspend fun cloudFetch(subjectName: String, calls: Int): SyncReply = withContext(Dispatchers.IO) {
        val key = com.pastq.cbt.BuildConfig.SUPABASE_KEY
        val subjectKey = Subjects.keyByName[subjectName] ?: error("Unknown subject")
        try {
            CloudApi.service.syncAloc(key, "Bearer $key", SyncRequest(subjectKey, calls))
        } catch (e: retrofit2.HttpException) {
            val raw = e.response()?.errorBody()?.string().orEmpty()
            val msg = Regex("\"error\"\\s*:\\s*\"([^\"]*)\"").find(raw)?.groupValues?.get(1)
            error(msg ?: "Server error ${e.code()}")
        }
    }

    suspend fun leaderboard(period: String): List<LeaderRow> = withContext(Dispatchers.IO) {
        val key = com.pastq.cbt.BuildConfig.SUPABASE_KEY
        CloudApi.service.leaderboard(key, "Bearer $key", LeaderboardRequest(period))
    }

    /** Sends the answers for server-side grading and ranking. */
    suspend fun submitScore(req: SubmitRequest): ScoreStatus = withContext(Dispatchers.IO) {
        val key = com.pastq.cbt.BuildConfig.SUPABASE_KEY
        val token = AuthManager.token ?: return@withContext ScoreStatus.SignedOut
        try {
            ScoreStatus.Done(CloudApi.service.submitScore(key, "Bearer $token", req))
        } catch (e: retrofit2.HttpException) {
            if (e.code() == 401) AuthManager.sessionExpired()
            ScoreStatus.Failed(e.friendlyMessage())
        } catch (e: Exception) {
            ScoreStatus.Failed(e.friendlyMessage())
        }
    }

    /**
     * Downloads the (small) list of questions whose answer key the AI check disputes and hides them
     * on this device. Ids only, so it costs very little data.
     */
    suspend fun refreshReviewStatus() = withContext(Dispatchers.IO) {
        val key = com.pastq.cbt.BuildConfig.SUPABASE_KEY
        val ids = mutableListOf<String>()
        var offset = 0
        while (true) {
            val page = CloudApi.service.disputedIds(key, "Bearer $key", limit = 1000, offset = offset)
            ids += page.map { it.id }
            if (page.size < 1000) break
            offset += 1000
        }
        qDao.clearDisputed()
        ids.chunked(500).forEach { qDao.markDisputed(it) }
    }

    /** Runs [refreshReviewStatus] at most once a day, quietly. */
    suspend fun autoRefreshReviewStatus() {
        val prefs = context.getSharedPreferences("sync", Context.MODE_PRIVATE)
        val now = System.currentTimeMillis()
        if (now - prefs.getLong("review_ts", 0L) < 24L * 60 * 60 * 1000) return
        try {
            refreshReviewStatus()
            prefs.edit().putLong("review_ts", now).apply()
        } catch (e: Exception) {
            // Offline or server unavailable: try again next launch.
        }
    }

    /** Personal test history is kept for 7 days. */
    suspend fun pruneOldResults() = withContext(Dispatchers.IO) {
        rDao.deleteBefore(System.currentTimeMillis() - 7L * 24 * 60 * 60 * 1000)
    }

    /** Quick top-up used by the practice screen (3 API calls). Returns questions added. */
    suspend fun refreshFromApi(subjectName: String): Int {
        val r = syncSubject(subjectName, 3)
        r.error?.let { error(it) }
        return r.added
    }

    /**
     * Downloads questions for one subject, using at most [maxCalls] API calls.
     * Every batch is saved immediately, so progress is kept even if it stops early.
     * Stops on its own after 3 calls in a row that bring no new questions (subject saturated).
     */
    suspend fun syncSubject(
        subjectName: String,
        maxCalls: Int,
        onProgress: (done: Int, total: Int) -> Unit = { _, _ -> },
    ): SyncResult = withContext(Dispatchers.IO) {
        val key = Subjects.keyByName[subjectName] ?: return@withContext SyncResult(0, 0, "Unknown subject")
        if (!AlocApi.hasToken) {
            return@withContext SyncResult(0, 0, "No ALOC token in this build. Add the ALOC_TOKEN secret and rebuild.")
        }
        val before = qDao.countFor(subjectName)
        var calls = 0
        var stale = 0
        var error: String? = null
        while (calls < maxCalls && stale < 3) {
            val beforeBatch = qDao.countFor(subjectName)
            try {
                fetchBatch(key, subjectName)
            } catch (e: Exception) {
                error = e.message ?: "Could not reach ALOC"
                break
            }
            calls++
            val gained = qDao.countFor(subjectName) - beforeBatch
            stale = if (gained == 0) stale + 1 else 0
            onProgress(calls, maxCalls)
            delay(300)
        }
        SyncResult(qDao.countFor(subjectName) - before, calls, error)
    }
}

/** Raise this whenever app/src/main/assets/questions.json gains questions, so installed apps top up from it. */
private const val BUNDLE_VERSION = 3

/** Raise this whenever questions.json is refreshed with newer topics, so installed apps copy them onto the questions they already have. */
private const val BUNDLE_TOPICS_VERSION = 1

data class SyncResult(val added: Int, val calls: Int, val error: String?)
