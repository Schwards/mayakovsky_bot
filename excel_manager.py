import openpyxl
from datetime import datetime, timedelta
import hashlib
import os
import time

class ExcelManager:
    def __init__(self, excel_file='мероприятия.xlsx'):
        self.file_path = excel_file
        self.max_retries = 5
        self.retry_delay = 2
        self._ensure_file_exists()
    
    def _ensure_file_exists(self):
        if not os.path.exists(self.file_path):
            raise FileNotFoundError(f"Файл {self.file_path} не найден!")
    
    def _get_workbook(self):
        for attempt in range(self.max_retries):
            try:
                return openpyxl.load_workbook(self.file_path, data_only=True)
            except PermissionError:
                if attempt < self.max_retries - 1:
                    print(f"⚠️ Файл занят, повторная попытка через {self.retry_delay} сек...")
                    time.sleep(self.retry_delay)
                else:
                    raise
            except FileNotFoundError:
                raise
    
    def _save_workbook(self, wb):
        for attempt in range(self.max_retries):
            try:
                wb.save(self.file_path)
                return
            except PermissionError:
                if attempt < self.max_retries - 1:
                    print(f"⚠️ Не удалось сохранить файл, повторная попытка через {self.retry_delay} сек...")
                    time.sleep(self.retry_delay)
                else:
                    print(f"❌ Не удалось сохранить файл после {self.max_retries} попыток")
                    raise
    
    def get_all_events(self):
        """Получить все мероприятия из таблицы"""
        print(f"📂 Открываю файл: {self.file_path}")
        wb = self._get_workbook()
        sheet = wb.active
        events = []
        
        for idx, row in enumerate(sheet.iter_rows(min_row=2, values_only=True), start=2):
            if not row[0]:
                continue
            
            try:
                # Парсим дату
                date_value = row[0]
                if isinstance(date_value, datetime):
                    event_date = date_value.date()
                    date_str = date_value.strftime('%d.%m.%Y')
                else:
                    date_str = str(date_value)
                    event_date = datetime.strptime(date_str, '%d.%m.%Y').date()
                
                # Парсим время
                time_value = row[2]
                if hasattr(time_value, 'strftime'):
                    time_str = time_value.strftime('%H:%M')
                else:
                    time_str = str(time_value) if time_value else '00:00'
                
                # Генерируем ID (НЕ записываем его обратно в файл!)
                # Передаём idx для стабильности
                event_id = row[11] if row[11] else self._generate_event_id(date_str, str(row[1]), time_str, idx)
                
                events.append({
                    'row_index': idx,
                    'id': event_id,
                    'date': event_date,
                    'date_str': date_str,
                    'title': str(row[1]) if row[1] else '',
                    'time': time_str,
                    'category': str(row[3]) if row[3] else '',
                    'description': str(row[4]) if row[4] else '',
                    'location': str(row[5]) if row[5] else '',
                    'price': str(row[6]) if row[6] else '',
                    'date_added': str(row[7]) if row[7] else '',
                    'max_seats': int(row[8]) if row[8] else 0,
                    'registered': int(row[9]) if row[9] else 0,
                    'avg_rating': float(row[10]) if row[10] else 0.0,
                    'mailing_status': str(row[12]) if row[12] else 'Не отправлено',
                    'cancel_reason': str(row[13]) if row[13] else ''
                })
                
                print(f"✅ Прочитано мероприятие: {date_str} {time_str} — {row[1]} (ID: {event_id})")
                
            except Exception as e:
                print(f"❌ Ошибка парсинга строки {idx}: {e}")
                continue
        
        wb.close()
        events.sort(key=lambda x: (x['date'], x['time']))
        print(f"✅ Всего прочитано мероприятий: {len(events)}")
        return events
    
    def _generate_event_id(self, date, title, time, row_index):
        """Генерирует уникальный и стабильный ID для мероприятия"""
        # Используем номер строки для гарантии уникальности и стабильности
        hash_string = f"{row_index}_{date}_{title}_{time}"
        return hashlib.md5(hash_string.encode()).hexdigest()[:8]
    
    def get_upcoming_events(self):
        today = datetime.now().date()
        print(f"🔍 Сегодня: {today}")
        all_events = self.get_all_events()
        print(f"🔍 Всего мероприятий: {len(all_events)}")
        
        for event in all_events:
            print(f"  📅 {event['date']} — {event['title']} (будущее? {event['date'] >= today}, статус: {event.get('mailing_status')})")
        
        filtered = [e for e in all_events if e['date'] >= today and e.get('mailing_status') != 'Отменено']
        print(f"✅ Будущих мероприятий: {len(filtered)}")
        
        return filtered
    
    def get_events_for_week(self, weeks_ahead=0):
        today = datetime.now().date()
        start_date = today + timedelta(weeks=weeks_ahead)
        end_date = start_date + timedelta(days=7)
        
        print(f"🔍 Фильтр дат: от {start_date} до {end_date}")
        
        all_events = self.get_all_events()
        print(f"🔍 Всего мероприятий в файле: {len(all_events)}")
        
        for event in all_events:
            print(f"  📅 {event['date']} — {event['title']} (в диапазоне? {start_date <= event['date'] < end_date})")
        
        filtered = [e for e in all_events if start_date <= event['date'] < end_date and e.get('mailing_status') != 'Отменено']
        print(f"✅ После фильтрации: {len(filtered)} мероприятий")
        
        return filtered
    
    def get_event_by_id(self, event_id):
        all_events = self.get_all_events()
        for event in all_events:
            if event['id'] == event_id:
                return event
        return None
    
    def update_registered_count(self, row_index, count):
        try:
            wb = self._get_workbook()
            sheet = wb.active
            sheet.cell(row=row_index, column=10, value=count)
            self._save_workbook(wb)
            wb.close()
        except Exception as e:
            print(f"❌ Ошибка обновления счётчика: {e}")
    
    def update_avg_rating(self, row_index, rating):
        try:
            wb = self._get_workbook()
            sheet = wb.active
            sheet.cell(row=row_index, column=11, value=rating)
            self._save_workbook(wb)
            wb.close()
        except Exception as e:
            print(f"❌ Ошибка обновления рейтинга: {e}")
    
    def update_mailing_status(self, row_index, status):
        try:
            wb = self._get_workbook()
            sheet = wb.active
            sheet.cell(row=row_index, column=13, value=status)
            self._save_workbook(wb)
            wb.close()
        except Exception as e:
            print(f"❌ Ошибка обновления статуса рассылки: {e}")
    
    def get_new_events_for_mailing(self):
        all_events = self.get_all_events()
        return [e for e in all_events if e['mailing_status'] == 'Не отправлено' and e['date'] >= datetime.now().date()]
    
    def mark_as_sent(self, row_index):
        self.update_mailing_status(row_index, 'Отправлено')
    
    def get_canceled_events(self):
        all_events = self.get_all_events()
        return [e for e in all_events if e.get('mailing_status') == 'Отменено']