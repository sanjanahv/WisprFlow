package ai.flowfiles.android.voice
import android.content.Context
import android.content.Intent
import android.os.Bundle
import android.speech.RecognitionListener
import android.speech.RecognizerIntent
import android.speech.SpeechRecognizer
class VoiceController(private val context:Context,private val onState:(String)->Unit,private val onText:(String)->Unit,private val onLevel:(Float)->Unit={}){
 private var recognizer:SpeechRecognizer?=null
 fun start(){if(!SpeechRecognizer.isRecognitionAvailable(context)){onState("Speech recognition unavailable");return};stop();recognizer=SpeechRecognizer.createSpeechRecognizer(context).also{r->r.setRecognitionListener(object:RecognitionListener{
  override fun onReadyForSpeech(p:Bundle?)=onState("Listening");override fun onBeginningOfSpeech()=onState("Listening");override fun onRmsChanged(v:Float)=onLevel(((v+2f)/12f).coerceIn(0f,1f));override fun onBufferReceived(b:ByteArray?)=Unit;override fun onEndOfSpeech()=onState("Understanding")
  override fun onError(e:Int)=onState(if(e==SpeechRecognizer.ERROR_NO_MATCH||e==SpeechRecognizer.ERROR_SPEECH_TIMEOUT)"I didn't catch that" else "Voice error "+e)
  override fun onResults(b:Bundle?){val t=b?.getStringArrayList(SpeechRecognizer.RESULTS_RECOGNITION)?.firstOrNull();if(t.isNullOrBlank())onState("I didn't catch that")else onText(t)}
  override fun onPartialResults(b:Bundle?)=Unit;override fun onEvent(t:Int,p:Bundle?)=Unit
 });r.startListening(Intent(RecognizerIntent.ACTION_RECOGNIZE_SPEECH).apply{putExtra(RecognizerIntent.EXTRA_LANGUAGE_MODEL,RecognizerIntent.LANGUAGE_MODEL_FREE_FORM);putExtra(RecognizerIntent.EXTRA_LANGUAGE,"mul-IN");putExtra(RecognizerIntent.EXTRA_PARTIAL_RESULTS,true);putExtra(RecognizerIntent.EXTRA_PREFER_OFFLINE,true)})}}
 fun stop(){recognizer?.cancel();recognizer?.destroy();recognizer=null}
}
