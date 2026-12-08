@file:OptIn(ExperimentalMaterial3Api::class, ExperimentalLayoutApi::class)

package com.pastq.cbt.ui

import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.ExperimentalLayoutApi
import androidx.compose.foundation.layout.FlowRow
import androidx.compose.foundation.layout.fillMaxHeight
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.Button
import androidx.compose.material3.Card
import androidx.compose.material3.CardDefaults
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.FilterChip
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Scaffold
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.alpha
import androidx.compose.ui.draw.clip
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import com.pastq.cbt.data.Repository
import com.pastq.cbt.data.TopicShow
import com.pastq.cbt.data.TopicStat
import com.pastq.cbt.data.matching

/** Practice, step 2: pick a topic of the chosen subject (or all topics) and which of its questions to see. */
@Composable
fun TopicPickScreen(repo: Repository, onStart: () -> Unit, onBack: () -> Unit) {
    var stats by remember { mutableStateOf<List<TopicStat>?>(null) }
    var show by remember { mutableStateOf(TopicShow.All) }
    LaunchedEffect(Unit) {
        stats = repo.topicStats(Session.practiceSubject, Session.practiceType, Session.practiceYear)
    }
    fun start(topic: String) {
        Session.practiceTopic = topic
        Session.practiceShow = show
        onStart()
    }
    Scaffold(topBar = { BackBar("${Session.practiceSubject}: topics", onBack) }) { pad ->
        val list = stats
        when {
            list == null -> Box(Modifier.fillMaxSize().padding(pad), contentAlignment = Alignment.Center) { CircularProgressIndicator() }
            list.isEmpty() -> Column(Modifier.padding(pad).padding(16.dp), verticalArrangement = Arrangement.spacedBy(12.dp)) {
                Text("There are no topics for these questions yet.")
                Button(onClick = { start("") }, modifier = Modifier.fillMaxWidth()) { Text("Practise all questions") }
            }
            else -> Column(Modifier.fillMaxSize().padding(pad).padding(horizontal = 16.dp).verticalScroll(rememberScrollState())) {
                TopicPicker(
                    stats = list, selected = "", allLabel = "All topics", reviewedWord = false,
                    show = show, onShow = { show = it }, onPick = ::start,
                )
                Box(Modifier.height(16.dp))
            }
        }
    }
}

/**
 * The topic list used by practice and by theory: a search box (for long lists), the "Show" chips (practice only: [show] is null for
 * theory), an "All topics" row and one row per topic with its size and progress bar. A row with nothing to show under the chosen
 * "Show" filter is greyed out. Not lazy, so it can sit inside a scrolling column.
 */
@Composable
fun TopicPicker(
    stats: List<TopicStat>,
    selected: String,
    allLabel: String,
    reviewedWord: Boolean,
    show: TopicShow?,
    onShow: (TopicShow) -> Unit,
    onPick: (String) -> Unit,
) {
    var query by remember { mutableStateOf("") }
    val filter = show ?: TopicShow.All
    val shown = stats.filter { query.isBlank() || it.name.contains(query.trim(), ignoreCase = true) }
    Column(verticalArrangement = Arrangement.spacedBy(8.dp)) {
        if (stats.size > 6) {
            OutlinedTextField(
                value = query, onValueChange = { query = it }, singleLine = true,
                label = { Text("Search ${stats.size} topics") }, modifier = Modifier.fillMaxWidth(),
            )
        }
        if (show != null) {
            Text("Show", style = MaterialTheme.typography.titleSmall)
            FlowRow(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                TopicShow.entries.forEach { s ->
                    FilterChip(selected = show == s, onClick = { onShow(s) }, label = { Text(s.label) })
                }
            }
        }
        val total = stats.sumOf { it.n }
        TopicRow(
            title = allLabel, sub = "$total question${if (total == 1) "" else "s"}", fraction = -1f,
            selected = selected.isEmpty(), enabled = stats.sumOf { it.matching(filter) } > 0, onClick = { onPick("") },
        )
        shown.forEach { t ->
            val sub = buildString {
                append("${t.n} question${if (t.n == 1) "" else "s"}")
                if (t.tried > 0) append(if (reviewedWord) " · ${t.right} reviewed" else " · ${t.right}/${t.tried} right")
            }
            TopicRow(
                title = t.name, sub = sub, fraction = if (t.n > 0) t.right.toFloat() / t.n else 0f,
                selected = selected == t.name, enabled = t.matching(filter) > 0, onClick = { onPick(t.name) },
            )
        }
        if (shown.isEmpty()) Text("No topic matches your search.", style = MaterialTheme.typography.bodySmall)
    }
}

@Composable
private fun TopicRow(title: String, sub: String, fraction: Float, selected: Boolean, enabled: Boolean, onClick: () -> Unit) {
    val cs = MaterialTheme.colorScheme
    Card(
        colors = CardDefaults.cardColors(containerColor = if (selected) cs.primaryContainer else cs.surfaceVariant),
        modifier = Modifier.fillMaxWidth().alpha(if (enabled) 1f else 0.5f).clickable(enabled = enabled, onClick = onClick),
    ) {
        Column(Modifier.padding(12.dp), verticalArrangement = Arrangement.spacedBy(4.dp)) {
            Text(title, fontWeight = FontWeight.SemiBold, style = MaterialTheme.typography.bodyMedium)
            Text(sub, style = MaterialTheme.typography.bodySmall)
            if (fraction >= 0f) {
                Box(Modifier.fillMaxWidth().height(4.dp).clip(RoundedCornerShape(2.dp)).background(cs.outlineVariant)) {
                    Box(Modifier.fillMaxWidth(fraction.coerceIn(0f, 1f)).fillMaxHeight().background(cs.primary))
                }
            }
        }
    }
}
