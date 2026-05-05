def get_all_questions(db):
    """ Получение всех вопросов из БД с информацией о категориях """
    query = """
        SELECT q.id, q.question_number, q.question_text, q.category_id, qc.name as category_name
        FROM questions q
        JOIN question_categories qc ON q.category_id = qc.id
        ORDER BY q.question_number
    """
    result = db.execute_query(query)
    return result if result else []


def get_questions_list(db):
    """ Получение списка вопросов для опросника (номер и текст) """
    query = """
        SELECT question_number, question_text
        FROM questions
        ORDER BY question_number
    """
    result = db.execute_query(query)
    return result if result else []


def get_total_questions_count(db):
    """ Получение общего количества вопросов в опроснике """
    query = "SELECT COUNT(*) FROM questions"
    result = db.execute_query(query)
    return result[0][0] if result else 0


def get_questions_paginated(db, page, per_page=5):
    """ Получение вопросов с пагинацией """
    total_questions = get_total_questions_count(db)
    total_pages = (total_questions + per_page - 1) // per_page if total_questions > 0 else 1
    
    if page < 1:
        page = 1
    if page > total_pages:
        page = total_pages
    
    offset = (page - 1) * per_page
    
    query = """
        SELECT question_number, question_text
        FROM questions
        ORDER BY question_number
        LIMIT %s OFFSET %s
    """
    result = db.execute_query(query, (per_page, offset))
    
    return (result if result else [], total_questions, total_pages)


def get_question_by_id(db, question_id):
    """ Получение вопроса по ID """
    query = """
        SELECT id, question_number, category_id, question_text 
        FROM questions 
        WHERE id = %s
    """
    result = db.execute_query(query, (question_id,))
    return result[0] if result else None


def get_question_by_number(db, question_number):
    """ Получение вопроса по его номеру """
    query = """
        SELECT id, question_number, category_id, question_text 
        FROM questions 
        WHERE question_number = %s
    """
    result = db.execute_query(query, (question_number,))
    return result[0] if result else None


def add_question(db, question_number, category_id, question_text):
    """ Добавление нового вопроса """
    # Проверяем, не существует ли вопрос с таким номером
    existing = get_question_by_number(db, question_number)
    if existing:
        return False, "Вопрос с номером %s уже существует" % question_number
    
    # Проверяем, существует ли категория
    check_cat_query = "SELECT id FROM question_categories WHERE id = %s"
    cat_exists = db.execute_query(check_cat_query, (category_id,))
    if not cat_exists:
        return False, "Выбранная категория не существует"
    
    insert_query = """
        INSERT INTO questions (question_number, category_id, question_text)
        VALUES (%s, %s, %s)
    """
    db.execute_insert(insert_query, (question_number, category_id, question_text))
    db.conn.commit()
    return True, "Вопрос успешно добавлен"


def update_question(db, question_id, question_number, category_id, question_text):
    """ Изменение существующего вопроса """
    # Проверяем, не занят ли номер другим вопросом
    check_query = """
        SELECT id FROM questions 
        WHERE question_number = %s AND id != %s
    """
    existing = db.execute_query(check_query, (question_number, question_id))
    if existing:
        return False, "Вопрос с номером %s уже существует" % question_number
    
    # Проверяем, существует ли категория
    check_cat_query = "SELECT id FROM question_categories WHERE id = %s"
    cat_exists = db.execute_query(check_cat_query, (category_id,))
    if not cat_exists:
        return False, "Выбранная категория не существует"
    
    update_query = """
        UPDATE questions 
        SET question_number = %s, category_id = %s, question_text = %s
        WHERE id = %s
    """
    db.execute_insert(update_query, (question_number, category_id, question_text, question_id))
    db.conn.commit()
    return True, "Вопрос успешно обновлен"


def delete_question(db, question_id):
    """ Удаление вопроса """
    # Проверяем, есть ли ответы на этот вопрос
    check_query = """
        SELECT COUNT(*) FROM survey_answers sa
        JOIN questions q ON sa.question_id = q.id
        WHERE q.id = %s
    """
    answers_count = db.execute_query(check_query, (question_id,))
    
    if answers_count and answers_count[0][0] > 0:
        return False, "Невозможно удалить вопрос, так как на него уже есть ответы (%s шт.)" % answers_count[0][0]
    
    delete_query = "DELETE FROM questions WHERE id = %s"
    db.execute_insert(delete_query, (question_id,))
    db.conn.commit()
    return True, "Вопрос успешно удален"


def reorder_question_numbers(db):
    """
    Последовательная перенумерация вопросов (1, 2, 3...).
    Используется после удаления вопросов для восстановления нумерации
    """
    try:
        # Получаем все вопросы, отсортированные по текущему номеру
        query = "SELECT id FROM questions ORDER BY question_number"
        questions = db.execute_query(query)
        
        if not questions:
            return True
        
        # Обновляем номера последовательно
        for idx, (q_id,) in enumerate(questions, start=1):
            update_query = "UPDATE questions SET question_number = %s WHERE id = %s"
            db.execute_insert(update_query, (idx, q_id))
        
        db.conn.commit()
        return True
    except Exception as e:
        db.conn.rollback()
        print("Error reordering questions: %s" % e)
        return False


# ========== Функции для работы с категориями ==========

def get_all_categories(db):
    """ Получение всех категори2 с количеством вопросов в каждой """
    query = """
        SELECT qc.id, qc.name, COUNT(q.id) as questions_count
        FROM question_categories qc
        LEFT JOIN questions q ON qc.id = q.category_id
        GROUP BY qc.id, qc.name
        ORDER BY qc.id
    """
    result = db.execute_query(query)
    return result if result else []


def get_categories_list(db):
    """ Получение списка категорий (id, name) для выпадающих списков """
    query = "SELECT id, name FROM question_categories ORDER BY id"
    result = db.execute_query(query)
    return result if result else []


def get_category_by_id(db, category_id):
    """ Получение категорию по ID """
    query = "SELECT id, name FROM question_categories WHERE id = %s"
    result = db.execute_query(query, (category_id,))
    return result[0] if result else None


def add_category(db, name):
    """Добавление новой категории"""
    try:
        # Проверяем, существует ли категория с таким названием
        check_query = "SELECT id FROM question_categories WHERE name = %s"
        existing = db.execute_query(check_query, (name,))
        if existing:
            return False, "Категория с таким названием уже существует"
        
        # Вставляем без указания ID (пусть база данных сама определяет)
        query = """
            INSERT INTO question_categories (name) 
            VALUES (%s)
            RETURNING id
        """
        result = db.execute_query(query, (name,))
        db.conn.commit()
        
        # Если последовательность всё равно даёт большие числа, сбрасываем её
        reset_sequence_query = """
            SELECT setval('question_categories_id_seq', 
                COALESCE((SELECT MAX(id) FROM question_categories), 1), true)
        """
        db.execute_query(reset_sequence_query)
        db.conn.commit()
        
        return True, "Категория успешно добавлена"
    except Exception as e:
        db.conn.rollback()
        return False, f"Ошибка при добавлении категории: {str(e)}"


def update_category(db, category_id, category_name):
    """ Изменение категории """
    category_name = category_name.strip()
    if not category_name:
        return False, "Название категории не может быть пустым"
    
    # Проверяем, не занято ли название другой категорией
    check_query = "SELECT id FROM question_categories WHERE name = %s AND id != %s"
    existing = db.execute_query(check_query, (category_name, category_id))
    
    if existing:
        return False, "Категория с таким названием уже существует"
    
    update_query = "UPDATE question_categories SET name = %s WHERE id = %s"
    db.execute_insert(update_query, (category_name, category_id))
    db.conn.commit()
    return True, "Категория успешно обновлена"


def delete_category(db, category_id):
    """ Удаление категории """
    # Проверяем, есть ли вопросы в этой категории
    check_query = "SELECT COUNT(*) FROM questions WHERE category_id = %s"
    questions_count = db.execute_query(check_query, (category_id,))
    
    if questions_count and questions_count[0][0] > 0:
        return False, "Невозможно удалить категорию, так как в ней есть %s вопросов. Сначала переместите или удалите вопросы." % questions_count[0][0]
    
    delete_query = "DELETE FROM question_categories WHERE id = %s"
    db.execute_insert(delete_query, (category_id,))
    db.conn.commit()
    return True, "Категория успешно удалена"