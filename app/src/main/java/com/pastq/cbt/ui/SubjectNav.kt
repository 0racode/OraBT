@file:OptIn(ExperimentalMaterial3Api::class)

package com.pastq.cbt.ui

import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.lazy.LazyRow
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.lazy.itemsIndexed
import androidx.compose.foundation.lazy.rememberLazyListState
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.FilterChip
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.ui.Modifier
import androidx.compose.ui.unit.dp

/** One subject's questions: their positions in the full list, in order. */
data class SubjectGroup(val subject: String, val idxs: List<Int>)

/** Groups questions by subject, in the order each subject first appears. A blank subject is shown as "Questions". */
fun subjectGroups(subjects: List<String>): List<SubjectGroup> {
    val m = LinkedHashMap<String, MutableList<Int>>()
    subjects.forEachIndexed { i, s -> m.getOrPut(s.trim().ifEmpty { "Questions" }) { mutableListOf() }.add(i) }
    return m.map { SubjectGroup(it.key, it.value) }
}

/** One chip per subject with how many of its questions are done (answered, or answered correctly in the corrections). Hidden for one subject. */
@Composable
fun SubjectTabs(
    groups: List<SubjectGroup>,
    current: String,
    done: (Int) -> Boolean,
    onSelect: (SubjectGroup) -> Unit,
    modifier: Modifier = Modifier,
) {
    if (groups.size < 2) return
    LazyRow(
        modifier.fillMaxWidth().padding(vertical = 4.dp),
        contentPadding = PaddingValues(horizontal = 12.dp),
        horizontalArrangement = Arrangement.spacedBy(6.dp),
    ) {
        items(groups) { g ->
            FilterChip(
                selected = g.subject == current,
                onClick = { onSelect(g) },
                label = { Text("${g.subject}  ${g.idxs.count(done)}/${g.idxs.size}") },
            )
        }
    }
}

/** The number boxes of ONE subject, numbered from 1 inside it. Answered = filled, not answered = red outline. */
@Composable
fun SubjectNumberRow(
    group: SubjectGroup,
    currentIdx: Int,
    done: (Int) -> Boolean,
    onPick: (Int) -> Unit,
    modifier: Modifier = Modifier,
) {
    val state = rememberLazyListState()
    val pos = group.idxs.indexOf(currentIdx)
    LaunchedEffect(group.subject, pos) { if (pos >= 0) state.animateScrollToItem(pos) }
    LazyRow(
        modifier.fillMaxWidth().padding(vertical = 4.dp),
        state = state,
        contentPadding = PaddingValues(horizontal = 12.dp),
        horizontalArrangement = Arrangement.spacedBy(6.dp),
    ) {
        itemsIndexed(group.idxs) { k, gi ->
            NumberCell(k + 1, current = gi == currentIdx, answered = done(gi)) { onPick(gi) }
        }
    }
}
