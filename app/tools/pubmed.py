"""
ابزار جست‌وجوی PubMed از طریق NCBI E-utilities (رایگان، بدون نیاز به API key
برای حجم درخواست پایین — رعایت‌کردن نرخ ۳ درخواست در ثانیه کافیه).

مستندات: https://www.ncbi.nlm.nih.gov/books/NBK25501/

نکته‌ی مهم: فقط عنوان مقاله کافی نیست — مدل برای گزارش اعداد واقعی (RR، CI،
p-value) نیاز به متن چکیده (Abstract) داره، وگرنه مجبور می‌شه از دانش عمومی
حدس بزنه که ممکنه با یافته‌ی واقعی مقاله فرق داشته باشه. برای همین بعد از
esummary (برای عنوان/نویسنده/مجله)، یه مرحله‌ی efetch هم می‌زنیم تا خود
چکیده رو بگیریم.
"""
import xml.etree.ElementTree as ET

import httpx

from app.config import settings

ESEARCH_URL = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/esearch.fcgi"
ESUMMARY_URL = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/esummary.fcgi"
EFETCH_URL = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/efetch.fcgi"

ABSTRACT_CHAR_LIMIT = 1200  # جلوگیری از حجیم شدن بیش از حد پاسخ به مدل


async def search_pubmed(query: str, max_results: int = 5) -> list[dict]:
    """
    جست‌وجو در PubMed و برگردوندن لیست مقالات (عنوان، نویسنده، سال، PMID، لینک، چکیده).
    سه مرحله: esearch برای PMIDها، esummary برای متادیتا، efetch برای متن چکیده.
    """
    max_results = max_results or settings.max_results_default

    async with httpx.AsyncClient(timeout=20.0) as client:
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

        # مرحله ۲: گرفتن متادیتا (عنوان، نویسنده، مجله، تاریخ)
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

        # مرحله ۳: گرفتن متن چکیده (Abstract) — همون چیزی که قبلاً جا افتاده بود
        abstracts = await _fetch_abstracts(client, id_list)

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
            "abstract": abstracts.get(pmid, ""),
            "url": f"https://pubmed.ncbi.nlm.nih.gov/{pmid}/",
        })

    return articles


async def _fetch_abstracts(client: httpx.AsyncClient, id_list: list[str]) -> dict[str, str]:
    """چکیده‌ی هر PMID رو از efetch (فرمت XML) می‌گیره و به یه دیکشنری pmid->abstract برمی‌گردونه."""
    params = {
        "db": "pubmed",
        "id": ",".join(id_list),
        "rettype": "abstract",
        "retmode": "xml",
    }
    if settings.ncbi_email:
        params["email"] = settings.ncbi_email

    try:
        resp = await client.get(EFETCH_URL, params=params)
        resp.raise_for_status()
    except httpx.HTTPError:
        return {}  # اگه efetch شکست خورد، بدون چکیده ادامه بده (بهتر از کرش کردن کامل)

    abstracts: dict[str, str] = {}
    try:
        root = ET.fromstring(resp.text)
    except ET.ParseError:
        return {}

    for article in root.findall(".//PubmedArticle"):
        pmid_el = article.find(".//PMID")
        if pmid_el is None or not pmid_el.text:
            continue
        pmid = pmid_el.text

        # چکیده ممکنه چندبخشی باشه (Background/Methods/Results/Conclusions)
        parts = []
        for abstract_text in article.findall(".//Abstract/AbstractText"):
            label = abstract_text.get("Label")
            text = "".join(abstract_text.itertext()).strip()
            if not text:
                continue
            parts.append(f"{label}: {text}" if label else text)

        if parts:
            full_text = " ".join(parts)
            abstracts[pmid] = _truncate(full_text)

    return abstracts


def _truncate(text: str, limit: int = ABSTRACT_CHAR_LIMIT) -> str:
    text = text.strip()
    return text if len(text) <= limit else text[:limit] + "..."


# ==== تعریف ابزار برای Tool Calling مدل ====
TOOL_DEFINITION = {
    "name": "search_pubmed",
    "description": (
        "جست‌وجو در پایگاه داده PubMed برای یافتن مقالات علمی پزشکی مرتبط با یک موضوع، "
        "بیماری، دارو، یا سوال بالینی. برای سوالات مربوط به شواهد پژوهشی و مقالات منتشرشده استفاده کن. "
        "خروجی هر مقاله شامل فیلد 'abstract' (متن چکیده) هم هست — همیشه قبل از گزارش هر عدد یا "
        "نتیجه‌ی کمّی (مثل RR، CI، p-value)، حتماً به همین متن چکیده مراجعه کن، نه به حافظه‌ی خودت؛ "
        "اگه چکیده خالی بود، صریح بگو که جزئیات کمّی این مقاله در دسترس نبوده."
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
