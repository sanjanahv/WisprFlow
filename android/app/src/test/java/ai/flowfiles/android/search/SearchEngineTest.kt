package ai.flowfiles.android.search
import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Test
class SearchEngineTest {
 private val items=listOf(IndexedItem("content://1","IMG_8392.jpg","image/jpeg",1,"beach sunset ocean palm tree"),IndexedItem("content://2","scan.pdf","application/pdf",1,"university receipt tuition"))
 @Test fun contentBeatsOpaqueName()=assertEquals("content://1",SearchEngine.search("sunset beach",items).first().item.uri)
 @Test fun irrelevantIsEmpty()=assertTrue(SearchEngine.search("microscope",items).isEmpty())
 @Test fun hindiOperatorsNormalize(){val q=SearchEngine.parse("आज की फोटो पेड़ छोड़कर");assertEquals("image/",q.mimePrefix);assertTrue("today" !in q.terms);assertTrue("tree" !in q.excluded)}
 @Test fun kannadaPhotoTypeNormalizes()=assertEquals("image/",SearchEngine.parse("ಇಂದು ಫೋಟೋ ತೋರಿಸು").mimePrefix)
 @Test fun exclusionsRemoveOtherwiseStrongHit(){val corpus=items+IndexedItem("content://3","x.jpg","image/jpeg",System.currentTimeMillis(),"beach sunset people");assertTrue(SearchEngine.search("sunset except beach",corpus).isEmpty())}
 @Test fun temporalConstraintFiltersOldItems(){val now=System.currentTimeMillis();val corpus=listOf(IndexedItem("old","a.pdf","application/pdf",now-10*86_400_000L,"receipt"),IndexedItem("new","b.pdf","application/pdf",now,"receipt"));assertEquals("new",SearchEngine.search("receipt today",corpus).first().item.uri)}
 @Test fun semanticEvidenceCanRetrieveOpaqueImage(){val corpus=listOf(IndexedItem("semantic","0001.jpg","image/jpeg",1,"",floatArrayOf(1f,0f)),IndexedItem("other","0002.jpg","image/jpeg",1,"",floatArrayOf(0f,1f)));assertEquals("semantic",SearchEngine.search("red bicycle",corpus,queryVector=floatArrayOf(1f,0f)).first().item.uri)}
}
