package ai.flowfiles.android.voice

import android.content.Context
import android.content.Intent
import android.media.MediaPlayer
import android.media.MediaRecorder
import android.os.Bundle
import android.os.Handler
import android.os.Looper
import android.speech.RecognitionListener
import android.speech.RecognizerIntent
import android.speech.SpeechRecognizer
import android.util.Base64
import org.json.JSONObject
import java.io.File
import java.net.HttpURLConnection
import java.net.URL
import java.util.UUID
import java.util.concurrent.Executors

class VoiceController(
    private val context: Context,
    private val onState: (String) -> Unit,
    private val onText: (String) -> Unit,
    private val onLevel: (Float) -> Unit = {}
) {
    companion object {
        const val PREFS = "flowfiles_voice"
        const val CLOUD_ENABLED = "sarvam_cloud_enabled"
        const val GATEWAY_URL = "gateway_url"
        const val DEFAULT_GATEWAY = "http://127.0.0.1:3000"
    }

    private val main = Handler(Looper.getMainLooper())
    private val io = Executors.newSingleThreadExecutor()
    private var recognizer: SpeechRecognizer? = null
    private var recorder: MediaRecorder? = null
    private var recordingFile: File? = null
    private var cloudRecording = false
    private var speechStarted = false
    private var quietSince = 0L
    private var startedAt = 0L
    private var player: MediaPlayer? = null

    fun start() {
        if (cloudEnabled()) startCloud() else startLocal()
    }

    private fun cloudEnabled() = context.getSharedPreferences(PREFS, Context.MODE_PRIVATE)
        .getBoolean(CLOUD_ENABLED, false)

    private fun gateway(): String = context.getSharedPreferences(PREFS, Context.MODE_PRIVATE)
        .getString(GATEWAY_URL, DEFAULT_GATEWAY)?.trimEnd('/') ?: DEFAULT_GATEWAY

    private fun startLocal() {
        if (!SpeechRecognizer.isRecognitionAvailable(context)) {
            onState("Speech recognition unavailable")
            return
        }
        stop()
        recognizer = SpeechRecognizer.createSpeechRecognizer(context).also { r ->
            r.setRecognitionListener(object : RecognitionListener {
                override fun onReadyForSpeech(p: Bundle?) = onState("Listening")
                override fun onBeginningOfSpeech() = onState("Listening")
                override fun onRmsChanged(v: Float) = onLevel(((v + 2f) / 12f).coerceIn(0f, 1f))
                override fun onBufferReceived(b: ByteArray?) = Unit
                override fun onEndOfSpeech() = onState("Understanding")
                override fun onError(e: Int) = onState(if (e == SpeechRecognizer.ERROR_NO_MATCH || e == SpeechRecognizer.ERROR_SPEECH_TIMEOUT) "I didn't catch that" else "Voice error $e")
                override fun onResults(b: Bundle?) {
                    val text = b?.getStringArrayList(SpeechRecognizer.RESULTS_RECOGNITION)?.firstOrNull()
                    if (text.isNullOrBlank()) onState("I didn't catch that") else onText(text)
                }
                override fun onPartialResults(b: Bundle?) = Unit
                override fun onEvent(t: Int, p: Bundle?) = Unit
            })
            r.startListening(Intent(RecognizerIntent.ACTION_RECOGNIZE_SPEECH).apply {
                putExtra(RecognizerIntent.EXTRA_LANGUAGE_MODEL, RecognizerIntent.LANGUAGE_MODEL_FREE_FORM)
                putExtra(RecognizerIntent.EXTRA_LANGUAGE, "mul-IN")
                putExtra(RecognizerIntent.EXTRA_PARTIAL_RESULTS, true)
                putExtra(RecognizerIntent.EXTRA_PREFER_OFFLINE, true)
            })
        }
    }

    @Suppress("DEPRECATION")
    private fun startCloud() {
        stop()
        val output = File.createTempFile("flowfiles-voice-", ".m4a", context.cacheDir)
        try {
            recorder = MediaRecorder().apply {
                setAudioSource(MediaRecorder.AudioSource.MIC)
                setOutputFormat(MediaRecorder.OutputFormat.MPEG_4)
                setAudioEncoder(MediaRecorder.AudioEncoder.AAC)
                setAudioSamplingRate(16000)
                setAudioEncodingBitRate(64000)
                setOutputFile(output.absolutePath)
                prepare()
                start()
            }
            recordingFile = output
            cloudRecording = true
            speechStarted = false
            quietSince = 0L
            startedAt = System.currentTimeMillis()
            onState("Listening")
            main.post(meter)
        } catch (_: Exception) {
            output.delete()
            recorder?.release()
            recorder = null
            onState("Microphone unavailable")
        }
    }

    private val meter = object : Runnable {
        override fun run() {
            if (!cloudRecording) return
            val now = System.currentTimeMillis()
            val level = runCatching { (recorder?.maxAmplitude ?: 0) / 32767f }.getOrDefault(0f).coerceIn(0f, 1f)
            onLevel(level)
            if (level > .035f) {
                speechStarted = true
                quietSince = 0L
            } else if (speechStarted && quietSince == 0L) quietSince = now
            val timedOut = now - startedAt >= 15_000L
            val finishedSpeaking = speechStarted && quietSince > 0L && now - quietSince >= 1_200L && now - startedAt >= 1_000L
            if (timedOut || finishedSpeaking) finishCloud() else main.postDelayed(this, 80L)
        }
    }

    private fun finishCloud() {
        if (!cloudRecording) return
        cloudRecording = false
        main.removeCallbacks(meter)
        runCatching { recorder?.stop() }
        recorder?.release()
        recorder = null
        val audio = recordingFile
        recordingFile = null
        if (!speechStarted || audio == null || audio.length() < 512) {
            audio?.delete()
            onState("I didn't catch that")
            return
        }
        onState("Understanding")
        io.execute {
            try {
                val transcript = transcribe(audio)
                main.post { if (transcript.isBlank()) onState("I didn't catch that") else onText(transcript) }
            } catch (e: Exception) {
                val message = when {
                    e.message?.contains("401") == true || e.message?.contains("403") == true -> "Sarvam key rejected"
                    else -> "Sarvam unavailable · use local voice"
                }
                main.post { onState(message) }
            } finally {
                audio.delete()
            }
        }
    }

    private fun transcribe(audio: File): String {
        val boundary = "flowfiles-${UUID.randomUUID()}"
        val connection = (URL("${gateway()}/api/voice/transcribe").openConnection() as HttpURLConnection).apply {
            requestMethod = "POST"
            connectTimeout = 5_000
            readTimeout = 20_000
            doOutput = true
            setRequestProperty("Content-Type", "multipart/form-data; boundary=$boundary")
            setRequestProperty("x-voice-cloud-consent", "true")
        }
        connection.outputStream.use { out ->
            out.write("--$boundary\r\nContent-Disposition: form-data; name=\"audio\"; filename=\"voice.m4a\"\r\nContent-Type: audio/mp4\r\n\r\n".toByteArray())
            audio.inputStream().use { it.copyTo(out) }
            out.write("\r\n--$boundary--\r\n".toByteArray())
        }
        val code = connection.responseCode
        val body = (if (code in 200..299) connection.inputStream else connection.errorStream)
            ?.bufferedReader()?.use { it.readText().take(1_000_000) }.orEmpty()
        connection.disconnect()
        if (code !in 200..299) throw IllegalStateException("Gateway HTTP $code")
        return JSONObject(body).optString("text").trim()
    }

    fun speak(text: String, languageCode: String = languageFor(text)) {
        if (!cloudEnabled() || text.isBlank()) return
        io.execute {
            try {
                val connection = (URL("${gateway()}/api/voice/speak").openConnection() as HttpURLConnection).apply {
                    requestMethod = "POST"
                    connectTimeout = 5_000
                    readTimeout = 20_000
                    doOutput = true
                    setRequestProperty("Content-Type", "application/json")
                }
                val request = JSONObject().put("text", text.take(160)).put("language_code", languageCode)
                connection.outputStream.use { it.write(request.toString().toByteArray()) }
                val code = connection.responseCode
                val body = (if (code in 200..299) connection.inputStream else connection.errorStream)
                    ?.bufferedReader()?.use { it.readText().take(2_000_000) }.orEmpty()
                connection.disconnect()
                if (code !in 200..299) return@execute
                val audio = JSONObject(body).optString("audio_base64")
                if (audio.isBlank()) return@execute
                val file = File.createTempFile("flowfiles-reply-", ".wav", context.cacheDir)
                file.writeBytes(Base64.decode(audio, Base64.DEFAULT))
                main.post {
                    player?.release()
                    player = MediaPlayer().apply {
                        setDataSource(file.absolutePath)
                        setOnCompletionListener { it.release(); if (player === it) player = null; file.delete() }
                        setOnErrorListener { mp, _, _ -> mp.release(); if (player === mp) player = null; file.delete(); true }
                        prepare()
                        start()
                    }
                }
            } catch (_: Exception) {
                // Visual feedback remains authoritative when optional TTS is unavailable.
            }
        }
    }

    fun stop() {
        main.removeCallbacks(meter)
        cloudRecording = false
        runCatching { recorder?.stop() }
        recorder?.release()
        recorder = null
        recordingFile?.delete()
        recordingFile = null
        recognizer?.cancel()
        recognizer?.destroy()
        recognizer = null
    }

    fun close() {
        stop()
        player?.release()
        player = null
        io.shutdownNow()
    }

    private fun languageFor(text: String): String = when {
        text.any { it.code in 0x0C80..0x0CFF } -> "kn-IN"
        text.any { it.code in 0x0900..0x097F } -> "hi-IN"
        else -> "en-IN"
    }
}
