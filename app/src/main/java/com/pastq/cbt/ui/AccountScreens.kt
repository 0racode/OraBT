@file:OptIn(ExperimentalMaterial3Api::class)

package com.pastq.cbt.ui

import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.itemsIndexed
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.Button
import androidx.compose.material3.Card
import androidx.compose.material3.CardDefaults
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.FilterChip
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Scaffold
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.input.KeyboardType
import androidx.compose.ui.text.input.PasswordVisualTransformation
import androidx.compose.ui.unit.dp
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import com.pastq.cbt.data.AuthManager
import com.pastq.cbt.data.AuthReply
import com.pastq.cbt.data.LeaderRow
import com.pastq.cbt.data.Repository
import com.pastq.cbt.data.friendlyMessage
import kotlinx.coroutines.launch

@Composable
fun AccountScreen(onBack: () -> Unit) {
    val account by AuthManager.account.collectAsStateWithLifecycle()
    if (account == null) SignedOutContent(onBack) else SignedInContent(account!!, onBack)
}

@Composable
private fun SignedOutContent(onBack: () -> Unit) {
    var creating by remember { mutableStateOf(true) }
    var first by remember { mutableStateOf("") }
    var last by remember { mutableStateOf("") }
    var email by remember { mutableStateOf("") }
    var password by remember { mutableStateOf("") }
    var busy by remember { mutableStateOf(false) }
    var error by remember { mutableStateOf<String?>(null) }
    var resetting by remember { mutableStateOf(false) }
    var step by remember { mutableStateOf(1) }            // forgot password: 1 email + name, 2 maths question, 3 code + new password
    var question by remember { mutableStateOf("") }
    var challenge by remember { mutableStateOf("") }
    var answer by remember { mutableStateOf("") }
    var code by remember { mutableStateOf("") }
    var info by remember { mutableStateOf<String?>(null) }
    val scope = rememberCoroutineScope()

    val canSubmit = !busy && email.contains("@") && when {
        resetting && step == 1 -> first.trim().length >= 2
        resetting && step == 2 -> answer.trim().isNotEmpty()
        resetting -> code.trim().length == 6 && password.length >= 6
        else -> password.length >= 6 && (!creating || first.trim().length >= 2)
    }

    Scaffold(
        topBar = { BackBar(if (resetting) "Reset password" else if (creating) "Create account" else "Log in", onBack) },
        bottomBar = {
            Surface(tonalElevation = 3.dp, shadowElevation = 6.dp) {
                Column(Modifier.fillMaxWidth().padding(16.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
                    Button(
                        enabled = canSubmit,
                        onClick = {
                            scope.launch {
                                busy = true; error = null; info = null
                                if (resetting) {
                                    when (step) {
                                        1 -> {
                                            val (q, err) = AuthManager.resetStart(email.trim(), first.trim())
                                            if (q != null) { question = q.first; challenge = q.second; answer = ""; step = 2 } else error = err
                                        }
                                        2 -> {
                                            val (c, err) = AuthManager.resetChallenge(challenge, answer.trim())
                                            if (c != null) { code = c; step = 3 } else {
                                                error = err
                                                // a wrong answer needs a fresh question
                                                val (q, _) = AuthManager.resetStart(email.trim(), first.trim())
                                                if (q != null) { question = q.first; challenge = q.second; answer = "" }
                                            }
                                        }
                                        else -> {
                                            val r = AuthManager.resetPassword(email.trim(), code.trim(), password)
                                            if (r == null) {
                                                resetting = false; creating = false; code = ""; password = ""; step = 1
                                                info = "Password changed. Log in with your new password."
                                            } else error = r
                                        }
                                    }
                                    busy = false
                                    return@launch
                                }
                                val result = if (creating) AuthManager.signUp(email.trim(), password, first, last)
                                else AuthManager.signIn(email.trim(), password)
                                busy = false
                                if (result == null) onBack() else error = result
                            }
                        },
                        modifier = Modifier.fillMaxWidth(),
                    ) { Text(if (busy) "Please wait..." else if (resetting) (when (step) { 1 -> "Continue"; 2 -> "Get my code"; else -> "Set new password" }) else if (creating) "Create account" else "Log in") }
                    if (resetting) {
                        if (step == 1) {
                            TextButton(onClick = { step = 3; error = null; code = "" }, modifier = Modifier.fillMaxWidth()) { Text("I already have a code from the admin") }
                        }
                        TextButton(onClick = { resetting = false; step = 1; error = null }, modifier = Modifier.fillMaxWidth()) { Text("Back to log in") }
                    } else {
                        TextButton(onClick = { creating = !creating; error = null; info = null }, modifier = Modifier.fillMaxWidth()) {
                            Text(if (creating) "I already have an account" else "Create a new account")
                        }
                        if (!creating) {
                            TextButton(onClick = { resetting = true; step = 1; error = null; info = null; password = "" }, modifier = Modifier.fillMaxWidth()) { Text("Forgot password?") }
                        }
                    }
                }
            }
        },
    ) { pad ->
        Column(
            Modifier.padding(pad).padding(16.dp).fillMaxSize().verticalScroll(rememberScrollState()),
            verticalArrangement = Arrangement.spacedBy(12.dp),
        ) {
            Text(
                "An account is optional. It puts your best scores on the daily, weekly and monthly leaderboards.",
                style = MaterialTheme.typography.bodyMedium,
            )
            if (resetting && step == 1) {
                OutlinedTextField(first, { first = it.take(40) }, label = { Text("Your first name") }, singleLine = true, modifier = Modifier.fillMaxWidth())
            }
            if (creating) {
                OutlinedTextField(first, { first = it.take(40) }, label = { Text("First name (required)") }, isError = first.isNotEmpty() && first.trim().length < 2, singleLine = true, modifier = Modifier.fillMaxWidth())
                OutlinedTextField(last, { last = it.take(40) }, label = { Text("Last name (optional)") }, singleLine = true, modifier = Modifier.fillMaxWidth())
            }
            OutlinedTextField(
                email, { email = it }, label = { Text("Email") }, singleLine = true,
                keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.Email), modifier = Modifier.fillMaxWidth(),
            )
            if (resetting) {
                when (step) {
                    1 -> Text("Enter the email and first name on your account. We will ask a quick maths question, then give you a code.", style = MaterialTheme.typography.bodyMedium)
                    2 -> {
                        Text("What is $question ?", style = MaterialTheme.typography.headlineSmall)
                        OutlinedTextField(
                            answer, { answer = it.filter { c -> c.isDigit() || c == '-' }.take(5) }, label = { Text("Your answer") }, singleLine = true,
                            keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.Number), modifier = Modifier.fillMaxWidth(),
                        )
                    }
                    else -> {
                        Text("Your code is below. It works once and lasts 15 minutes. Type a new password to finish.", style = MaterialTheme.typography.bodyMedium)
                        OutlinedTextField(
                            code, { code = it.filter { c -> c.isDigit() }.take(6) }, label = { Text("6-digit code") }, singleLine = true,
                            keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.Number), modifier = Modifier.fillMaxWidth(),
                        )
                    }
                }
            }
            info?.let { Text(it, color = MaterialTheme.colorScheme.primary) }
            if (!resetting || step == 3) OutlinedTextField(
                password, { password = it }, label = { Text(if (resetting) "New password (at least 6 characters)" else "Password (at least 6 characters)") }, singleLine = true,
                visualTransformation = PasswordVisualTransformation(),
                keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.Password), modifier = Modifier.fillMaxWidth(),
            )
            error?.let { Text(it, color = MaterialTheme.colorScheme.error) }
            if (creating) {
                Text(
                    "Your first name is shown in live tests and on leaderboards (leaderboards add your last initial).",
                    style = MaterialTheme.typography.bodySmall,
                )
            }
        }
    }
}

@Composable
private fun SignedInContent(account: AuthManager.Account, onBack: () -> Unit) {
    var first by remember(account) { mutableStateOf(account.firstName) }
    var last by remember(account) { mutableStateOf(account.lastName) }
    var oldPw by remember { mutableStateOf("") }
    var newPw by remember { mutableStateOf("") }
    var message by remember { mutableStateOf<String?>(null) }
    var busy by remember { mutableStateOf(false) }
    var confirmDelete by remember { mutableStateOf(false) }
    val scope = rememberCoroutineScope()

    if (confirmDelete) {
        AlertDialog(
            onDismissRequest = { confirmDelete = false },
            title = { Text("Delete your account?") },
            text = { Text("Your account and all your leaderboard scores will be removed. This can't be undone.") },
            confirmButton = {
                TextButton(onClick = {
                    confirmDelete = false
                    scope.launch {
                        val err = AuthManager.deleteAccount()
                        if (err == null) onBack() else message = err
                    }
                }) { Text("Delete") }
            },
            dismissButton = { TextButton(onClick = { confirmDelete = false }) { Text("Cancel") } },
        )
    }

    Scaffold(topBar = { BackBar("Profile", onBack) }) { pad ->
        Column(
            Modifier.padding(pad).padding(16.dp).fillMaxSize().verticalScroll(rememberScrollState()),
            verticalArrangement = Arrangement.spacedBy(12.dp),
        ) {
            Text(account.displayName, style = MaterialTheme.typography.titleLarge)
            Text(account.email, style = MaterialTheme.typography.bodyMedium)

            Text("Your name (first name is required)", style = MaterialTheme.typography.titleMedium)
            OutlinedTextField(first, { first = it.take(40) }, label = { Text("First name") }, singleLine = true, modifier = Modifier.fillMaxWidth())
            OutlinedTextField(last, { last = it.take(40) }, label = { Text("Last name") }, singleLine = true, modifier = Modifier.fillMaxWidth())
            Button(
                enabled = !busy && first.trim().length >= 2,
                onClick = {
                    scope.launch {
                        busy = true
                        message = AuthManager.updateProfile(first, last) ?: "Profile saved."
                        busy = false
                    }
                },
            ) { Text("Save name") }

            Text("Change password", style = MaterialTheme.typography.titleMedium)
            OutlinedTextField(
                oldPw, { oldPw = it }, label = { Text("Current password") }, singleLine = true,
                visualTransformation = PasswordVisualTransformation(), modifier = Modifier.fillMaxWidth(),
            )
            OutlinedTextField(
                newPw, { newPw = it }, label = { Text("New password (6+ characters)") }, singleLine = true,
                visualTransformation = PasswordVisualTransformation(), modifier = Modifier.fillMaxWidth(),
            )
            OutlinedButton(
                enabled = !busy && oldPw.isNotEmpty() && newPw.length >= 6,
                onClick = {
                    scope.launch {
                        busy = true
                        message = AuthManager.changePassword(oldPw, newPw) ?: "Password changed."
                        if (message == "Password changed.") { oldPw = ""; newPw = "" }
                        busy = false
                    }
                },
            ) { Text("Change password") }

            message?.let { Text(it, color = MaterialTheme.colorScheme.primary) }

            TeacherSection(account)

            Row(horizontalArrangement = Arrangement.spacedBy(12.dp), modifier = Modifier.padding(top = 8.dp)) {
                OutlinedButton(onClick = { scope.launch { AuthManager.signOut(); onBack() } }) { Text("Sign out") }
                TextButton(onClick = { confirmDelete = true }) { Text("Delete account", color = MaterialTheme.colorScheme.error) }
            }
        }
    }
}

/** Ask the admin for teacher access, see where the request stands, or find out that it was approved. */
@Composable
private fun TeacherSection(account: AuthManager.Account) {
    var status by remember { mutableStateOf<AuthReply?>(null) }
    var loaded by remember { mutableStateOf(false) }
    var reload by remember { mutableStateOf(0) }
    var showForm by remember { mutableStateOf(false) }
    var org by remember { mutableStateOf("") }
    var phone by remember { mutableStateOf("") }
    var reason by remember { mutableStateOf("") }
    var busy by remember { mutableStateOf(false) }
    var info by remember { mutableStateOf<String?>(null) }
    var problem by remember { mutableStateOf<String?>(null) }
    val scope = rememberCoroutineScope()

    LaunchedEffect(reload) {
        status = AuthManager.teacherStatus()
        loaded = true
    }

    val req = status?.request
    val state = req?.status
    val wait = parseIsoUtc(status?.reapply_after)?.takeIf { it > System.currentTimeMillis() }

    Card(Modifier.fillMaxWidth(), colors = CardDefaults.cardColors(containerColor = MaterialTheme.colorScheme.surfaceVariant)) {
        Column(Modifier.padding(14.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
            Text("Teacher access", style = MaterialTheme.typography.titleMedium)
            when {
                account.isTeacher -> Text(
                    "You are an approved teacher. Open Live tests, tap \"Admin / teacher sign in\" and continue as teacher to run tests for your own students. You only see your own tests.",
                    style = MaterialTheme.typography.bodyMedium,
                )
                !loaded -> Text("Checking...", style = MaterialTheme.typography.bodySmall)
                state == "pending" -> {
                    Text("Your request for ${req?.org_name.orEmpty()} is waiting for the admin.", style = MaterialTheme.typography.bodyMedium)
                    TextButton(
                        enabled = !busy,
                        onClick = {
                            scope.launch {
                                busy = true
                                problem = AuthManager.cancelTeacherRequest()
                                busy = false
                                info = null
                                reload++
                            }
                        },
                    ) { Text("Cancel my request") }
                }
                else -> {
                    when (state) {
                        "rejected" -> Text("Your last request was not approved.", style = MaterialTheme.typography.bodyMedium)
                        "revoked" -> Text("Your teacher access was removed.", style = MaterialTheme.typography.bodyMedium)
                        else -> Text(
                            "Want to run live tests for your own students? Ask the admin for teacher access. You will only see tests you make yourself.",
                            style = MaterialTheme.typography.bodyMedium,
                        )
                    }
                    val note = req?.decision_note.orEmpty()
                    if (note.isNotBlank()) Text("Note from the admin: $note", style = MaterialTheme.typography.bodySmall)
                    if (wait != null) {
                        Text("You can ask again after ${formatWhen(wait)}.", style = MaterialTheme.typography.bodySmall)
                    } else if (!showForm) {
                        Button(onClick = { showForm = true; info = null; problem = null }) { Text("Become a teacher") }
                    } else {
                        OutlinedTextField(org, { org = it.take(120) }, label = { Text("School or organisation") }, singleLine = true, modifier = Modifier.fillMaxWidth())
                        OutlinedTextField(
                            phone, { phone = it.take(30) }, label = { Text("Phone number (optional)") }, singleLine = true,
                            keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.Phone), modifier = Modifier.fillMaxWidth(),
                        )
                        OutlinedTextField(
                            reason, { reason = it.take(600) }, label = { Text("Why do you want to be a teacher?") },
                            minLines = 3, modifier = Modifier.fillMaxWidth(),
                        )
                        Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                            Button(
                                enabled = !busy && org.trim().length >= 2 && reason.trim().length >= 10,
                                onClick = {
                                    scope.launch {
                                        busy = true; problem = null
                                        val err = AuthManager.requestTeacher(org.trim(), phone.trim(), reason.trim())
                                        busy = false
                                        if (err == null) {
                                            showForm = false
                                            info = "Request sent. The admin will look at it."
                                            reload++
                                        } else {
                                            problem = err
                                        }
                                    }
                                },
                            ) { Text(if (busy) "Sending..." else "Send request") }
                            TextButton(onClick = { showForm = false }) { Text("Cancel") }
                        }
                    }
                }
            }
            info?.let { Text(it, color = MaterialTheme.colorScheme.primary) }
            problem?.let { Text(it, color = MaterialTheme.colorScheme.error) }
        }
    }
}

@Composable
fun LeaderboardScreen(repo: Repository, onBack: () -> Unit) {
    val periods = listOf("day" to "Today", "week" to "This week", "month" to "This month")
    var period by remember { mutableStateOf("day") }
    var rows by remember { mutableStateOf<List<LeaderRow>?>(null) }
    var error by remember { mutableStateOf<String?>(null) }
    var reload by remember { mutableStateOf(0) }

    LaunchedEffect(period, reload) {
        rows = null; error = null
        try {
            rows = repo.leaderboard(period)
        } catch (e: Exception) {
            error = e.friendlyMessage()
        }
    }

    Scaffold(topBar = { BackBar("Leaderboard", onBack) }) { pad ->
        Column(Modifier.padding(pad).padding(horizontal = 16.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
            Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                periods.forEach { (key, label) ->
                    FilterChip(selected = period == key, onClick = { period = key }, label = { Text(label) })
                }
            }
            Text(
                "Each person's best score. Exams of 20+ questions count. Resets daily, weekly and monthly (Nigerian time).",
                style = MaterialTheme.typography.bodySmall,
            )
            when {
                error != null -> Column(verticalArrangement = Arrangement.spacedBy(8.dp)) {
                    Text(error!!, color = MaterialTheme.colorScheme.error)
                    OutlinedButton(onClick = { reload++ }) { Text("Try again") }
                }
                rows == null -> Column(Modifier.fillMaxWidth().padding(top = 32.dp), horizontalAlignment = Alignment.CenterHorizontally) {
                    CircularProgressIndicator()
                }
                rows!!.isEmpty() -> Text("No scores yet for this period. Take an exam while signed in to be the first.")
                else -> LazyColumn(verticalArrangement = Arrangement.spacedBy(6.dp)) {
                    itemsIndexed(rows!!) { _, r ->
                        Card(
                            Modifier.fillMaxWidth(),
                            colors = CardDefaults.cardColors(
                                containerColor = if (r.rank <= 3) MaterialTheme.colorScheme.primaryContainer
                                else MaterialTheme.colorScheme.surfaceVariant
                            ),
                        ) {
                            Row(
                                Modifier.padding(14.dp).fillMaxWidth(),
                                horizontalArrangement = Arrangement.SpaceBetween,
                                verticalAlignment = Alignment.CenterVertically,
                            ) {
                                Row(horizontalArrangement = Arrangement.spacedBy(12.dp), verticalAlignment = Alignment.CenterVertically) {
                                    Text("#${r.rank}", fontWeight = FontWeight.Bold, style = MaterialTheme.typography.titleMedium)
                                    Column {
                                        Text(r.name, style = MaterialTheme.typography.bodyLarge)
                                        Text(
                                            "${r.correct}/${r.total} · ${r.mode} · ${formatTime(r.seconds)}",
                                            style = MaterialTheme.typography.bodySmall,
                                        )
                                    }
                                }
                                Text("${"%.1f".format(r.pct)}%", style = MaterialTheme.typography.titleMedium)
                            }
                        }
                    }
                }
            }
        }
    }
}
