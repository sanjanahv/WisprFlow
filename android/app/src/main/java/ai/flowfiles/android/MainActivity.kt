package ai.flowfiles.android
import android.Manifest
import android.content.Intent
import android.graphics.Bitmap
import android.net.Uri
import android.os.Build
import android.os.Bundle
import android.provider.Settings
import android.util.Size
import androidx.activity.ComponentActivity
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.compose.setContent
import androidx.activity.result.contract.ActivityResultContracts
import androidx.activity.viewModels
import androidx.compose.animation.AnimatedContent
import androidx.compose.animation.core.animateFloatAsState
import androidx.compose.foundation.Canvas
import androidx.compose.foundation.Image
import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.isSystemInDarkTheme
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.asImageBitmap
import androidx.compose.ui.hapticfeedback.HapticFeedbackType
import androidx.compose.ui.platform.LocalHapticFeedback
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext
import ai.flowfiles.android.voice.FloatingVoiceService
import ai.flowfiles.android.voice.VoiceController

class MainActivity:ComponentActivity(){
 private val vm by viewModels<MainViewModel>();private lateinit var voice:VoiceController
 override fun onCreate(savedInstanceState:Bundle?){super.onCreate(savedInstanceState);voice=VoiceController(this,vm::voiceState,{vm.search(it)},vm::level);setContent{FlowFilesApp()}}
 override fun onDestroy(){voice.stop();super.onDestroy()}
 @Composable private fun FlowFilesApp(){
  val s by vm.state.collectAsState();val dark=isSystemInDarkTheme();val bg=if(dark)Color(0xFF0C0D0D)else Color(0xFFF3F1EA);val surface=if(dark)Color(0xFF191B19)else Color(0xFFFFFFFF);val ink=if(dark)Color(0xFFF2F3EE)else Color(0xFF171916);val muted=if(dark)Color(0xFFA5AAA2)else Color(0xFF666B63);val accent=Color(0xFFC8F05A)
  val permissions=rememberLauncherForActivityResult(ActivityResultContracts.RequestMultiplePermissions()){vm.index()};val tree=rememberLauncherForActivityResult(ActivityResultContracts.OpenDocumentTree()){u->u?.let{contentResolver.takePersistableUriPermission(it,Intent.FLAG_GRANT_READ_URI_PERMISSION);vm.index()}}
  MaterialTheme(colorScheme=if(dark)darkColorScheme(primary=accent,background=bg,surface=surface,onSurface=ink)else lightColorScheme(primary=Color(0xFF465F00),background=bg,surface=surface,onSurface=ink)){Surface(Modifier.fillMaxSize(),color=bg){Column(Modifier.statusBarsPadding().padding(horizontal=20.dp)){
   Spacer(Modifier.height(22.dp));Row(Modifier.fillMaxWidth(),Arrangement.SpaceBetween,Alignment.CenterVertically){Column{Text("FlowFiles",style=MaterialTheme.typography.headlineMedium,fontWeight=FontWeight.SemiBold);Text("Private intelligence for your device",color=muted,style=MaterialTheme.typography.bodySmall)};Box(Modifier.size(10.dp).background(accent,CircleShape))}
   Spacer(Modifier.height(24.dp));CoverageCard(s,surface,muted,accent)
   s.progress?.let{Spacer(Modifier.height(10.dp));LinearProgressIndicator(progress={it},modifier=Modifier.fillMaxWidth().height(3.dp),color=accent,trackColor=surface)}
   Spacer(Modifier.height(18.dp));Row(horizontalArrangement=Arrangement.spacedBy(8.dp)){AssistChip(onClick={val p=mutableListOf(Manifest.permission.RECORD_AUDIO);p+=if(Build.VERSION.SDK_INT>=33)Manifest.permission.READ_MEDIA_IMAGES else Manifest.permission.READ_EXTERNAL_STORAGE;permissions.launch(p.toTypedArray())},label={Text("Photos + voice")});AssistChip(onClick={tree.launch(null)},label={Text("Documents")});AssistChip(onClick={if(Settings.canDrawOverlays(this@MainActivity))startForegroundService(Intent(this@MainActivity,FloatingVoiceService::class.java))else startActivity(Intent(Settings.ACTION_MANAGE_OVERLAY_PERMISSION,Uri.parse("package:$packageName")))},label={Text("Floating bar")})}
   Spacer(Modifier.height(22.dp));if(s.transcript.isNotBlank()){Text("“${s.transcript}”",style=MaterialTheme.typography.titleMedium);Spacer(Modifier.height(12.dp))}
   LazyColumn(Modifier.weight(1f),verticalArrangement=Arrangement.spacedBy(10.dp)){items(s.results,key={it.item.uri}){hit->Card(Modifier.fillMaxWidth().clickable{vm.open(hit)},shape=RoundedCornerShape(20.dp),colors=CardDefaults.cardColors(containerColor=surface)){Row(Modifier.padding(12.dp),verticalAlignment=Alignment.CenterVertically){ResultThumbnail(hit.item.uri,hit.item.mime,dark);Spacer(Modifier.width(14.dp));Column(Modifier.weight(1f)){Text(hit.item.name,fontWeight=FontWeight.Medium,maxLines=1);Text((if(hit.confidence.name=="STRONG")"Strong match" else "Possible match")+" · "+hit.evidence.joinToString(" + ").ifBlank{"metadata"},color=muted,style=MaterialTheme.typography.bodySmall)};Text("Open",color=MaterialTheme.colorScheme.primary,style=MaterialTheme.typography.labelMedium)}}}}
   VoiceCapsule(s,accent,ink){if(s.stage==VoiceStage.LISTENING){voice.stop();vm.voiceState("Ready")}else voice.start()};Spacer(Modifier.navigationBarsPadding().height(14.dp))
  }}}
 }
 @Composable private fun ResultThumbnail(uri:String,mime:String,dark:Boolean){val bitmap by produceState<Bitmap?>(null,uri){value=if(mime.startsWith("image/"))withContext(Dispatchers.IO){runCatching{contentResolver.loadThumbnail(Uri.parse(uri),Size(160,160),null)}.getOrNull()}else null};Box(Modifier.size(56.dp).background(if(dark)Color(0xFF252824)else Color(0xFFE9E7E0),RoundedCornerShape(16.dp)),contentAlignment=Alignment.Center){if(bitmap!=null)Image(bitmap!!.asImageBitmap(),null,Modifier.fillMaxSize(),contentScale=androidx.compose.ui.layout.ContentScale.Crop)else Text("≡",style=MaterialTheme.typography.titleLarge)}}
 @Composable private fun CoverageCard(s:UiState,surface:Color,muted:Color,accent:Color){var consent by remember{mutableStateOf(false)};if(consent)AlertDialog(onDismissRequest={consent=false},title={Text("Advanced on-device intelligence")},text={Text("Download the verified 388 MB EmbeddingGemma model? Photos stay on this device. Semantic indexing runs only while charging and idle, and can be paused or disabled.")},confirmButton={TextButton(onClick={consent=false;vm.downloadAdvanced()}){Text("Download")}},dismissButton={TextButton(onClick={consent=false}){Text("Not now")}});Card(shape=RoundedCornerShape(22.dp),colors=CardDefaults.cardColors(containerColor=surface)){Column(Modifier.padding(18.dp)){Row(Modifier.fillMaxWidth(),Arrangement.SpaceBetween){Text("Device index",fontWeight=FontWeight.SemiBold);Text("${s.coverage.basic} ready",color=accent)};Spacer(Modifier.height(12.dp));Text("Basic search",style=MaterialTheme.typography.labelLarge);Text("OCR, labels and file details · complete as items are scanned",color=muted,style=MaterialTheme.typography.bodySmall);Spacer(Modifier.height(12.dp));Row(Modifier.fillMaxWidth(),Arrangement.SpaceBetween){Column(Modifier.weight(1f)){Text("Advanced intelligence",style=MaterialTheme.typography.labelLarge);Text(when{s.modelDownload!=null->"Downloading · ${(s.modelDownload*100).toInt()}%";!s.advancedReady->"Optional · semantic coverage unavailable";s.advancedPaused->"Paused · ${s.coverage.advanced} of ${s.coverage.advanced+s.coverage.pending}";else->"${s.coverage.advanced} of ${s.coverage.advanced+s.coverage.pending} photos · partial coverage"},color=muted,style=MaterialTheme.typography.bodySmall)};when{!s.advancedReady&&s.modelDownload==null->TextButton(onClick={consent=true}){Text("Enable")};s.advancedEnabled->TextButton(onClick={vm.advanced(if(s.advancedPaused)"resume" else "pause")}){Text(if(s.advancedPaused)"Resume" else "Pause")}}};if(s.advancedEnabled)TextButton(onClick={vm.advanced("disable")},contentPadding=PaddingValues(0.dp)){Text("Disable advanced indexing",color=muted)}}}}
 @Composable private fun VoiceCapsule(s:UiState,accent:Color,ink:Color,onClick:()->Unit){val haptic=LocalHapticFeedback.current;val level by animateFloatAsState(s.level,label="voice");Button(onClick={haptic.performHapticFeedback(HapticFeedbackType.LongPress);onClick()},Modifier.fillMaxWidth().height(68.dp),shape=RoundedCornerShape(28.dp),colors=ButtonDefaults.buttonColors(containerColor=Color(0xFF181A18),contentColor=Color(0xFFF5F5EF))){AnimatedContent(s.stage,label="stage"){stage->Row(verticalAlignment=Alignment.CenterVertically){Canvas(Modifier.width(48.dp).height(24.dp)){for(i in 0..6){val x=size.width*i/6f;val wave=if(stage==VoiceStage.LISTENING)(4f+level*size.height*(if(i%2==0).65f else .95f))else 5f;drawLine(accent,Offset(x,size.height/2-wave/2),Offset(x,size.height/2+wave/2),strokeWidth=3f)} };Spacer(Modifier.width(12.dp));Text(when(stage){VoiceStage.LISTENING->"Listening · tap to cancel";VoiceStage.TRANSCRIBING->"Understanding";VoiceStage.SEARCHING->"Searching your device";VoiceStage.COMPLETE->"Done · ask again";VoiceStage.ERROR->s.status;else->"Ask FlowFiles"},fontWeight=FontWeight.Medium)}}}}
}
