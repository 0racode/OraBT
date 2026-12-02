@file:OptIn(ExperimentalMaterial3Api::class)

package com.pastq.cbt.ui

import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.material3.Button
import androidx.compose.material3.Card
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Scaffold
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateListOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.setValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import com.pastq.cbt.data.LiveManager
import com.pastq.cbt.data.TheoryAdmin
import com.pastq.cbt.data.TheoryRow
import com.pastq.cbt.data.TheoryStatus
import com.pastq.cbt.data.examTypeLabel
import com.pastq.cbt.data.friendlyMessage
import kotlinx.coroutines.launch

/**
 * Main admin: reads the AI-drafted model answers of theory and practical questions, edits them if needed and confirms them
 * (confirmed answers lose the "AI-drafted" warning that students see) or discards them so they can be drafted again.
 */
@Composable
fun AdminTheoryReviewScreen(onBack: () -> Unit) {
    val admin by LiveManager.admin.collectAsStateWithLifecycle()
    val rows = remember { mutableStateListOf<TheoryRow>() }
    var status by remember { mutableStateOf<TheoryStatus?>(null) }
    var loading by remember { mutableStateOf(false) }
    var more by remember { mutableStateOf(true) }
    var error by remember { mutableStateOf<String?>(null) }
    val scope = rememberCoroutineScope()

    LaunchedEffect(admin) { if (admin == null) onBack() }

    // Confirmed and discarded drafts leave the server's list, so the next page starts after the ones still shown here.
    suspend fun loadMore() {
        loading = true
        try {
            val page = TheoryAdmin.drafts(rows.size)
            rows.addAll(page.filter { p -> rows.none { it.id == p.id } })
            more = page.size >= 20
            error = null
        } catch (e: Exception) {
            error = e.friendlyMessage()
        }
        loading = false
    }

    suspend fun loadStatus() {
        runCatching { TheoryAdmin.status() }.onSuccess { status = it }
    }

    LaunchedEffect(Unit) { loadMore(); loadStatus() }

    Scaffold(topBar = { BackBar("Theory answers", onBack) }) { pad ->
        LazyColumn(
            Modifier.fillMaxSize().padding(pad).padding(horizontal = 16.dp),
            verticalArrangement = Arrangement.spacedBy(12.dp),
            contentPadding = PaddingValues(vertical = 12.dp),
        ) {
            item {
                Column(verticalArrangement = Arrangement.spacedBy(4.dp)) {
                    status?.let {
                        Text(
                            "${it.ai_draft} drafts waiting · ${it.confirmed} confirmed · ${it.no_answer} still without an answer",
                            style = MaterialTheme.typography.bodyMedium, fontWeight = FontWeight.Bold,
                        )
                    }
                    Text(
                        "Read each AI draft, fix it if needed, then confirm. Confirmed answers no longer carry the AI-drafted warning for students. Questions the AI was unsure about come first.",
                        style = MaterialTheme.typography.bodySmall,
                    )
                    error?.let { Text(it, color = MaterialTheme.colorScheme.error) }
                }
            }
            if (rows.isEmpty() && !loading && !more && error == null) {
                item { Text("No drafts waiting. New ones appear as the AI works through the questions.") }
            }
            items(rows, key = { it.id }) { q ->
                TheoryDraftCard(q) {
                    rows.remove(q)
                    scope.launch { loadStatus() }
                }
            }
            item {
                if (loading) CircularProgressIndicator()
                else if (more) OutlinedButton(onClick = { scope.launch { loadMore() } }, modifier = Modifier.fillMaxWidth()) { Text("Load more") }
            }
        }
    }
}

@Composable
private fun TheoryDraftCard(q: TheoryRow, onDone: () -> Unit) {
    val parts = remember(q.id) { q.partList() }
    var text by remember(q.id) { mutableStateOf(q.answer) }
    var busy by remember(q.id) { mutableStateOf(false) }
    var error by remember(q.id) { mutableStateOf<String?>(null) }
    val scope = rememberCoroutineScope()
    val edited = text.trim() != q.answer.trim()
    val meta = listOfNotNull(
        q.subject.takeIf { it.isNotBlank() },
        q.exam_type.takeIf { it.isNotBlank() }?.let(::examTypeLabel),
        q.year.takeIf { it.isNotBlank() },
        q.number.takeIf { it.isNotBlank() }?.let { "Q$it" },
        q.kind.replaceFirstChar { it.uppercase() },
    ).joinToString(" · ")

    Card(Modifier.fillMaxWidth()) {
        Column(Modifier.padding(14.dp), verticalArrangement = Arrangement.spacedBy(10.dp)) {
            Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.SpaceBetween) {
                Text(meta, style = MaterialTheme.typography.bodySmall, modifier = Modifier.weight(1f))
                if (q.review_status == "unsure") {
                    Text("AI unsure", color = MaterialTheme.colorScheme.error, fontWeight = FontWeight.Bold, style = MaterialTheme.typography.bodySmall)
                }
            }
            if (q.question.isNotBlank()) HtmlText(q.question, style = MaterialTheme.typography.bodyMedium)
            parts.forEach { p ->
                HtmlText(p.text, prefix = if (p.label.isNotBlank()) "(${p.label}) " else "", style = MaterialTheme.typography.bodyMedium)
            }
            Text("Draft answer", fontWeight = FontWeight.Bold, style = MaterialTheme.typography.labelLarge)
            OutlinedTextField(
                value = text, onValueChange = { text = it },
                modifier = Modifier.fillMaxWidth(), minLines = 4, enabled = !busy,
            )
            error?.let { Text(it, color = MaterialTheme.colorScheme.error, style = MaterialTheme.typography.bodySmall) }
            Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                Button(
                    enabled = !busy && text.isNotBlank(),
                    onClick = {
                        busy = true; error = null
                        scope.launch {
                            try { TheoryAdmin.confirm(q.id, if (edited) text.trim() else null); onDone() }
                            catch (e: Exception) { error = e.friendlyMessage(); busy = false }
                        }
                    },
                ) { Text(if (edited) "Save & confirm" else "Confirm") }
                OutlinedButton(
                    enabled = !busy,
                    onClick = {
                        busy = true; error = null
                        scope.launch {
                            try { TheoryAdmin.discard(q.id); onDone() }
                            catch (e: Exception) { error = e.friendlyMessage(); busy = false }
                        }
                    },
                ) { Text("Discard", color = MaterialTheme.colorScheme.error) }
            }
        }
    }
}
