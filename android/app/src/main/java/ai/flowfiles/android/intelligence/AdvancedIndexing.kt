package ai.flowfiles.android.intelligence

import android.content.Context
import androidx.work.Constraints
import androidx.work.CoroutineWorker
import androidx.work.ExistingWorkPolicy
import androidx.work.NetworkType
import androidx.work.OneTimeWorkRequestBuilder
import androidx.work.WorkManager
import androidx.work.WorkerParameters
import ai.flowfiles.android.data.IndexStore
import com.google.ai.edge.litertlm.Backend
import com.google.ai.edge.litertlm.EmbeddingEngine
import com.google.ai.edge.litertlm.EmbeddingEngineConfig
import com.google.ai.edge.litertlm.InputData
import java.io.File
import java.security.MessageDigest

object AdvancedIndexing {
 const val MODEL_FILE="embeddinggemma-2-text-vision-440m.litertlm"
 const val MODEL_ID="embeddinggemma-2-text-vision-440m@538e"
 const val EXPECTED_SHA256="92dc87fa11c7e40b81e54172eb446753d971233369772b024668ba673f762eb0"
 const val OFFICIAL_SOURCE="https://huggingface.co/litert-community/embeddinggemma-2-text-vision-440m-litert-lm"
 const val DOWNLOAD_URL="$OFFICIAL_SOURCE/resolve/main/embeddinggemma-2-text-vision-440m.litertlm"
 fun modelFile(context:Context)=File(context.filesDir,"models/$MODEL_FILE")
 fun isVerified(context:Context):Boolean{val file=modelFile(context);return file.isFile&&sha256(file)==EXPECTED_SHA256}
 fun schedule(context:Context){val store=IndexStore(context);if(store.setting("advanced_enabled")!="true"||store.setting("advanced_paused")=="true"||!isVerified(context))return;val constraints=Constraints.Builder().setRequiresCharging(true).setRequiresDeviceIdle(true).setRequiredNetworkType(NetworkType.NOT_REQUIRED).build();val request=OneTimeWorkRequestBuilder<SemanticIndexWorker>().setConstraints(constraints).build();WorkManager.getInstance(context).enqueueUniqueWork("flowfiles-semantic-index",ExistingWorkPolicy.KEEP,request)}
 fun pause(context:Context){IndexStore(context).setSetting("advanced_paused","true");WorkManager.getInstance(context).cancelUniqueWork("flowfiles-semantic-index")}
 fun resume(context:Context){IndexStore(context).setSetting("advanced_paused","false");schedule(context)}
 fun disable(context:Context){val s=IndexStore(context);s.setSetting("advanced_enabled","false");pause(context)}
 private fun sha256(file:File):String{val digest=MessageDigest.getInstance("SHA-256");file.inputStream().use{input->val buffer=ByteArray(1024*1024);while(true){val n=input.read(buffer);if(n<0)break;digest.update(buffer,0,n)}};return digest.digest().joinToString(""){"%02x".format(it)}}
}

object SemanticQueryEngine {
 @Volatile private var engine:EmbeddingEngine?=null
 @Synchronized fun embed(context:Context,text:String):FloatArray?{
  if(!AdvancedIndexing.isVerified(context)||IndexStore(context).setting("advanced_enabled")!="true")return null
  return runCatching{val active=engine?:EmbeddingEngine(EmbeddingEngineConfig(modelPath=AdvancedIndexing.modelFile(context).absolutePath,backend=Backend.CPU(),visionBackend=Backend.CPU())).also{engine=it};active.computeEmbedding(listOf(InputData.Text("task: search query | text: ${text.trim()}"))).embedding}.getOrNull()
 }
}

class SemanticIndexWorker(context:Context,params:WorkerParameters):CoroutineWorker(context,params){
 override suspend fun doWork():Result{
  val store=IndexStore(applicationContext);if(store.setting("advanced_enabled")!="true"||store.setting("advanced_paused")=="true"||!AdvancedIndexing.isVerified(applicationContext))return Result.success()
  val queue=store.semanticQueue(8);if(queue.isEmpty())return Result.success()
  val config=EmbeddingEngineConfig(modelPath=AdvancedIndexing.modelFile(applicationContext).absolutePath,backend=Backend.CPU(),visionBackend=Backend.CPU())
  return try{EmbeddingEngine(config).use{engine->queue.forEach{item->if(isStopped)return@forEach;applicationContext.contentResolver.openInputStream(android.net.Uri.parse(item.uri))?.use{stream->val bytes=stream.readBytes();val vector=engine.computeEmbedding(listOf(InputData.Image(bytes))).embedding;store.saveVector(item.uri,item.modified,AdvancedIndexing.MODEL_ID,vector)}}};if(store.semanticQueue(1).isNotEmpty())AdvancedIndexing.schedule(applicationContext);Result.success()}catch(_:Throwable){Result.retry()}
 }
}
