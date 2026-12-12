package com.pastq.cbt.data

import androidx.room.Dao
import androidx.room.Database
import androidx.room.Insert
import androidx.room.OnConflictStrategy
import androidx.room.Query
import androidx.room.RoomDatabase
import kotlinx.coroutines.flow.Flow

@Dao
interface QuestionDao {
    @Query("SELECT COUNT(*) FROM questions")
    suspend fun count(): Int

    @Insert(onConflict = OnConflictStrategy.REPLACE)
    suspend fun insertAll(items: List<QuestionEntity>)

    /** Adds questions this phone does not have yet and leaves every stored question (and its review status) untouched. */
    @Insert(onConflict = OnConflictStrategy.IGNORE)
    suspend fun insertMissing(items: List<QuestionEntity>)

    /** Brings a stored question's content up to date (corrected key, section, picture, ...) and leaves its review status alone. */
    @Query("UPDATE questions SET question = :question, a = :a, b = :b, c = :c, d = :d, e = :e, answer = :answer, section = :section, solution = :solution, image = :image WHERE id = :id")
    suspend fun updateContent(id: String, question: String, a: String, b: String, c: String, d: String, e: String, answer: String, section: String, solution: String, image: String)

    @Query("UPDATE questions SET reviewStatus = 'ok' WHERE reviewStatus = 'disputed'")
    suspend fun clearDisputed()

    @Query("UPDATE questions SET reviewStatus = 'disputed' WHERE id IN (:ids)")
    suspend fun markDisputed(ids: List<String>)

    @Query("SELECT COUNT(*) FROM questions WHERE subject = :subject")
    suspend fun countFor(subject: String): Int

    @Query("SELECT subject, COUNT(*) AS count FROM questions GROUP BY subject ORDER BY subject")
    fun subjectCounts(): Flow<List<SubjectCount>>

    @Query("SELECT DISTINCT type FROM questions WHERE subject = :subject AND type != '' ORDER BY type")
    suspend fun types(subject: String): List<String>

    @Query("SELECT DISTINCT year FROM questions WHERE subject = :subject AND year != '' ORDER BY year DESC")
    suspend fun years(subject: String): List<String>

    /** Practice list: empty-string filter means "any". [types] is a comma-separated list such as "utme,wassce". */
    @Query(
        "SELECT * FROM questions WHERE subject = :subject " +
            "AND (:types = '' OR instr(',' || :types || ',', ',' || type || ',') > 0) " +
            "AND (:year = '' OR year = :year) " +
            "AND (:topic = '' OR topic = :topic) ORDER BY RANDOM()"
    )
    suspend fun practice(subject: String, types: String, year: String, topic: String): List<QuestionEntity>

    @Query("SELECT * FROM questions WHERE id IN (:ids)")
    suspend fun byIds(ids: List<String>): List<QuestionEntity>

    /** Ids and topics of the questions that have a topic, for the same filters as [practice] (topic list with counts). */
    @Query(
        "SELECT id, topic FROM questions WHERE subject = :subject AND topic != '' " +
            "AND (:types = '' OR instr(',' || :types || ',', ',' || type || ',') > 0) " +
            "AND (:year = '' OR year = :year)"
    )
    suspend fun topicIds(subject: String, types: String, year: String): List<TopicId>

    @Query("SELECT COUNT(*) FROM questions WHERE subject = :subject AND topic != ''")
    suspend fun topicCount(subject: String): Int

    @Query("UPDATE questions SET topic = :topic WHERE id = :id")
    suspend fun updateTopic(id: String, topic: String)

    /** Random draw for exams. [types] is empty for "any" or a comma-separated list such as "utme,wassce". */
    @Query(
        "SELECT * FROM questions WHERE subject = :subject " +
            "AND (:types = '' OR instr(',' || :types || ',', ',' || type || ',') > 0) " +
            "ORDER BY RANDOM() LIMIT :limit"
    )
    suspend fun random(subject: String, types: String, limit: Int): List<QuestionEntity>
}

@Dao
interface ResultDao {
    @Insert
    suspend fun insert(result: ExamResultEntity)

    @Query("DELETE FROM results WHERE timestamp < :cutoff")
    suspend fun deleteBefore(cutoff: Long)

    @Query("SELECT * FROM results ORDER BY timestamp DESC")
    fun all(): Flow<List<ExamResultEntity>>
}

@Database(entities = [QuestionEntity::class, ExamResultEntity::class], version = 6, exportSchema = false)
abstract class AppDatabase : RoomDatabase() {
    abstract fun questions(): QuestionDao
    abstract fun results(): ResultDao
}
