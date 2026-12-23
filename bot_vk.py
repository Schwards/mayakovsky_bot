import vk_api
from vk_api.longpoll import VkLongPoll, VkEventType
from vk_api.keyboard import VkKeyboard, VkKeyboardColor
import json
import threading
import time
from excel_manager import ExcelManager
from database import Database

# === НАСТРОЙКИ ===
from config import VK_TOKEN, EXCEL_PATH, MODE

print(f"🚀 Бот запущен в режиме: {MODE}")
print(f"📂 Путь к файлу: {EXCEL_PATH}")

# Инициализация
vk_session = vk_api.VkApi(token=VK_TOKEN)
vk = vk_session.get_api()
longpoll = VkLongPoll(vk_session)

excel = ExcelManager(EXCEL_PATH)
db = Database()

# === ФУНКЦИИ ОТПРАВКИ ===
def send_message(user_id, message, keyboard=None):
    """Отправляет сообщение с опциональной клавиатурой"""
    params = {
        'user_id': user_id,
        'message': message,
        'random_id': 0
    }
    if keyboard:
        params['keyboard'] = keyboard
    
    try:
        vk.messages.send(**params)
    except Exception as e:
        print(f"❌ Ошибка отправки пользователю {user_id}: {e}")

# === КЛАВИАТУРЫ ===
def get_main_keyboard():
    keyboard = VkKeyboard(one_time=False)
    keyboard.add_button("📅 Афиша", color=VkKeyboardColor.PRIMARY, payload={"cmd": "afisha"})
    keyboard.add_button("🔔 Уведомления", color=VkKeyboardColor.SECONDARY, payload={"cmd": "notifications"})
    keyboard.add_line()
    keyboard.add_button("📊 Мои записи", color=VkKeyboardColor.POSITIVE, payload={"cmd": "my_registrations"})
    return keyboard.get_keyboard()

def get_schedule_keyboard():
    keyboard = VkKeyboard(one_time=False)
    keyboard.add_button("На эту неделю", color=VkKeyboardColor.SECONDARY, payload={"cmd": "week_this"})
    keyboard.add_button("На следующую неделю", color=VkKeyboardColor.SECONDARY, payload={"cmd": "week_next"})
    keyboard.add_line()
    keyboard.add_button("Все мероприятия", color=VkKeyboardColor.SECONDARY, payload={"cmd": "all_events"})
    keyboard.add_line()
    keyboard.add_button("🔙 Назад в меню", color=VkKeyboardColor.NEGATIVE, payload={"cmd": "menu"})
    return keyboard.get_keyboard()

def get_notifications_keyboard(settings):
    keyboard = VkKeyboard(one_time=False)
    status_new = "✅" if settings['new_events'] else "❌"
    status_day = "✅" if settings['day_before'] else "❌"
    status_hours = "✅" if settings['hours_before'] else "❌"
    
    keyboard.add_button(f"{status_new} О новых мероприятиях", color=VkKeyboardColor.SECONDARY, payload={"cmd": "toggle_new"})
    keyboard.add_line()
    keyboard.add_button(f"{status_day} Напоминание за день", color=VkKeyboardColor.SECONDARY, payload={"cmd": "toggle_day"})
    keyboard.add_line()
    keyboard.add_button(f"{status_hours} Напоминание за 3 часа", color=VkKeyboardColor.SECONDARY, payload={"cmd": "toggle_hours"})
    keyboard.add_line()
    keyboard.add_button("🔙 Назад в меню", color=VkKeyboardColor.NEGATIVE, payload={"cmd": "menu"})
    return keyboard.get_keyboard()

def get_event_buttons(event_id, is_registered):
    """Возвращает клавиатуру для конкретного мероприятия"""
    keyboard = VkKeyboard(one_time=False)
    if is_registered:
        keyboard.add_button("❌ Я передумал", color=VkKeyboardColor.NEGATIVE, payload={"cmd": "unregister", "event_id": event_id})
    else:
        keyboard.add_button("✅ Я иду", color=VkKeyboardColor.POSITIVE, payload={"cmd": "register", "event_id": event_id})
    keyboard.add_line()
    keyboard.add_button("🔙 К афише", color=VkKeyboardColor.SECONDARY, payload={"cmd": "afisha"})
    return keyboard.get_keyboard()

# === ОБРАБОТКА СООБЩЕНИЙ ===
# Словарь для хранения последнего просмотренного мероприятия для каждого пользователя
user_last_event = {}

def handle_message(event):
    user_id = event.user_id
    
    # Отладка
    print(f"🔍 Событие: {event}")
    if hasattr(event, 'message'):
        print(f"🔍 Message: {event.message}")
        if hasattr(event.message, 'payload'):
            print(f"🔍 Payload: {event.message.payload}")
    
    # Определяем команду
    cmd = None
    payload_data = {}
    
    if hasattr(event, 'message') and hasattr(event.message, 'payload'):
        try:
            payload_data = json.loads(event.message.payload)
            cmd = payload_data.get('cmd', '').lower()
            print(f"🔘 Нажата кнопка с командой: {cmd}")
        except Exception as e:
            print(f"⚠️ Ошибка парсинга payload: {e}")
            cmd = None
    
    if cmd is None:
        text = event.text.strip().lower() if event.text else ''
        print(f"📩 Получен текст от {user_id}: '{text}'")
        
        # Маппинг текста на команды
        text_to_cmd = {
            'начать': 'menu',
            'start': 'menu',
            '/start': 'menu',
            'меню': 'menu',
            '📅 афиша': 'afisha',
            'афиша': 'afisha',
            '🔔 уведомления': 'notifications',
            'уведомления': 'notifications',
            '📊 мои записи': 'my_registrations',
            'мои записи': 'my_registrations',
            'на эту неделю': 'week_this',
            'на следующую неделю': 'week_next',
            'все мероприятия': 'all_events',
            '🔙 назад в меню': 'menu',
            '✅ я иду': 'register',
            '❌ я передумал': 'unregister',
            '🔙 к афише': 'afisha',
        }
        cmd = text_to_cmd.get(text, None)
        
        # Обработка динамических кнопок
        if cmd is None:
            if text.startswith('👀 '):
                cmd = 'event_details'
                title_part = text.replace('👀 ', '').replace('...', '').strip()
                payload_data['title'] = title_part
                print(f"🔍 Пользователь хочет посмотреть мероприятие: {title_part}")
            
            elif text.startswith('✅ о новых мероприятиях') or text.startswith('❌ о новых мероприятиях'):
                cmd = 'toggle_new'
            
            elif text.startswith('✅ напоминание за день') or text.startswith('❌ напоминание за день'):
                cmd = 'toggle_day'
            
            elif text.startswith('✅ напоминание за 3 часа') or text.startswith('❌ напоминание за 3 часа'):
                cmd = 'toggle_hours'
            
            elif text.startswith('❌ отменить:'):
                cmd = 'unregister'
                title_part = text.replace('❌ отменить:', '').replace('...', '').strip()
                payload_data['title'] = title_part
    else:
        print(f"📩 Получена команда от {user_id}: '{cmd}'")
    
    # Добавляем пользователя в БД
    db.add_user(user_id, f"vk_user_{user_id}")
    
    # === МАРШРУТИЗАЦИЯ КОМАНД ===
    
    if cmd == 'menu':
        send_message(user_id, 
            "👋 Добро пожаловать в бот мероприятий библиотеки им. Маяковского!\n\n"
            "Выберите действие:", 
            get_main_keyboard())
        return
    
    if cmd == 'afisha':
        send_message(user_id, "📅 Афиша мероприятий\n\nВыберите период:", get_schedule_keyboard())
        return
    
    if cmd == 'week_this':
        events = excel.get_events_for_week(weeks_ahead=0)
        send_events_list(user_id, events, "📅 Мероприятия на этой неделе:")
        return
    
    if cmd == 'week_next':
        events = excel.get_events_for_week(weeks_ahead=1)
        send_events_list(user_id, events, "📅 Мероприятия на следующей неделе:")
        return
    
    if cmd == 'all_events':
        events = excel.get_upcoming_events()
        send_events_list(user_id, events, "📋 Все предстоящие мероприятия:")
        return
    
    if cmd == 'event_details':
        title_part = payload_data.get('title')
        if title_part:
            events = excel.get_all_events()
            target_event = None
            for e in events:
                if title_part.lower() in e['title'].lower():
                    target_event = e
                    break
            
            if target_event:
                event_id = target_event['id']
                # СОХРАНЯЕМ последнее просмотренное мероприятие для этого пользователя
                user_last_event[user_id] = event_id
                print(f"💾 Сохранено последнее мероприятие для пользователя {user_id}: {event_id}")
                
                is_registered = db.is_registered(user_id, event_id)
                registered_count = db.get_registration_count(event_id)
                
                msg = f"📚 {target_event['title']}\n\n"
                msg += f"📅 {target_event['date'].strftime('%d.%m.%Y')}, {target_event['time']}\n"
                msg += f"📍 {target_event['location']}\n"
                
                if target_event['price'] and str(target_event['price']) != '0':
                    msg += f"💰 Цена: {target_event['price']} руб.\n"
                
                if target_event['max_seats'] > 0:
                    msg += f"👥 Мест: {registered_count}/{target_event['max_seats']}\n"
                
                if target_event['description']:
                    msg += f"\n{target_event['description']}\n"
                
                if is_registered:
                    msg += "\n✅ Вы записаны на это мероприятие"
                
                send_message(user_id, msg, get_event_buttons(event_id, is_registered))
            else:
                send_message(user_id, "❌ Мероприятие не найдено.", get_main_keyboard())
        else:
            send_message(user_id, "❌ Не удалось определить мероприятие.", get_main_keyboard())
        return
    
    if cmd == 'notifications':
        settings = db.get_user_settings(user_id)
        send_message(user_id, 
            "🔔 Настройки уведомлений\n\n"
            "Нажмите на кнопку, чтобы включить или выключить:", 
            get_notifications_keyboard(settings))
        return
    
    if cmd == 'toggle_new':
        toggle_setting(user_id, 'notifications_new_events')
        return
    if cmd == 'toggle_day':
        toggle_setting(user_id, 'notifications_day_before')
        return
    if cmd == 'toggle_hours':
        toggle_setting(user_id, 'notifications_hours_before')
        return
    
    if cmd == 'my_registrations':
        show_my_registrations(user_id)
        return
    
    if cmd == 'register':
        # Берем event_id из payload или из сохраненного состояния
        event_id = payload_data.get('event_id') or user_last_event.get(user_id)
        print(f"✅ Запись на мероприятие: event_id={event_id}, из payload={payload_data.get('event_id')}, из состояния={user_last_event.get(user_id)}")
        register_for_event(user_id, event_id)
        return
    
    if cmd == 'unregister':
        event_id = payload_data.get('event_id') or user_last_event.get(user_id)
        print(f"❌ Отмена записи: event_id={event_id}")
        unregister_from_event(user_id, event_id)
        return
    
    send_message(user_id, 
        "Я не понял команду. Выберите действие из меню:", 
        get_main_keyboard())
    
    # Добавляем пользователя в БД
    db.add_user(user_id, f"vk_user_{user_id}")
    
    # === МАРШРУТИЗАЦИЯ КОМАНД ===
    
    # Главное меню
    if cmd == 'menu':
        send_message(user_id, 
            "👋 Добро пожаловать в бот мероприятий библиотеки им. Маяковского!\n\n"
            "Выберите действие:", 
            get_main_keyboard())
        return
    
    # Афиша — выбор периода
    if cmd == 'afisha':
        send_message(user_id, "📅 Афиша мероприятий\n\nВыберите период:", get_schedule_keyboard())
        return
    
    # Мероприятия на эту неделю
    if cmd == 'week_this':
        events = excel.get_events_for_week(weeks_ahead=0)
        send_events_list(user_id, events, "📅 Мероприятия на этой неделе:")
        return
    
    # Мероприятия на следующую неделю
    if cmd == 'week_next':
        events = excel.get_events_for_week(weeks_ahead=1)
        send_events_list(user_id, events, "📅 Мероприятия на следующей неделе:")
        return
    
    # Все мероприятия
    if cmd == 'all_events':
        events = excel.get_upcoming_events()
        send_events_list(user_id, events, "📋 Все предстоящие мероприятия:")
        return
    
    # Просмотр деталей мероприятия
    if cmd == 'event_details':
        title_part = payload_data.get('title')
        if title_part:
            # Ищем мероприятие по частичному совпадению названия
            events = excel.get_all_events()
            target_event = None
            for e in events:
                if title_part.lower() in e['title'].lower():
                    target_event = e
                    break
            
            if target_event:
                event_id = target_event['id']
                is_registered = db.is_registered(user_id, event_id)
                registered_count = db.get_registration_count(event_id)
                
                msg = f"📚 {target_event['title']}\n\n"
                msg += f"📅 {target_event['date'].strftime('%d.%m.%Y')}, {target_event['time']}\n"
                msg += f"📍 {target_event['location']}\n"
                
                if target_event['price'] and str(target_event['price']) != '0':
                    msg += f"💰 Цена: {target_event['price']} руб.\n"
                
                if target_event['max_seats'] > 0:
                    msg += f"👥 Мест: {registered_count}/{target_event['max_seats']}\n"
                
                if target_event['description']:
                    msg += f"\n{target_event['description']}\n"
                
                if is_registered:
                    msg += "\n✅ Вы записаны на это мероприятие"
                
                send_message(user_id, msg, get_event_buttons(event_id, is_registered))
            else:
                send_message(user_id, "❌ Мероприятие не найдено.", get_main_keyboard())
        else:
            send_message(user_id, "❌ Не удалось определить мероприятие.", get_main_keyboard())
        return
    
    # Уведомления
    if cmd == 'notifications':
        settings = db.get_user_settings(user_id)
        send_message(user_id, 
            "🔔 Настройки уведомлений\n\n"
            "Нажмите на кнопку, чтобы включить или выключить:", 
            get_notifications_keyboard(settings))
        return
    
    # Переключатели уведомлений
    if cmd == 'toggle_new':
        toggle_setting(user_id, 'notifications_new_events')
        return
    if cmd == 'toggle_day':
        toggle_setting(user_id, 'notifications_day_before')
        return
    if cmd == 'toggle_hours':
        toggle_setting(user_id, 'notifications_hours_before')
        return
    
    # Мои записи
    if cmd == 'my_registrations':
        show_my_registrations(user_id)
        return
    
    # Запись на мероприятие
    if cmd == 'register':
        event_id = payload_data.get('event_id')
        title = payload_data.get('title')
        register_for_event(user_id, event_id, title)
        return
    
    # Отмена записи
    if cmd == 'unregister':
        event_id = payload_data.get('event_id')
        title = payload_data.get('title')
        unregister_from_event(user_id, event_id, title)
        return
    
    # Нераспознанная команда
    send_message(user_id, 
        "Я не понял команду. Выберите действие из меню:", 
        get_main_keyboard())

# === ВСПОМОГАТЕЛЬНЫЕ ФУНКЦИИ ===

def send_events_list(user_id, events, title):
    """Отправляет список мероприятий с кнопками"""
    if not events:
        keyboard = VkKeyboard(one_time=False)
        keyboard.add_button("🔙 Назад в меню", color=VkKeyboardColor.NEGATIVE, payload={"cmd": "menu"})
        send_message(user_id, f"{title}\n\nМероприятий пока нет.", keyboard.get_keyboard())
        return
    
    msg = f"{title}\n\n"
    keyboard = VkKeyboard(one_time=False)
    
    for event in events[:5]:  # Ограничиваем 5 штуками
        msg += f"📚 {event['date'].strftime('%d.%m.%Y')}, {event['time']}\n"
        msg += f"{event['title']}\n"
        msg += f"📍 {event['location']}"
        if event['price'] and str(event['price']) != '0':
            msg += f" | 💰 {event['price']} руб."
        if event['max_seats'] > 0:
            registered = db.get_registration_count(event['id'])
            msg += f" | 👥 {registered}/{event['max_seats']}"
        msg += "\n\n"
        
        # Кнопка "Подробнее" для каждого мероприятия
        keyboard.add_button(
            f"👀 {event['title'][:25]}...", 
            color=VkKeyboardColor.PRIMARY,
            payload={"cmd": "event_details", "event_id": event['id']}
        )
        keyboard.add_line()
    
    keyboard.add_button("🔙 Назад в меню", color=VkKeyboardColor.NEGATIVE, payload={"cmd": "menu"})
    send_message(user_id, msg, keyboard.get_keyboard())

def show_my_registrations(user_id):
    """Показывает список записей пользователя"""
    registrations = db.get_user_registrations(user_id)
    
    if not registrations:
        keyboard = VkKeyboard(one_time=False)
        keyboard.add_button("🔙 Назад в меню", color=VkKeyboardColor.NEGATIVE, payload={"cmd": "menu"})
        send_message(user_id, "📊 У вас пока нет записей на мероприятия.", keyboard.get_keyboard())
        return
    
    msg = "📊 Мои записи:\n\n"
    keyboard = VkKeyboard(one_time=False)
    
    for event_id in registrations:
        event = excel.get_event_by_id(event_id)
        if event:
            msg += f"📚 {event['date'].strftime('%d.%m.%Y')}, {event['time']} — {event['title']}\n"
            msg += f"📍 {event['location']}\n\n"
            keyboard.add_button(
                f"❌ Отменить: {event['title'][:20]}...", 
                color=VkKeyboardColor.NEGATIVE,
                payload={"cmd": "unregister", "event_id": event_id}
            )
            keyboard.add_line()
    
    keyboard.add_button("🔙 Назад в меню", color=VkKeyboardColor.SECONDARY, payload={"cmd": "menu"})
    send_message(user_id, msg, keyboard.get_keyboard())

def register_for_event(user_id, event_id=None, title=None):
    """Регистрирует пользователя на мероприятие"""
    target_event = None
    
    # Если есть event_id — ищем по нему
    if event_id:
        target_event = excel.get_event_by_id(event_id)
    # Если есть title — ищем по названию
    elif title:
        events = excel.get_all_events()
        for e in events:
            if title.lower() in e['title'].lower():
                target_event = e
                break
    
    if not target_event:
        send_message(user_id, "❌ Мероприятие не найдено.", get_main_keyboard())
        return
    
    event_id = target_event['id']
    
    if db.is_registered(user_id, event_id):
        send_message(user_id, "⚠️ Вы уже записаны на это мероприятие.", get_main_keyboard())
        return
    
    registered_count = db.get_registration_count(event_id)
    if target_event['max_seats'] > 0 and registered_count >= target_event['max_seats']:
        send_message(user_id, "❌ К сожалению, все места заняты.", get_main_keyboard())
        return
    
    db.register_for_event(user_id, event_id)
    new_count = db.get_registration_count(event_id)
    excel.update_registered_count(target_event['row_index'], new_count)
    
    send_message(user_id, 
        f"✅ Вы успешно записаны на «{target_event['title']}»!\n\n"
        f"📅 {target_event['date'].strftime('%d.%m.%Y')}, {target_event['time']}\n"
        f"📍 {target_event['location']}\n\n"
        f"Ждём вас!",
        get_main_keyboard())

def unregister_from_event(user_id, event_id=None, title=None):
    """Отменяет запись пользователя"""
    target_event = None
    
    if event_id:
        target_event = excel.get_event_by_id(event_id)
    elif title:
        events = excel.get_all_events()
        for e in events:
            if title.lower() in e['title'].lower():
                target_event = e
                break
    
    if not target_event:
        send_message(user_id, "❌ Мероприятие не найдено.", get_main_keyboard())
        return
    
    event_id = target_event['id']
    
    db.unregister_from_event(user_id, event_id)
    new_count = db.get_registration_count(event_id)
    excel.update_registered_count(target_event['row_index'], new_count)
    
    send_message(user_id, 
        f"❌ Запись на «{target_event['title']}» отменена.\n\n"
        f"Будем ждать вас на других мероприятиях!",
        get_main_keyboard())

def toggle_setting(user_id, setting_name):
    """Переключает настройку уведомлений"""
    settings = db.get_user_settings(user_id)
    setting_short = setting_name.replace('notifications_', '')
    current_value = settings.get(setting_short, False)
    new_value = 0 if current_value else 1
    db.update_notification_setting(user_id, setting_name, new_value)
    
    new_settings = db.get_user_settings(user_id)
    send_message(user_id, 
        "✅ Настройки обновлены!\n\n"
        "🔔 Настройки уведомлений\n\n"
        "Нажмите на кнопку, чтобы изменить:", 
        get_notifications_keyboard(new_settings))

# === ФОНОВЫЕ ЗАДАЧИ ===
def background_tasks():
    """Проверяет новые мероприятия и рассылает уведомления"""
    print("🔄 Фоновые задачи запущены (проверка каждые 30 минут)")
    while True:
        try:
            new_events = excel.get_new_events_for_mailing()
            for event in new_events:
                users = db.get_all_users_with_notifications('new_event')
                for user_id in users:
                    if not db.has_notification_been_sent(user_id, event['id'], 'new_event'):
                        msg = (
                            f"🆕 Новое мероприятие!\n\n"
                            f"📚 {event['title']}\n"
                            f"📅 {event['date'].strftime('%d.%m.%Y')}, {event['time']}\n"
                            f"📍 {event['location']}"
                        )
                        if event['description']:
                            msg += f"\n\n_{event['description'][:150]}..._"
                        send_message(user_id, msg)
                        db.log_notification(user_id, event['id'], 'new_event')
                
                excel.mark_as_sent(event['row_index'])
                print(f"✅ Разослано уведомление о: {event['title']}")
                
        except Exception as e:
            print(f"❌ Ошибка в фоновых задачах: {e}")
            
        time.sleep(1800)  # 30 минут

# === ЗАПУСК ===
if __name__ == "__main__":
    print("✅ Бот ВКонтакте запущен и слушает сообщения...")
    
    # Запускаем фоновые задачи в отдельном потоке
    threading.Thread(target=background_tasks, daemon=True).start()
    
    try:
        for event in longpoll.listen():
            if event.type == VkEventType.MESSAGE_NEW and event.to_me:
                handle_message(event)
    except KeyboardInterrupt:
        print("\n🛑 Бот остановлен.")