package ai.flowfiles.android.data

import android.content.ContentUris
import android.content.Context
import android.graphics.Bitmap
import android.graphics.pdf.PdfRenderer
import android.net.Uri
import android.provider.MediaStore
import android.provider.OpenableColumns
import ai.flowfiles.android.search.IndexedItem
import com.google.mlkit.vision.common.InputImage
import com.google.mlkit.vision.label.ImageLabeling
import com.google.mlkit.vision.label.defaults.ImageLabelerOptions
import com.google.mlkit.vision.text.TextRecognition
import com.google.mlkit.vision.text.latin.TextRecognizerOptions
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.tasks.await
import kotlinx.coroutines.withContext
import java.util.zip.ZipInputStream

class ContentIndexer(private val context:Context,private val store:IndexStore){
 private val labels=ImageLabeling.getClient(ImageLabelerOptions.DEFAULT_OPTIONS)
 private val ocr=TextRecognition.getClient(TextRecognizerOptions.DEFAULT_OPTIONS)
 suspend fun index(onProgress:(Int,Int)->Unit):Int=withContext(Dispatchers.IO){
  val files=mediaImages()+documentTrees();val valid=files.map{it.uri}.toSet();var done=0
  files.forEach{x->if(store.needsIndex(x.uri,x.modified)){runCatching{extract(x)}.getOrNull()?.let(store::put)};done++;withContext(Dispatchers.Main){onProgress(done,files.size)}}
  store.prune(valid);done
 }
 private fun mediaImages():List<IndexedItem>{val out=mutableListOf<IndexedItem>();val cols=arrayOf(MediaStore.Images.Media._ID,MediaStore.Images.Media.DISPLAY_NAME,MediaStore.Images.Media.MIME_TYPE,MediaStore.Images.Media.DATE_MODIFIED);context.contentResolver.query(MediaStore.Images.Media.EXTERNAL_CONTENT_URI,cols,null,null,MediaStore.Images.Media.DATE_MODIFIED+" DESC")?.use{c->while(c.moveToNext()){val uri=ContentUris.withAppendedId(MediaStore.Images.Media.EXTERNAL_CONTENT_URI,c.getLong(0));out+=IndexedItem(uri.toString(),c.getString(1)?:"image",c.getString(2)?:"image/*",c.getLong(3),"")}};return out}
 private fun documentTrees():List<IndexedItem>{val out=mutableListOf<IndexedItem>();context.contentResolver.persistedUriPermissions.filter{it.isReadPermission}.forEach{grant->walk(android.provider.DocumentsContract.buildChildDocumentsUriUsingTree(grant.uri,android.provider.DocumentsContract.getTreeDocumentId(grant.uri)),out)};return out}
 private fun walk(children:Uri,out:MutableList<IndexedItem>){val p=arrayOf(android.provider.DocumentsContract.Document.COLUMN_DOCUMENT_ID,android.provider.DocumentsContract.Document.COLUMN_DISPLAY_NAME,android.provider.DocumentsContract.Document.COLUMN_MIME_TYPE,android.provider.DocumentsContract.Document.COLUMN_LAST_MODIFIED);context.contentResolver.query(children,p,null,null,null)?.use{c->while(c.moveToNext()){val id=c.getString(0);val uri=android.provider.DocumentsContract.buildDocumentUriUsingTree(children,id);val mime=c.getString(2)?:"application/octet-stream";if(mime==android.provider.DocumentsContract.Document.MIME_TYPE_DIR)walk(android.provider.DocumentsContract.buildChildDocumentsUriUsingTree(uri,id),out)else if(mime.startsWith("text/")||mime.contains("pdf")||mime.contains("word")||mime.startsWith("image/"))out+=IndexedItem(uri.toString(),c.getString(1)?:"document",mime,c.getLong(3),"")}}}
 private suspend fun extract(x:IndexedItem):IndexedItem{val uri=Uri.parse(x.uri);val text=when{ x.mime.startsWith("image/")->imageText(uri);x.mime=="application/pdf"->pdfText(uri);x.mime.contains("wordprocessingml")->docxText(uri);x.mime.startsWith("text/")->context.contentResolver.openInputStream(uri)!!.bufferedReader().use{it.readText().take(500_000)};else->""};return x.copy(content=text)}
 private suspend fun imageText(uri:Uri):String{val image=InputImage.fromFilePath(context,uri);val found=labels.process(image).await().filter{it.confidence>=.55f}.joinToString(" "){it.text};val words=ocr.process(image).await().text;return "$found $words".trim()}
 private suspend fun pdfText(uri:Uri):String{val fd=context.contentResolver.openFileDescriptor(uri,"r")?:return "";return fd.use{parcel->PdfRenderer(parcel).use{pdf->buildString{for(i in 0 until minOf(pdf.pageCount,12)){pdf.openPage(i).use{p->val scale=minOf(1f,1600f/p.width);val bmp=Bitmap.createBitmap((p.width*scale).toInt(),(p.height*scale).toInt(),Bitmap.Config.ARGB_8888);p.render(bmp,null,null,PdfRenderer.Page.RENDER_MODE_FOR_DISPLAY);append(ocr.process(InputImage.fromBitmap(bmp,0)).await().text).append('\n');bmp.recycle()}}}}}}
 private fun docxText(uri:Uri):String=context.contentResolver.openInputStream(uri)!!.use{input->ZipInputStream(input).use{zip->var e=zip.nextEntry;while(e!=null){if(e.name=="word/document.xml")return@use zip.bufferedReader().readText().replace(Regex("<[^>]+>")," ");e=zip.nextEntry};""}}
}
