@file:OptIn(ExperimentalLayoutApi::class, ExperimentalMaterial3Api::class)

package com.pastq.cbt.ui

import androidx.compose.foundation.border
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.ExperimentalLayoutApi
import androidx.compose.foundation.layout.FlowRow
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.lazy.itemsIndexed
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.Button
import androidx.compose.material3.Card
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.Scaffold
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.material3.TopAppBar
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.unit.dp
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import androidx.lifecycle.viewmodel.compose.viewModel
import androidx.lifecycle.viewmodel.initializer
import androidx.lifecycle.viewmodel.viewModelFactory
import com.pastq.cbt.data.LiveManager
import com.pastq.cbt.data.LiveResults
import com.pastq.cbt.data.Repository
import com.pastq.cbt.data.TopicShow
import com.pastq.cbt.data.ScoreStatus
import java.text.DateFormat
import java.util.Date

@Composable
fun PracticeScreen(repo: Repository, onBack: () -> Unit) {
    val vm: PracticeViewModel = viewModel(factory = viewModelFactory { initializer { PracticeViewModel(repo) } })
    val ctx = androidx.compose.ui.platform.LocalContext.current
    androidx.compose.runtime.LaunchedEffect(vm.questions) { QuestionImages.prefetch(ctx, vm.questions.map { it.image }) }
    Scaffold(topBar = { BackBar(when (Session.practiceRevision) { "saved" -> "Saved questions"; "wrong" -> "Questions I got wrong"; else -> Session.practiceSubject }, onBack) }) { pad ->
        when {
            vm.loading -> Column(Modifier.fillMaxSize().padding(pad), verticalArrangement = Arrangement.Center, horizontalAlignment = Alignment.CenterHorizontally) {
                CircularProgressIndicator()
            }
            vm.questions.isEmpty() -> Column(Modifier.padding(pad).padding(24.dp)) {
                Text("No questions match that filter. Go back and choose a different topic, type or year.")
            }
            else -> Column(Modifier.padding(pad).padding(16.dp).fillMaxSize(), verticalArrangement = Arrangement.SpaceBetween) {
                Column(Modifier.weight(1f).verticalScroll(rememberScrollState())) {
                    Text(
                        "Question ${vm.index + 1} of ${vm.questions.size}" + if (Session.practiceRevision.isNotEmpty()) "  ·  ${vm.questions[vm.index].subject}" else "",
                        style = MaterialTheme.typography.labelLarge,
                    )
                    if (vm.topic.isNotEmpty()) Text("Topic: ${vm.topic}", style = MaterialTheme.typography.labelMedium, color = MaterialTheme.colorScheme.primary)
                    QuestionCard(
                        q = vm.questions[vm.index],
                        picked = vm.picked[vm.index],
                        showAnswer = true,
                        onPick = vm::pick,
                        modifier = Modifier.padding(top = 8.dp),
                    )
                    val isSaved = vm.saved[vm.questions[vm.index].id] == true
                    TextButton(onClick = vm::toggleSaved) { Text(if (isSaved) "★ Saved for revision" else "☆ Save for revision") }
                }
                Row(Modifier.fillMaxWidth().padding(top = 8.dp), horizontalArrangement = Arrangement.spacedBy(12.dp)) {
                    OutlinedButton(
                        onClick = { vm.index -= 1 }, enabled = vm.index > 0, modifier = Modifier.weight(1f),
                    ) { Text("Previous") }
                    Button(
                        onClick = { vm.index += 1 }, enabled = vm.index < vm.questions.lastIndex, modifier = Modifier.weight(1f),
                    ) { Text("Next") }
                }
                if (vm.nextTopic.isNotEmpty() && vm.index == vm.questions.lastIndex) {
                    Button(onClick = vm::goNextTopic, modifier = Modifier.fillMaxWidth().padding(top = 8.dp)) {
                        Text("Next topic: ${vm.nextTopic}")
                    }
                }
            }
        }
    }
}

/** Light-weight numbered cell for the question jump grid (cheap enough for 180+ questions). Shared with SubjectNav.kt. */
@Composable
fun NumberCell(n: Int, current: Boolean, answered: Boolean, onClick: () -> Unit) {
    val cs = MaterialTheme.colorScheme
    // answered = solid fill; not answered = outlined in the warning colour so skipped questions stand out
    val bg = when { current -> cs.primary; answered -> cs.tertiary; else -> androidx.compose.ui.graphics.Color.Transparent }
    val fg = when { current -> cs.onPrimary; answered -> cs.onTertiary; else -> cs.error }
    val shape = RoundedCornerShape(8.dp)
    Box(
        Modifier.size(38.dp).clip(shape).background(bg)
            .then(if (!answered && !current) Modifier.border(1.5.dp, cs.error, shape) else Modifier)
            .clickable(onClick = onClick),
        contentAlignment = Alignment.Center,
    ) { Text("$n", color = fg, style = MaterialTheme.typography.labelMedium, fontWeight = if (answered || current) FontWeight.Bold else FontWeight.Normal) }
}

@Composable
private fun LegendDot(color: androidx.compose.ui.graphics.Color, outlined: Boolean, label: String) {
    val shape = RoundedCornerShape(4.dp)
    Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(4.dp)) {
        Box(Modifier.size(14.dp).clip(shape).then(if (outlined) Modifier.border(1.5.dp, color, shape) else Modifier.background(color)))
        Text(label, style = MaterialTheme.typography.labelSmall)
    }
}

@Composable
fun ExamScreen(repo: Repository, onFinished: () -> Unit) {
    val vm: ExamViewModel = viewModel(factory = viewModelFactory { initializer { ExamViewModel(repo) } })
    val ctx = androidx.compose.ui.platform.LocalContext.current
    androidx.compose.runtime.LaunchedEffect(vm.questions) { QuestionImages.prefetch(ctx, vm.questions.map { it.image }) }
    var confirm by remember { mutableStateOf(false) }

    LaunchedEffect(vm.finished) { if (vm.finished) onFinished() }

    // Timed exams are closed when the student leaves the app: the answers given so far are submitted and the exam cannot be resumed.
    val lifecycleOwner = androidx.lifecycle.compose.LocalLifecycleOwner.current
    val hostActivity = run {
        var c: android.content.Context? = ctx
        while (c is android.content.ContextWrapper && c !is android.app.Activity) c = c.baseContext
        c as? android.app.Activity
    }
    androidx.compose.runtime.DisposableEffect(lifecycleOwner) {
        val observer = androidx.lifecycle.LifecycleEventObserver { _, event ->
            if (event == androidx.lifecycle.Lifecycle.Event.ON_STOP && !vm.loading && vm.questions.isNotEmpty() &&
                !vm.finished && hostActivity?.isChangingConfigurations != true
            ) {
                Session.leftExam = true
                vm.submit()
            }
        }
        lifecycleOwner.lifecycle.addObserver(observer)
        onDispose { lifecycleOwner.lifecycle.removeObserver(observer) }
    }

    if (confirm) {
        val unanswered = vm.questions.size - vm.answers.size
        AlertDialog(
            onDismissRequest = { confirm = false },
            title = { Text("Submit exam?") },
            text = { Text(if (unanswered > 0) "You have $unanswered unanswered question(s)." else "You have answered every question.") },
            confirmButton = { TextButton(onClick = { confirm = false; vm.submit() }) { Text("Submit") } },
            dismissButton = { TextButton(onClick = { confirm = false }) { Text("Keep going") } },
        )
    }

    Scaffold(
        topBar = {
            TopAppBar(
                title = {
                    Text(
                        formatTime(vm.remaining),
                        color = if (vm.remaining < 300) MaterialTheme.colorScheme.error else MaterialTheme.colorScheme.onSurface,
                    )
                },
                actions = { TextButton(onClick = { confirm = true }) { Text("Submit") } },
            )
        },
    ) { pad ->
        when {
            vm.loading -> Column(Modifier.fillMaxSize().padding(pad), verticalArrangement = Arrangement.Center, horizontalAlignment = Alignment.CenterHorizontally) {
                CircularProgressIndicator()
            }
            vm.questions.isEmpty() -> Column(Modifier.padding(pad).padding(24.dp)) { Text("No questions could be loaded.") }
            else -> {
                // Each subject has its own tab and its own number boxes, numbered from 1 inside the subject.
                val groups = remember(vm.questions) { subjectGroups(vm.questions.map { it.subject }) }
                val g = groups.firstOrNull { vm.index in it.idxs } ?: groups.first()
                val lastIn = remember { mutableMapOf<String, Int>() }
                LaunchedEffect(vm.index) { lastIn[g.subject] = vm.index }
                val isDone: (Int) -> Boolean = { vm.answers[it] != null }
                val k = g.idxs.indexOf(vm.index)
                val gAnswered = g.idxs.count(isDone)
                Column(Modifier.padding(pad).fillMaxSize()) {
                    SubjectTabs(groups, g.subject, isDone, { t -> vm.index = lastIn[t.subject]?.takeIf { it in t.idxs } ?: t.idxs.first() })
                    Column(Modifier.padding(16.dp).fillMaxSize(), verticalArrangement = Arrangement.SpaceBetween) {
                        Column(Modifier.weight(1f).verticalScroll(rememberScrollState())) {
                            Text(
                                (if (groups.size > 1) "${g.subject} · " else "") + "Question ${k + 1} of ${g.idxs.size} · answered $gAnswered/${g.idxs.size}" +
                                    (if (groups.size > 1) " (${vm.answers.size}/${vm.questions.size} in all)" else ""),
                                style = MaterialTheme.typography.labelLarge,
                            )
                            QuestionCard(
                                q = vm.questions[vm.index],
                                picked = vm.answers[vm.index],
                                showAnswer = false,
                                onPick = vm::select,
                                modifier = Modifier.padding(top = 8.dp),
                            )
                            Text(if (groups.size > 1) "Jump to (${g.subject})" else "Jump to", style = MaterialTheme.typography.labelLarge, modifier = Modifier.padding(top = 16.dp))
                            Row(Modifier.padding(top = 4.dp), horizontalArrangement = Arrangement.spacedBy(14.dp)) {
                                LegendDot(MaterialTheme.colorScheme.tertiary, false, "Answered ($gAnswered)")
                                LegendDot(MaterialTheme.colorScheme.error, true, "Not answered (${g.idxs.size - gAnswered})")
                            }
                            if (gAnswered < g.idxs.size) {
                                TextButton(onClick = {
                                    val n = g.idxs.size
                                    val next = (1..n).map { g.idxs[(k + it) % n] }.firstOrNull { !isDone(it) }
                                    if (next != null) vm.index = next
                                }) { Text("Go to next unanswered") }
                            }
                            FlowRow(
                                Modifier.padding(top = 8.dp),
                                horizontalArrangement = Arrangement.spacedBy(6.dp),
                                verticalArrangement = Arrangement.spacedBy(6.dp),
                            ) {
                                g.idxs.forEachIndexed { n, gi ->
                                    NumberCell(n + 1, current = gi == vm.index, answered = isDone(gi)) { vm.index = gi }
                                }
                            }
                        }
                        Row(Modifier.fillMaxWidth().padding(top = 8.dp), horizontalArrangement = Arrangement.spacedBy(12.dp)) {
                            OutlinedButton(onClick = { vm.index -= 1 }, enabled = vm.index > 0, modifier = Modifier.weight(1f)) { Text("Previous") }
                            Button(onClick = { vm.index += 1 }, enabled = vm.index < vm.questions.lastIndex, modifier = Modifier.weight(1f)) { Text("Next") }
                        }
                    }
                }
            }
        }
    }
}

@Composable
fun ResultScreen(onHome: () -> Unit, onAccount: () -> Unit) {
    val scoreStatus by Session.scoreStatus.collectAsStateWithLifecycle()
    val outcome = Session.outcome
    val review = Session.review
    var subjectShown by remember { mutableStateOf("") }
    Scaffold(
        topBar = { TopAppBar(title = { Text("Result") }) },
        bottomBar = {
            androidx.compose.material3.Surface(tonalElevation = 3.dp, shadowElevation = 6.dp) {
                Button(onClick = onHome, modifier = Modifier.fillMaxWidth().padding(16.dp)) { Text("Back to home") }
            }
        },
    ) { pad ->
        if (outcome == null) {
            Column(Modifier.padding(pad).padding(24.dp)) { Text("No result to show.") }
            return@Scaffold
        }
        val pct = if (outcome.total == 0) 0 else outcome.correct * 100 / outcome.total
        LazyColumn(Modifier.padding(pad).padding(horizontal = 16.dp), verticalArrangement = Arrangement.spacedBy(16.dp)) {
            if (Session.leftExam) {
                item {
                    Card(Modifier.fillMaxWidth().padding(top = 8.dp)) {
                        Text(
                            "This exam was closed because you left the app. Only the answers you had given were marked. Stay in the app during a timed exam.",
                            Modifier.padding(16.dp), color = MaterialTheme.colorScheme.error, style = MaterialTheme.typography.bodyMedium,
                        )
                    }
                }
            }
            item {
                Column(Modifier.fillMaxWidth().padding(top = 8.dp), horizontalAlignment = Alignment.CenterHorizontally) {
                    Text("$pct%", style = MaterialTheme.typography.displayLarge, color = MaterialTheme.colorScheme.primary)
                    Text("${outcome.correct} / ${outcome.total} correct · ${formatTime(outcome.seconds)}")
                    Text(outcome.mode + " exam", style = MaterialTheme.typography.labelLarge)
                    outcome.breakdown.forEach { Text(it, style = MaterialTheme.typography.bodyMedium) }
                }
            }
            item {
                Card(Modifier.fillMaxWidth()) {
                    Column(Modifier.padding(16.dp), verticalArrangement = Arrangement.spacedBy(6.dp)) {
                        Text("Leaderboard", style = MaterialTheme.typography.titleSmall)
                        when (val st = scoreStatus) {
                            is ScoreStatus.SignedOut -> {
                                Text("Sign in to put this score on the daily, weekly and monthly leaderboards.")
                                OutlinedButton(onClick = onAccount) { Text("Sign in or create account") }
                            }
                            is ScoreStatus.Submitting -> Row(horizontalArrangement = Arrangement.spacedBy(12.dp), verticalAlignment = Alignment.CenterVertically) {
                                CircularProgressIndicator(Modifier.size(20.dp), strokeWidth = 2.dp)
                                Text("Checking your score...")
                            }
                            is ScoreStatus.TooShort -> Text("Only exams of 20 or more questions are ranked. This one had ${st.count}.")
                            is ScoreStatus.Failed -> Text(st.message, color = MaterialTheme.colorScheme.error)
                            is ScoreStatus.Done -> {
                                val r = st.reply
                                if (r.eligible) {
                                    val ranks = r.ranks
                                    fun place(v: Int?) = if (v == null) "-" else "#$v"
                                    Text("Verified score: ${r.correct}/${r.total} (${"%.1f".format(r.pct)}%)")
                                    Text("Today ${place(ranks?.day)}  ·  This week ${place(ranks?.week)}  ·  This month ${place(ranks?.month)}")
                                } else {
                                    Text(r.message ?: "This score can't be ranked.")
                                }
                            }
                            else -> Text("")
                        }
                    }
                }
            }
            item { Text("Review", style = MaterialTheme.typography.titleMedium) }
            // One subject at a time, numbered inside the subject. The chips show how many you got right in each.
            val groups = subjectGroups(review.map { it.q.subject })
            if (groups.isNotEmpty()) {
                val shown = groups.firstOrNull { it.subject == subjectShown } ?: groups.first()
                val right: (Int) -> Boolean = { review[it].picked != null && review[it].picked == review[it].q.answer.firstOrNull() }
                if (groups.size > 1) {
                    item { SubjectTabs(groups, shown.subject, right, { subjectShown = it.subject }) }
                }
                itemsIndexed(shown.idxs) { n, gi ->
                    val item = review[gi]
                    Text(
                        (if (groups.size > 1) "${shown.subject} · " else "") + "Question ${n + 1} of ${shown.idxs.size}",
                        style = MaterialTheme.typography.labelMedium, color = MaterialTheme.colorScheme.primary,
                    )
                    QuestionCard(q = item.q, picked = item.picked ?: item.q.answer.firstOrNull(), showAnswer = true, onPick = {})
                    if (item.picked == null) Text("Not answered", color = MaterialTheme.colorScheme.error)
                }
            }
        }
    }
}

@Composable
fun HistoryScreen(repo: Repository, onBack: () -> Unit) {
    val results by repo.results.collectAsStateWithLifecycle(initialValue = emptyList())
    val liveSaved = remember { runCatching { LiveManager.savedResults() }.getOrDefault(emptyList()) }
    var opened by remember { mutableStateOf<LiveResults?>(null) }
    val shown = opened
    if (shown != null) {
        LiveResultsContent(shown, onBack = { opened = null }, saved = true)
        return
    }
    Scaffold(topBar = { BackBar("My results", onBack) }) { pad ->
        if (results.isEmpty() && liveSaved.isEmpty()) {
            Column(Modifier.padding(pad).padding(24.dp)) { Text("No exams taken yet. Results are kept for 7 days.") }
        } else {
            LazyColumn(Modifier.padding(pad).padding(horizontal = 16.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
                items(liveSaved) { sv ->
                    val lr = sv.r
                    val pct = if (lr.total == 0) 0 else lr.correct * 100 / lr.total
                    Card(Modifier.fillMaxWidth().clickable { opened = lr }) {
                        Column(Modifier.padding(16.dp), verticalArrangement = Arrangement.spacedBy(2.dp)) {
                            Text("$pct%  (${lr.correct}/${lr.total})  ·  Live test", style = MaterialTheme.typography.titleMedium)
                            Text(lr.title.ifBlank { "Live test" }, style = MaterialTheme.typography.bodyMedium)
                            Text(
                                DateFormat.getDateTimeInstance().format(Date(sv.at)) + " · Tap to see questions and corrections",
                                style = MaterialTheme.typography.bodySmall,
                                color = MaterialTheme.colorScheme.onSurfaceVariant,
                            )
                        }
                    }
                }
                items(results) { r ->
                    val pct = if (r.total == 0) 0 else r.correct * 100 / r.total
                    Card(Modifier.fillMaxWidth()) {
                        Column(Modifier.padding(16.dp), verticalArrangement = Arrangement.spacedBy(2.dp)) {
                            Text(
                                "$pct%  (${r.correct}/${r.total})" + if (r.mode.isNotBlank()) "  ·  ${r.mode}" else "",
                                style = MaterialTheme.typography.titleMedium,
                            )
                            // Older results only have a title; newer ones list the subjects and per-subject scores.
                            Text(r.subjects.ifBlank { r.title }, style = MaterialTheme.typography.bodyMedium)
                            if (r.breakdown.isNotBlank()) Text(r.breakdown, style = MaterialTheme.typography.bodySmall)
                            Text(
                                DateFormat.getDateTimeInstance().format(Date(r.timestamp)) + " · " + formatTime(r.seconds),
                                style = MaterialTheme.typography.bodySmall,
                                color = MaterialTheme.colorScheme.onSurfaceVariant,
                            )
                        }
                    }
                }
            }
        }
    }
}


/** Revision: go over the questions that were answered wrong in practice, or that were saved with the star. */
@Composable
fun RevisionScreen(repo: Repository, onStart: () -> Unit, onBack: () -> Unit) {
    var wrong by remember { mutableStateOf<Int?>(null) }
    var saved by remember { mutableStateOf<Int?>(null) }
    androidx.compose.runtime.LaunchedEffect(Unit) {
        wrong = repo.questionsByIds(repo.revisionIds("wrong")).size
        saved = repo.questionsByIds(repo.revisionIds("saved")).size
    }
    Scaffold(topBar = { BackBar("Revision", onBack) }) { pad ->
        Column(Modifier.padding(pad).padding(16.dp), verticalArrangement = Arrangement.spacedBy(12.dp)) {
            Text("Go over the questions you got wrong or saved while practising. Save a question with the star button under it.", style = MaterialTheme.typography.bodyMedium)
            Button(
                onClick = { Session.practiceRevision = "wrong"; Session.practiceTopic = ""; Session.practiceShow = TopicShow.All; onStart() },
                enabled = (wrong ?: 0) > 0, modifier = Modifier.fillMaxWidth(),
            ) { Text("Questions I got wrong (${wrong ?: "…"})") }
            Text("A right answer takes a question off this list.", style = MaterialTheme.typography.bodySmall)
            Button(
                onClick = { Session.practiceRevision = "saved"; Session.practiceTopic = ""; Session.practiceShow = TopicShow.All; onStart() },
                enabled = (saved ?: 0) > 0, modifier = Modifier.fillMaxWidth(),
            ) { Text("Saved questions (${saved ?: "…"})") }
        }
    }
}
