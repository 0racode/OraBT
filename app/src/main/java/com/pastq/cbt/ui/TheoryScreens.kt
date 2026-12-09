package com.pastq.cbt.ui

import androidx.activity.compose.BackHandler
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.ExperimentalLayoutApi
import androidx.compose.foundation.layout.FlowRow
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.itemsIndexed
import androidx.compose.foundation.clickable
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.Button
import androidx.compose.material3.Card
import androidx.compose.material3.CardDefaults
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.FilterChip
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.Scaffold
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.platform.LocalUriHandler
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import com.pastq.cbt.data.TheoryApi
import com.pastq.cbt.data.TheoryProgress
import com.pastq.cbt.data.TopicOrder
import com.pastq.cbt.data.TopicStat
import com.pastq.cbt.data.nextTopicAfter
import com.pastq.cbt.data.orderTopics
import com.pastq.cbt.data.TheoryRow
import com.pastq.cbt.data.examTypeLabel
import kotlinx.coroutines.launch

private enum class TheoryStage { Setup, List, Question }

private fun kindLabel(k: String) = when (k) {
    "theory" -> "Theory"
    "practical" -> "Practical"
    else -> k.replaceFirstChar { it.uppercase() }
}

private fun metaOf(q: TheoryRow) = listOfNotNull(
    q.exam_type.takeIf { it.isNotBlank() }?.let(::examTypeLabel),
    q.year.takeIf { it.isNotBlank() },
    q.number.takeIf { it.isNotBlank() }?.let { "Question $it" },
    kindLabel(q.kind),
).joinToString(" · ")

/**
 * Theory & practical past questions. Practice only: nothing is marked, scored or saved, and it is not part of the CBT exam.
 * The student works the question on paper, then taps Show answer. Mirrors the web app's Theory & practical section.
 */
@OptIn(ExperimentalMaterial3Api::class, ExperimentalLayoutApi::class)
@Composable
fun TheoryScreen(onBack: () -> Unit) {
    val context = LocalContext.current
    val scope = rememberCoroutineScope()
    var stage by remember { mutableStateOf(TheoryStage.Setup) }
    var loading by remember { mutableStateOf(true) }
    var starting by remember { mutableStateOf(false) }
    var error by remember { mutableStateOf<String?>(null) }
    var offline by remember { mutableStateOf(false) }
    var reload by remember { mutableIntStateOf(0) }
    var index by remember { mutableStateOf<List<TheoryRow>>(emptyList()) }
    var subject by remember { mutableStateOf("") }
    var kind by remember { mutableStateOf("") }
    var examType by remember { mutableStateOf("") }
    var year by remember { mutableStateOf("") }
    var list by remember { mutableStateOf<List<TheoryRow>>(emptyList()) }
    var pos by remember { mutableIntStateOf(0) }
    var topic by remember { mutableStateOf("") }
    var allRows by remember { mutableStateOf<List<TheoryRow>>(emptyList()) }
    var topicOrder by remember { mutableStateOf<List<String>>(emptyList()) }
    val progress = remember { TheoryProgress(context) }
    var reviewed by remember { mutableStateOf(progress.reviewed()) }

    // Keep the topics in syllabus order (a saved copy works offline).
    LaunchedEffect(subject) {
        if (subject.isNotEmpty()) {
            topicOrder = TopicOrder.get(context, subject)
            TopicOrder.refresh(context, subject)
            topicOrder = TopicOrder.get(context, subject)
        }
    }

    LaunchedEffect(reload) {
        loading = true; error = null
        try {
            val (rows, fromCache) = TheoryApi.index(context)
            index = rows; offline = fromCache
        } catch (e: Exception) {
            error = "Theory questions need an internet connection the first time you open them."
        }
        loading = false
    }

    BackHandler(enabled = stage != TheoryStage.Setup) {
        stage = if (stage == TheoryStage.Question) TheoryStage.List else TheoryStage.Setup
    }

    fun matchesNoTopic(r: TheoryRow) =
        (kind.isEmpty() || r.kind == kind) && (examType.isEmpty() || r.exam_type == examType) && (year.isEmpty() || r.year == year)

    fun matches(r: TheoryRow) = matchesNoTopic(r) && (topic.isEmpty() || r.topic == topic)

    // Topics of this subject (under the paper, exam type and year chosen), in syllabus order, with how many answers were looked at.
    val topicStats: List<TopicStat> = if (subject.isEmpty()) emptyList() else orderTopics(
        index.filter { it.subject == subject && it.topic.isNotEmpty() && matchesNoTopic(it) }
            .groupBy { it.topic }
            .map { (name, rows) -> rows.count { it.id in reviewed }.let { seen -> TopicStat(name, rows.size, seen, seen) } },
        { it.name }, topicOrder,
    )

    when (stage) {
        TheoryStage.Setup -> {
            val inSubject = if (subject.isEmpty()) emptyList() else index.filter { it.subject == subject }
            val matching = inSubject.count(::matches)
            Scaffold(
                topBar = { BackBar("Theory & practical", onBack) },
                bottomBar = {
                    if (!loading && error == null && index.isNotEmpty()) BottomActionBar {
                        Text(
                            if (subject.isEmpty()) "Pick a subject to start" else "$matching question${if (matching == 1) "" else "s"} match",
                            style = MaterialTheme.typography.bodySmall,
                        )
                        Button(
                            onClick = {
                                scope.launch {
                                    starting = true
                                    try {
                                        allRows = TheoryApi.subject(context, subject)
                                        list = allRows.filter(::matches)
                                        pos = 0
                                        stage = TheoryStage.List
                                    } catch (e: Exception) {
                                        error = "Could not load this subject. Check your internet connection and try again."
                                    }
                                    starting = false
                                }
                            },
                            enabled = matching > 0 && !starting,
                            modifier = Modifier.fillMaxWidth(),
                        ) { Text(if (starting) "Loading…" else "Show questions") }
                    }
                },
            ) { pad ->
                Column(Modifier.fillMaxSize().padding(pad).padding(16.dp).verticalScroll(rememberScrollState()), verticalArrangement = Arrangement.spacedBy(12.dp)) {
                    when {
                        loading -> Box(Modifier.fillMaxWidth().padding(24.dp), contentAlignment = Alignment.Center) { CircularProgressIndicator() }
                        index.isEmpty() && error == null ->
                            Text("Theory and practical past questions are being added. Please check back soon.")
                        else -> {
                            error?.let {
                                Text(it, color = MaterialTheme.colorScheme.error)
                                if (index.isEmpty()) OutlinedButton(onClick = { reload++ }) { Text("Try again") }
                            }
                            if (index.isNotEmpty()) {
                                Text(
                                    "Work the question on paper first, then check the answer here. Nothing is marked or saved." +
                                        if (offline) " You are offline, so this is the list from your last visit." else "",
                                    style = MaterialTheme.typography.bodySmall,
                                )
                                Text("Subject", style = MaterialTheme.typography.titleMedium)
                                val subjects = index.groupingBy { it.subject }.eachCount().toSortedMap()
                                FlowRow(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                                    subjects.forEach { (name, count) ->
                                        FilterChip(
                                            selected = subject == name,
                                            onClick = { subject = name; kind = ""; examType = ""; year = ""; topic = "" },
                                            label = { Text("$name ($count)") },
                                        )
                                    }
                                }
                                if (subject.isNotEmpty()) {
                                    val kinds = inSubject.map { it.kind }.distinct().sorted()
                                    val types = inSubject.map { it.exam_type }.filter { it.isNotBlank() }.distinct().sorted()
                                    val years = inSubject.map { it.year }.filter { it.isNotBlank() }.distinct().sortedDescending()
                                    if (kinds.size > 1) {
                                        Text("Paper", style = MaterialTheme.typography.titleMedium)
                                        FlowRow(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                                            FilterChip(selected = kind.isEmpty(), onClick = { kind = "" }, label = { Text("Any") })
                                            kinds.forEach { k -> FilterChip(selected = kind == k, onClick = { kind = k }, label = { Text(kindLabel(k)) }) }
                                        }
                                    }
                                    if (types.isNotEmpty()) {
                                        Text("Exam type", style = MaterialTheme.typography.titleMedium)
                                        FlowRow(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                                            FilterChip(selected = examType.isEmpty(), onClick = { examType = "" }, label = { Text("Any") })
                                            types.forEach { t -> FilterChip(selected = examType == t, onClick = { examType = t }, label = { Text(examTypeLabel(t)) }) }
                                        }
                                    }
                                    if (years.isNotEmpty()) {
                                        Text("Year", style = MaterialTheme.typography.titleMedium)
                                        FlowRow(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                                            FilterChip(selected = year.isEmpty(), onClick = { year = "" }, label = { Text("Any") })
                                            years.forEach { y -> FilterChip(selected = year == y, onClick = { year = y }, label = { Text(y) }) }
                                        }
                                    }
                                    if (topicStats.isNotEmpty()) {
                                        Text("Topic", style = MaterialTheme.typography.titleMedium)
                                        TopicPicker(
                                            stats = topicStats, selected = topic, allLabel = "All topics", reviewedWord = true,
                                            show = null, onShow = {}, onPick = { topic = it },
                                        )
                                    }
                                }
                            }
                        }
                    }
                }
            }
        }

        TheoryStage.List -> Scaffold(topBar = { BackBar(subject, onBack = { stage = TheoryStage.Setup }) }) { pad ->
            if (list.isEmpty()) {
                Text("No questions to show. Go back and pick a subject.", Modifier.padding(pad).padding(16.dp))
            } else {
                LazyColumn(Modifier.fillMaxSize().padding(pad), contentPadding = androidx.compose.foundation.layout.PaddingValues(16.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
                    item {
                        Text("${list.size} question${if (list.size == 1) "" else "s"}. Tap one to open it.", style = MaterialTheme.typography.bodySmall)
                    }
                    itemsIndexed(list, key = { _, q -> q.id }) { i, q ->
                        val text = Html.plain(q.question.ifBlank { q.partList().firstOrNull()?.text.orEmpty() }).replace(Regex("\\s+"), " ").trim()
                        Card(Modifier.fillMaxWidth().clickable { pos = i; stage = TheoryStage.Question }) {
                            Column(Modifier.padding(12.dp), verticalArrangement = Arrangement.spacedBy(4.dp)) {
                                Text((if (q.id in reviewed) "✓ " else "") + metaOf(q), fontWeight = FontWeight.SemiBold, style = MaterialTheme.typography.bodyMedium)
                                Text(if (text.length > 120) text.take(120) + "…" else text, style = MaterialTheme.typography.bodySmall)
                            }
                        }
                    }
                    val next = nextTopicAfter(topicStats.map { it.name }, topic)
                    if (next.isNotEmpty()) item {
                        Button(
                            onClick = {
                                topic = next
                                list = allRows.filter { matchesNoTopic(it) && it.topic == next }
                                pos = 0
                            },
                            modifier = Modifier.fillMaxWidth(),
                        ) { Text("Next topic: $next") }
                    }
                }
            }
        }

        TheoryStage.Question -> TheoryQuestion(
            list = list, pos = pos,
            onPos = { pos = it },
            onBack = { stage = TheoryStage.List },
            title = subject,
            onShown = { id -> progress.markReviewed(id); reviewed = reviewed + id },
        )
    }
}

@Composable
private fun TheoryQuestion(list: List<TheoryRow>, pos: Int, onPos: (Int) -> Unit, onBack: () -> Unit, title: String, onShown: (String) -> Unit) {
    val base = list[pos]
    // The answer is hidden again whenever the student moves to another question.
    var shown by remember(base.id) { mutableStateOf(false) }
    // A question without an answer gets one drafted on the server when the student taps Show answer (see TheoryApi.ask).
    var asked by remember(base.id) { mutableStateOf<com.pastq.cbt.data.TheoryAsk?>(null) }
    var asking by remember(base.id) { mutableStateOf(false) }
    val scope = rememberCoroutineScope()
    val q = asked?.takeIf { it.answer.isNotBlank() }?.let { base.copy(answer = it.answer, answer_status = it.answer_status) } ?: base
    val parts = remember(q.id) { q.partList() }
    val uriHandler = LocalUriHandler.current
    Scaffold(
        topBar = { BackBar(title, onBack) },
        bottomBar = {
            BottomActionBar {
                if (shown) OutlinedButton(onClick = { shown = false }, modifier = Modifier.fillMaxWidth()) { Text("Hide answer") }
                else Button(onClick = {
                    shown = true
                    onShown(base.id)
                    if (!base.hasAnswer() && base.image.isBlank() && asked == null && !asking) {
                        asking = true
                        scope.launch { asked = TheoryApi.ask(base.id) ?: com.pastq.cbt.data.TheoryAsk(pending = true, reason = "offline"); asking = false }
                    }
                }, modifier = Modifier.fillMaxWidth()) { Text("Show answer") }
                Row(horizontalArrangement = Arrangement.spacedBy(12.dp)) {
                    OutlinedButton(onClick = { onPos(pos - 1) }, enabled = pos > 0, modifier = Modifier.weight(1f)) { Text("Previous") }
                    OutlinedButton(onClick = { onPos(pos + 1) }, enabled = pos < list.lastIndex, modifier = Modifier.weight(1f)) { Text("Next") }
                }
            }
        },
    ) { pad ->
        Column(Modifier.fillMaxSize().padding(pad).padding(16.dp).verticalScroll(rememberScrollState()), verticalArrangement = Arrangement.spacedBy(12.dp)) {
            Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.SpaceBetween) {
                Text("${pos + 1} of ${list.size}", style = MaterialTheme.typography.bodySmall)
                Text(metaOf(q), style = MaterialTheme.typography.bodySmall)
            }
            if (q.topic.isNotBlank()) Text("Topic: ${q.topic}", style = MaterialTheme.typography.labelMedium, color = MaterialTheme.colorScheme.primary)
            if (q.specimens.isNotBlank()) {
                Card(colors = CardDefaults.cardColors(containerColor = MaterialTheme.colorScheme.secondaryContainer)) {
                    Column(Modifier.padding(12.dp), verticalArrangement = Arrangement.spacedBy(4.dp)) {
                        Text("List of specimens", fontWeight = FontWeight.Bold)
                        Text(
                            "Your school sets these out for the practical and labels them A, B, C… If you practise alone, picture each one.",
                            style = MaterialTheme.typography.bodySmall,
                        )
                        HtmlText(q.specimens)
                    }
                }
            }
            if (q.question.isNotBlank()) HtmlText(q.question, style = MaterialTheme.typography.bodyLarge)
            QuestionImage(q.image)
            parts.forEach { p ->
                Card(Modifier.fillMaxWidth()) {
                    Column(Modifier.padding(12.dp), verticalArrangement = Arrangement.spacedBy(6.dp)) {
                        val marks = p.marks.takeIf { it.isNotBlank() }?.let { m -> "  [$m mark${if (m == "1") "" else "s"}]" }.orEmpty()
                        HtmlText(p.text, prefix = if (p.label.isNotBlank()) "(${p.label}) " else "", suffix = marks)
                        if (shown && p.answer.isNotBlank()) {
                            Card(colors = CardDefaults.cardColors(containerColor = MaterialTheme.colorScheme.secondaryContainer)) {
                                Column(Modifier.padding(10.dp)) {
                                    Text("Answer", fontWeight = FontWeight.Bold)
                                    HtmlText(p.answer)
                                }
                            }
                        }
                    }
                }
            }
            if (shown) {
                if (q.answer.isNotBlank()) {
                    if (q.isAiDraft) {
                        Card(colors = CardDefaults.cardColors(containerColor = MaterialTheme.colorScheme.errorContainer)) {
                            Text(
                                "AI-drafted answer, not yet checked by a teacher. Compare it with your textbook or teacher.",
                                Modifier.padding(10.dp), style = MaterialTheme.typography.bodySmall,
                            )
                        }
                    }
                    Card(colors = CardDefaults.cardColors(containerColor = MaterialTheme.colorScheme.primaryContainer)) {
                        Column(Modifier.padding(12.dp)) {
                            Text(if (parts.isNotEmpty()) "Model answer" else "Answer", fontWeight = FontWeight.Bold)
                            HtmlText(q.answer)
                        }
                    }
                    QuestionImage(q.answer_image)
                } else if (asking) {
                    Row(Modifier.padding(10.dp), verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(12.dp)) {
                        CircularProgressIndicator(Modifier.size(24.dp), strokeWidth = 2.dp)
                        Text("Preparing an answer… this can take a few seconds.")
                    }
                } else if (!q.hasAnswer()) {
                    Card(colors = CardDefaults.cardColors(containerColor = MaterialTheme.colorScheme.errorContainer)) {
                        Text(
                            if (asked?.pending == true && asked?.reason != "picture") "The answer isn't ready yet. Please try again a little later."
                            else "No model answer has been added for this question yet.",
                            Modifier.padding(10.dp),
                        )
                    }
                }
            }
            if (q.source.isNotBlank()) {
                val link = q.source_url.takeIf { it.startsWith("https://") }
                Text(
                    "Source: ${q.source}",
                    style = MaterialTheme.typography.bodySmall,
                    color = if (link != null) MaterialTheme.colorScheme.primary else androidx.compose.ui.graphics.Color.Unspecified,
                    modifier = if (link != null) Modifier.clickable { runCatching { uriHandler.openUri(link) } } else Modifier,
                )
            }
        }
    }
}
