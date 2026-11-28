package ai.flowfiles.android.voice

import android.animation.ValueAnimator
import android.app.*
import android.content.Context
import android.content.Intent
import android.graphics.*
import android.graphics.drawable.GradientDrawable
import android.net.Uri
import android.os.IBinder
import android.view.Gravity
import android.view.HapticFeedbackConstants
import android.view.View
import android.view.WindowManager
import ai.flowfiles.android.MainActivity
import ai.flowfiles.android.data.IndexStore
import ai.flowfiles.android.intelligence.SemanticQueryEngine
import ai.flowfiles.android.search.SearchEngine
import kotlin.math.sin

private class VoiceCapsuleView(context:Context):View(context){
 private val bg=Paint(Paint.ANTI_ALIAS_FLAG).apply{color=Color.rgb(24,26,24)};private val border=Paint(Paint.ANTI_ALIAS_FLAG).apply{color=Color.rgb(62,66,60);style=Paint.Style.STROKE;strokeWidth=1.5f};private val wave=Paint(Paint.ANTI_ALIAS_FLAG).apply{color=Color.rgb(200,240,90);strokeWidth=4f;strokeCap=Paint.Cap.ROUND};private val label=Paint(Paint.ANTI_ALIAS_FLAG).apply{color=Color.rgb(244,245,239);textSize=42f;typeface=Typeface.create("sans-serif-medium",Typeface.NORMAL)}
 var message="Ask FlowFiles";private var level=0f;private var displayedLevel=0f;private var phase=0f;var listening=false
 init{elevation=18f;setLayerType(LAYER_TYPE_SOFTWARE,null);setOnClickListener{performHapticFeedback(HapticFeedbackConstants.CONFIRM);onCapsuleClick?.invoke()}}
 var onCapsuleClick:(()->Unit)?=null
 fun updateMessage(value:String,isListening:Boolean=false){message=value;listening=isListening;contentDescription=value;animate().alpha(1f).scaleX(1f).scaleY(1f).setDuration(180).start();invalidate()}
 fun updateLevel(value:Float){level=value.coerceIn(0f,1f);if(!listening)return;ValueAnimator.ofFloat(displayedLevel,level).apply{duration=80;addUpdateListener{displayedLevel=it.animatedValue as Float;phase+=.16f;invalidate()};start()}}
 override fun onMeasure(w:Int,h:Int)=setMeasuredDimension(resolveSize(760,w),resolveSize(154,h))
 override fun onDraw(c:Canvas){super.onDraw(c);val r=height/2f;c.drawRoundRect(2f,2f,width-2f,height-2f,r,r,bg);c.drawRoundRect(2f,2f,width-2f,height-2f,r,r,border);val cx=68f;for(i in 0..6){val x=cx+i*14f;val modulation=.45f+.55f*sin(phase+i*.82f).let{kotlin.math.abs(it)};val bar=if(listening)16f+displayedLevel*62f*modulation else 13f;c.drawLine(x,height/2f-bar/2,x,height/2f+bar/2,wave)};val baseline=height/2f-(label.ascent()+label.descent())/2;c.drawText(message.take(31),180f,baseline,label)}
}

class FloatingVoiceService:Service(){
 private lateinit var wm:WindowManager;private var capsule:VoiceCapsuleView?=null;private var voice:VoiceController?=null
 override fun onCreate(){super.onCreate();val channel="flowfiles_voice";getSystemService(NotificationManager::class.java).createNotificationChannel(NotificationChannel(channel,"FlowFiles voice",NotificationManager.IMPORTANCE_LOW));val pending=PendingIntent.getActivity(this,0,Intent(this,MainActivity::class.java),PendingIntent.FLAG_IMMUTABLE);startForeground(10,Notification.Builder(this,channel).setContentTitle("FlowFiles · private voice access").setSmallIcon(android.R.drawable.ic_btn_speak_now).setContentIntent(pending).build());wm=getSystemService(WINDOW_SERVICE) as WindowManager
  capsule=VoiceCapsuleView(this);voice=VoiceController(this,{state->capsule?.updateMessage(when(state){"Listening"->"Listening · tap to cancel";"Understanding"->"Understanding";else->state},state=="Listening")},{query->capsule?.updateMessage("Searching your device");Thread{val vector=SemanticQueryEngine.embed(this,query);val hit=SearchEngine.search(query,IndexStore(this).all(),1,vector).firstOrNull();capsule?.post{if(hit==null)capsule?.updateMessage("No confident match")else{capsule?.updateMessage("Opening ${hit.item.name}");runCatching{startActivity(Intent(Intent.ACTION_VIEW).setDataAndType(Uri.parse(hit.item.uri),hit.item.mime).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK or Intent.FLAG_GRANT_READ_URI_PERMISSION))}}}}.start()},capsule!!::updateLevel)
  capsule?.onCapsuleClick={if(capsule?.listening==true){voice?.stop();capsule?.updateMessage("Ask FlowFiles")}else voice?.start()}
  wm.addView(capsule,WindowManager.LayoutParams(760,154,WindowManager.LayoutParams.TYPE_APPLICATION_OVERLAY,WindowManager.LayoutParams.FLAG_NOT_FOCUSABLE or WindowManager.LayoutParams.FLAG_LAYOUT_NO_LIMITS,PixelFormat.TRANSLUCENT).apply{gravity=Gravity.BOTTOM or Gravity.CENTER_HORIZONTAL;y=96})
 }
 override fun onDestroy(){voice?.stop();capsule?.let{wm.removeView(it)};capsule=null;super.onDestroy()}
 override fun onBind(i:Intent?):IBinder?=null
}
