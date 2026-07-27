"""Onboarding handlers: intro video, welcome, benefits, payment, consent.

All copy is served from the backend ``bot_screens`` block (injected as
``screens`` by :class:`ScreensMiddleware`). Nothing user-facing is hardcoded.

Onboarding edits a single screen message in place (welcome -> benefits ->
payment -> consent -> menu); the intro video is the one separate message. A
returning, already-consented user skips onboarding straight to the menu.
"""

from aiogram import F, Router
from aiogram.filters import CommandStart
from aiogram.types import CallbackQuery, Message

from qigong_tgbot.backend.client import BackendClient
from qigong_tgbot.backend.errors import PaymentUnavailableError
from qigong_tgbot.backend.screens import Screens
from qigong_tgbot.bot.handlers.utils import edit_screen
from qigong_tgbot.bot.keyboards import common
from qigong_tgbot.bot.services.intro import deliver_intro
from qigong_tgbot.bot.services.message_sink import MessageVideoSink

router = Router(name="start")


@router.message(CommandStart())
async def handle_start(
    message: Message,
    backend: BackendClient,
    access_token: str,
    screens: Screens,
) -> None:
    """Deliver onboarding for new users; land returning users on the menu.

    A user who has already accepted the legal documents skips the intro and
    welcome funnel and goes straight to the main menu.
    """
    profile = await backend.get_profile(access_token=access_token)
    if profile.consent_accepted:
        await message.answer(screens.menu_title, reply_markup=common.main_menu_keyboard(screens))
        return
    await deliver_intro(sink=MessageVideoSink(message), backend=backend)
    await message.answer(screens.welcome, reply_markup=common.welcome_keyboard(screens))


@router.callback_query(F.data == common.CB_SHOW_BENEFITS)
async def show_benefits(callback: CallbackQuery, screens: Screens) -> None:
    """Show the benefits screen (screen 2)."""
    await edit_screen(callback, screens.benefits, common.benefits_keyboard(screens))


@router.callback_query(F.data == common.CB_SHOW_PAYMENT)
async def show_payment(callback: CallbackQuery, screens: Screens) -> None:
    """Show the payment screen (screen 3)."""
    await edit_screen(callback, screens.payment, common.payment_keyboard(screens))


@router.callback_query(F.data == common.CB_BACK_WELCOME)
async def back_to_welcome(callback: CallbackQuery, screens: Screens) -> None:
    """Return to the welcome screen."""
    await edit_screen(callback, screens.welcome, common.welcome_keyboard(screens))


@router.callback_query(F.data == common.CB_PAY)
async def start_payment(
    callback: CallbackQuery,
    backend: BackendClient,
    access_token: str,
    screens: Screens,
) -> None:
    """Attempt to start a payment, then show the consent screen in place.

    Acquiring is stubbed: ``create_payment`` returns 503 with a detail message
    which we surface as an alert. Either way we move the user to the consent
    screen so the testable (admin-grant) access path can continue.
    """
    try:
        await backend.create_payment(access_token=access_token)
    except PaymentUnavailableError as error:
        await callback.answer(str(error), show_alert=True)
    else:
        await callback.answer()
    await _show_consent(callback, backend, screens)


async def _show_consent(callback: CallbackQuery, backend: BackendClient, screens: Screens) -> None:
    """Edit the current screen into the consent screen with document links."""
    documents = await backend.get_documents()
    if isinstance(callback.message, Message):
        await callback.message.edit_text(
            screens.documents_intro,
            reply_markup=common.consent_keyboard(screens, documents),
        )


@router.callback_query(F.data == common.CB_ACCEPT_DOCS)
async def accept_documents(
    callback: CallbackQuery,
    backend: BackendClient,
    access_token: str,
    screens: Screens,
) -> None:
    """Persist the user's legal consent, then open the main menu in place."""
    await backend.accept_consent(access_token=access_token)
    await edit_screen(callback, screens.menu_title, common.main_menu_keyboard(screens))
