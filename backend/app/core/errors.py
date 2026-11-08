import logging

import sentry_sdk
from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

logger = logging.getLogger(__name__)


class AppError(Exception):

    status: int = 400
    code: str = "app_error"

    def __init__(self, message: str | None = None):
        self.message = message or self.code
        super().__init__(self.message)


class NotFoundError(AppError):
    status = 404
    code = "not_found"


class ConflictError(AppError):
    status = 409
    code = "conflict"


class LastAdminError(ConflictError):
    """This action would leave nobody able to open the admin panel.

    A code of its own rather than a bare conflict, for the same reason `NoAccessError`
    has one: the client shows a generic "that did not work" for anything it cannot
    name, and here the only useful thing to say is what to do instead — appoint
    somebody else first. Three different screens can raise it, and one word covers
    all three.
    """

    code = "last_admin"


class AccessRequiredError(ConflictError):
    """Cannot be made an administrator: this number cannot sign in.

    Its own code for the same reason as `LastAdminError` — the useful thing to say is
    what to do first, and a bare conflict would reach the screen as "that did not
    work".
    """

    code = "access_required"


class AlreadyInYourLanguageError(ConflictError):
    """"Translate" pressed under a message that is in the reader's own reading language.

    There is nothing to translate it into, and the press would otherwise be accepted
    and never answered, leaving the spinner up. The app does not show the button there;
    this is for a stale screen or a hand-made request.
    """

    code = "already_in_your_language"


class AuthError(AppError):
    status = 401
    code = "unauthorized"


class ForbiddenError(AppError):
    """Not named PermissionError: that shadows the builtin, so any module importing
    from here would silently stop catching real OS permission failures."""

    status = 403
    code = "forbidden"


class AccountBannedError(ForbiddenError):
    """This account was banned by an administrator after a report.

    A code of its own, not a bare 403: the app answers it with a screen that says the
    account is blocked for breaking the rules and where to write, and every other 403
    gets the generic message. The same reasoning as `NoAccessError`, which this must
    never be mistaken for — that one is a number not on the list, and is fixed by
    asking for access. A ban is not.
    """

    code = "account_banned"


class NoAccessError(AppError):
    """This phone number is not on the allow-list.

    A code of its own, not a bare 403: the sign-in screen shows its fallback message
    for anything it cannot name, and that fallback is "invalid phone number" — which
    would tell someone their own number is malformed when the truth is that nobody
    has given them access yet. Wrong, and a support call.
    """

    status = 403
    code = "no_access"


class FileTooLargeError(AppError):
    """413 rather than a plain 400: the client can say the one useful thing — how big
    the file was allowed to be — only if it can tell this apart from every other
    reason an upload was refused."""

    status = 413
    code = "file_too_large"


class UnsupportedFileError(AppError):
    """415, for the same reason. "That kind of file is not accepted" and "that file
    is too big" send a person to two different next actions."""

    status = 415
    code = "unsupported_file"


class VoiceTooLongError(FileTooLargeError):
    """A recording over its limits, in length or in bytes.

    A code of its own for the reason `DocumentTooLargeError` has one: the client says
    "no more than 25 MB" for `file_too_large`, and a voice message is held to minutes,
    not to that figure. The sentence has to match the ceiling that actually stopped it.
    """

    code = "voice_too_long"


class DocumentTooLargeError(FileTooLargeError):
    """Small enough to upload, too big to translate — and those are different limits.

    A code of its own for the same reason `LastAdminError` has one: the client says
    "no more than 25 MB" for `file_too_large`, and that sentence is a lie here. The
    ceiling that stopped this is measured in characters, not bytes, so a 3 MB
    spreadsheet with two million cells hits it while the size on disk looks fine.
    Telling that person to send a smaller file sends them to shrink the wrong thing.
    """

    code = "document_too_large"


class DocumentUnreadableError(AppError):
    """We accept this type, and this particular file still has no text in it.

    422 rather than 415: 415 says "not that kind of file", which would be wrong — a
    scanned PDF is a PDF and the upload was right to take it. What is missing is a
    text layer, and the only useful thing to say is "this is a picture of a page, not
    a page", which is a different next action from every other refusal here.
    """

    status = 422
    code = "document_unreadable"


class DocumentNotReadyError(ConflictError):
    """Asked for a translated file that is still being translated.

    Its own code because the client's fallback for a bare conflict is "that did not
    work", and here nothing has gone wrong at all — the answer is "not yet", and the
    right thing for the screen to do is keep showing that it is working. Reached by a
    client that asked before its socket told it to, which is any client that was
    asleep when the frame went out.
    """

    code = "document_not_ready"


class DocumentFailedError(ConflictError):
    """Asked for a translated file whose translation failed.

    A separate code from `document_not_ready` for one reason: shown as "still
    translating", this leaves a person waiting for something that is never coming.
    The useful sentence is "that did not work — try again", and the button that does
    so is right there.
    """

    code = "document_failed"


class RateLimitError(AppError):
    status = 429
    code = "rate_limited"


class BudgetSpentError(RateLimitError):
    """The company's translation budget for today is gone. Nobody in particular did it.

    A rate limit, and 429 is the honest status for it — too much has been asked for and
    the answer is to come back later. But its own code, because the sentence the client
    shows for `rate_limited` is "slow down", and there is nothing this person can slow
    down: the limit is shared, they may have pressed the button once, and the answer is
    tomorrow rather than in a minute.
    """

    code = "translation_budget_spent"


class OwnVoiceError(ConflictError):
    """The speaker pressed "Show text" on their own recording.

    A code of its own so a client does not have to read the message to tell this from
    any other conflict. The button is not drawn for the speaker, so this is an old build
    or a hand-made request.
    """

    code = "own_voice"


class VoiceBudgetSpentError(BudgetSpentError):
    """The company's speech recognition budget for today is gone.

    Its own code for the reason `BudgetSpentError` has one: "slow down" is no use to a
    person who pressed once, and "translation budget" names the wrong thing — the
    words are not the part that is spent. Words already recognised are still shown.
    """

    code = "voice_budget_spent"


class ServiceBusyError(AppError):
    """503 and not 429: nobody did anything wrong, there is just no room right now.

    The difference matters to the client. 429 means "you have sent too much" and the
    right answer is to slow down; this means "come back in a moment" and the right
    answer is to try the same thing again.
    """

    status = 503
    code = "service_busy"


class BadRequestError(AppError):
    status = 400
    code = "bad_request"


class VoiceTooShortError(BadRequestError):
    """A tap and a release. Not an error the person did wrong so much as nothing to
    send, which is a different thing to say to them than "the request was invalid"."""

    code = "voice_too_short"


_HTTP_CODES = {401: "unauthorized", 403: "forbidden", 404: "not_found", 405: "method_not_allowed"}


def register_exception_handlers(app: FastAPI) -> None:
    @app.exception_handler(AppError)
    async def _handle_app_error(_: Request, exc: AppError) -> JSONResponse:
        return JSONResponse(
            status_code=exc.status,
            content={"error": {"code": exc.code, "message": exc.message}},
        )

    @app.exception_handler(StarletteHTTPException)
    async def _handle_http_error(_: Request, exc: StarletteHTTPException) -> JSONResponse:
        """Routing's own refusals, in the envelope the client reads.

        Starlette answers an unknown path or a wrong method with `{"detail": ...}`, which
        the client cannot name and shows as a generic failure.
        """
        code = _HTTP_CODES.get(exc.status_code, "bad_request")
        return JSONResponse(
            status_code=exc.status_code,
            content={"error": {"code": code, "message": code}},
            headers=exc.headers,
        )

    @app.exception_handler(RequestValidationError)
    async def _handle_validation_error(_: Request, __: RequestValidationError) -> JSONResponse:
        return JSONResponse(
            status_code=422,
            content={"error": {"code": "validation_error", "message": "invalid request data"}},
        )

    @app.exception_handler(Exception)
    async def _handle_unexpected(_: Request, exc: Exception) -> JSONResponse:
        logger.exception("unhandled error")
        sentry_sdk.capture_exception(exc)
        return JSONResponse(
            status_code=500,
            content={"error": {"code": "internal_error", "message": "internal server error"}},
        )
