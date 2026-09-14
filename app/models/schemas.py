from pydantic import BaseModel


class Source(BaseModel):
    type: str          # "pubmed" | "clinical_trial" | "fda"
    id: str            # PMID یا NCT number یا نام دارو
    title: str
    url: str
    extra: str | None = None  # اطلاعات کوتاه اضافه (مثلاً فاز کارآزمایی)


class AskRequest(BaseModel):
    question: str


class AskResponse(BaseModel):
    summary: str
    sources: list[Source]
    disclaimer: str = "این خلاصه‌ی شواهد علمی است، نه توصیه‌ی درمانی. تصمیم بالینی نهایی بر عهده‌ی پزشک معالج است."
