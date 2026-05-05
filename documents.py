from docx import Document
from docx.shared import Pt, Cm
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.enum.table import WD_TABLE_ALIGNMENT
from datetime import datetime
from db import Database


def get_criteria_questions_from_db(db):
    """Получить соответствие критериев и вопросов из базы данных"""
    query = """
        SELECT qc.id as criteria_id, qc.name as criteria_name, 
               array_agg(q.question_number ORDER BY q.question_number) as questions
        FROM question_categories qc
        JOIN questions q ON q.category_id = qc.id
        GROUP BY qc.id, qc.name
        ORDER BY qc.id
    """
    result = db.execute_query(query)
    
    criteria_questions = {}
    criteria_names = {}
    
    if result:
        for row in result:
            criteria_id = row[0]
            criteria_name = row[1]
            questions = row[2] if row[2] else []
            criteria_questions[criteria_id] = questions
            criteria_names[criteria_id] = criteria_name
    
    return criteria_questions, criteria_names


def get_threshold_for_criteria(criteria_id, total_questions_in_criteria):
    """
    Получить пороговое значение для критерия.
    По умолчанию порог = 70% от количества вопросов в критерии
    """
    thresholds = {
        # Пример: для особых критериев можно задать свои пороги
    }
    
    if criteria_id in thresholds:
        return thresholds[criteria_id]
    
    # По умолчанию 70% (округляем вниз, минимум 1)
    threshold = int(total_questions_in_criteria * 0.7)
    return max(1, threshold)


def calculate_criteria_scores(survey_id):
    """Рассчитать баллы по критериям для конкретного опроса (динамически)"""
    db = Database(host="localhost", database="surveysdb", user="postgres", password="123")
    if db.connect():
        # Получаем все ответы для опроса
        answers_query = """
            SELECT q.question_number, sa.answer
            FROM survey_answers sa
            JOIN questions q ON sa.question_id = q.id
            WHERE sa.survey_id = %s
        """
        answers = db.execute_query(answers_query, (survey_id,))
        
        if not answers:
            db.close()
            return None
        
        # Преобразуем ответы в словарь: question_number -> answer ('+' или '-')
        answers_dict = {row[0]: row[1] for row in answers}
        
        # Получаем структуру критериев из БД
        criteria_questions, criteria_names = get_criteria_questions_from_db(db)
        
        if not criteria_questions:
            db.close()
            return None
        
        # Рассчитываем баллы по каждому критерию
        scores = {}
        for criteria_id, question_numbers in criteria_questions.items():
            total = 0
            for q_num in question_numbers:
                if q_num in answers_dict and answers_dict[q_num] == '+':
                    total += 1
            scores[criteria_id] = total
        
        db.close()
        return scores
    
    return None


def generate_group_protocol_doc(group_name, surveys_data):
    """Сформировать протокол для всей группы (динамический)"""
    doc = Document()
    
    # Настройка стилей
    style = doc.styles['Normal']
    style.font.name = 'Times New Roman'
    style.font.size = Pt(12)
    
    # Заголовок учебного заведения
    title = doc.add_paragraph()
    title.alignment = WD_ALIGN_PARAGRAPH.CENTER
    run = title.add_run('КГБПОУ «Красноярский политехнический техникум»')
    run.font.size = Pt(14)
    run.font.bold = True
    
    doc.add_paragraph()
    
    # Номер протокола и дата
    protocol_info = doc.add_paragraph()
    protocol_info.alignment = WD_ALIGN_PARAGRAPH.RIGHT
    current_date = datetime.now()
    months = ['января', 'февраля', 'марта', 'апреля', 'мая', 'июня', 
             'июля', 'августа', 'сентября', 'октября', 'ноября', 'декабря']
    protocol_info.add_run(f'Протокол №______ от «{current_date.day}» {months[current_date.month - 1]} {current_date.year}г.')
    
    doc.add_paragraph()
    
    # Место
    place = doc.add_paragraph()
    place.alignment = WD_ALIGN_PARAGRAPH.CENTER
    place.add_run('г. Красноярск')
    
    doc.add_paragraph()
    
    # Название исследования
    study_title = doc.add_paragraph()
    study_title.alignment = WD_ALIGN_PARAGRAPH.CENTER
    run = study_title.add_run('Первичная диагностика и выявление скрытых признаков «группы риска» среди')
    run.font.bold = True
    run = study_title.add_run('\nстудентов первого курса')
    run.font.bold = True
    
    group_header = doc.add_paragraph()
    group_header.alignment = WD_ALIGN_PARAGRAPH.CENTER
    group_header.add_run(f'группы {group_name if group_name else "___________"}')
    
    doc.add_paragraph()
    
    # Заголовок таблицы
    table_title = doc.add_paragraph()
    table_title.add_run('Таблица 1 – Результаты диагностики группы').bold = True
    
    doc.add_paragraph()
    
    # Получаем динамическую структуру критериев
    db = Database(host="localhost", database="surveysdb", user="postgres", password="123")
    if not db.connect():
        db.close()
        return doc
    
    criteria_questions, criteria_names = get_criteria_questions_from_db(db)
    db.close()
    
    if not criteria_questions:
        # Если нет критериев, создаем простую таблицу
        table = doc.add_table(rows=1 + len(surveys_data), cols=3)
        table.style = 'Table Grid'
        table.alignment = WD_TABLE_ALIGNMENT.CENTER
        
        header_row = table.rows[0]
        header_row.cells[0].text = '№ п/п'
        header_row.cells[1].text = 'ФИО'
        header_row.cells[2].text = 'Результат'
        
        for idx, survey in enumerate(surveys_data, 1):
            data_row = table.rows[idx]
            data_row.cells[0].text = str(idx)
            data_row.cells[1].text = f"{survey[1]} {survey[2]} {survey[3] or ''}".strip()
            data_row.cells[2].text = 'Завершен'
        
        return doc
    
    # Подготавливаем пороговые значения для каждого критерия
    criteria_thresholds = {}
    for criteria_id, questions in criteria_questions.items():
        criteria_thresholds[criteria_id] = get_threshold_for_criteria(criteria_id, len(questions))
    
    criteria_list = sorted(criteria_questions.keys())
    num_criteria = len(criteria_list)
    
    # Создаём таблицу: колонка №, ФИО + по одной колонке на каждый критерий
    table = doc.add_table(rows=2 + len(surveys_data), cols=2 + num_criteria)
    table.style = 'Table Grid'
    table.alignment = WD_TABLE_ALIGNMENT.CENTER
    
    # Настройка ширины колонок
    col_widths = [Cm(1.0), Cm(4.0)] + [Cm(1.5) for _ in range(num_criteria)]
    for i, width in enumerate(col_widths):
        if i < len(table.columns):
            table.columns[i].width = width
    
    # Заполняем первую строку заголовка
    header_row1 = table.rows[0]
    header_row1.cells[0].text = '№ п/п'
    header_row1.cells[1].text = 'ФИО'
    
    for idx, criteria_id in enumerate(criteria_list):
        criteria_name = criteria_names.get(criteria_id, f'Критерий {criteria_id}')
        threshold = criteria_thresholds[criteria_id]
        short_name = criteria_name[:20] + '...' if len(criteria_name) > 20 else criteria_name
        header_row1.cells[2 + idx].text = f'{short_name}\n(N < {threshold})'
    
    for cell in header_row1.cells:
        for paragraph in cell.paragraphs:
            for run in paragraph.runs:
                run.font.bold = True
                run.font.size = Pt(10)
            paragraph.alignment = WD_ALIGN_PARAGRAPH.CENTER
    
    # Заполняем данными студентов
    for idx, survey in enumerate(surveys_data, 1):
        survey_id = survey[0]
        last_name = survey[1]
        first_name = survey[2]
        middle_name = survey[3] or ''
        
        scores = calculate_criteria_scores(survey_id)
        data_row = table.rows[1 + idx]
        
        data_row.cells[0].text = str(idx)
        data_row.cells[1].text = f"{last_name} {first_name} {middle_name}".strip()
        
        if scores:
            for col_idx, criteria_id in enumerate(criteria_list):
                score = scores.get(criteria_id, 0)
                data_row.cells[2 + col_idx].text = str(score)
        else:
            for col_idx in range(num_criteria):
                data_row.cells[2 + col_idx].text = '0'
        
        for cell in data_row.cells:
            for paragraph in cell.paragraphs:
                paragraph.alignment = WD_ALIGN_PARAGRAPH.CENTER
                for run in paragraph.runs:
                    run.font.size = Pt(11)
    
    # Добавляем подписи
    doc.add_paragraph()
    doc.add_paragraph()
    
    signature = doc.add_paragraph()
    signature.alignment = WD_ALIGN_PARAGRAPH.RIGHT
    signature.add_run('Педагог-психолог: __________________ /__________________/').bold = True
    
    return doc


def generate_answer_sheet_doc(survey, answers):
    """Сформировать бланк ответов для студента (динамический)"""
    doc = Document()
    
    # Настройка стилей
    style = doc.styles['Normal']
    style.font.name = 'Times New Roman'
    style.font.size = Pt(12)
    
    # Заголовок бланка
    title = doc.add_paragraph()
    title.alignment = WD_ALIGN_PARAGRAPH.CENTER
    run = title.add_run('Бланк ответов к опроснику')
    run.font.size = Pt(14)
    run.font.bold = True
    
    doc.add_paragraph()
    
    # Дата заполнения
    current_date = datetime.now()
    survey_date = survey[1] if survey[1] else current_date
    months = ['января', 'февраля', 'марта', 'апреля', 'мая', 'июня', 
             'июля', 'августа', 'сентября', 'октября', 'ноября', 'декабря']
    
    date_paragraph = doc.add_paragraph()
    date_run = date_paragraph.add_run(f'Дата заполнения: «{survey_date.day}» '
                                      f'{months[survey_date.month - 1]} '
                                      f'{survey_date.year}г.')
    date_run.font.size = Pt(12)
    
    doc.add_paragraph()
    
    # Информация о студенте
    group_name = survey[7] if len(survey) > 7 and survey[7] else '___________'
    birth_date = survey[5].strftime('%d.%m.%Y') if len(survey) > 5 and survey[5] else '___________'
    gender = survey[6] if len(survey) > 6 and survey[6] else '___________'
    full_name = f"{survey[2]} {survey[3]} {survey[4] or ''}".strip()
    
    info_paragraph = doc.add_paragraph()
    info_paragraph.add_run(f'Группа: {group_name}           Дата рождения: {birth_date}           Пол: {gender}')
    
    doc.add_paragraph()
    
    name_paragraph = doc.add_paragraph()
    name_paragraph.add_run(f'Фамилия, имя: {full_name}')
    
    doc.add_paragraph()
    
    # Инструкция
    instruction = doc.add_paragraph()
    instruction.add_run('Инструкция: Прочитайте вопрос и в бланке ответов поставьте знак «+», если вы согласны с ним, '
                       'и знак «-», если не согласны с ним. Работайте как можно быстрее, долго не раздумывайте')
    instruction.alignment = WD_ALIGN_PARAGRAPH.LEFT
    
    doc.add_paragraph()
    
    # Получаем все вопросы из БД
    db = Database()
    if not db.connect():
        table = doc.add_table(rows=1, cols=2)
        table.style = 'Table Grid'
        table.rows[0].cells[0].text = 'Ошибка'
        table.rows[0].cells[1].text = 'Не удалось загрузить вопросы из базы данных'
        return doc
    
    questions_query = """
        SELECT question_number, question_text 
        FROM questions 
        ORDER BY question_number
    """
    all_questions = db.execute_query(questions_query)
    db.close()
    
    if not all_questions:
        table = doc.add_table(rows=1, cols=2)
        table.style = 'Table Grid'
        table.rows[0].cells[0].text = 'Нет вопросов'
        table.rows[0].cells[1].text = 'В опроснике пока нет вопросов'
        return doc
    
    total_questions = len(all_questions)
    
    # Определяем оптимальное количество колонок
    if total_questions <= 40:
        cols_per_row = 4
    elif total_questions <= 60:
        cols_per_row = 6
    else:
        cols_per_row = 8
    
    pairs_per_row = cols_per_row // 2
    rows_needed = (total_questions + pairs_per_row - 1) // pairs_per_row
    
    # Создаем таблицу
    table = doc.add_table(rows=rows_needed, cols=cols_per_row)
    table.style = 'Table Grid'
    
    col_width = Cm(2.0) if cols_per_row <= 6 else Cm(1.8)
    for i in range(cols_per_row):
        table.columns[i].width = col_width
    
    # Заполняем таблицу вопросами
    question_idx = 0
    for row_idx in range(rows_needed):
        row = table.rows[row_idx]
        for pair_idx in range(pairs_per_row):
            num_col_idx = pair_idx * 2
            answer_col_idx = pair_idx * 2 + 1
            
            if question_idx < total_questions:
                question_num = all_questions[question_idx][0]
                answer = answers.get(question_num, '')
                
                num_cell = row.cells[num_col_idx]
                num_cell.text = str(question_num)
                for paragraph in num_cell.paragraphs:
                    paragraph.alignment = WD_ALIGN_PARAGRAPH.CENTER
                    for run in paragraph.runs:
                        run.font.size = Pt(11)
                        run.font.bold = True
                
                answer_cell = row.cells[answer_col_idx]
                answer_cell.text = answer
                for paragraph in answer_cell.paragraphs:
                    paragraph.alignment = WD_ALIGN_PARAGRAPH.CENTER
                    for run in paragraph.runs:
                        run.font.size = Pt(11)
            else:
                row.cells[num_col_idx].text = ''
                row.cells[answer_col_idx].text = ''
            
            question_idx += 1
    
    return doc