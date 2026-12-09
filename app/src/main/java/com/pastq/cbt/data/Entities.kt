package com.pastq.cbt.data

import androidx.room.ColumnInfo
import androidx.room.Entity
import androidx.room.Index
import androidx.room.PrimaryKey
import kotlinx.serialization.SerialName
import kotlinx.serialization.Serializable

/** One past question. [id] is "<subjectKey>-<number>", e.g. "chemistry-12". */
@Serializable
@Entity(tableName = "questions", indices = [Index("subject"), Index("type"), Index("year")])
data class QuestionEntity(
    @PrimaryKey val id: String,
    val subject: String,
    val question: String,
    val a: String,
    val b: String,
    val c: String,
    val d: String,
    @ColumnInfo(defaultValue = "''") val e: String = "",
    val answer: String,
    val section: String = "",
    val solution: String = "",
    val type: String = "",
    val year: String = "",
    /** Result of the AI answer-key check: unchecked, ok, disputed, unverifiable or confirmed. */
    @SerialName("review_status") @ColumnInfo(defaultValue = "'unchecked'") val reviewStatus: String = "unchecked",
    /** Picture URL(s) for questions that need a diagram, one per line. */
    @ColumnInfo(defaultValue = "''") val image: String = "",
    /** Syllabus topic of the question (e.g. "Basic Ecological Concepts"); empty when the subject has no topic list or the phone has not got it yet. */
    @ColumnInfo(defaultValue = "''") val topic: String = "",
) {
    fun optionText(letter: Char): String = when (letter) {
        'a' -> a
        'b' -> b
        'c' -> c
        'd' -> d
        else -> e
    }
}

@Entity(tableName = "results")
data class ExamResultEntity(
    @PrimaryKey(autoGenerate = true) val id: Long = 0,
    val title: String,
    val total: Int,
    val correct: Int,
    val seconds: Int,
    val timestamp: Long,
    @ColumnInfo(defaultValue = "''") val mode: String = "",
    @ColumnInfo(defaultValue = "''") val subjects: String = "",
    @ColumnInfo(defaultValue = "''") val breakdown: String = "",
)

data class SubjectCount(val subject: String, val count: Int)

/** A question's id and topic only (used to count and order topics without loading whole questions). */
data class TopicId(val id: String, val topic: String)
