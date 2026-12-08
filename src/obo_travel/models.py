"""Small typed views of tool results.

Result shapes may grow over time, so every parser here tolerates unknown and
missing fields. Each object keeps the full dict it was built from in ``.raw``.
Links (``booking_url``, ``hotel_url``, ``search_url``, ``planner_url``) must be
passed on exactly as received.
"""

from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Union

__all__ = [
    "Money",
    "Price",
    "Freshness",
    "ToolResult",
    "Destination",
    "DestinationSearch",
    "HotelResult",
    "HotelSearch",
    "HotelDetails",
    "Offer",
    "HotelOffers",
    "OfferPolicies",
    "PriceCalendar",
    "Deal",
    "Deals",
    "TripOffer",
    "TripPlan",
    "TripIdea",
    "TripIdeas",
    "Brand",
    "BrandHotels",
    "ComparedHotel",
    "HotelComparison",
    "FlexibleDate",
    "FlexibleDates",
    "Weekend",
    "Weekends",
    "BookingLink",
]


def _d(value: Any) -> Dict[str, Any]:
    return value if isinstance(value, dict) else {}


def _l(value: Any) -> List[Any]:
    return value if isinstance(value, list) else []


def _hotel_id(data: Dict[str, Any]) -> Optional[str]:
    # Older answers call the same opaque value hotel_token.
    value = data.get("hotel_id")
    if value is None:
        value = data.get("hotel_token")
    return value


@dataclass
class Money:
    amount: Optional[float] = None
    currency: Optional[str] = None

    @classmethod
    def parse(cls, value: Any) -> Optional["Money"]:
        if isinstance(value, dict):
            return cls(amount=value.get("amount"), currency=value.get("currency"))
        return None

    def __str__(self) -> str:
        if self.amount is None:
            return ""
        return "{} {}".format(self.amount, self.currency or "").strip()


@dataclass
class Price:
    total: Optional[Money] = None
    nightly: Optional[Money] = None
    total_usd: Optional[float] = None
    nightly_usd: Optional[float] = None
    taxes_included: Optional[bool] = None
    fees_included: Optional[bool] = None
    extra_charges: List[Any] = field(default_factory=list)
    inclusions_note: Optional[str] = None
    raw: Dict[str, Any] = field(default_factory=dict, repr=False)

    @classmethod
    def parse(cls, value: Any) -> Optional["Price"]:
        if not isinstance(value, dict):
            return None
        return cls(
            total=Money.parse(value.get("total")),
            nightly=Money.parse(value.get("nightly")),
            total_usd=value.get("total_usd"),
            nightly_usd=value.get("nightly_usd"),
            taxes_included=value.get("taxes_included"),
            fees_included=value.get("fees_included"),
            extra_charges=_l(value.get("extra_charges")),
            inclusions_note=value.get("inclusions_note"),
            raw=value,
        )


PriceLike = Union[Price, float, int, None]


def _price(value: Any) -> Any:
    """A price block becomes a Price; a bare number or other value is kept as is."""
    if isinstance(value, dict):
        return Price.parse(value)
    return value


@dataclass
class Freshness:
    quoted_at: Optional[str] = None
    age_seconds: Optional[float] = None
    source: Optional[str] = None
    raw: Dict[str, Any] = field(default_factory=dict, repr=False)

    @classmethod
    def parse(cls, value: Any) -> Optional["Freshness"]:
        if not isinstance(value, dict):
            return None
        return cls(
            quoted_at=value.get("quoted_at"),
            age_seconds=value.get("age_seconds"),
            source=value.get("source"),
            raw=value,
        )


@dataclass
class ToolResult:
    """The generic result of ``call_tool``."""

    name: str
    structured: Dict[str, Any]
    text: str = ""
    correlation_id: Optional[str] = None
    raw: Dict[str, Any] = field(default_factory=dict, repr=False)

    @classmethod
    def parse(cls, name: str, result: Any) -> "ToolResult":
        result = _d(result)
        texts = [
            str(item.get("text", ""))
            for item in _l(result.get("content"))
            if isinstance(item, dict) and item.get("type") == "text"
        ]
        return cls(
            name=name,
            structured=_d(result.get("structuredContent")),
            text="\n".join(texts),
            correlation_id=_d(result.get("_meta")).get("correlation_id"),
            raw=result,
        )


@dataclass
class Destination:
    destination_id: Optional[str] = None
    name: Optional[str] = None
    type: Optional[str] = None
    city: Optional[str] = None
    region: Optional[str] = None
    country: Optional[str] = None
    country_code: Optional[str] = None
    latitude: Optional[float] = None
    longitude: Optional[float] = None
    confidence: Optional[float] = None
    hotel_count: Optional[int] = None
    search_url: Optional[str] = None
    hotel_id: Optional[str] = None
    stars: Optional[float] = None
    raw: Dict[str, Any] = field(default_factory=dict, repr=False)

    @classmethod
    def parse(cls, value: Any) -> "Destination":
        d = _d(value)
        return cls(
            destination_id=d.get("destination_id"),
            name=d.get("name"),
            type=d.get("type"),
            city=d.get("city"),
            region=d.get("region"),
            country=d.get("country"),
            country_code=d.get("country_code"),
            latitude=d.get("latitude"),
            longitude=d.get("longitude"),
            confidence=d.get("confidence"),
            hotel_count=d.get("hotel_count"),
            search_url=d.get("search_url"),
            hotel_id=_hotel_id(d),
            stars=d.get("stars"),
            raw=d,
        )


@dataclass
class DestinationSearch:
    query: Optional[str] = None
    candidates: List[Destination] = field(default_factory=list)
    ambiguous: Optional[bool] = None
    count: Optional[int] = None
    note: Optional[str] = None
    translated_query: Optional[str] = None
    incomplete: Optional[bool] = None
    raw: Dict[str, Any] = field(default_factory=dict, repr=False)

    @classmethod
    def parse(cls, value: Any) -> "DestinationSearch":
        d = _d(value)
        return cls(
            query=d.get("query"),
            # Without a query the server lists cities under "destinations".
            candidates=[
                Destination.parse(c)
                for c in _l(d.get("candidates") if "candidates" in d else d.get("destinations"))
            ],
            ambiguous=d.get("ambiguous"),
            count=d.get("count"),
            note=d.get("note"),
            translated_query=d.get("translated_query"),
            incomplete=d.get("incomplete"),
            raw=d,
        )


@dataclass
class HotelResult:
    hotel_id: Optional[str] = None
    name: Optional[str] = None
    stars: Optional[float] = None
    city: Optional[str] = None
    country: Optional[str] = None
    guest_rating: Optional[Dict[str, Any]] = None
    distance_km: Optional[float] = None
    price: PriceLike = None
    board: Optional[str] = None
    free_cancellation_until: Optional[str] = None
    booking_url: Optional[str] = None
    hotel_url: Optional[str] = None
    photo_url: Optional[str] = None
    freshness: Optional[Freshness] = None
    recommendation: Any = None
    raw: Dict[str, Any] = field(default_factory=dict, repr=False)

    @classmethod
    def parse(cls, value: Any) -> "HotelResult":
        d = _d(value)
        return cls(
            hotel_id=_hotel_id(d),
            name=d.get("name"),
            stars=d.get("stars"),
            city=d.get("city"),
            country=d.get("country"),
            guest_rating=d.get("guest_rating") if isinstance(d.get("guest_rating"), dict) else None,
            distance_km=d.get("distance_km"),
            price=_price(d.get("price")),
            board=d.get("board"),
            free_cancellation_until=d.get("free_cancellation_until"),
            booking_url=d.get("booking_url"),
            hotel_url=d.get("hotel_url"),
            photo_url=d.get("photo_url"),
            freshness=Freshness.parse(d.get("freshness")),
            recommendation=d.get("recommendation"),
            raw=d,
        )


@dataclass
class HotelSearch:
    results: List[HotelResult] = field(default_factory=list)
    total: Optional[int] = None
    offset: Optional[int] = None
    next_offset: Optional[int] = None
    partial: Optional[bool] = None
    freshness: Optional[Freshness] = None
    currency: Optional[str] = None
    nights: Optional[int] = None
    all_results_url: Optional[str] = None
    unrecognized_arguments: List[Any] = field(default_factory=list)
    raw: Dict[str, Any] = field(default_factory=dict, repr=False)

    @classmethod
    def parse(cls, value: Any) -> "HotelSearch":
        d = _d(value)
        return cls(
            results=[HotelResult.parse(r) for r in _l(d.get("results"))],
            total=d.get("total"),
            offset=d.get("offset"),
            next_offset=d.get("next_offset"),
            partial=d.get("partial"),
            freshness=Freshness.parse(d.get("freshness")),
            currency=d.get("currency"),
            nights=d.get("nights"),
            all_results_url=d.get("all_results_url"),
            unrecognized_arguments=_l(d.get("unrecognized_arguments")),
            raw=d,
        )


@dataclass
class HotelDetails:
    hotel_id: Optional[str] = None
    name: Optional[str] = None
    stars: Optional[float] = None
    guest_rating: Any = None
    address: Any = None
    coordinates: Optional[Dict[str, Any]] = None
    description: Optional[str] = None
    image_count: Optional[int] = None
    check_in_time: Optional[str] = None
    check_out_time: Optional[str] = None
    facilities: List[Any] = field(default_factory=list)
    rooms: List[Any] = field(default_factory=list)
    hotel_url: Optional[str] = None
    note: Optional[str] = None
    raw: Dict[str, Any] = field(default_factory=dict, repr=False)

    @classmethod
    def parse(cls, value: Any) -> "HotelDetails":
        d = _d(value)
        h = _d(d.get("hotel"))
        return cls(
            hotel_id=_hotel_id(h),
            name=h.get("name"),
            stars=h.get("stars"),
            guest_rating=h.get("guest_rating"),
            address=h.get("address"),
            coordinates=h.get("coordinates") if isinstance(h.get("coordinates"), dict) else None,
            description=h.get("description"),
            image_count=h.get("image_count"),
            check_in_time=h.get("check_in_time"),
            check_out_time=h.get("check_out_time"),
            facilities=_l(h.get("facilities")),
            rooms=_l(h.get("rooms")),
            hotel_url=h.get("hotel_url"),
            note=d.get("note"),
            raw=d,
        )


@dataclass
class Offer:
    offer_id: Optional[str] = None
    room: Any = None
    room_name: Optional[str] = None
    board: Optional[str] = None
    meal_plan: Optional[str] = None
    price: PriceLike = None
    refundable: Optional[bool] = None
    free_cancellation_until: Optional[str] = None
    cancellation: Any = None
    payment: Any = None
    availability: Any = None
    freshness: Optional[Freshness] = None
    booking_url: Optional[str] = None
    raw: Dict[str, Any] = field(default_factory=dict, repr=False)

    @classmethod
    def parse(cls, value: Any) -> "Offer":
        d = _d(value)
        return cls(
            offer_id=d.get("offer_id"),
            room=d.get("room"),
            room_name=d.get("room_name"),
            board=d.get("board"),
            meal_plan=d.get("meal_plan"),
            price=_price(d.get("price")),
            refundable=d.get("refundable"),
            free_cancellation_until=d.get("free_cancellation_until"),
            cancellation=d.get("cancellation"),
            payment=d.get("payment"),
            availability=d.get("availability"),
            freshness=Freshness.parse(d.get("freshness")),
            booking_url=d.get("booking_url"),
            raw=d,
        )


@dataclass
class HotelOffers:
    hotel: Any = None
    offers: List[Offer] = field(default_factory=list)
    available: Optional[bool] = None
    booking_url: Optional[str] = None
    freshness: Optional[Freshness] = None
    cheapest_total: Any = None
    cheapest_refundable_total: Any = None
    offer_expires_at: Optional[str] = None
    raw: Dict[str, Any] = field(default_factory=dict, repr=False)

    @classmethod
    def parse(cls, value: Any) -> "HotelOffers":
        d = _d(value)
        summary = _d(d.get("summary"))
        return cls(
            hotel=d.get("hotel"),
            offers=[Offer.parse(o) for o in _l(d.get("offers"))],
            available=d.get("available"),
            booking_url=d.get("booking_url"),
            freshness=Freshness.parse(d.get("freshness")),
            cheapest_total=summary.get("cheapest_total"),
            cheapest_refundable_total=summary.get("cheapest_refundable_total"),
            offer_expires_at=d.get("offer_expires_at"),
            raw=d,
        )


@dataclass
class OfferPolicies:
    """``confirmed_price`` holds flat numbers (total_price, per_night, currency,
    total_price_usd, per_night_usd). ``penalties`` items carry from, to, kind
    and the fee fields; ``cancellation`` has the same shape as on an offer."""

    offer_id: Optional[str] = None
    hotel: Optional[Dict[str, Any]] = None
    room: Optional[str] = None
    board: Optional[str] = None
    meal_plan: Optional[str] = None
    check_in: Optional[str] = None
    check_out: Optional[str] = None
    nights: Optional[int] = None
    confirmed_price: Optional[Dict[str, Any]] = None
    price: PriceLike = None
    price_changed_since_search: Optional[bool] = None
    currency: Optional[str] = None
    free_cancellation: Optional[bool] = None
    free_cancellation_until: Optional[str] = None
    cancellation_deadline: Optional[str] = None
    cancellation: Optional[Dict[str, Any]] = None
    penalties: List[Dict[str, Any]] = field(default_factory=list)
    restrictions: List[str] = field(default_factory=list)
    payment: Optional[Dict[str, Any]] = None
    note: Optional[str] = None
    booking_url: Optional[str] = None
    raw: Dict[str, Any] = field(default_factory=dict, repr=False)

    @classmethod
    def parse(cls, value: Any) -> "OfferPolicies":
        d = _d(value)
        return cls(
            offer_id=d.get("offer_id"),
            hotel=d.get("hotel") if isinstance(d.get("hotel"), dict) else None,
            room=d.get("room"),
            board=d.get("board"),
            meal_plan=d.get("meal_plan"),
            check_in=d.get("check_in"),
            check_out=d.get("check_out"),
            nights=d.get("nights"),
            confirmed_price=d.get("confirmed_price") if isinstance(d.get("confirmed_price"), dict) else None,
            price=_price(d.get("price")),
            price_changed_since_search=d.get("price_changed_since_search"),
            currency=d.get("currency"),
            free_cancellation=d.get("free_cancellation"),
            free_cancellation_until=d.get("free_cancellation_until"),
            cancellation_deadline=d.get("cancellation_deadline"),
            cancellation=d.get("cancellation") if isinstance(d.get("cancellation"), dict) else None,
            penalties=[x for x in _l(d.get("penalties")) if isinstance(x, dict)],
            restrictions=[str(x) for x in _l(d.get("restrictions"))],
            payment=d.get("payment") if isinstance(d.get("payment"), dict) else None,
            note=d.get("note"),
            booking_url=d.get("booking_url"),
            raw=d,
        )


@dataclass
class PriceCalendar:
    hotel: Any = None
    start_date: Optional[str] = None
    end_date: Optional[str] = None
    currency: Optional[str] = None
    nights: Dict[str, Any] = field(default_factory=dict)
    nights_with_prices: Optional[int] = None
    cheapest_night: Any = None
    freshness: Optional[Freshness] = None
    partial: Optional[bool] = None
    raw: Dict[str, Any] = field(default_factory=dict, repr=False)

    @classmethod
    def parse(cls, value: Any) -> "PriceCalendar":
        d = _d(value)
        return cls(
            hotel=d.get("hotel"),
            start_date=d.get("start_date"),
            end_date=d.get("end_date"),
            currency=d.get("currency"),
            nights=_d(d.get("nights")),
            nights_with_prices=d.get("nights_with_prices"),
            cheapest_night=d.get("cheapest_night"),
            freshness=Freshness.parse(d.get("freshness")),
            partial=d.get("partial"),
            raw=d,
        )


@dataclass
class Deal:
    check_in: Optional[str] = None
    check_out: Optional[str] = None
    hotel_id: Optional[str] = None
    hotel: Any = None
    stars: Optional[float] = None
    board: Optional[str] = None
    free_cancellation_until: Optional[str] = None
    price: PriceLike = None
    booking_url: Optional[str] = None
    raw: Dict[str, Any] = field(default_factory=dict, repr=False)

    @classmethod
    def parse(cls, value: Any) -> "Deal":
        d = _d(value)
        return cls(
            check_in=d.get("check_in"),
            check_out=d.get("check_out"),
            hotel_id=_hotel_id(d),
            hotel=d.get("hotel"),
            stars=d.get("stars"),
            board=d.get("board"),
            free_cancellation_until=d.get("free_cancellation_until"),
            price=_price(d.get("price")),
            booking_url=d.get("booking_url"),
            raw=d,
        )


@dataclass
class Deals:
    destination: Optional[str] = None
    nights: Optional[int] = None
    deals: List[Deal] = field(default_factory=list)
    windows_checked: List[str] = field(default_factory=list)
    windows_skipped: List[str] = field(default_factory=list)
    note: Optional[str] = None
    currency: Optional[str] = None
    partial: Optional[bool] = None
    raw: Dict[str, Any] = field(default_factory=dict, repr=False)

    @classmethod
    def parse(cls, value: Any) -> "Deals":
        d = _d(value)
        return cls(
            destination=d.get("destination"),
            nights=d.get("nights"),
            deals=[Deal.parse(x) for x in _l(d.get("deals"))],
            windows_checked=[str(x) for x in _l(d.get("windows_checked"))],
            windows_skipped=[str(x) for x in _l(d.get("windows_skipped"))],
            note=d.get("note"),
            currency=d.get("currency"),
            partial=d.get("partial"),
            raw=d,
        )


@dataclass
class TripOffer:
    hotel_id: Optional[str] = None
    name: Optional[str] = None
    city: Optional[str] = None
    country: Optional[str] = None
    check_in: Optional[str] = None
    check_out: Optional[str] = None
    total_price: Any = None
    per_night: Any = None
    price: PriceLike = None
    leftover: Any = None
    currency: Optional[str] = None
    over_budget: Optional[bool] = None
    why: Any = None
    photo_url: Optional[str] = None
    booking_url: Optional[str] = None
    raw: Dict[str, Any] = field(default_factory=dict, repr=False)

    @classmethod
    def parse(cls, value: Any) -> "TripOffer":
        d = _d(value)
        return cls(
            hotel_id=_hotel_id(d),
            name=d.get("name"),
            city=d.get("city"),
            country=d.get("country"),
            check_in=d.get("check_in"),
            check_out=d.get("check_out"),
            total_price=d.get("total_price"),
            per_night=d.get("per_night"),
            price=_price(d.get("price")),
            leftover=d.get("leftover"),
            currency=d.get("currency"),
            over_budget=d.get("over_budget"),
            why=d.get("why"),
            photo_url=d.get("photo_url"),
            booking_url=d.get("booking_url"),
            raw=d,
        )


@dataclass
class TripPlan:
    budget: Any = None
    offers: List[TripOffer] = field(default_factory=list)
    planner_url: Optional[str] = None
    min_price_found: Any = None
    relaxed: Any = None
    raw: Dict[str, Any] = field(default_factory=dict, repr=False)

    @classmethod
    def parse(cls, value: Any) -> "TripPlan":
        d = _d(value)
        return cls(
            budget=d.get("budget"),
            offers=[TripOffer.parse(o) for o in _l(d.get("offers"))],
            planner_url=d.get("planner_url"),
            min_price_found=d.get("min_price_found"),
            relaxed=d.get("relaxed"),
            raw=d,
        )


@dataclass
class TripIdea:
    city: Optional[str] = None
    why: Optional[str] = None
    hotels_on_obo: Optional[int] = None
    search_url: Optional[str] = None
    destination_id: Optional[str] = None
    raw: Dict[str, Any] = field(default_factory=dict, repr=False)

    @classmethod
    def parse(cls, value: Any) -> "TripIdea":
        d = _d(value)
        return cls(
            city=d.get("city"),
            why=d.get("why"),
            hotels_on_obo=d.get("hotels_on_obo"),
            search_url=d.get("search_url"),
            destination_id=d.get("destination_id"),
            raw=d,
        )


@dataclass
class TripIdeas:
    theme: Optional[str] = None
    ideas: List[TripIdea] = field(default_factory=list)
    available_themes: List[Any] = field(default_factory=list)
    raw: Dict[str, Any] = field(default_factory=dict, repr=False)

    @classmethod
    def parse(cls, value: Any) -> "TripIdeas":
        d = _d(value)
        return cls(
            theme=d.get("theme"),
            ideas=[TripIdea.parse(i) for i in _l(d.get("ideas"))],
            available_themes=_l(d.get("available_themes")),
            raw=d,
        )


@dataclass
class Brand:
    name: Optional[str] = None
    slug: Optional[str] = None
    raw: Dict[str, Any] = field(default_factory=dict, repr=False)

    @classmethod
    def parse(cls, value: Any) -> Optional["Brand"]:
        if isinstance(value, dict):
            return cls(name=value.get("name"), slug=value.get("slug"), raw=value)
        if isinstance(value, str):  # tolerate a plain brand name
            return cls(name=value)
        return None


@dataclass
class BrandHotels:
    brand: Optional[Brand] = None
    threshold: Optional[str] = None
    from_price: Optional[Dict[str, Any]] = None
    regions: List[Dict[str, Any]] = field(default_factory=list)
    countries: List[Dict[str, Any]] = field(default_factory=list)
    hotels: List[Dict[str, Any]] = field(default_factory=list)
    url: Optional[str] = None
    currency: Optional[str] = None
    raw: Dict[str, Any] = field(default_factory=dict, repr=False)

    @classmethod
    def parse(cls, value: Any) -> "BrandHotels":
        d = _d(value)
        return cls(
            brand=Brand.parse(d.get("brand")),
            threshold=d.get("threshold"),
            from_price=d.get("from_price") if isinstance(d.get("from_price"), dict) else None,
            regions=[r for r in _l(d.get("regions")) if isinstance(r, dict)],
            countries=[c for c in _l(d.get("countries")) if isinstance(c, dict)],
            hotels=[h for h in _l(d.get("hotels")) if isinstance(h, dict)],
            url=d.get("url"),
            currency=d.get("currency"),
            raw=d,
        )


@dataclass
class ComparedHotel:
    hotel_id: Optional[str] = None
    available: Optional[bool] = None
    total: Any = None
    nightly: Any = None
    total_usd: Optional[float] = None
    cheapest_refundable_total: Any = None
    cheapest_offer_id: Optional[str] = None
    booking_url: Optional[str] = None
    freshness: Optional[Freshness] = None
    raw: Dict[str, Any] = field(default_factory=dict, repr=False)

    @classmethod
    def parse(cls, value: Any) -> "ComparedHotel":
        d = _d(value)
        return cls(
            hotel_id=_hotel_id(d),
            available=d.get("available"),
            total=d.get("total"),
            nightly=d.get("nightly"),
            total_usd=d.get("total_usd"),
            cheapest_refundable_total=d.get("cheapest_refundable_total"),
            cheapest_offer_id=d.get("cheapest_offer_id"),
            booking_url=d.get("booking_url"),
            freshness=Freshness.parse(d.get("freshness")),
            raw=d,
        )


@dataclass
class HotelComparison:
    comparison: List[ComparedHotel] = field(default_factory=list)
    winners: Any = None
    shared_amenities: List[Any] = field(default_factory=list)
    raw: Dict[str, Any] = field(default_factory=dict, repr=False)

    @classmethod
    def parse(cls, value: Any) -> "HotelComparison":
        d = _d(value)
        return cls(
            comparison=[ComparedHotel.parse(c) for c in _l(d.get("comparison"))],
            winners=d.get("winners"),
            shared_amenities=_l(d.get("shared_amenities")),
            raw=d,
        )


@dataclass
class FlexibleDate:
    check_in: Optional[str] = None
    check_out: Optional[str] = None
    nights: Optional[int] = None
    price: PriceLike = None
    savings_vs_median: Any = None
    hotel: Any = None
    search_url: Optional[str] = None
    booking_url: Optional[str] = None
    freshness: Optional[Freshness] = None
    raw: Dict[str, Any] = field(default_factory=dict, repr=False)

    @classmethod
    def parse(cls, value: Any) -> "FlexibleDate":
        d = _d(value)
        return cls(
            check_in=d.get("check_in"),
            check_out=d.get("check_out"),
            nights=d.get("nights"),
            price=_price(d.get("price")),
            savings_vs_median=d.get("savings_vs_median"),
            hotel=d.get("hotel"),
            search_url=d.get("search_url"),
            booking_url=d.get("booking_url"),
            freshness=Freshness.parse(d.get("freshness")),
            raw=d,
        )


@dataclass
class FlexibleDates:
    mode: Optional[str] = None
    results: List[FlexibleDate] = field(default_factory=list)
    median_total: Any = None
    freshness: Optional[Freshness] = None
    partial: Optional[bool] = None
    raw: Dict[str, Any] = field(default_factory=dict, repr=False)

    @classmethod
    def parse(cls, value: Any) -> "FlexibleDates":
        d = _d(value)
        return cls(
            mode=d.get("mode"),
            results=[FlexibleDate.parse(r) for r in _l(d.get("results"))],
            median_total=d.get("median_total"),
            freshness=Freshness.parse(d.get("freshness")),
            partial=d.get("partial"),
            raw=d,
        )


@dataclass
class Weekend:
    check_in: Optional[str] = None
    check_out: Optional[str] = None
    label: Optional[str] = None
    price: PriceLike = None
    saving_pct: Optional[float] = None
    search_url: Optional[str] = None
    raw: Dict[str, Any] = field(default_factory=dict, repr=False)

    @classmethod
    def parse(cls, value: Any) -> "Weekend":
        d = _d(value)
        return cls(
            check_in=d.get("check_in"),
            check_out=d.get("check_out"),
            label=d.get("label"),
            price=_price(d.get("price")),
            saving_pct=d.get("saving_pct"),
            search_url=d.get("search_url"),
            raw=d,
        )


@dataclass
class Weekends:
    destination: Any = None
    country: Optional[str] = None
    note: Optional[str] = None
    tracked: Any = None
    weeks: Optional[int] = None
    currency: Optional[str] = None
    weekends: List[Weekend] = field(default_factory=list)
    raw: Dict[str, Any] = field(default_factory=dict, repr=False)

    @classmethod
    def parse(cls, value: Any) -> "Weekends":
        d = _d(value)
        return cls(
            destination=d.get("destination"),
            country=d.get("country"),
            note=d.get("note"),
            tracked=d.get("tracked"),
            weeks=d.get("weeks"),
            currency=d.get("currency"),
            weekends=[Weekend.parse(w) for w in _l(d.get("weekends"))],
            raw=d,
        )


@dataclass
class BookingLink:
    url: Optional[str] = None
    expires_at: Optional[str] = None
    revalidate: Any = None
    room_name: Optional[str] = None
    note: Optional[str] = None
    hotel: Any = None
    offer: Any = None
    destination: Any = None
    stay: Any = None
    raw: Dict[str, Any] = field(default_factory=dict, repr=False)

    @classmethod
    def parse(cls, value: Any) -> "BookingLink":
        d = _d(value)
        link = _d(d.get("link"))
        return cls(
            url=d.get("url") or link.get("url"),
            expires_at=d.get("expires_at") or link.get("expires_at"),
            revalidate=d.get("revalidate", link.get("revalidate")),
            room_name=link.get("room_name"),
            note=link.get("note"),
            hotel=d.get("hotel"),
            offer=d.get("offer"),
            destination=d.get("destination"),
            stay=d.get("stay"),
            raw=d,
        )


def price_text(price: Any) -> str:
    """A short human string for a price value, whatever its shape."""
    if isinstance(price, Price):
        if price.total is not None and price.total.amount is not None:
            return str(price.total)
        if price.nightly is not None and price.nightly.amount is not None:
            return "{} a night".format(price.nightly)
        return ""
    if isinstance(price, dict):
        money = Money.parse(price)
        return str(money) if money else ""
    if price is None:
        return ""
    return str(price)
