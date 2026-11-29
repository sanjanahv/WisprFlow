package ai.flowfiles.android
import android.app.Application
import android.content.Intent
import android.net.Uri
import androidx.lifecycle.AndroidViewModel
import androidx.lifecycle.viewModelScope
import ai.flowfiles.android.data.ContentIndexer
import ai.flowfiles.android.data.IndexCoverage
import ai.flowfiles.android.data.IndexStore
import ai.flowfiles.android.intelligence.AdvancedIndexing
import ai.flowfiles.android.intelligence.SemanticQueryEngine
import ai.flowfiles.android.search.SearchEngine
import ai.flowfiles.android.search.SearchHit
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.launch

enum class VoiceStage { IDLE, LISTENING, TRANSCRIBING, SEARCHING, COMPLETE, ERROR }
data class UiState(val status:String="Ready",val coverage:IndexCoverage=IndexCoverage(0,0,0),val progress:Float?=null,val transcript:String="",val results:List<SearchHit> = emptyList(),val stage:VoiceStage=VoiceStage.IDLE,val level:Float=0f,val advancedEnabled:Boolean=false,val advancedPaused:Boolean=false,val advancedReady:Boolean=false,val modelDownload:Float?=null)
class MainViewModel(app:Application):AndroidViewModel(app){
 private val store=IndexStore(app);private val indexer=ContentIndexer(app,store);private val _state=MutableStateFlow(UiState());val state=_state.asStateFlow()
 private var lastQuery:String=""
 init{if(store.setting("advanced_enabled")==null&&AdvancedIndexing.isVerified(app)){store.setSetting("advanced_enabled","true");store.setSetting("advanced_paused","false");AdvancedIndexing.schedule(app)};refresh()}
 fun refresh(){_state.value=_state.value.copy(coverage=store.coverage(),advancedEnabled=store.setting("advanced_enabled")=="true",advancedPaused=store.setting("advanced_paused")=="true",advancedReady=AdvancedIndexing.isVerified(getApplication()))}
 fun index(){if(_state.value.progress!=null)return;viewModelScope.launch{_state.value=_state.value.copy(status="Building private index",progress=0f);indexer.index{d,t->_state.value=_state.value.copy(progress=if(t==0)1f else d.toFloat()/t,coverage=store.coverage())};refresh();_state.value=_state.value.copy(status="Ready",progress=null)}}
 fun voiceState(value:String){val stage=when(value){"Listening"->VoiceStage.LISTENING;"Understanding"->VoiceStage.TRANSCRIBING;else->if(value.startsWith("Voice")||value.contains("catch"))VoiceStage.ERROR else VoiceStage.IDLE};_state.value=_state.value.copy(stage=stage,status=value)}
 fun level(v:Float){_state.value=_state.value.copy(level=v)}
 fun search(text:String){val normalized=SearchEngine.normalize(text);val contextual=if(lastQuery.isNotBlank()&&(normalized.startsWith("except ")||normalized.startsWith("without ")||normalized.startsWith("not ")||normalized.startsWith("बಿಟ್ಟು ")||normalized.startsWith("छोड़कर ")))"$lastQuery $text" else text;lastQuery=contextual;_state.value=_state.value.copy(stage=VoiceStage.SEARCHING,status="Searching");viewModelScope.launch(Dispatchers.Default){val vector=SemanticQueryEngine.embed(getApplication(),contextual);val hits=SearchEngine.search(contextual,store.all(),queryVector=vector);_state.value=_state.value.copy(transcript=text,results=hits,status=if(hits.isEmpty())"No confident match" else if(hits.size==1)"Best match" else "${hits.size} matches",stage=if(hits.isEmpty())VoiceStage.ERROR else VoiceStage.COMPLETE)}}
 fun downloadAdvanced(){if(_state.value.modelDownload!=null)return;viewModelScope.launch(Dispatchers.IO){_state.value=_state.value.copy(modelDownload=0f,status="Downloading private model");val target=AdvancedIndexing.modelFile(getApplication());val part=java.io.File(target.path+".part");runCatching{target.parentFile?.mkdirs();val connection=java.net.URL(AdvancedIndexing.DOWNLOAD_URL).openConnection();val total=connection.contentLengthLong.coerceAtLeast(1);connection.getInputStream().use{input->part.outputStream().use{output->val buf=ByteArray(1024*1024);var read:Long=0;while(true){val n=input.read(buf);if(n<0)break;output.write(buf,0,n);read+=n;_state.value=_state.value.copy(modelDownload=(read.toFloat()/total).coerceIn(0f,1f))}}};if(!part.renameTo(target))error("Could not finalize model");if(!AdvancedIndexing.isVerified(getApplication()))error("Model integrity check failed");store.setSetting("advanced_enabled","true");store.setSetting("advanced_paused","false");AdvancedIndexing.schedule(getApplication());refresh();_state.value=_state.value.copy(modelDownload=null,status="Advanced intelligence ready")}.onFailure{part.delete();_state.value=_state.value.copy(modelDownload=null,status="Model download failed",stage=VoiceStage.ERROR)}}}
 fun advanced(action:String){when(action){"pause"->AdvancedIndexing.pause(getApplication());"resume"->AdvancedIndexing.resume(getApplication());"disable"->AdvancedIndexing.disable(getApplication())};refresh()}
 fun open(hit:SearchHit){val app=getApplication<Application>();runCatching{app.startActivity(Intent(Intent.ACTION_VIEW).setDataAndType(Uri.parse(hit.item.uri),hit.item.mime).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK or Intent.FLAG_GRANT_READ_URI_PERMISSION))}.onFailure{_state.value=_state.value.copy(status="No app can open this item",stage=VoiceStage.ERROR)}}
}
