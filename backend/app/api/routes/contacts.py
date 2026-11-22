import uuid

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user, get_session, rate_limit_phone_lookup
from app.models import Contact, User
from app.schemas.contact import (
    ContactCreate,
    ContactList,
    ContactPerson,
    ContactRename,
    PhoneSearch,
    PhoneSearchResults,
)
from app.services import contacts as contacts_service

router = APIRouter(prefix="/contacts", tags=["contacts"])


def _person(user: User, contact: Contact | None) -> ContactPerson:
    """The number is withheld unless this owner proved they already had it.

    Sharing a chat hands you someone's id; adding them by that id must not hand you
    their number in return. The client has always shown "—" there — this is what
    stops the API contradicting it.
    """
    return ContactPerson(
        id=user.id,
        display_name=user.display_name,
        alias=contact.alias if contact else None,
        phone=user.phone if contact and contact.phone_known else None,
        reading_language=user.reading_language,
        avatar_url=user.avatar_url,
        avatar_preset=user.avatar_preset,
        is_contact=contact is not None,
    )


@router.post("/search", response_model=PhoneSearchResults)
async def search_by_phone(
    body: PhoneSearch,
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
) -> PhoneSearchResults:
    """Look someone up by their number.

    A POST for what is plainly a read, and deliberately: the number goes in the body so
    it never reaches an access log. That trade was already made for the admin API; this
    endpoint was the last one still writing a phone number into a URL.

    The number is not echoed back unless the caller already proved they had it — the
    same rule as `_person`, and this is the endpoint that used to break it. It matters
    because the match is a prefix with the last few digits missing: handing the full
    number back turned "I know almost all of it" into "I know all of it", and with a
    rate limit of twenty a minute against a thousand-odd prefixes per operator code,
    an afternoon bought every colleague's name and number. Now a sweep yields names
    that were already visible in any shared chat, and nothing new.

    Rate limited on top of that, because the endpoint still answers "is this number
    registered" and that question should not be free to ask a thousand times.
    """
    await rate_limit_phone_lookup(current_user.id)
    found = await contacts_service.find_by_phone(session, current_user.id, body.phone)
    known = await contacts_service.known_contacts(session, current_user.id)
    return PhoneSearchResults(
        people=[
            ContactPerson(
                id=u.id,
                display_name=u.display_name,
                phone=u.phone if known.get(u.id) else None,
                reading_language=u.reading_language,
                avatar_url=u.avatar_url,
                avatar_preset=u.avatar_preset,
                is_contact=u.id in known,
            )
            for u in found
        ]
    )


@router.get("", response_model=ContactList)
async def list_contacts(
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
) -> ContactList:
    items = await contacts_service.list_contacts(session, current_user.id)
    return ContactList(contacts=[_person(user, contact) for contact, user in items])


@router.post("", response_model=ContactPerson, status_code=201)
async def add_contact(
    body: ContactCreate,
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
) -> ContactPerson:
    contact, user = await contacts_service.add_contact(
        session, current_user.id, body.user_id, body.phone
    )
    await session.commit()
    return _person(user, contact)


@router.patch("/{user_id}", response_model=ContactPerson)
async def rename_contact(
    user_id: uuid.UUID,
    body: ContactRename,
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
) -> ContactPerson:
    contact, user = await contacts_service.rename_contact(
        session, current_user.id, user_id, body.alias
    )
    await session.commit()
    return _person(user, contact)


@router.delete("/{user_id}", status_code=204)
async def remove_contact(
    user_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
) -> None:
    await contacts_service.remove_contact(session, current_user.id, user_id)
    await session.commit()
