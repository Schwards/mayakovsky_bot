import asyncio
from aiogram import Bot, Dispatcher, types, F
from aiogram.filters import Command
from aiogram.types import InlineKeyboardMarkup, InlineKeyboardButton
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.client.session.aiohttp import AiohttpSession
from aiohttp_socks import ProxyConnector, ProxyType

from sheets_manager import SheetsManager
from database import Database
from datetime import datetime, timedelta

TOKEN = "9290925337:AAEpkUlkNYkOIInb6ZUrM-T6JnYhZDNiXGQ"

# --- ВАЖНО: НЕ создаём connector здесь, на уровне модуля! ---
# Создадим его позже, внутри main(), когда event loop уже запущен

# Пока что создаём обычного бота (без прокси) — это нужно для инициализации
bot = Bot(token=TOKEN)
dp = Dispatcher()

sheets = SheetsManager()
db = Database()

# Состояния для FSM
class RatingStates(StatesGroup):
    waiting_for_rating = State()

# Главное меню
def get_main_menu():
    keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="📅 Афиша", callback_data="menu_schedule")],
        [InlineKeyboardButton(text="🔔 Уведомления", callback_data="menu_notifications")],
        [InlineKeyboardButton(text="📊 Мои записи", callback_data="menu_registrations")]
    ])
    return keyboard

@dp.message(Command("start"))
async def cmd_start(message: types.Message):
    db.add_user(message.from_user.id, message.from_user.username)
    
    await message.answer(
        "👋 <b>Добро пожаловать в бот мероприятий в Маяковке!</b>\n\n"
        "Я помогу тебе не пропустить интересные события и записаться на них.\n\n"
        "Выбери действие:",
        reply_markup=get_main_menu(),
        parse_mode="HTML"
    )

# Обработка главного меню
@dp.callback_query(F.data == "menu_schedule")
async def callback_schedule(callback: types.CallbackQuery):
    keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="📅 На эту неделю", callback_data="schedule_this_week")],
        [InlineKeyboardButton(text="📅 На следующую неделю", callback_data="schedule_next_week")],
        [InlineKeyboardButton(text="📋 Все мероприятия", callback_data="schedule_all")],
        [InlineKeyboardButton(text="🔙 Назад", callback_data="back_to_menu")]
    ])
    await callback.message.edit_text("📅 <b>Афиша мероприятий</b>\n\nВыбери период:", reply_markup=keyboard, parse_mode="HTML")

@dp.callback_query(F.data == "menu_notifications")
async def callback_notifications(callback: types.CallbackQuery):
    settings = db.get_user_settings(callback.from_user.id)
    
    keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(
            text=f"{'✅' if settings['new_events'] else '❌'} Уведомления о новых мероприятиях",
            callback_data="toggle_new_events"
        )],
        [InlineKeyboardButton(
            text=f"{'✅' if settings['day_before'] else '❌'} Напоминание за день",
            callback_data="toggle_day_before"
        )],
        [InlineKeyboardButton(
            text=f"{'✅' if settings['hours_before'] else '❌'} Напоминание за 3 часа",
            callback_data="toggle_hours_before"
        )],
        [InlineKeyboardButton(text="🔙 Назад", callback_data="back_to_menu")]
    ])
    
    await callback.message.edit_text(
        "🔔 <b>Настройки уведомлений</b>\n\n"
        "Включи или выключи уведомления:",
        reply_markup=keyboard,
        parse_mode="HTML"
    )

@dp.callback_query(F.data.startswith("toggle_"))
async def callback_toggle_notification(callback: types.CallbackQuery):
    setting_map = {
        'toggle_new_events': ('notifications_new_events', 'new_events'),
        'toggle_day_before': ('notifications_day_before', 'day_before'),
        'toggle_hours_before': ('notifications_hours_before', 'hours_before')
    }
    
    db_field, _ = setting_map[callback.data]
    settings = db.get_user_settings(callback.from_user.id)
    
    # Переключаем значение
    current_value = settings.get(db_field.replace('notifications_', ''), False)
    new_value = 0 if current_value else 1
    
    db.update_notification_setting(callback.from_user.id, db_field, new_value)
    
    # Обновляем меню
    await callback.answer("Настройки обновлены!")
    await callback_notifications(callback)

@dp.callback_query(F.data == "menu_registrations")
async def callback_registrations(callback: types.CallbackQuery):
    registrations = db.get_user_registrations(callback.from_user.id)
    
    if not registrations:
        keyboard = InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="🔙 Назад", callback_data="back_to_menu")]
        ])
        await callback.message.edit_text(
            "📊 <b>Мои записи</b>\n\n"
            "У вас пока нет записей на мероприятия.",
            reply_markup=keyboard,
            parse_mode="HTML"
        )
        return
    
    keyboard_buttons = []
    for event_id in registrations:
        event = sheets.get_event_by_id(event_id)
        if event:
            keyboard_buttons.append([
                InlineKeyboardButton(
                    text=f"❌ {event['date'].strftime('%d.%m')} - {event['title']}",
                    callback_data=f"unregister_{event_id}"
                )
            ])
    
    keyboard_buttons.append([InlineKeyboardButton(text="🔙 Назад", callback_data="back_to_menu")])
    keyboard = InlineKeyboardMarkup(inline_keyboard=keyboard_buttons)
    
    await callback.message.edit_text(
        "📊 <b>Мои записи</b>\n\n"
        "Нажмите на мероприятие, чтобы отменить запись:",
        reply_markup=keyboard,
        parse_mode="HTML"
    )

@dp.callback_query(F.data.startswith("unregister_"))
async def callback_unregister(callback: types.CallbackQuery):
    event_id = callback.data.replace("unregister_", "")
    db.unregister_from_event(callback.from_user.id, event_id)
    
    # Обновляем счётчик в Google Sheets
    event = sheets.get_event_by_id(event_id)
    if event:
        new_count = db.get_registration_count(event_id)
        sheets.update_registered_count(event['row_index'], new_count)
    
    await callback.answer("Запись отменена!")
    await callback_registrations(callback)

@dp.callback_query(F.data == "back_to_menu")
async def callback_back_to_menu(callback: types.CallbackQuery):
    await callback.message.edit_text(
        "👋 <b>Добро пожаловать в бот мероприятий в Маяковке!</b>\n\n"
        "Выбери действие:",
        reply_markup=get_main_menu(),
        parse_mode="HTML"
    )

# Афиша
@dp.callback_query(F.data.startswith("schedule_"))
async def callback_show_schedule(callback: types.CallbackQuery):
    if callback.data == "schedule_this_week":
        events = sheets.get_events_for_week(weeks_ahead=0)
        title = "📅 Мероприятия на этой неделе"
    elif callback.data == "schedule_next_week":
        events = sheets.get_events_for_week(weeks_ahead=1)
        title = "📅 Мероприятия на следующей неделе"
    else:  # schedule_all
        events = sheets.get_upcoming_events()
        title = "📋 Все предстоящие мероприятия"
    
    if not events:
        keyboard = InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="🔙 Назад", callback_data="menu_schedule")]
        ])
        await callback.message.edit_text(f"{title}\n\nМероприятий нет.", reply_markup=keyboard, parse_mode="HTML")
        return
    
    text = f"<b>{title}</b>\n\n"
    keyboard_buttons = []
    
    for event in events:
        text += (
            f"📚 <b>{event['date'].strftime('%d.%m.%Y')}, {event['time']}</b>\n"
            f"{event['title']}\n"
            f"📍 {event['location']}"
        )
        if event['price']:
            text += f" | 💰 {event['price']} руб."
        text += "\n"
        if event['description']:
            text += f"_{event['description'][:100]}..._\n"
        text += "\n"
        
        # Кнопка "Подробнее"
        keyboard_buttons.append([
            InlineKeyboardButton(
                text=f"👀 {event['title'][:30]}",
                callback_data=f"event_{event['id']}"
            )
        ])
    
    keyboard_buttons.append([InlineKeyboardButton(text="🔙 Назад", callback_data="menu_schedule")])
    keyboard = InlineKeyboardMarkup(inline_keyboard=keyboard_buttons)
    
    await callback.message.edit_text(text, reply_markup=keyboard, parse_mode="HTML")

@dp.callback_query(F.data.startswith("event_"))
async def callback_event_details(callback: types.CallbackQuery):
    event_id = callback.data.replace("event_", "")
    event = sheets.get_event_by_id(event_id)
    
    if not event:
        await callback.answer("Мероприятие не найдено", show_alert=True)
        return
    
    registered_count = db.get_registration_count(event_id)
    is_registered = db.is_registered(callback.from_user.id, event_id)
    
    text = (
        f"📚 <b>{event['title']}</b>\n\n"
        f"📅 <b>Дата:</b> {event['date'].strftime('%d.%m.%Y')}\n"
        f"🕐 <b>Время:</b> {event['time']}\n"
        f"📍 <b>Место:</b> {event['location']}\n"
        f"🏷 <b>Категория:</b> {event['category']}\n"
    )
    
    if event['price']:
        text += f"💰 <b>Цена:</b> {event['price']} руб.\n"
    
    if event['max_seats'] > 0:
        text += f"👥 <b>Мест:</b> {registered_count}/{event['max_seats']}\n"
    
    if event['description']:
        text += f"\n📝 <b>Описание:</b>\n{event['description']}\n"
    
    keyboard_buttons = []
    
    if is_registered:
        keyboard_buttons.append([
            InlineKeyboardButton(text="❌ Я передумал", callback_data=f"unregister_{event_id}")
        ])
        text += "\n✅ <i>Вы записаны на это мероприятие</i>"
    else:
        if event['max_seats'] == 0 or registered_count < event['max_seats']:
            keyboard_buttons.append([
                InlineKeyboardButton(text="✅ Я иду", callback_data=f"register_{event_id}")
            ])
        else:
            text += "\n❌ <i>Все места заняты</i>"
    
    keyboard_buttons.append([InlineKeyboardButton(text="🔙 Назад", callback_data="schedule_all")])
    keyboard = InlineKeyboardMarkup(inline_keyboard=keyboard_buttons)
    
    await callback.message.edit_text(text, reply_markup=keyboard, parse_mode="HTML")

@dp.callback_query(F.data.startswith("register_"))
async def callback_register(callback: types.CallbackQuery):
    event_id = callback.data.replace("register_", "")
    event = sheets.get_event_by_id(event_id)
    
    if not event:
        await callback.answer("Мероприятие не найдено", show_alert=True)
        return
    
    # Проверяем количество мест
    registered_count = db.get_registration_count(event_id)
    if event['max_seats'] > 0 and registered_count >= event['max_seats']:
        await callback.answer("К сожалению, все места заняты", show_alert=True)
        return
    
    # Регистрируем
    success = db.register_for_event(callback.from_user.id, event_id)
    if success:
        new_count = db.get_registration_count(event_id)
        sheets.update_registered_count(event['row_index'], new_count)
        await callback.answer("Вы записаны!", show_alert=True)
        await callback_event_details(callback)
    else:
        await callback.answer("Вы уже записаны", show_alert=True)

# Обработка оценки
@dp.callback_query(F.data.startswith("rate_"))
async def callback_rate(callback: types.CallbackQuery, state: FSMContext):
    event_id = callback.data.replace("rate_", "")
    await state.update_data(event_id=event_id)
    await state.set_state(RatingStates.waiting_for_rating)
    
    keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text=str(i), callback_data=f"rating_{i}") for i in range(1, 6)],
        [InlineKeyboardButton(text=str(i), callback_data=f"rating_{i}") for i in range(6, 11)]
    ])
    
    await callback.message.edit_text(
        "Пожалуйста, оцените мероприятие на шкале от 1 до 10:",
        reply_markup=keyboard
    )

@dp.callback_query(F.data.startswith("rating_"), RatingStates.waiting_for_rating)
async def callback_rating(callback: types.CallbackQuery, state: FSMContext):
    rating = int(callback.data.replace("rating_", ""))
    data = await state.get_data()
    event_id = data['event_id']
    
    db.add_rating(callback.from_user.id, event_id, rating)
    
    # Обновляем среднюю оценку в Google Sheets
    event = sheets.get_event_by_id(event_id)
    if event:
        avg_rating = db.get_average_rating(event_id)
        sheets.update_avg_rating(event['row_index'], round(avg_rating, 1))
    
    await state.clear()
    await callback.message.edit_text(
        "Спасибо за оценку! Нам важно Ваше мнение!",
        reply_markup=get_main_menu()
    )

# Фоновые задачи
async def send_new_events_notifications():
    """Рассылает уведомления о новых мероприятиях"""
    new_events = sheets.get_new_events_for_mailing()
    
    for event in new_events:
        users = db.get_all_users_with_notifications('new_event')
        
        for user_id in users:
            if not db.has_notification_been_sent(user_id, event['id'], 'new_event'):
                try:
                    text = (
                        f"🆕 <b>Новое мероприятие!</b>\n\n"
                        f"📚 <b>{event['title']}</b>\n"
                        f"📅 {event['date'].strftime('%d.%m.%Y')}, {event['time']}\n"
                        f"📍 {event['location']}\n"
                    )
                    if event['description']:
                        text += f"\n_{event['description'][:150]}..._\n"
                    
                    keyboard = InlineKeyboardMarkup(inline_keyboard=[
                        [InlineKeyboardButton(text="Подробнее", callback_data=f"event_{event['id']}")]
                    ])
                    
                    await bot.send_message(user_id, text, reply_markup=keyboard, parse_mode="HTML")
                    db.log_notification(user_id, event['id'], 'new_event')
                except Exception as e:
                    print(f"Ошибка отправки пользователю {user_id}: {e}")
        
        sheets.mark_as_sent(event['row_index'])
        print(f"✅ Разослано уведомление о мероприятии: {event['title']}")

async def send_reminders():
    """Отправляет напоминания за день и за 3 часа"""
    now = datetime.now()
    events = sheets.get_upcoming_events()
    
    for event in events:
        event_datetime = datetime.strptime(f"{event['date_str']} {event['time']}", '%d.%m.%Y %H:%M')
        time_diff = event_datetime - now
        
        # Напоминание за день (24 часа ± 30 минут)
        if timedelta(hours=23, minutes=30) <= time_diff <= timedelta(hours=24, minutes=30):
            users = db.get_registered_users(event['id'])
            for user_id in users:
                if not db.has_notification_been_sent(user_id, event['id'], 'day_before'):
                    settings = db.get_user_settings(user_id)
                    if settings and settings['day_before']:
                        try:
                            await bot.send_message(
                                user_id,
                                f"⏰ <b>Напоминание!</b>\n\n"
                                f"Завтра состоится мероприятие «{event['title']}»\n"
                                f"📅 {event['date'].strftime('%d.%m.%Y')}, {event['time']}\n"
                                f"📍 {event['location']}",
                                parse_mode="HTML"
                            )
                            db.log_notification(user_id, event['id'], 'day_before')
                        except Exception as e:
                            print(f"Ошибка отправки напоминания пользователю {user_id}: {e}")
        
        # Напоминание за 3 часа (± 15 минут)
        elif timedelta(hours=2, minutes=45) <= time_diff <= timedelta(hours=3, minutes=15):
            users = db.get_registered_users(event['id'])
            for user_id in users:
                if not db.has_notification_been_sent(user_id, event['id'], 'hours_before'):
                    settings = db.get_user_settings(user_id)
                    if settings and settings['hours_before']:
                        try:
                            await bot.send_message(
                                user_id,
                                f"⏰ <b>Напоминание!</b>\n\n"
                                f"Через 3 часа состоится мероприятие «{event['title']}»\n"
                                f"🕐 {event['time']}\n"
                                f"📍 {event['location']}",
                                parse_mode="HTML"
                            )
                            db.log_notification(user_id, event['id'], 'hours_before')
                        except Exception as e:
                            print(f"Ошибка отправки напоминания пользователю {user_id}: {e}")

async def send_cancellation_notifications():
    """Отправляет уведомления об отмене мероприятий"""
    canceled_events = sheets.get_canceled_events()
    
    for event in canceled_events:
        if event.get('mailing_status') == 'Отменено' and event.get('cancel_reason'):
            users = db.get_registered_users(event['id'])
            
            for user_id in users:
                if not db.has_notification_been_sent(user_id, event['id'], 'canceled'):
                    try:
                        await bot.send_message(
                            user_id,
                            f"⚠️ <b>Внимание!</b>\n\n"
                            f"Мероприятие «{event['title']}» "
                            f"({event['date'].strftime('%d.%m.%Y')}, {event['location']}) отменено.\n\n"
                            f"Просим извинения за неудобства.\n"
                            f"Причина отмены: {event['cancel_reason']}",
                            parse_mode="HTML"
                        )
                        db.log_notification(user_id, event['id'], 'canceled')
                        db.unregister_from_event(user_id, event['id'])
                    except Exception as e:
                        print(f"Ошибка отправки уведомления об отмене пользователю {user_id}: {e}")

async def request_ratings():
    """Запрашивает оценки после проведения мероприятий"""
    yesterday = datetime.now().date() - timedelta(days=1)
    events = sheets.get_all_events()
    
    for event in events:
        if event['date'] == yesterday:
            users = db.get_registered_users(event['id'])
            
            for user_id in users:
                if not db.has_rated(user_id, event['id']):
                    if not db.has_notification_been_sent(user_id, event['id'], 'rating_request'):
                        try:
                            keyboard = InlineKeyboardMarkup(inline_keyboard=[
                                [InlineKeyboardButton(text="Оценить", callback_data=f"rate_{event['id']}")]
                            ])
                            
                            await bot.send_message(
                                user_id,
                                f"Вчера прошло мероприятие «{event['title']}».\n"
                                f"Пожалуйста, оцените его:",
                                reply_markup=keyboard
                            )
                            db.log_notification(user_id, event['id'], 'rating_request')
                        except Exception as e:
                            print(f"Ошибка отправки запроса оценки пользователю {user_id}: {e}")

async def background_tasks():
    """Фоновый цикл"""
    while True:
        try:
            await send_new_events_notifications()
            await send_reminders()
            await send_cancellation_notifications()
            await request_ratings()
        except Exception as e:
            print(f"Ошибка в фоновых задачах: {e}")
        
        await asyncio.sleep(1800)  # 30 минут

async def main():
    global bot
    # Просто создаём бота с токеном. Никаких прокси, IP и портов!
    bot = Bot(token=TOKEN)
    
    print("Бот запущен и слушает команды...")
    await asyncio.gather(
        dp.start_polling(bot),
        background_tasks()
    )

if __name__ == "__main__":
    asyncio.run(main())