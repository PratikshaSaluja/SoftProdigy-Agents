from pydantic import BaseModel, Field


class SEOBriefRequest(BaseModel):
    keyword_cluster: list[str] = Field(min_length=1)
    geo: str = "us"
    competitors: list[str] = Field(min_length=1)
    client_id: str = "default"


class SEOBrief(BaseModel):
    title: str
    meta_description: str = Field(max_length=160)
    target_keyword: str
    cluster_keywords: list[str]
    h1: str
    h2_headings: list[str]
    internal_link_suggestions: list[str]
    word_count_target: int = Field(gt=0)
    brief_outline: str
    confidence_score: float = Field(ge=0.0, le=1.0)
    asana_task_id: str
