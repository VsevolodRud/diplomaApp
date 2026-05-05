import psycopg2
from psycopg2 import Error
import os

class Database:
    def __init__(self, host=None, database=None, user=None, password=None):
        # Если параметры не переданы, берем из переменных окружения
        self.host = host or os.environ.get('DB_HOST', 'localhost')
        self.database = database or os.environ.get('DB_NAME', 'surveysdb')
        self.user = user or os.environ.get('DB_USER', 'postgres')
        self.password = password or os.environ.get('DB_PASSWORD', '123')
        self.conn = None

    def connect(self):
        try:
            # Пытаемся подключиться по отдельным параметрам
            self.conn = psycopg2.connect(
                host=self.host, 
                database=self.database, 
                user=self.user, 
                password=self.password
            )
            return self.conn
        except Error as e:
            # Если не получилось отдельными параметрами, пробуем через DATABASE_URL
            try:
                database_url = os.environ.get('DATABASE_URL')
                if database_url:
                    # Render выдает строку postgres://, а psycopg2 требует postgresql://
                    if database_url.startswith('postgres://'):
                        database_url = database_url.replace('postgres://', 'postgresql://', 1)
                    self.conn = psycopg2.connect(database_url)
                    return self.conn
            except Error as e2:
                print(f"Ошибка подключения к базе данных через DATABASE_URL: {e2}")
            
            print(f"Ошибка подключения к базе данных: {e}")
            return None
        
    def close(self):
        if self.conn:
            self.conn.close()

    def execute_query(self, query, params=None):
        if not self.conn:
            return None
        try:
            cur = self.conn.cursor()
            if params:
                cur.execute(query, params)
            else:
                cur.execute(query)
            result = cur.fetchall()
            cur.close()
            return result
        except Error as e:
            print(f"Ошибка выполнения запроса: {e}")
            return None
        
    def execute_insert(self, query, params=None):
        if not self.conn:
            return False
        try:
            cur = self.conn.cursor()
            if params:
                cur.execute(query, params)
            else:
                cur.execute(query)
            self.conn.commit()
            cur.close()
            return True
        except Error as e:
            self.conn.rollback()
            print(f"Ошибка выполнения запроса: {e}")
            return False
        
    def get_id_by_name(self, table, name_column, name_value):
        query = f"SELECT * FROM {table} WHERE {name_column} = %s"
        result = self.execute_query(query, (name_value,))
        return result[0][0] if result else None