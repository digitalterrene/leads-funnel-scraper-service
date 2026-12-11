from typing import Any, Literal, Optional
from pydantic import BaseModel, Field, HttpUrl


class FetchRequest(BaseModel):
    url: HttpUrl
    renderJs: bool = False
    timeoutMs: int = Field(default=15_000, ge=1_000, le=30_000)
    asyncJob: bool = False


class FetchResponse(BaseModel):
    finalUrl: str
    status: int = Field(ge=0, le=599)
    markdown: str = Field(max_length=500_000)
    links: list[str] = Field(default_factory=list, max_length=300)
    fetchedAt: str
    error: Optional[str] = None


class ContactItem(BaseModel):
    value: str = Field(min_length=2, max_length=254)
    type: Literal["email", "phone", "social"]
    subtype: Optional[str] = Field(default=None, max_length=60)
    source_url: str
    found_via: Literal["mailto", "tel", "jsonld", "regex"]
    snippet: str = Field(max_length=400)
    confidence: Literal["high", "medium", "low"]


class ExtractContactsRequest(BaseModel):
    url: HttpUrl
    maxPages: int = Field(default=4, ge=1, le=6)
    asyncJob: bool = False


class ExtractContactsResponse(BaseModel):
    domain: Optional[str] = None
    contacts: list[ContactItem] = Field(default_factory=list, max_length=50)


class RawListing(BaseModel):
    name: str = Field(min_length=1, max_length=160)
    category: Optional[str] = Field(default=None, max_length=120)
    address: Optional[str] = Field(default=None, max_length=240)
    suburb: Optional[str] = Field(default=None, max_length=100)
    city: Optional[str] = Field(default=None, max_length=100)
    phone: Optional[str] = Field(default=None, max_length=40)
    email: Optional[str] = Field(default=None, max_length=254)
    website: Optional[str] = Field(default=None, max_length=400)
    socialUrls: Optional[list[str]] = Field(default=None, max_length=10)
    rating: Optional[float] = Field(default=None, ge=0, le=5)
    reviewCount: Optional[int] = Field(default=None, ge=0)
    hours: Optional[str] = Field(default=None, max_length=300)
    businessStatus: Optional[
        Literal["OPERATIONAL", "CLOSED_TEMPORARILY", "CLOSED_PERMANENTLY", "UNKNOWN"]
    ] = None
    placeId: Optional[str] = Field(default=None, max_length=160)
    source: str = Field(min_length=1, max_length=60)
    sourceUrl: str
    lastSeenAt: Optional[str] = None
    rawPayload: Optional[dict[str, Any]] = None


class DiscoverRequest(BaseModel):
    source: Literal["yellosa", "directory"] = "directory"
    niche: str = Field(min_length=2, max_length=120)
    area: str = Field(min_length=2, max_length=120)
    directoryUrl: Optional[HttpUrl] = None
    limit: int = Field(default=20, ge=1, le=50)
    asyncJob: bool = False


class DiscoverResponse(BaseModel):
    listings: list[RawListing] = Field(default_factory=list, max_length=100)


class JobResponse(BaseModel):
    jobId: str
    status: Literal["queued", "running", "completed", "failed"]
    result: Optional[Any] = None
    error: Optional[str] = None
