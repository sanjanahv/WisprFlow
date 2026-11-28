package ai.flowfiles.android.search

import java.text.Normalizer
import java.util.Locale
import kotlin.math.ln
import kotlin.math.sqrt

data class IndexedItem(val uri:String,val name:String,val mime:String,val modified:Long,val content:String,val semanticVector:FloatArray?=null)
enum class MatchConfidence { STRONG, POSSIBLE }
data class SearchHit(val item:IndexedItem,val score:Double,val confidence:MatchConfidence=MatchConfidence.POSSIBLE,val evidence:List<String> = emptyList())
data class QueryIntent(val terms:List<String>,val excluded:List<String>,val afterMillis:Long?=null,val beforeMillis:Long?=null,val mimePrefix:String?=null)

object SearchEngine {
 private val aliases=mapOf("आज" to "today","कल" to "yesterday","पिछले" to "last","दिन" to "days","छोड़कर" to "except","नहीं" to "not","फोटो" to "photos","तस्वीर" to "photos","ಇಂದು" to "today","ನಿನ್ನೆ" to "yesterday","ಕಳೆದ" to "last","ದಿನ" to "days","ಬಿಟ್ಟು" to "except","ಅಲ್ಲ" to "not","ಫೋಟೋ" to "photos","ಚಿತ್ರ" to "photos")
 fun normalize(value:String):String { var out=Normalizer.normalize(value.lowercase(Locale.ROOT),Normalizer.Form.NFKC);aliases.forEach{(a,b)->out=out.replace(a," $b ")};return out.replace(Regex("\\s+")," ").trim() }
 fun tokens(value:String)=normalize(value).split(Regex("[^\\p{L}\\p{N}._-]+")).filter{it.length>1}
 fun parse(query:String,now:Long=System.currentTimeMillis()):QueryIntent {
  val q=normalize(query);val day=86_400_000L;var after:Long?=null;var before:Long?=null
  when { Regex("\\btoday\\b").containsMatchIn(q)->after=now-day;Regex("\\byesterday\\b").containsMatchIn(q)->{after=now-2*day;before=now-day};else->Regex("\\blast\\s+(\\d+)\\s+(day|days|week|weeks|month|months)").find(q)?.let{val n=it.groupValues[1].toLong();val d=when{it.groupValues[2].startsWith("week")->7;it.groupValues[2].startsWith("month")->30;else->1};after=now-n*d*day}}
  val exclusion=Regex("\\b(?:except|excluding|without|not)\\s+([\\p{L}\\p{N}._-]+(?:\\s+[\\p{L}\\p{N}._-]+){0,2})")
  val excluded=exclusion.findAll(q).flatMap{tokens(it.groupValues[1]).asSequence()}.toList()
  val cleaned=q.replace(exclusion," ").replace(Regex("\\b(?:today|yesterday|last\\s+\\d+\\s+(?:day|days|week|weeks|month|months))\\b")," ")
  val mime=when{Regex("\\b(photo|photos|image|images|picture|pictures)\\b").containsMatchIn(cleaned)->"image/";Regex("\\b(pdf|document|documents|notes|receipt|receipts)\\b").containsMatchIn(cleaned)->"document/";else->null}
  val stop=setOf("find","show","open","get","my","me","the","a","an","from","with","in","of","please","photos","photo","images","image","documents","document")
  return QueryIntent(tokens(cleaned).filterNot{it in stop},excluded,after,before,mime)
 }
 fun search(query:String,items:List<IndexedItem>,limit:Int=12,queryVector:FloatArray?=null):List<SearchHit>{
  val intent=parse(query);if(intent.terms.isEmpty()&&intent.afterMillis==null)return emptyList();val total=items.size.coerceAtLeast(1);val df=intent.terms.associateWith{t->items.count{t in tokens(it.content)}.coerceAtLeast(1)}
  val hits=items.asSequence().filter{i->(intent.afterMillis==null||i.modified>=intent.afterMillis)&&(intent.beforeMillis==null||i.modified<intent.beforeMillis)&&(intent.mimePrefix==null||if(intent.mimePrefix=="document/")!i.mime.startsWith("image/")else i.mime.startsWith(intent.mimePrefix))&&intent.excluded.none{it in tokens(i.content+" "+i.name)}}.mapNotNull{i->
   val body=tokens(i.content);val names=tokens(i.name);val lexical=intent.terms.sumOf{t->val f=body.count{it==t};if(f==0)0.0 else(1+ln(f.toDouble()))*ln(1+total.toDouble()/df.getValue(t))};val filename=intent.terms.count{it in names}*.18;val semantic=if(queryVector!=null&&i.semanticVector!=null)cosine(queryVector,i.semanticVector).coerceAtLeast(0.0)else 0.0;val score=lexical+filename+semantic*2.2;val evidence=buildList{if(lexical>0)add("content");if(semantic>.18)add("semantic");if(filename>0)add("filename")};if(score<.42||evidence.isEmpty())null else SearchHit(i,score,if(lexical>=1||semantic>=.35)MatchConfidence.STRONG else MatchConfidence.POSSIBLE,evidence)
  }.sortedByDescending{it.score}.take(limit).toList();return hits
 }
 private fun cosine(a:FloatArray,b:FloatArray):Double{if(a.size!=b.size||a.isEmpty())return 0.0;var d=0.0;var aa=0.0;var bb=0.0;for(i in a.indices){d+=a[i]*b[i];aa+=a[i]*a[i];bb+=b[i]*b[i]};return if(aa==0.0||bb==0.0)0.0 else d/(sqrt(aa)*sqrt(bb))}
}
