package ai.flowfiles.android.data

import android.content.ContentValues
import android.content.Context
import android.database.sqlite.SQLiteDatabase
import android.database.sqlite.SQLiteOpenHelper
import ai.flowfiles.android.search.IndexedItem
import java.nio.ByteBuffer
import java.nio.ByteOrder

data class IndexCoverage(val basic:Int,val advanced:Int,val pending:Int)
class IndexStore(context:Context):SQLiteOpenHelper(context,"flowfiles-index.db",null,3){
 override fun onCreate(db:SQLiteDatabase){db.execSQL("CREATE TABLE items(uri TEXT PRIMARY KEY,name TEXT NOT NULL,mime TEXT NOT NULL,modified INTEGER NOT NULL,content TEXT NOT NULL,indexed INTEGER NOT NULL,semantic_vector BLOB,semantic_model TEXT,semantic_indexed INTEGER,semantic_priority INTEGER NOT NULL DEFAULT 0)");db.execSQL("CREATE TABLE settings(key TEXT PRIMARY KEY,value TEXT NOT NULL)");db.execSQL("CREATE INDEX items_semantic_queue ON items(semantic_vector,semantic_priority DESC,modified DESC)")}
 override fun onUpgrade(db:SQLiteDatabase,oldVersion:Int,newVersion:Int){if(oldVersion<2){db.execSQL("ALTER TABLE items ADD COLUMN semantic_vector BLOB");db.execSQL("ALTER TABLE items ADD COLUMN semantic_model TEXT");db.execSQL("ALTER TABLE items ADD COLUMN semantic_indexed INTEGER");db.execSQL("ALTER TABLE items ADD COLUMN semantic_priority INTEGER NOT NULL DEFAULT 0");db.execSQL("CREATE TABLE IF NOT EXISTS settings(key TEXT PRIMARY KEY,value TEXT NOT NULL)")};if(oldVersion<3)db.execSQL("CREATE INDEX IF NOT EXISTS items_semantic_queue ON items(semantic_vector,semantic_priority DESC,modified DESC)")}
 fun needsIndex(uri:String,modified:Long)=readableDatabase.rawQuery("SELECT modified FROM items WHERE uri=?",arrayOf(uri)).use{!it.moveToFirst()||it.getLong(0)!=modified}
 fun put(x:IndexedItem){writableDatabase.execSQL("""INSERT INTO items(uri,name,mime,modified,content,indexed) VALUES(?,?,?,?,?,?) ON CONFLICT(uri) DO UPDATE SET name=excluded.name,mime=excluded.mime,modified=excluded.modified,content=excluded.content,indexed=excluded.indexed,semantic_vector=CASE WHEN items.modified=excluded.modified THEN items.semantic_vector ELSE NULL END,semantic_model=CASE WHEN items.modified=excluded.modified THEN items.semantic_model ELSE NULL END,semantic_indexed=CASE WHEN items.modified=excluded.modified THEN items.semantic_indexed ELSE NULL END""",arrayOf<Any>(x.uri,x.name,x.mime,x.modified,x.content,System.currentTimeMillis()))}
 fun all():List<IndexedItem>{val out=mutableListOf<IndexedItem>();readableDatabase.rawQuery("SELECT uri,name,mime,modified,content,semantic_vector FROM items",null).use{c->while(c.moveToNext())out+=IndexedItem(c.getString(0),c.getString(1),c.getString(2),c.getLong(3),c.getString(4),c.getBlob(5)?.floats())};return out}
 fun semanticQueue(limit:Int=8):List<IndexedItem>{val out=mutableListOf<IndexedItem>();readableDatabase.rawQuery("SELECT uri,name,mime,modified,content FROM items WHERE mime LIKE 'image/%' AND semantic_vector IS NULL ORDER BY semantic_priority DESC,modified DESC LIMIT ?",arrayOf(limit.toString())).use{c->while(c.moveToNext())out+=IndexedItem(c.getString(0),c.getString(1),c.getString(2),c.getLong(3),c.getString(4))};return out}
 fun saveVector(uri:String,modified:Long,model:String,vector:FloatArray){val values=ContentValues().apply{put("semantic_vector",vector.bytes());put("semantic_model",model);put("semantic_indexed",System.currentTimeMillis())};writableDatabase.update("items",values,"uri=? AND modified=?",arrayOf(uri,modified.toString()))}
 fun coverage():IndexCoverage=readableDatabase.rawQuery("SELECT COUNT(*),SUM(CASE WHEN semantic_vector IS NOT NULL THEN 1 ELSE 0 END),SUM(CASE WHEN mime LIKE 'image/%' AND semantic_vector IS NULL THEN 1 ELSE 0 END) FROM items",null).use{it.moveToFirst();IndexCoverage(it.getInt(0),it.getInt(1),it.getInt(2))}
 fun setting(key:String,fallback:String="")=readableDatabase.rawQuery("SELECT value FROM settings WHERE key=?",arrayOf(key)).use{if(it.moveToFirst())it.getString(0)else fallback}
 fun setSetting(key:String,value:String){writableDatabase.execSQL("INSERT INTO settings(key,value) VALUES(?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value",arrayOf(key,value))}
 fun prune(valid:Set<String>){if(valid.isEmpty())return;writableDatabase.delete("items","uri NOT IN (${valid.joinToString(","){"?"}})",valid.toTypedArray())}
 private fun FloatArray.bytes()=ByteBuffer.allocate(size*4).order(ByteOrder.LITTLE_ENDIAN).also{b->forEach(b::putFloat)}.array()
 private fun ByteArray.floats():FloatArray{val b=ByteBuffer.wrap(this).order(ByteOrder.LITTLE_ENDIAN);return FloatArray(size/4){b.float}}
}
