"""
ابزار جست‌وجوی PubMed از طریق NCBI E-utilities (رایگان، بدون نیاز به API key
برای حجم درخواست پایین — رعایت‌کردن نرخ ۳ درخواست در ثانیه کافیه).

مستندات: https://www.ncbi.nlm.nih.gov/books/NBK25501/
"""
import httpx

from app.config import settings

ESEARCH_URL = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/esearch.fcgi"
ESUMMARY_URL = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/esummary.fcgi"


async def search_pubmed(query: str, max_results: int = 5) -> list[dict]:
    """
    جست‌وجو در PubMed و برگردوندن لیست مقالات (عنوان، نویسنده، سال، PMID، لینک).
    دو مرحله: اول esearch برای گرفتن لیست PMIDها، بعد esummary برای جزئیات.
    """
    max_results = max_results or settings.max_results_default

    async with httpx.AsyncClient(timeout=15.0) as client:
        # مرحله ۱: پیدا کردن PMIDها
        search_params = {
            "db": "pubmed",
            "term": query,
            "retmax": max_results,
            "retmode": "json",
            "sort": "relevance",
        }
        if settings.ncbi_email:
            search_params["email"] = settings.ncbi_email

        search_resp = await client.get(ESEARCH_URL, params=search_params)
        search_resp.raise_for_status()
        id_list = search_resp.json().get("esearchresult", {}).get("idlist", [])

        if not id_list:
            return []

        # مرحله ۲: گرفتن جزئیات هر مقاله
        summary_params = {
            "db": "pubmed",
            "id": ",".join(id_list),
            "retmode": "json",
        }
        if settings.ncbi_email:
            summary_params["email"] = settings.ncbi_email

        summary_resp = await client.get(ESUMMARY_URL, params=summary_params)
        summary_resp.raise_for_status()
        result = summary_resp.json().get("result", {})

    articles = []
    for pmid in id_list:
        doc = result.get(pmid)
        if not doc:
            continue
        authors = doc.get("authors", [])
        first_author = authors[0]["name"] if authors else "نامشخص"
        author_str = f"{first_author} و همکاران" if len(authors) > 1 else first_author

        articles.append({
            "pmid": pmid,
            "title": doc.get("title", "").strip(),
            "authors": author_str,
            "journal": doc.get("fulljournalname", ""),
            "pub_date": doc.get("pubdate", ""),
            "url": f"https://pubmed.ncbi.nlm.nih.gov/{pmid}/",
        })

    return articles


# ==== تعریف ابزار برای Tool Calling مدل ====
TOOL_DEFINITION = {
    "name": "search_pubmed",
    "description": (
        "جست‌وجو در پایگاه داده PubMed برای یافتن مقالات علمی پزشکی مرتبط با یک موضوع، "
        "بیماری، دارو، یا سوال بالینی. برای سوالات مربوط به شواهد پژوهشی و مقالات منتشرشده استفاده کن."
    ),
    "input_schema": {
        "type": "object",
        "properties": {
            "query": {
                "type": "string",
                "description": "عبارت جست‌وجو به انگلیسی (PubMed بهترین نتیجه رو با اصطلاحات انگلیسی می‌ده)",
            },
            "max_results": {
                "type": "integer",
                "description": "حداکثر تعداد نتایج (پیش‌فرض ۵)",
                "default": 5,
            },
        },
        "required": ["query"],
    },
}
