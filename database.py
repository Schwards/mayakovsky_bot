
import sqlite3
from datetime import datetime

class Database:
    def __init__(self, db_file='bot_database.db'):
        self.conn = sqlite3.connect(db_file, check_same_thread=False)
        self.cursor = self.conn.cursor()
        self._create_tables()
    
    def _create_tables(self):
        """Создаёт таблицы, если их нет"""
        self.cursor.execute('''
            CREATE TABLE IF NOT EXISTS users (
                user_id INTEGER PRIMARY KEY,
                username TEXT,
                notifications_new_events BOOLEAN DEFAULT 1,
                notifications_day_before BOOLEAN DEFAULT 1,
                notifications_hours_before BOOLEAN DEFAULT 1,
                registered_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        ''')
        
        self.cursor.execute('''
            CREATE TABLE IF NOT EXISTS registrations (
                user_id INTEGER,
                event_id TEXT,
                registered_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                PRIMARY KEY (user_id, event_id)
            )
        ''')
        
        self.cursor.execute('''
            CREATE TABLE IF NOT EXISTS ratings (
                user_id INTEGER,
                event_id TEXT,
                rating INTEGER,
                rated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                PRIMARY KEY (user_id, event_id)
            )
        ''')
        
        self.cursor.execute('''
            CREATE TABLE IF NOT EXISTS notification_log (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER,
                event_id TEXT,
                notification_type TEXT,
                sent_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        ''')
        
        self.conn.commit()
    
    def add_user(self, user_id, username):
        """Добавляет пользователя"""
        self.cursor.execute(
            'INSERT OR IGNORE INTO users (user_id, username) VALUES (?, ?)',
            (user_id, username)
        )
        self.conn.commit()
    
    def get_user_settings(self, user_id):
        """Получает настройки уведомлений пользователя"""
        self.cursor.execute(
            'SELECT notifications_new_events, notifications_day_before, notifications_hours_before FROM users WHERE user_id = ?',
            (user_id,)
        )
        result = self.cursor.fetchone()
        if result:
            return {
                'new_events': bool(result[0]),
                'day_before': bool(result[1]),
                'hours_before': bool(result[2])
            }
        return None
    
    def update_notification_setting(self, user_id, setting_name, value):
        """Обновляет настройку уведомлений"""
        self.cursor.execute(
            f'UPDATE users SET {setting_name} = ? WHERE user_id = ?',
            (value, user_id)
        )
        self.conn.commit()
    
    def register_for_event(self, user_id, event_id):
        """Регистрирует пользователя на мероприятие"""
        try:
            self.cursor.execute(
                'INSERT INTO registrations (user_id, event_id) VALUES (?, ?)',
                (user_id, event_id)
            )
            self.conn.commit()
            return True
        except sqlite3.IntegrityError:
            return False  # Уже зарегистрирован
    
    def unregister_from_event(self, user_id, event_id):
        """Отменяет регистрацию"""
        self.cursor.execute(
            'DELETE FROM registrations WHERE user_id = ? AND event_id = ?',
            (user_id, event_id)
        )
        self.conn.commit()
    
    def get_user_registrations(self, user_id):
        """Получает все регистрации пользователя"""
        self.cursor.execute(
            'SELECT event_id FROM registrations WHERE user_id = ?',
            (user_id,)
        )
        return [row[0] for row in self.cursor.fetchall()]
    
    def get_registered_users(self, event_id):
        """Получает всех зарегистрированных на мероприятие"""
        self.cursor.execute(
            'SELECT user_id FROM registrations WHERE event_id = ?',
            (event_id,)
        )
        return [row[0] for row in self.cursor.fetchall()]
    
    def get_registration_count(self, event_id):
        """Получает количество зарегистрированных"""
        self.cursor.execute(
            'SELECT COUNT(*) FROM registrations WHERE event_id = ?',
            (event_id,)
        )
        return self.cursor.fetchone()[0]
    
    def is_registered(self, user_id, event_id):
        """Проверяет, зарегистрирован ли пользователь"""
        self.cursor.execute(
            'SELECT 1 FROM registrations WHERE user_id = ? AND event_id = ?',
            (user_id, event_id)
        )
        return self.cursor.fetchone() is not None
    
    def add_rating(self, user_id, event_id, rating):
        """Добавляет оценку"""
        self.cursor.execute(
            'INSERT OR REPLACE INTO ratings (user_id, event_id, rating) VALUES (?, ?, ?)',
            (user_id, event_id, rating)
        )
        self.conn.commit()
    
    def get_event_ratings(self, event_id):
        """Получает все оценки мероприятия"""
        self.cursor.execute(
            'SELECT rating FROM ratings WHERE event_id = ?',
            (event_id,)
        )
        return [row[0] for row in self.cursor.fetchall()]
    
    def get_average_rating(self, event_id):
        """Получает среднюю оценку"""
        ratings = self.get_event_ratings(event_id)
        if not ratings:
            return 0
        return sum(ratings) / len(ratings)
    
    def has_rated(self, user_id, event_id):
        """Проверяет, оценил ли пользователь мероприятие"""
        self.cursor.execute(
            'SELECT 1 FROM ratings WHERE user_id = ? AND event_id = ?',
            (user_id, event_id)
        )
        return self.cursor.fetchone() is not None
    
    def log_notification(self, user_id, event_id, notification_type):
        """Логирует отправленное уведомление"""
        self.cursor.execute(
            'INSERT INTO notification_log (user_id, event_id, notification_type) VALUES (?, ?, ?)',
            (user_id, event_id, notification_type)
        )
        self.conn.commit()
    
    def has_notification_been_sent(self, user_id, event_id, notification_type):
        """Проверяет, было ли уже отправлено уведомление"""
        self.cursor.execute(
            'SELECT 1 FROM notification_log WHERE user_id = ? AND event_id = ? AND notification_type = ?',
            (user_id, event_id, notification_type)
        )
        return self.cursor.fetchone() is not None
    
    def get_all_users_with_notifications(self, notification_type):
        """Получает всех пользователей с включёнными уведомлениями определённого типа"""
        setting_map = {
            'new_event': 'notifications_new_events',
            'day_before': 'notifications_day_before',
            'hours_before': 'notifications_hours_before'
        }
        setting_name = setting_map.get(notification_type)
        if not setting_name:
            return []
        
        self.cursor.execute(
            f'SELECT user_id FROM users WHERE {setting_name} = 1'
        )
        return [row[0] for row in self.cursor.fetchall()]