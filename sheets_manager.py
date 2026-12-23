import gspread
from datetime import datetime, timedelta
import hashlib

class SheetsManager:
    def __init__(self, credentials_file='google_credentials.json', sheet_name='Маяковки мероприятий бот'):
        self.gc = gspread.service_account(filename=credentials_file)
        self.sheet = self.gc.open(sheet_name).sheet1
    
    def get_all_events(self):
        """Получить все мероприятия из таблицы"""
        data = self.sheet.get_all_records()
        events = []
        
        for idx, row in enumerate(data, start=2):  # start=2, т.к. первая строка - заголовки
            if not row.get('Дата'):
                continue
            
            try:
                event_date = datetime.strptime(row['Дата'], '%d.%m.%Y').date()
                
                # Генерируем ID, если его нет
                event_id = row.get('ID', '')
                if not event_id:
                    event_id = self._generate_event_id(row['Дата'], row['Название'], row['Время'])
                    # Обновляем таблицу
                    self.sheet.update_cell(idx, 13, event_id)  # Колонка ID (M)
                
                events.append({
                    'row_index': idx,
                    'id': event_id,
                    'date': event_date,
                    'date_str': row['Дата'],
                    'title': row['Название'],
                    'time': row['Время'],
                    'category': row.get('Категория', ''),
                    'description': row.get('Описание', ''),
                    'location': row.get('Место', ''),
                    'price': row.get('Цена', ''),
                    'date_added': row.get('Дата добавления', ''),
                    'max_seats': int(row.get('Количество мест', 0)) if row.get('Количество мест') else 0,
                    'registered': int(row.get('Пойдут', 0)) if row.get('Пойдут') else 0,
                    'avg_rating': float(row.get('Ср. оценка', 0)) if row.get('Ср. оценка') else 0,
                    'mailing_status': row.get('Статус рассылки', 'Не отправлено'),
                    'cancel_reason': row.get('Причина отмены', '')
                })
            except Exception as e:
                print(f"Ошибка парсинга строки {idx}: {row}, ошибка: {e}")
        
        events.sort(key=lambda x: (x['date'], x['time']))
        return events
    
    def _generate_event_id(self, date, title, time):
        """Генерирует уникальный ID для мероприятия"""
        hash_string = f"{date}_{title}_{time}"
        return hashlib.md5(hash_string.encode()).hexdigest()[:8]
    
    def get_upcoming_events(self):
        """Получить только будущие мероприятия"""
        today = datetime.now().date()
        all_events = self.get_all_events()
        return [e for e in all_events if e['date'] >= today and e.get('mailing_status') != 'Отменено']
    
    def get_events_for_week(self, weeks_ahead=0):
        """Получить мероприятия на неделю (weeks_ahead=0 - эта неделя, 1 - следующая)"""
        today = datetime.now().date()
        start_date = today + timedelta(weeks=weeks_ahead)
        end_date = start_date + timedelta(days=7)
        
        all_events = self.get_all_events()
        return [e for e in all_events if start_date <= e['date'] < end_date and e.get('mailing_status') != 'Отменено']
    
    def get_event_by_id(self, event_id):
        """Получить мероприятие по ID"""
        all_events = self.get_all_events()
        for event in all_events:
            if event['id'] == event_id:
                return event
        return None
    
    def update_registered_count(self, row_index, count):
        """Обновить количество зарегистрированных"""
        self.sheet.update_cell(row_index, 11, count)  # Колонка "Пойдут" (K)
    
    def update_avg_rating(self, row_index, rating):
        """Обновить среднюю оценку"""
        self.sheet.update_cell(row_index, 12, rating)  # Колонка "Ср. оценка" (L)
    
    def update_mailing_status(self, row_index, status):
        """Обновить статус рассылки"""
        self.sheet.update_cell(row_index, 14, status)  # Колонка "Статус рассылки" (N)
    
    def get_new_events_for_mailing(self):
        """Получить мероприятия, которые ещё не были разосланы"""
        all_events = self.get_all_events()
        return [e for e in all_events if e['mailing_status'] == 'Не отправлено' and e['date'] >= datetime.now().date()]
    
    def mark_as_sent(self, row_index):
        """Пометить мероприятие как разосланное"""
        self.update_mailing_status(row_index, 'Отправлено')
    
    def get_canceled_events(self):
        """Получить отменённые мероприятия"""
        all_events = self.get_all_events()
        return [e for e in all_events if e.get('mailing_status') == 'Отменено']