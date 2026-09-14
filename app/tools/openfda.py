"""
ابزار جست‌وجوی openFDA برای اطلاعات ایمنی دارو (عوارض جانبی، هشدارها، تداخلات).
مستندات: https://open.fda.gov/apis/drug/label/

نکته: تداخلات بالینی مهم (مثل تداخل متفورمین با ماده‌ی حاجب یددار) همیشه تو
فیلد رسمی drug_interactions نیستن — گاهی فقط تو warnings یا
precautions اومدن. برای همین چندتا فیلد رو با هم می‌گیریم، نه فقط یکی.
"""
import httpx

from app.config import settings

LABEL_URL = "https://api.fda.gov/drug/label.json"
EVENT_URL = "https://api.fda.gov/drug/event.json"


async def search_drug_safety(drug_name: str, max_results: int = 3) -> dict:
    """
    اطلاعات برچسب دارو (هشدار جدی، هشدارها/احتیاط‌ها، تداخلات، عوارض جانبی) رو برمی‌گردونه.
    """
    max_results = max_results or settings.max_results_default

    params = {
        "search": f'openfda.brand_name:"{drug_name}" OR openfda.generic_name:"{drug_name}"',
        "limit": max_results,
    }

    async with httpx.AsyncClient(timeout=15.0) as client:
        resp = await client.get(LABEL_URL, params=params)

    if resp.status_code == 404:
        return {"drug_name": drug_name, "found": False, "results": []}

    resp.raise_for_status()
    data = resp.json()

    results = []
    for entry in data.get("results", []):
        openfda = entry.get("openfda", {})
        results.append({
            "brand_name": (openfda.get("brand_name") or ["نامشخص"])[0],
            "generic_name": (openfda.get("generic_name") or ["نامشخص"])[0],
            "boxed_warning": _field(entry, "boxed_warning"),
            "warnings": _field(entry, "warnings"),
            "warnings_and_cautions": _field(entry, "warnings_and_cautions"),
            "precautions": _field(entry, "precautions"),
            "drug_interactions": _field(entry, "drug_interactions"),
            "adverse_reactions": _field(entry, "adverse_reactions"),
        })

    return {"drug_name": drug_name, "found": bool(results), "results": results}


def _field(entry: dict, key: str, limit: int = 800) -> str:
    """یه فیلد از برچسب FDA رو می‌خونه (اگه وجود داشت) و کوتاهش می‌کنه."""
    values = entry.get(key)
    if not values:
        return ""
    text = values[0].strip()
    return text if len(text) <= limit else text[:limit] + "..."


# ==== تعریف ابزار برای Tool Calling مدل ====
TOOL_DEFINITION = {
    "name": "search_drug_safety",
    "description": (
        "جست‌وجوی اطلاعات ایمنی رسمی FDA برای یک دارو: هشدار جدی (boxed warning)، "
        "هشدارها و احتیاط‌ها، تداخلات دارویی ثبت‌شده، و عوارض جانبی. برای سوالات مربوط "
        "به ایمنی یا تداخل دارویی استفاده کن. توجه: بعضی تداخلات بالینی مهم (مثلاً تداخل "
        "با مواد حاجب یددار یا شرایط خاص) ممکنه فقط تو فیلد warnings یا precautions اومده "
        "باشن، نه لزوماً تو drug_interactions — همه‌ی این فیلدها رو قبل از پاسخ بررسی کن."
    ),
    "input_schema": {
        "type": "object",
        "properties": {
            "drug_name": {
                "type": "string",
                "description": "نام دارو به انگلیسی (نام تجاری یا ژنریک)",
            },
        },
        "required": ["drug_name"],
    },
}
